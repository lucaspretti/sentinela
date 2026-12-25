"""A porta única: recebe um link, uma frase, uma loja ou uma imagem e mostra a resposta que o Sentinela mandaria. Nada é enviado a ninguém.

    uv run python experimentos/checar.py "https://exemplo.gov.br/noticia"
    uv run python experimentos/checar.py "https://loja-do-anuncio.com/produto/x"
    uv run python experimentos/checar.py --imagem print.jpg

Quem escolhe entre notícia e loja é a regra fixa de `entrada.py` (#73). Na notícia, a leitura das páginas é a do núcleo, com a internet de
verdade, e a busca é a do `agy`. O modelo é o Neon, ou o Luna para ler imagem, os dois por assinatura (#63).
Mande só texto e imagem públicos: nada de conversa de pessoa.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from busca_aberta import BuscaAberta
from busca_agy import BuscaAgy
from entrada import PERGUNTAS, Caminho, Escolha, desembrulhar, escolher
from ler_imagem import AVISO, ILEGIVEL, NAO_LI, VERSAO_DA_LEITURA, concordam, ler_duas_vezes
from listas import carregar
from loja import ABERTAS, LISTAS, OFICIAIS, Meios, achar_nas_listas, checar_loja, publicavel
from medir import abrir_modelo, insistir, medir, pedir_modelo

from sentinela import instrucoes, resposta
from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro
from sentinela.texto import tem_frase
from sentinela.tipos import Recusa

Listas = Mapping[str, Mapping[str, date]]
NEON, LUNA = ("agy", "gemini-4-neon"), ("openai-codex", "gpt-6-luna")
NAO_ABRI = "Não abri o link do Instagram, do Facebook ou do Threads, porque a regra deles não deixa programas."


def _escolher(mensagem: str, listas: Listas) -> Escolha:
    return escolher(mensagem, lambda host: bool(achar_nas_listas(host, listas)))


def _sem_checar(texto: str, estado: str) -> dict:
    return {"estado": estado, "causa": "", "buscas": [], "eventos": [], "checagens": [], "segundos": 0, "resposta": texto}


def _com_aviso(r: dict, aviso: str) -> dict:
    return r | {"resposta": r["resposta"] and f"{r['resposta']}\n{aviso}"}


def checar(mensagem: str, modelo: object, versao: str, busca: BuscaAgy, hoje: date) -> dict:
    limites = Limites(segundos_por_mensagem=900)
    caso = {"alegacao": mensagem, "data_de_referencia": hoje.isoformat()}
    r = insistir(lambda: medir(caso, busca, modelo, versao, limites, LeitorSeguro(limites, hoje=lambda: hoje)))
    return {"mensagem": mensagem, "dia": hoje.isoformat(), "modelo": versao, "instrucao": instrucoes.VERSAO, "buscas": busca.feitas} | r


def receber(mensagem: str, modelo: object, versao: str, hoje: date, listas: Listas) -> dict:
    mensagem = desembrulhar(mensagem)
    escolha = _escolher(mensagem, listas)
    if escolha.caminho in PERGUNTAS:
        r = _sem_checar(PERGUNTAS[escolha.caminho], "perguntou")
    elif escolha.caminho == Caminho.LOJA:
        r = {"modelo": versao} | checar_loja(escolha.loja, Meios(hoje, listas, BuscaAberta(ABERTAS), modelo))
    else:
        r = checar(mensagem, modelo, versao, BuscaAgy(), hoje)
    r = _com_aviso(r, NAO_ABRI) if escolha.fechado else r
    return {"caminho": escolha.caminho, "mensagem": mensagem} | r


def avisar_da_foto(r: dict) -> dict:
    """Uma frase certa pode vir com a foto errada. Quem só recebeu uma pergunta não precisa do aviso."""
    return r if r.get("estado") in ("perguntou", "nao_lida") else _com_aviso(r, AVISO)


def receber_imagem(imagem: bytes, modelo: object, versao: str, hoje: date, listas: Listas) -> dict:
    """Segue pelo que está escrito na imagem."""
    lido, de_novo = ler_duas_vezes(modelo, imagem)
    if ILEGIVEL in lido + de_novo or not concordam(lido, de_novo):
        r = {"mensagem": lido} | _sem_checar(NAO_LI, "nao_lida")
    elif not tem_frase(lido) and _escolher(lido, listas).caminho == Caminho.NOTICIA:
        r = {"mensagem": lido} | _sem_checar(resposta.RECUSAS[Recusa.SEM_ALEGACAO], "nao_lida")
    else:
        r = avisar_da_foto(receber(lido, modelo, versao, hoje, listas))
    return r | {"de_novo": de_novo, "leitura": VERSAO_DA_LEITURA}


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("mensagem", nargs="?", help="o link, a frase ou o endereço da loja")
    leitor.add_argument("--imagem", type=Path, help="uma imagem pública, no lugar da mensagem. Quem lê é o Luna")
    leitor.add_argument("--do-print", action="store_true", help="a mensagem foi copiada de um print, e a foto não foi conferida")
    leitor.add_argument("--saida", type=Path, help="guarda também o caminho inteiro, uma linha por checagem")
    pedir_modelo(leitor)
    leitor.set_defaults(fornecedor=NEON[0], modelo=NEON[1])
    op = leitor.parse_args()
    if bool(op.mensagem) == bool(op.imagem):
        leitor.error("mande uma mensagem ou uma --imagem")
    if op.imagem and op.fornecedor == NEON[0]:
        op.fornecedor, op.modelo = LUNA  # o `agy` só recebe texto: para ver a imagem, precisaria de uma ferramenta de abrir arquivo
    hoje, listas = date.today(), carregar(OFICIAIS, tuple(LISTAS))
    with abrir_modelo(op, leitor) as (modelo, versao):
        if op.imagem:
            r = receber_imagem(op.imagem.read_bytes(), modelo, versao, hoje, listas) | {"imagem": op.imagem.name}
        else:
            r = receber(op.mensagem, modelo, versao, hoje, listas)
            r = avisar_da_foto(r) if op.do_print else r
    if op.saida:
        with op.saida.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps(publicavel(r) if "loja" in r else r, ensure_ascii=False) + "\n")
    if op.imagem:
        print(f"[li na imagem: {r['mensagem'] or 'nada'}]\n")
    print(r["resposta"] or f"Sem resposta: {r['estado']} {r['causa']}")
    if "loja" in r:
        andamento = f"{r['achados']} páginas citam a loja; {r['barradas']} frases barradas"
    else:
        achadas = sum(len(b["enderecos"]) for b in r["buscas"])
        andamento = f"{achadas} páginas achadas em {len(r['buscas'])} buscas; {', '.join(r['eventos']) or 'sem avisos'}"
    print(f"\n[caminho: {r.get('caminho', 'nenhum')}; {r['segundos']:.0f} s; {andamento}]")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
