"""Que trechos o modelo vai ler, quando as páginas abertas não cabem inteiras.

A ordem é a do BM25, o método clássico de busca por palavras (Manning, Raghavan e Schütze, *Introduction to
Information Retrieval*, cap. 11), sobre a raiz das palavras: "reeleito" acha "reeleitos". Os parâmetros são os
de costume; o que foi escolhido medindo está em docs/nucleo.md, com o teste de `experimentos/entregar.py`.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence

from .texto import normalizar, tokens_estimados
from .tipos import Trecho

LETRAS_DA_RAIZ = 5  # em português, o fim da palavra é o que mais varia
CABECALHO = 40  # tokens do número, do título e da data que vão antes de cada trecho
COM_VIZINHOS = 3  # os primeiros levam um trecho de cada lado: a regra que continua no pedaço seguinte
_K, _B = 1.2, 0.75  # quanto a repetição de uma palavra e o tamanho do trecho pesam


def _raizes(texto: str) -> Counter[str]:
    palavras = (p for p in normalizar(texto).split() if len(p) > 2 or p.isdigit())  # com três letras há siglas: STF, Pix
    return Counter(p if p.isdigit() else p[:LETRAS_DA_RAIZ] for p in palavras)


def _notas(textos: Sequence[str], assunto: str) -> list[float]:
    contagens = [_raizes(t) for t in textos]
    tamanhos = [c.total() for c in contagens]
    medio = sum(tamanhos) / len(textos) if any(tamanhos) else 1
    pesos = {}
    for raiz in _raizes(assunto):
        em_quantos = sum(raiz in c for c in contagens)
        pesos[raiz] = math.log(1 + (len(textos) - em_quantos + 0.5) / (em_quantos + 0.5))

    def nota(contagem: Counter[str], tamanho: int) -> float:
        folga = _K * (1 - _B + _B * tamanho / medio)
        return sum(p * contagem[r] * (_K + 1) / (contagem[r] + folga) for r, p in pesos.items() if r in contagem)

    return [nota(c, t) for c, t in zip(contagens, tamanhos, strict=True)]


def ordenar(textos: Sequence[str], assunto: str) -> list[int]:
    """Índices, do que mais trata do assunto ao que menos. O que não trata nada fica de fora, se algum tratar."""
    notas = _notas(textos, assunto)
    minimo = min((n for n in notas if n > 0), default=0)
    return sorted((i for i, n in enumerate(notas) if n >= minimo), key=lambda i: -notas[i])


def _vizinhos(trechos: Sequence[Trecho], i: int) -> list[int]:
    """O de depois e o de antes, se forem da mesma página."""
    aqui = (trechos[i].url, trechos[i].pagina)
    return [v for v in (i + 1, i - 1) if 0 <= v < len(trechos) and (trechos[v].url, trechos[v].pagina) == aqui]


def escolher(trechos: Sequence[Trecho], assunto: str, limite: int) -> list[Trecho]:
    """Os que mais tratam do assunto, até o limite de tokens, na ordem em que aparecem.

    Só os primeiros levam contexto. Dar contexto a todos ocupa o lugar de outras provas.
    """
    custos = [tokens_estimados(t.texto) + CABECALHO for t in trechos]
    cabem: set[int] = set()
    for posicao, i in enumerate(ordenar([t.texto for t in trechos], assunto)):
        if i not in cabem and custos[i] > limite:
            break
        for v in (i, *(_vizinhos(trechos, i) if posicao < COM_VIZINHOS else ())):
            if v not in cabem and custos[v] <= limite:
                cabem.add(v)
                limite -= custos[v]
    return [trechos[i] for i in sorted(cabem)]
