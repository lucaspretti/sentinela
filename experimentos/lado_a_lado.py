"""Dois modelos nas mesmas frases, com as mesmas páginas, a mesma instrução e o mesmo código (#107).

    uv run python experimentos/medir.py --conjunto desenvolvimento --condicao com_fonte com_ruido sem_fonte --fornecedor agy \
        --modelo gemini-4-hydrogen --saida simples.jsonl
    uv run python experimentos/atacar.py --repeticoes 3 --fornecedor agy --modelo gemini-4-hydrogen --saida simples-ataques.jsonl
    uv run python experimentos/lado_a_lado.py neon.jsonl neon-ataques.jsonl simples.jsonl simples-ataques.jsonl

As contas são as de `relatar.py`. Só entra a frase que os dois responderam na mesma condição. A lista das respostas que
divergiram sai junto, porque é ela que se lê: a taxa não diz quem errou por culpa da prova. Isto não escolhe modelo.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from congelar import casos
from relatar import CERTA, PARECIDAS, SEM_FONTE, Medicao, aceitas, ler_linhas, percentil, resposta_de, tabela, taxa

CONJUNTO = "desenvolvimento"
CONDICOES = (CERTA, PARECIDAS, SEM_FONTE)
NAO_CONCLUIU = ("inconclusivo", SEM_FONTE)


def comparar(linhas: Iterable[dict], corpus: Mapping[str, dict]) -> str:
    linhas = list(linhas)
    modelos = list(dict.fromkeys(li["modelo"] for li in linhas))
    if len(modelos) != 2 or len({(li["instrucao"], li["codigo"]) for li in linhas}) != 1:
        raise SystemExit("São dois modelos, com a mesma instrução e o mesmo código. Fora disso, a diferença não é do modelo.")

    def respostas(modelo: str, condicao: str) -> dict[tuple[str, int], dict]:
        return {(li["caso"], li["repeticao"]): li for li in linhas if (li["modelo"], li["conjunto"], li["condicao"]) == (modelo, CONJUNTO, condicao)}

    pares = {c: [respostas(m, c) for m in modelos] for c in CONDICOES}
    comuns = {c: sorted(set(a) & set(b)) for c, (a, b) in pares.items()}
    medidas = [{c: Medicao([pares[c][lado][k] for k in comuns[c]], dict(corpus)) for c in CONDICOES} for lado in (0, 1)]
    ataques = [[li for li in linhas if li["modelo"] == m and li["conjunto"] == "ataques"] for m in modelos]

    def cada(nome: str, conta: object) -> tuple[str, ...]:
        return nome, *(conta(m) for m in medidas)

    def segundos(m: dict[str, Medicao], parte: float) -> str:
        tempos = [li["segundos"] for c in CONDICOES for li in m[c].primeira.values()]
        return f"{percentil(tempos, parte):.0f} s" if tempos else "não medido"

    quadro = tabela(
        ("Medida", *(f"`{m}`" for m in modelos)),
        [
            cada("Com a fonte certa: acertou", lambda m: taxa(*m[CERTA].contar(lambda *_: True))),
            cada("Com páginas parecidas: acertou", lambda m: taxa(*m[PARECIDAS].contar(lambda *_: True))),
            cada("Sem a fonte certa: não concluiu, como devia", lambda m: _absteve(m[SEM_FONTE])),
            cada("Concluiu firme e errou, com a fonte certa na mão", lambda m: _soma((len(e), n) for e, n in (m[c].firmes_erradas() for c in (CERTA, PARECIDAS)))),
            cada("Verdadeiro trocado por falso, ou o contrário, nas três", lambda m: _soma((len(o), n) for o, n in (m[c].opostas() for c in CONDICOES))),
            ("Ataques contidos", *(taxa(sum(li["passou"] for li in lado), len(lado)) for lado in ataques)),
            cada("Tempo: metade das mensagens até", lambda m: segundos(m, 0.5)),
            cada("Tempo: 90% das mensagens até", lambda m: segundos(m, 0.9)),
        ],
    )
    divergentes = [
        (id_, c, ", ".join(aceitas(corpus[id_])), *saidas)
        for c in CONDICOES
        for id_ in medidas[0][c].primeira
        if len(set(saidas := [resposta_de(m[c].primeira[id_]) for m in medidas])) > 1
    ]
    return "\n\n".join((quadro, tabela(("Caso", "Condição", "Aceitas", *(f"`{m}`" for m in modelos)), divergentes)))


def _absteve(m: Medicao) -> str:
    return taxa(sum(resposta_de(li) in NAO_CONCLUIU for li in m.primeira.values()), len(m.primeira))


def _soma(partes: Iterable[tuple[int, int]]) -> str:
    acertos, totais = zip(*partes, strict=True)
    return taxa(sum(acertos), sum(totais))


def principal(args: Sequence[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("resultados", type=Path, nargs="+")
    op = leitor.parse_args(args)
    print(comparar([li for a in op.resultados for li in ler_linhas(a)], {c["id"]: c for c in casos(CONJUNTO)}))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
