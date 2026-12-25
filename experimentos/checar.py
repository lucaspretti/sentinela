"""Recebe um link ou uma frase e mostra a resposta que o Sentinela mandaria. Nada é enviado a ninguém.

    uv run python experimentos/checar.py "https://exemplo.gov.br/noticia"

A leitura das páginas é a do núcleo, com a internet de verdade. A busca é a do `agy` e o modelo, o Luna, os dois por assinatura (#63).
Mande só texto público: nada de conversa de pessoa.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from busca_agy import BuscaAgy
from medir import abrir_modelo, insistir, medir, pedir_modelo

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro


def checar(mensagem: str, modelo: object, versao: str, busca: BuscaAgy, hoje: date) -> dict:
    limites = Limites(segundos_por_mensagem=900)
    caso = {"alegacao": mensagem, "data_de_referencia": hoje.isoformat()}
    r = insistir(lambda: medir(caso, busca, modelo, versao, limites, LeitorSeguro(limites, hoje=lambda: hoje)))
    return {"mensagem": mensagem, "dia": hoje.isoformat(), "modelo": versao, "instrucao": instrucoes.VERSAO, "buscas": busca.feitas} | r


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("mensagem", help="o link, ou a frase")
    leitor.add_argument("--saida", type=Path, help="guarda também o caminho inteiro, uma linha por checagem")
    pedir_modelo(leitor)
    leitor.set_defaults(fornecedor="openai-codex", modelo="gpt-6-luna")
    op = leitor.parse_args()
    with abrir_modelo(op, leitor) as (modelo, versao):
        r = checar(op.mensagem, modelo, versao, BuscaAgy(), date.today())
    if op.saida:
        with op.saida.open("a", encoding="utf-8") as saida:
            saida.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(r["resposta"] or f"Sem resposta: {r['estado']} {r['causa']}")
    print(f"\n[{r['segundos']:.0f} s; {sum(len(b['enderecos']) for b in r['buscas'])} páginas achadas em {len(r['buscas'])} buscas; {', '.join(r['eventos']) or 'sem avisos'}]")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
