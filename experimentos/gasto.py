"""Quanto cada modelo gastaria por mensagem, pelo preço público do Google (#107). Nada é cobrado: as chamadas são da assinatura.

    uv run python experimentos/gasto.py medir
    uv run python experimentos/gasto.py relatar

O `agy` manda milhares de tokens por conta própria em cada chamada. Eles são descontados, porque não existiriam no produto.
A busca e a leitura de imagem não entram na conta. O `medir` não guarda as respostas: elas não contam como medição.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import modelo_agy
from congelar import AQUI, casos
from medir import Acervo, medir
from relatar import PARECIDAS, ler_linhas, tabela

from sentinela.config import Limites

CONJUNTO = "desenvolvimento"
# Duas verdadeiras, quatro falsas e duas sem prova.
FRASES = ("dev-02", "dev-08", "dev-10", "dev-17", "dev-21", "dev-28", "dev-30", "dev-34")
RESULTADO = AQUI / "resultados" / "gasto.jsonl"
# US$ por milhão de tokens, de entrada e de saída. O raciocínio conta como saída. https://ai.google.dev/gemini-api/docs/pricing, em 26/12/2026.
PRECOS = {"gemini-4-neon": (3.0, 15.0), "gemini-4-hydrogen": (1.5, 7.5)}


def medir_gasto(modelo: str) -> dict:
    acervo, limites = Acervo(CONJUNTO), Limites(segundos_por_mensagem=900)
    escolhidas = [c for c in casos(CONJUNTO) if c["id"] in FRASES]
    quem = modelo_agy.ModeloAgy("agy", modelo, "low")
    modelo_agy.USOS.clear()
    with ThreadPoolExecutor(4) as varias:  # sem isto, são quatro minutos
        feitas = list(varias.map(lambda c: medir(c, acervo.fontes(c, PARECIDAS), quem, f"agy@{modelo}:low", limites), escolhidas))
    if quebradas := [c["id"] for c, r in zip(escolhidas, feitas, strict=True) if r["estado"] != "respondida"]:
        raise SystemExit(f"Sem resposta em {', '.join(quebradas)}. Nada foi gravado.")
    return {"modelo": modelo, "casos": [c["id"] for c in escolhidas], "chamadas": [[u["entrada"], u["saida"]] for u in modelo_agy.USOS]}


def relatar(linhas: Iterable[dict]) -> str:
    colunas = []
    for li in linhas:
        n, peso, (por_entrada, por_saida) = len(li["casos"]), modelo_agy.PESO_DO_AGY[li["modelo"]], PRECOS[li["modelo"]]
        entrada = sum(e - peso for e, _ in li["chamadas"]) / n
        saida = sum(s for _, s in li["chamadas"]) / n
        custo = (entrada * por_entrada + saida * por_saida) / 1000  # preço por milhão, vezes mil mensagens
        colunas.append((n, f"{entrada:_.0f}".replace("_", "."), f"{saida:_.0f}".replace("_", "."), f"US$ {custo:.0f}", li["modelo"]))
    nomes = ("Frases", "Tokens de entrada por frase", "Tokens de saída por frase, com o raciocínio", "Mil frases custariam")
    return tabela(("Conta", *(f"`{c[-1]}`" for c in colunas)), [(nome, *(c[i] for c in colunas)) for i, nome in enumerate(nomes)])


def principal(args: Sequence[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("acao", choices=("medir", "relatar"))
    leitor.add_argument("--arquivo", type=Path, default=RESULTADO)
    op = leitor.parse_args(args)
    if op.acao == "medir":
        linhas = [medir_gasto(m) for m in PRECOS]
        op.arquivo.write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in linhas), "utf-8")
    print(relatar(ler_linhas(op.arquivo)))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
