"""Recebe um link, uma frase ou uma imagem e mostra a resposta que o Sentinela mandaria. Nada é enviado a ninguém.

    uv run python experimentos/checar.py "https://exemplo.gov.br/noticia"
    uv run python experimentos/checar.py --imagem print.jpg

A leitura das páginas é a do núcleo, com a internet de verdade. A busca é a do `agy` e o modelo, o Luna, os dois por assinatura (#63).
Mande só texto e imagem públicos: nada de conversa de pessoa.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from busca_agy import BuscaAgy
from ler_imagem import AVISO, ILEGIVEL, NAO_LI, VERSAO_DA_LEITURA, concordam, ler_duas_vezes
from medir import abrir_modelo, insistir, medir, pedir_modelo

from sentinela import instrucoes, resposta
from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro
from sentinela.texto import tem_frase
from sentinela.tipos import Recusa


def checar(mensagem: str, modelo: object, versao: str, busca: BuscaAgy, hoje: date) -> dict:
    limites = Limites(segundos_por_mensagem=900)
    caso = {"alegacao": mensagem, "data_de_referencia": hoje.isoformat()}
    r = insistir(lambda: medir(caso, busca, modelo, versao, limites, LeitorSeguro(limites, hoje=lambda: hoje)))
    return {"mensagem": mensagem, "dia": hoje.isoformat(), "modelo": versao, "instrucao": instrucoes.VERSAO, "buscas": busca.feitas} | r


def checar_imagem(imagem: bytes, modelo: object, versao: str, busca: BuscaAgy, hoje: date) -> dict:
    """Checa a frase escrita na imagem. A resposta sempre diz que a foto não foi conferida: uma frase certa pode vir com a foto errada."""
    lido, de_novo = ler_duas_vezes(modelo, imagem)
    incerto = ILEGIVEL in lido + de_novo or not concordam(lido, de_novo)
    if incerto or not tem_frase(lido):
        texto = NAO_LI if incerto else resposta.RECUSAS[Recusa.SEM_ALEGACAO]
        r = {"mensagem": lido, "estado": "nao_lida", "causa": "", "buscas": [], "eventos": [], "checagens": [], "segundos": 0, "resposta": texto}
    else:
        r = checar(lido, modelo, versao, busca, hoje)
        r["resposta"] = r["resposta"] and f"{r['resposta']}\n{AVISO}"
    return r | {"de_novo": de_novo, "leitura": VERSAO_DA_LEITURA}


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("mensagem", nargs="?", help="o link, ou a frase")
    leitor.add_argument("--imagem", type=Path, help="uma imagem pública, no lugar da mensagem")
    leitor.add_argument("--saida", type=Path, help="guarda também o caminho inteiro, uma linha por checagem")
    pedir_modelo(leitor)
    leitor.set_defaults(fornecedor="openai-codex", modelo="gpt-6-luna")
    op = leitor.parse_args()
    if bool(op.mensagem) == bool(op.imagem):
        leitor.error("mande uma mensagem ou uma --imagem")
    with abrir_modelo(op, leitor) as (modelo, versao):
        if op.imagem:
            r = checar_imagem(op.imagem.read_bytes(), modelo, versao, BuscaAgy(), date.today()) | {"imagem": op.imagem.name}
        else:
            r = checar(op.mensagem, modelo, versao, BuscaAgy(), date.today())
    if op.saida:
        with op.saida.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps(r, ensure_ascii=False) + "\n")
    if op.imagem:
        print(f"[li na imagem: {r['mensagem'] or 'nada'}]\n")
    print(r["resposta"] or f"Sem resposta: {r['estado']} {r['causa']}")
    print(f"\n[{r['segundos']:.0f} s; {sum(len(b['enderecos']) for b in r['buscas'])} páginas achadas em {len(r['buscas'])} buscas; {', '.join(r['eventos']) or 'sem avisos'}]")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
