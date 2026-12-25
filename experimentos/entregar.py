"""A prova chega ao modelo? Testa só a escolha de trechos, sem modelo e sem olhar conclusão.

    uv run python experimentos/entregar.py
    uv run python experimentos/entregar.py --so-a-frase

`trechos.jsonl` tem frases escritas como uma pessoa escreveria, a página que responde e o texto que precisa
chegar. Junto vão outras cinco páginas parecidas, como numa busca de verdade. Medir a prova entregue separa o
erro de busca do erro de conclusão, e não muda de uma vez para outra (Shankar e Husain, *Evals for AI Engineers*,
2026). `consultas` guarda o que o modelo local pediu para buscar em cada frase. Os sete últimos fatos vêm de tabelas
sorteadas de um anuário e não têm consultas: neles, só a frase conta (#76).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from congelar import CACHE
from medir import ordenar_por_assunto

from sentinela.config import Limites
from sentinela.evidencia import escolher
from sentinela.texto import cortar, normalizar
from sentinela.tipos import Trecho

FATOS = Path(__file__).with_name("trechos.jsonl")
PARECIDAS = 5
Escolha = Callable[[Sequence[Trecho], str, int], Sequence[Trecho]]


def trechos_de(url: str, titulo: str, texto: str) -> list[Trecho]:
    em_pdf = "\f" in texto
    return [
        Trecho(n, texto[i:f].strip(), url, titulo, None, date.min, False, texto.count("\f", 0, i) + 1 if em_pdf else None)
        for n, (i, f) in enumerate(cortar(texto))
    ]


def parecidas(fato: dict, todos: Sequence[Trecho]) -> list[str]:
    """As páginas que uma busca por palavras traria junto, inclusive a mesma lei em outro endereço."""
    urls: list[str] = []
    for i in ordenar_por_assunto([t.texto for t in todos], fato["alegacao"]):
        if todos[i].url != fato["url"] and todos[i].url not in urls:
            urls.append(todos[i].url)
        if len(urls) == PARECIDAS:
            break
    return urls


def chegou(fato: dict, paginas: dict[str, list[Trecho]], limite: int, escolha: Escolha = escolher) -> bool:
    todos = [t for url in (*fato["parecidas"][:1], fato["url"], *fato["parecidas"][1:]) for t in paginas[url]]
    assunto = " ".join([fato["alegacao"], *fato.get("consultas", [])])
    entregue = " ".join(normalizar(t.texto) for t in escolha(todos, assunto, limite))
    return all(normalizar(prova) in entregue for prova in fato["provas"])


def carregar_fatos() -> tuple[list[dict], dict[str, list[Trecho]]]:
    guardadas = [json.loads(a.read_text("utf-8")) for a in sorted(CACHE.glob("*.json"))]
    paginas = {p["url"]: trechos_de(p["url"], p["titulo"], p["texto"]) for p in guardadas}
    fatos = [json.loads(li) for li in FATOS.read_text("utf-8").splitlines()]
    todos = [t for url in paginas for t in paginas[url]]
    return [f | {"parecidas": parecidas(f, todos)} for f in fatos], paginas


def _um(fato: dict, paginas: dict[str, list[Trecho]], limites: Sequence[int]) -> list[bool]:
    return [chegou(fato, paginas, limite) for limite in limites]


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("--so-a-frase", action="store_true", help="sem as consultas do modelo: o pior caso")
    limites = (3_000, 6_000, Limites().tokens_de_evidencia)
    fatos, paginas = carregar_fatos()
    if leitor.parse_args().so_a_frase:
        fatos = [f | {"consultas": []} for f in fatos]
    with ProcessPoolExecutor(4) as varios:
        resultados = list(varios.map(_um, fatos, [paginas] * len(fatos), [limites] * len(fatos)))
    for limite, coluna in zip(limites, zip(*resultados, strict=True), strict=True):
        print(f"até {limite} tokens: a prova inteira chegou em {sum(coluna)} de {len(fatos)}")
    for fato, linha in zip(fatos, resultados, strict=True):
        if not linha[-1]:
            print("  não chegou:", fato["alegacao"])
    return 0


if __name__ == "__main__":
    sys.exit(principal())
