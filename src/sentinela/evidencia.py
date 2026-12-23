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
COM_VIZINHOS = 3  # os primeiros levam um trecho de cada lado: a regra que continua no pedaço seguinte
COM_PAGINA = 3  # e, em PDF, a página inteira: a linha da tabela só faz sentido com o título
_K, _B = 1.2, 0.75  # quanto a repetição de uma palavra e o tamanho do trecho pesam


def _raizes(texto: str) -> Counter[str]:
    palavras = (p for p in normalizar(texto).split() if len(p) > 3 or p.isdigit())
    return Counter(p if p.isdigit() else p[:LETRAS_DA_RAIZ] for p in palavras)


def ordenar(textos: Sequence[str], assunto: str) -> list[int]:
    """Índices, do que mais trata do assunto ao que menos."""
    contagens = [_raizes(t) for t in textos]
    tamanhos = [c.total() for c in contagens]
    medio = sum(tamanhos) / len(textos) if any(tamanhos) else 1
    pesos = {}
    for raiz in _raizes(assunto):
        em_quantos = sum(raiz in c for c in contagens)
        pesos[raiz] = math.log(1 + (len(textos) - em_quantos + 0.5) / (em_quantos + 0.5))

    def nota(i: int) -> float:
        folga = _K * (1 - _B + _B * tamanhos[i] / medio)
        return sum(p * contagens[i][r] * (_K + 1) / (contagens[i][r] + folga) for r, p in pesos.items())

    return sorted(range(len(textos)), key=lambda i: -nota(i))


def _em_volta(trechos: Sequence[Trecho], i: int, alcance: int) -> list[int]:
    """Os da mesma página, do mais perto ao mais longe."""
    aqui = (trechos[i].url, trechos[i].pagina)
    perto = []
    for passo in (1, -1):
        v = i + passo
        while 0 <= v < len(trechos) and abs(v - i) <= alcance and (trechos[v].url, trechos[v].pagina) == aqui:
            perto.append(v)
            v += passo
    return sorted(perto, key=lambda v: abs(v - i))


def escolher(trechos: Sequence[Trecho], assunto: str, limite: int) -> list[Trecho]:
    """Os que mais tratam do assunto, até o limite de tokens, na ordem em que aparecem.

    Só os primeiros levam contexto. Dar contexto a todos ocupa o lugar de outras provas.
    """
    custos = [tokens_estimados(t.texto) for t in trechos]
    cabem: set[int] = set()
    for posicao, i in enumerate(ordenar([t.texto for t in trechos], assunto)):
        if i not in cabem and custos[i] > limite:
            break
        alcance = 0
        if trechos[i].pagina and posicao < COM_PAGINA:
            alcance = len(trechos)
        elif posicao < COM_VIZINHOS:
            alcance = 1
        for v in (i, *_em_volta(trechos, i, alcance)):
            if v not in cabem and custos[v] <= limite:
                cabem.add(v)
                limite -= custos[v]
    return [trechos[i] for i in sorted(cabem)]
