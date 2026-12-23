"""A escolha dos trechos que o modelo vai ler."""

import time

import pytest
from pecas import HOJE

from sentinela.evidencia import escolher, ordenar
from sentinela.texto import tokens_estimados
from sentinela.tipos import Trecho

ENCHE = "Enchimento longo e sem assunto. " * 20


def trechos(*onde):
    """(texto, endereço, página do PDF ou nada) de cada um."""
    return [Trecho(n, t, url, "t", None, HOJE.date(), False, pag) for n, (t, url, pag) in enumerate(onde)]


def numeros(escolhidos):
    return [t.numero for t in escolhidos]


def test_palavra_rara_pesa_mais_que_comum():
    textos = ["voto e eleição", "voto e urna", "voto facultativo depois dos 70 anos", "voto nulo"]
    assert ordenar(textos, "quem tem 70 anos, voto facultativo")[0] == 2


@pytest.mark.parametrize(
    ("assunto", "texto"),
    [("pode ser reeleito", "Poderão ser reeleitos uma vez."), ("quem se hospeda em hotel", "Registro de hóspedes.")],
)
def test_acha_a_palavra_com_outro_final(assunto, texto):
    assert ordenar(["Outra coisa.", "Mais uma coisa.", texto], assunto)[0] == 2


def test_texto_comprido_nao_ganha_so_pelo_tamanho():
    curto = "Multa por atraso."
    comprido = "Multa. " + "Palavra diferente número outra. " * 60
    assert ordenar([comprido, curto], "multa por atraso")[0] == 1


def test_sem_nada_em_comum_fica_a_ordem_da_pagina():
    assert ordenar(["a", "bbbb", "cccc"], "dddd") == [0, 1, 2]
    assert ordenar(["", ""], "dddd") == [0, 1]
    assert ordenar([], "dddd") == []


def test_nunca_passa_do_limite_e_sai_na_ordem_da_pagina():
    todos = trechos(*((f"multa atraso {n}. {ENCHE}", "a", None) for n in range(40)))
    escolhidos = escolher(todos, "multa por atraso", 2_000)
    assert 1_500 < sum(tokens_estimados(t.texto) for t in escolhidos) <= 2_000
    assert numeros(escolhidos) == sorted(numeros(escolhidos))
    assert escolher(todos, "multa por atraso", 10) == []


def test_os_primeiros_levam_o_vizinho_de_cada_lado():
    """A regra que continua no pedaço seguinte."""
    fora = [(ENCHE, "a", None)] * 5
    todos = trechos(*fora, ("antes " + ENCHE, "a", None), ("multa por atraso", "a", None), ("depois " + ENCHE, "a", None), *fora)
    assert numeros(escolher(todos, "multa por atraso", 400)) == [5, 6, 7]


def test_em_pdf_a_linha_da_tabela_vem_com_o_titulo_dela():
    """Quem trata do assunto é o título. A linha do estado, pedaços depois, só tem o nome e os números."""
    fora = [(f"{n} " + ENCHE, "a", n) for n in range(1, 9)]
    tabela = [("Mortes violentas por estado", "a", 9), *((f"Estado{n} 988 795 768", "a", 9) for n in range(6))]
    escolhidos = numeros(escolher(trechos(*fora, *tabela), "mortes violentas", 400))
    assert set(range(8, 15)) <= set(escolhidos)


def test_contexto_nao_sai_da_pagina_nem_do_documento():
    pdf = trechos((ENCHE, "a", 1), ("multa por atraso", "a", 2), (ENCHE, "a", 3))
    assert numeros(escolher(pdf, "multa por atraso", 100)) == [1]
    outro = trechos((ENCHE, "a", None), ("multa por atraso", "b", None), (ENCHE, "c", None))
    assert numeros(escolher(outro, "multa por atraso", 100)) == [1]


def test_so_os_primeiros_levam_contexto():
    """Dar contexto a todos ocuparia o lugar das outras provas: medido na #21."""
    todos = trechos(*(x for n in range(12) for x in ((f"multa atraso {n}", f"p{n}", None), (ENCHE, f"p{n}", None))))
    escolhidos = numeros(escolher(todos, "multa por atraso", 700))
    assert set(range(0, 24, 2)) <= set(escolhidos)


def test_documento_enorme_nao_trava():
    todos = trechos(*((f"multa {n} atraso. {ENCHE}", "a", 1) for n in range(4_000)))
    inicio = time.perf_counter()
    escolher(todos, "multa por atraso no pagamento da conta de luz", 12_000)
    assert time.perf_counter() - inicio < 3
