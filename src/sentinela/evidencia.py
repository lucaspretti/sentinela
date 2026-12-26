"""Que trechos o modelo vai ler, quando as páginas abertas não cabem inteiras, e que fonte a pessoa vai ver.

A ordem é a do BM25, o método clássico de busca por palavras (Manning, Raghavan e Schütze, *Introduction to
Information Retrieval*, cap. 11), sobre a raiz das palavras: "reeleito" acha "reeleitos". Os parâmetros são os
de costume; o que foi escolhido medindo está em docs/nucleo.md, com o teste de `experimentos/entregar.py`.

Numa tabela comprida, o título diz do que ela trata e a linha só tem o nome e os números. Então cada linha é
comparada junto com o título e o nome das colunas, e não vai ao modelo sem eles (#76).

A resposta curta mostra um link só. Ele é o da página que mais traz o que o motivo diz, e não o que o modelo citou
primeiro (#94). A conta também é de palavras: ela não sabe se a página sustenta o motivo, só se fala das mesmas coisas.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby

from .numeros import numeros_de
from .texto import TAMANHO_DO_TRECHO, normalizar, tokens_estimados
from .tipos import Trecho

LETRAS_DA_RAIZ = 5  # em português, o fim da palavra é o que mais varia
CABECALHO = 40  # tokens do número, do título e da data que vão antes de cada trecho
COM_VIZINHOS = 3  # os primeiros levam um trecho de cada lado: a regra que continua no pedaço seguinte
_K, _B = 1.2, 0.75  # quanto a repetição de uma palavra e o tamanho do trecho pesam

PESO_DA_ALEGACAO = 3  # o que a alegação e o motivo dizem juntos é o centro da resposta; o resto do motivo é detalhe
QUASE_IGUAL = 0.9  # a partir desta parte da melhor nota, duas páginas provam o mesmo, e vale a oficial

LINHAS_DE_UMA_TABELA = 3  # com menos, pode ser uma frase que acaba em números
_ENTRE_LINHAS = 2  # um nome comprido quebra em duas ou três
_VALOR = re.compile(r"[-–+(]?\d[\d.,]*%?\)?|[-–xX…]|\.{2,3}")  # traço, x e reticências: sem dado
_ANO = re.compile(r"(?:19|20)\d\d")


@dataclass(frozen=True)
class _Linha:
    """A linha de uma tabela, com o que está escrito acima da primeira."""

    trecho: int
    nome: str
    texto: str
    cabecalho: str
    acima: tuple[int, ...]  # os trechos em que está o cabeçalho


def _raizes(texto: str) -> Counter[str]:
    palavras = (p for p in normalizar(texto).split() if len(p) > 2 or p.isdigit())  # com três letras há siglas: STF, Pix
    return Counter(p if p.isdigit() else p[:LETRAS_DA_RAIZ] for p in palavras)


def _notas(textos: Sequence[str], assunto: str, linhas: Sequence[_Linha] = ()) -> list[float]:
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

    notas = [nota(c, t) for c, t in zip(contagens, tamanhos, strict=True)]
    for linha in linhas:  # os números não são palavras: não contam no tamanho
        palavras = _raizes(f"{linha.cabecalho}\n{linha.nome}").total()
        notas[linha.trecho] = max(notas[linha.trecho], nota(_raizes(f"{linha.cabecalho}\n{linha.texto}"), palavras))
    return notas


def _nome_da_linha(linha: str) -> str:
    """"Sergipe" em "Sergipe 988 795 768". Vazio se não é linha de tabela. "2024 2025" é nome de coluna, não valor."""
    palavras = linha.split()
    fim = len(palavras)
    while fim and _VALOR.fullmatch(palavras[fim - 1]):
        fim -= 1
    valores, nome = palavras[fim:], " ".join(palavras[:fim])
    return nome if len(valores) > 1 and not all(map(_ANO.fullmatch, valores)) and re.search(r"[^\W\d_]", nome) else ""


def _linhas_de_tabela(trechos: Sequence[Trecho]) -> list[_Linha]:
    achadas = []
    for _, grupo in groupby(range(len(trechos)), key=lambda i: (trechos[i].url, trechos[i].pagina)):
        pagina = [(i, linha) for i in grupo for linha in trechos[i].texto.split("\n")]
        nomes = [(n, nome) for n, (_, linha) in enumerate(pagina) if (nome := _nome_da_linha(linha))]
        tabelas: list[list[tuple[int, str]]] = []
        for n, nome in nomes:
            if not tabelas or n - tabelas[-1][-1][0] > _ENTRE_LINHAS + 1:
                tabelas.append([])
            tabelas[-1].append((n, nome))
        depois_de = 0  # o cabeçalho de uma tabela não entra na de cima
        for tabela in tabelas:
            inicio = primeira = tabela[0][0]
            letras = 0
            while inicio > depois_de and (letras := letras + len(pagina[inicio - 1][1])) <= TAMANHO_DO_TRECHO:
                inicio -= 1
            depois_de = tabela[-1][0] + 1
            if len(tabela) >= LINHAS_DE_UMA_TABELA:
                cabecalho = "\n".join(linha for _, linha in pagina[inicio:primeira])
                acima = tuple(dict.fromkeys(i for i, _ in pagina[inicio:primeira]))
                achadas += [_Linha(pagina[n][0], nome, pagina[n][1], cabecalho, acima) for n, nome in tabela]
    return achadas


def _em_ordem(notas: Sequence[float]) -> list[int]:
    minimo = min((n for n in notas if n > 0), default=0)
    return sorted((i for i, n in enumerate(notas) if n >= minimo), key=lambda i: -notas[i])


def ordenar(textos: Sequence[str], assunto: str) -> list[int]:
    """Índices, do que mais trata do assunto ao que menos. O que não trata nada fica de fora, se algum tratar."""
    return _em_ordem(_notas(textos, assunto))


def _vizinhos(trechos: Sequence[Trecho], i: int) -> list[int]:
    """O de depois e o de antes, se forem da mesma página."""
    aqui = (trechos[i].url, trechos[i].pagina)
    return [v for v in (i + 1, i - 1) if 0 <= v < len(trechos) and (trechos[v].url, trechos[v].pagina) == aqui]


def escolher(trechos: Sequence[Trecho], assunto: str, limite: int) -> list[Trecho]:
    """Os que mais tratam do assunto, até o limite de tokens, na ordem em que aparecem.

    Só os primeiros levam contexto. Dar contexto a todos ocupa o lugar de outras provas. A linha de tabela é
    exceção: sem o nome das colunas, ela não diz o que é cada número.
    """
    perguntado = _raizes(assunto)
    linhas = [li for li in _linhas_de_tabela(trechos) if not perguntado.keys().isdisjoint(_raizes(li.nome))]
    acima: dict[int, set[int]] = {}
    for linha in linhas:  # o trecho pode ter o fim de uma tabela e o começo de outra
        acima.setdefault(linha.trecho, set()).update(linha.acima)
    custos = [tokens_estimados(t.texto) + CABECALHO for t in trechos]
    cabem: set[int] = set()
    for posicao, i in enumerate(_em_ordem(_notas([t.texto for t in trechos], assunto, linhas))):
        juntos = ({i} | acima.get(i, set())) - cabem
        if sum(custos[j] for j in juntos) > limite:
            break
        cabem |= juntos
        limite -= sum(custos[j] for j in juntos)
        for v in _vizinhos(trechos, i) if posicao < COM_VIZINHOS and i not in acima else ():
            if v not in cabem and custos[v] <= limite:
                cabem.add(v)
                limite -= custos[v]
    return [trechos[i] for i in sorted(cabem)]


def _ditos(texto: str) -> set[object]:
    """As palavras e os números, para "treze mil" achar "13 mil"."""
    return {*_raizes(texto), *numeros_de(texto)}


def que_mais_prova(citados: Sequence[Trecho], motivo: str, alegacao: str) -> Trecho:
    """O trecho a mostrar: da página que mais traz o que o motivo diz. No quase empate, a oficial; sem ela, a que o modelo
    citou primeiro. Repetir uma palavra não conta duas vezes."""
    da_alegacao = _ditos(alegacao)
    pesos = {dito: PESO_DA_ALEGACAO if dito in da_alegacao else 1 for dito in _ditos(motivo)}

    def nota(trechos: Sequence[Trecho]) -> int:
        traz = set().union(*(_ditos(t.texto) for t in trechos))
        return sum(peso for dito, peso in pesos.items() if dito in traz)

    paginas: dict[str, list[Trecho]] = {}
    for t in citados:
        paginas.setdefault(t.url, []).append(t)
    notas = {url: nota(trechos) for url, trechos in paginas.items()}
    boas = [paginas[url] for url, n in notas.items() if n >= QUASE_IGUAL * max(notas.values())]
    pagina = next((trechos for trechos in boas if trechos[0].oficial), boas[0])
    return max(pagina, key=lambda t: nota([t]))
