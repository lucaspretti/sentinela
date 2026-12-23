"""Comando de operação: ver, parar e religar.

    sentinela ver --arquivo parada.json
    sentinela parar --arquivo parada.json --causa "motivo" [--tudo]
    sentinela suspender --arquivo parada.json --fonte exemplo.com
    sentinela religar --arquivo parada.json

Religar pergunta quem é, a causa e o teste novo, e só funciona com uma pessoa no terminal.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from .enderecos import EnderecoRecusado
from .parada import ChaveDeParada, Nivel, gravar_arquivo, ler_arquivo, so_eu, tirado


def ha_pessoa_no_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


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
        if any(evento.get("teste") == teste for evento in historico):
            raise ValueError("o teste precisa ser novo, feito depois da parada")
        historico.append(
            {"religou": responsavel, "causa": causa, "teste": teste, "em": agora.isoformat(timespec="seconds")}
        )
        gravar_arquivo(
            caminho,
            {"nivel": 0, "causa": "", "fontes_suspensas": dados.get("fontes_suspensas", []), "historico": historico},
        )
        tirado(caminho).unlink(missing_ok=True)


def principal(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="sentinela", description="Operação da chave de parada.")
    comandos = leitor.add_subparsers(dest="comando", required=True)
    for nome in ("ver", "parar", "suspender", "religar"):
        comando = comandos.add_parser(nome)
        comando.add_argument("--arquivo", type=Path, required=True)
        if nome == "parar":
            comando.add_argument("--causa", required=True)
            comando.add_argument("--tudo", action="store_true", help="nível 4: nem o texto de pausa sai")
        if nome == "suspender":
            comando.add_argument("--fonte", required=True)
    op = leitor.parse_args(argumentos)
    pedido = Nivel.LIGADO
    if op.comando == "parar":
        pedido = Nivel.TUDO if op.tudo else Nivel.RESPOSTAS
        ChaveDeParada(op.arquivo).parar(pedido, op.causa)
    elif op.comando == "suspender":
        try:
            ChaveDeParada(op.arquivo).suspender_fonte(op.fonte)
        except (EnderecoRecusado, OSError, ValueError):
            print("NÃO SUSPENDEU: confira o endereço e o arquivo.", file=sys.stderr)
            return 1
    elif op.comando == "religar":
        if not ha_pessoa_no_terminal():
            print("Religar exige uma pessoa no terminal.", file=sys.stderr)
            return 2
        respostas = [input(p) for p in ("Quem é você? ", "O que causou a parada? ", "Qual teste novo passou? ")]
        if input("Digite RELIGAR para confirmar: ") != "RELIGAR":
            return 1
        try:
            religar(
                op.arquivo, responsavel=respostas[0], causa=respostas[1], teste=respostas[2], agora=datetime.now(UTC)
            )
        except (OSError, ValueError, KeyError) as erro:
            print(f"NÃO RELIGOU: {erro}", file=sys.stderr)
            return 1
    estado = ChaveDeParada(op.arquivo).estado()  # lê de novo o que ficou gravado
    print(f"nível {int(estado.nivel)} ({estado.nivel.name.lower()}) {estado.causa}".strip())
    if estado.nivel < pedido:
        print("NÃO PAROU: o arquivo não foi gravado.", file=sys.stderr)
        return 1
    return 0
