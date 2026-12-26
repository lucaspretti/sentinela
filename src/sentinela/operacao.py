"""Comandos de operação: a chave de parada, o painel e a trilha de um caso.

    sentinela ver --arquivo parada.json
    sentinela parar --arquivo parada.json --causa "motivo" [--tudo]
    sentinela suspender --arquivo parada.json --fonte exemplo.com
    sentinela liberar --arquivo parada.json --fonte exemplo.com
    sentinela religar --arquivo parada.json

    sentinela painel --banco sentinela.db --saida painel.html --parada parada.json
    sentinela seguir <começo do id> --banco sentinela.db

    sentinela contestar <palavras da alegação ou começo do id> --banco sentinela.db
    sentinela contestacoes --banco sentinela.db
    sentinela analisar [começo do id] --banco sentinela.db

Religar e liberar perguntam quem é, a causa e o teste novo. Eles, contestar e analisar só funcionam
com uma pessoa no terminal.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import indicadores, painel, revisao, trilha
from .config import FUSO
from .enderecos import EnderecoRecusado
from .parada import ChaveDeParada, Nivel, anotar, gravar_arquivo, host_da_fonte, ler_arquivo, so_eu, tirado
from .registro import Registro
from .segredos import do_ambiente

CHAVE_DE_PSEUDONIMO = "SENTINELA_CHAVE_DE_PSEUDONIMO"


def ha_pessoa_no_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def agora_aqui() -> datetime:
    return datetime.now(ZoneInfo(FUSO))


def problema(caminho: Path) -> str:
    """Por que este arquivo não serve de chave de parada. Sem arquivo, tudo parece parado: é preciso dizer.

    Um arquivo que existe e só não pôde ser lido agora não é problema daqui: parar ainda tenta tirá-lo do lugar.
    """
    try:
        ler_arquivo(caminho)
    except FileNotFoundError:
        return "" if tirado(caminho).exists() else f"não achei {caminho}"
    except (ValueError, IsADirectoryError, NotADirectoryError):
        return f"{caminho} não é um arquivo de parada, ou está estragado"
    except OSError:
        pass
    return ""


def _teste_novo(historico: list[dict], teste: str) -> None:
    if any(evento.get("teste") == teste for evento in historico):
        raise ValueError("o teste precisa ser novo, feito depois da parada")


def liberar(caminho: Path, fonte: str, *, responsavel: str, causa: str, teste: str) -> None:
    """Uma fonte suspensa volta a valer. Não mexe no nível nem nas outras fontes."""
    if not (responsavel.strip() and causa.strip() and teste.strip()):
        raise ValueError("faltam responsável, causa ou teste")
    host = host_da_fonte(fonte)
    with so_eu(caminho):
        dados = ler_arquivo(caminho)
        suspensas = dados.get("fontes_suspensas", [])
        if host not in suspensas:
            raise ValueError(f"{host} não está suspensa. Suspensas: {', '.join(suspensas) or 'nenhuma'}")
        _teste_novo(dados.get("historico", []), teste)
        dados["fontes_suspensas"] = [s for s in suspensas if s != host]
        anotar(dados, liberou=host, responsavel=responsavel, causa=causa, teste=teste)
        gravar_arquivo(caminho, dados)


def religar(caminho: Path, *, responsavel: str, causa: str, teste: str, agora: datetime) -> None:
    """Liga pela primeira vez ou depois de uma parada. As fontes suspensas continuam suspensas."""
    if not (responsavel.strip() and causa.strip() and teste.strip()):
        raise ValueError("faltam responsável, causa ou teste")
    with so_eu(caminho):
        dados = {}
        for origem in (caminho, tirado(caminho)):
            if origem.exists():
                dados = ler_arquivo(origem)
                break
        historico = dados.get("historico", [])
        _teste_novo(historico, teste)
        historico.append(
            {"religou": responsavel, "causa": causa, "teste": teste, "em": agora.isoformat(timespec="seconds")}
        )
        gravar_arquivo(
            caminho,
            {"nivel": 0, "causa": "", "fontes_suspensas": dados.get("fontes_suspensas", []), "historico": historico},
        )
        tirado(caminho).unlink(missing_ok=True)


def _painel(op: argparse.Namespace) -> str:
    if not 1 <= op.dias <= 90:
        raise ValueError("o período vai de 1 a 90 dias")
    agora = datetime.now(ZoneInfo(FUSO))
    ate = op.ate or agora.date()
    numeros = indicadores.calcular(
        op.banco, de=ate - timedelta(days=op.dias - 1), ate=ate, agora=agora, testes=op.testes
    )
    estado = ChaveDeParada(op.parada).estado() if op.parada else None
    op.saida.write_text(painel.montar(numeros, parada=estado, agora=agora), "utf-8")
    return f"Painel em {op.saida}"


def _perguntar(acao: str, *perguntas: str) -> list[str] | None:
    """As respostas, ou nada se a pessoa não digitou a palavra que confirma."""
    respostas = [input(f"{p} ") for p in perguntas]
    return respostas if input(f"Digite {acao} para confirmar: ") == acao else None


def _voltar(op: argparse.Namespace, defeito: str) -> int:
    """Religar o sistema ou liberar uma fonte: só com uma pessoa, causa e teste novo."""
    acao = op.comando.upper()
    negado = "NÃO RELIGOU" if op.comando == "religar" else "NÃO LIBEROU"
    if not ha_pessoa_no_terminal():
        print(f"{op.comando.capitalize()} exige uma pessoa no terminal.", file=sys.stderr)
        return 2
    if defeito and op.comando == "religar" and not op.arquivo.exists():
        print(f"{op.arquivo} não existe. Se não é a primeira vez que o sistema é ligado, o caminho está errado.")
    elif defeito:
        print(f"{negado}: {defeito}.", file=sys.stderr)
        return 1
    respostas = _perguntar(acao, "Quem é você?", "O que causou a parada?", "Qual teste novo passou?")
    if not respostas:
        return 1
    responsavel, causa, teste = respostas
    try:
        if op.comando == "religar":
            religar(op.arquivo, responsavel=responsavel, causa=causa, teste=teste, agora=datetime.now(UTC))
        else:
            liberar(op.arquivo, op.fonte, responsavel=responsavel, causa=causa, teste=teste)
    except (EnderecoRecusado, OSError, ValueError) as erro:
        print(f"{negado}: {erro}", file=sys.stderr)
        return 1
    return 0


def _chave(op: argparse.Namespace) -> int:
    chave = ChaveDeParada(op.arquivo)
    defeito = problema(op.arquivo)
    if op.comando == "parar":
        if defeito:  # sem isto, a leitura do arquivo errado apareceria como sistema parado
            print(
                f"NÃO PAROU: {defeito}. Confira o caminho. Nada mudou."
                " Só se for mesmo este o arquivo do sistema, ele já está parado.",
                file=sys.stderr,
            )
            return 1
        chave.parar(Nivel.TUDO if op.tudo else Nivel.RESPOSTAS, op.causa)
    elif op.comando == "suspender":
        try:
            if defeito:
                raise ValueError(defeito)
            chave.suspender_fonte(op.fonte)
        except (EnderecoRecusado, OSError, ValueError) as erro:
            print(f"NÃO SUSPENDEU: {erro}. Confira o endereço e o arquivo.", file=sys.stderr)
            return 1
    elif op.comando in ("religar", "liberar") and (saida := _voltar(op, defeito)):
        return saida

    estado = ChaveDeParada(op.arquivo).estado()  # lê de novo o que ficou gravado
    print(f"nível {int(estado.nivel)} ({estado.nivel.name.lower()}) {estado.causa}".strip())
    if estado.fontes_suspensas:
        print(f"fontes suspensas: {', '.join(sorted(estado.fontes_suspensas))}")
    if op.comando == "parar" and estado.nivel < (Nivel.TUDO if op.tudo else Nivel.RESPOSTAS):
        print("NÃO PAROU: o arquivo não foi gravado.", file=sys.stderr)
        return 1
    if op.comando == "ver" and defeito:
        print(f"Atenção: {defeito}. Um sistema que use este arquivo está parado.", file=sys.stderr)
        return 1
    return 0


def _revisao(op: argparse.Namespace) -> int:
    """Contestar, listar e analisar. A lista não muda nada, e por isso não exige pessoa."""
    if op.comando != "contestacoes" and not ha_pessoa_no_terminal():
        print(f"{op.comando.capitalize()} exige uma pessoa no terminal.", file=sys.stderr)
        return 2
    registro = None
    try:
        registro = Registro.existente(op.banco, do_ambiente(CHAVE_DE_PSEUDONIMO))
        hoje = agora_aqui().date()
        if op.comando == "contestar":
            revisao.contestar(registro, " ".join(op.alegacao), hoje)
        elif op.comando == "contestacoes":
            revisao.listar(registro, hoje)
        else:
            revisao.analisar_uma(registro, op.id, hoje)
    except (revisao.Desistiu, EOFError, KeyboardInterrupt):
        print("\nParou aqui. Nada foi publicado, e o que estava fora do ar continua fora.", file=sys.stderr)
        return 1
    except (OSError, ValueError, sqlite3.Error) as erro:
        print(f"NÃO DEU: {erro}", file=sys.stderr)
        return 1
    finally:
        if registro:
            registro.fechar()
    return 0


def principal(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="sentinela", description="Operação do Sentinela.")
    comandos = leitor.add_subparsers(dest="comando", required=True)
    for nome in ("ver", "parar", "suspender", "liberar", "religar"):
        comando = comandos.add_parser(nome)
        comando.add_argument("--arquivo", type=Path, required=True)
        if nome == "parar":
            comando.add_argument("--causa", required=True)
            comando.add_argument("--tudo", action="store_true", help="nível 4: nem o texto de pausa sai")
        if nome in ("suspender", "liberar"):
            comando.add_argument("--fonte", required=True)
    comando = comandos.add_parser("painel", help="gera a página com os números do período")
    comando.add_argument("--banco", type=Path, required=True)
    comando.add_argument("--saida", type=Path, required=True)
    comando.add_argument("--parada", type=Path, help="arquivo da chave de parada, para mostrar o estado")
    comando.add_argument("--dias", type=int, default=30, help="de 1 a 90")
    comando.add_argument("--ate", type=date.fromisoformat, help="último dia, AAAA-MM-DD; sem isto, hoje")
    comando.add_argument("--testes", action="store_true", help="mostra o canal de teste em vez do uso real")
    comando = comandos.add_parser("seguir", help="mostra um caso de ponta a ponta, sem dizer de quem")
    comando.add_argument("id", help="começo do id da checagem, da execução ou do pedido")
    comando.add_argument("--banco", type=Path, required=True)
    for nome, ajuda in (
        ("contestar", "registra um erro apontado, e pode tirar a checagem do ar"),
        ("contestacoes", "lista as abertas, da mais antiga para a mais nova"),
        ("analisar", "mostra um caso, e mantém ou corrige a resposta"),
    ):
        comando = comandos.add_parser(nome, help=ajuda)
        comando.add_argument("--banco", type=Path, required=True)
        if nome == "contestar":
            comando.add_argument("alegacao", nargs="+", help="palavras da alegação, ou o começo do id da checagem")
        if nome == "analisar":
            comando.add_argument("id", nargs="?", default="", help="começo do id da contestação; sem isto, escolha na lista")
    op = leitor.parse_args(argumentos)
    if op.comando in ("contestar", "contestacoes", "analisar"):
        return _revisao(op)
    if op.comando in ("painel", "seguir"):
        try:
            print(_painel(op) if op.comando == "painel" else trilha.seguir(op.banco, op.id))
        except (OSError, ValueError, sqlite3.Error) as erro:
            print(f"NÃO DEU: {erro}", file=sys.stderr)
            return 1
        return 0
    return _chave(op)
