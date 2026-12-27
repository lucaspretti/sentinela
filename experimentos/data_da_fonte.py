"""A data ao lado da fonte é a da página?

    uv run python experimentos/data_da_fonte.py

Compara a leitura antiga da data com a nova (#116), nas mesmas páginas, já baixadas. Cada linha do arquivo diz a data que saía
antes, a que sai depois e, quando ela mudou, o veredito de quem abriu a página e leu. As que não mudaram não foram relidas.

A segunda tabela não depende dessa leitura: confere com a data que muitos sites escrevem no endereço, como `/2026/01/21/`.
As páginas não ficam no Git, porque são texto dos outros. Nenhum modelo é chamado.
"""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from idade import do_endereco
from relatar import ler_linhas, tabela

GUARDADO = Path(__file__).with_name("resultados") / "data-da-fonte.jsonl"
VEREDITOS = {
    "corrigida": "Errada, ficou certa",
    "fuso": "Mudou um dia, para o de Brasília",
    "achada": "Não tinha, e a certa apareceu",
    "retirada": "Errada, saiu",
    "perdida": "Certa, saiu",
    "erro novo": "Não tinha, e apareceu errada",
    "virou errada": "Certa, virou errada",
}
ULTIMA = "9"  # a única rodada de páginas que a versão final não tinha visto
GRUPOS = {"Já vistas": lambda r: r != ULTIMA, "Última prova": lambda r: r == ULTIMA, "Total": lambda r: True}


def contra_o_endereco(linha: dict, quando: str) -> str | None:
    dias = do_endereco(linha["url"])
    if not dias:
        return None
    if not linha[quando]:
        return "sem data"
    return "confere" if dias[0] <= date.fromisoformat(linha[quando]) <= dias[1] else "não confere"


def taxa(parte: int, todo: int) -> str:
    return f"{parte} de {todo} ({100 * parte / todo:.1f}%)".replace(".", ",") if todo else "sem páginas"


def relatar(linhas: Sequence[dict]) -> str:
    sem_veredito = [li["url"] for li in linhas if (li["antes"] != li["depois"]) != (li.get("veredito") in VEREDITOS)]
    if sem_veredito:
        raise SystemExit(f"mudou sem veredito, ou o contrário: {sem_veredito[:3]}")
    grupos = [[li for li in linhas if entra(li["rodada"])] for entra in GRUPOS.values()]
    contas = [Counter(li.get("veredito") for li in g) for g in grupos]
    corpo = [["Páginas", *(str(len(g)) for g in grupos)]]
    corpo += [[nome, *(str(c[veredito]) for c in contas)] for veredito, nome in VEREDITOS.items()]
    # As que não mudaram contam como certas, embora não tenham sido relidas.
    ficaram = [sum(bool(li["antes"]) and li["antes"] == li["depois"] for li in g) for g in grupos]
    corpo.append(["Perda, entre as certas", *(taxa(c["perdida"], c["perdida"] + f) for c, f in zip(contas, ficaram, strict=True))])
    endereco = {q: Counter(contra_o_endereco(li, q) for li in linhas) for q in ("antes", "depois")}
    com_endereco = len(linhas) - endereco["antes"][None]
    pioraram = sum(contra_o_endereco(li, "antes") == "confere" and contra_o_endereco(li, "depois") == "não confere" for li in linhas)
    return "\n\n".join(
        [
            tabela(["O que aconteceu com a data", *GRUPOS], corpo),
            f"Páginas com a data no endereço: {com_endereco} de {len(linhas)}. Em {pioraram}, a data conferia com ele e deixou de conferir.",
            tabela(
                ["A data mostrada, contra a do endereço", "Antes", "Depois"],
                [[k.capitalize(), str(endereco["antes"][k]), str(endereco["depois"][k])] for k in ("confere", "não confere", "sem data")],
            ),
        ]
    )


if __name__ == "__main__":
    sys.stdout.write(relatar(ler_linhas(GUARDADO)) + "\n")
