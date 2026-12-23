"""A escolha dos trechos que o modelo vai ler."""

import time
from dataclasses import replace
from datetime import date

import pytest
from pecas import HOJE

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.evidencia import CABECALHO, escolher, ordenar
from sentinela.texto import tokens_estimados
from sentinela.tipos import PedidoDeConclusao, Trecho

RESPOSTA_DO_MODELO = 900  # folga para o raciocínio e a resposta

ENCHE = "Enchimento longo e sem assunto. " * 20


def trechos(*onde):
    """(texto, endereço, página do PDF ou nada) de cada um."""
    return [Trecho(n, t, url, "t", None, HOJE.date(), False, pag) for n, (t, url, pag) in enumerate(onde)]


def numeros(escolhidos):
    return [t.numero for t in escolhidos]


def test_palavra_rara_pesa_mais_que_comum():
    textos = ["voto, voto e mais voto", "voto e urna", "voto nulo", "facultativo e livre"]
    assert ordenar(textos, "voto facultativo")[0] == 3


@pytest.mark.parametrize(
    ("assunto", "texto"),
    [("pode ser reeleito", "Poderão ser reeleitos uma vez."), ("quem se hospeda em hotel", "Registro de hóspedes.")],
)
def test_acha_a_palavra_com_outro_final(assunto, texto):
    assert ordenar(["Outra coisa.", "Mais uma coisa.", texto], assunto)[0] == 2


def test_texto_comprido_nao_ganha_so_pelo_tamanho():
    comprido = "Multa. " + "Palavra diferente número outra. " * 60
    assert ordenar([comprido, "Multa paga."], "multa por atraso")[0] == 1


@pytest.mark.parametrize("sigla", ["Pix", "STF", "SUS"])
def test_sigla_de_tres_letras_conta(sigla):
    textos = ["Nova taxa vai ser cobrada de todos.", f"O {sigla} continua gratuito."]
    assert ordenar(textos, f"O {sigla.upper()} será cobrado")[0] == 1


def test_sem_nada_em_comum_fica_a_ordem_da_pagina():
    assert ordenar(["a", "bbbb", "cccc"], "dddd") == [0, 1, 2]
    assert ordenar(["", ""], "dddd") == [0, 1]
    assert ordenar([], "dddd") == []


def test_nunca_passa_do_limite_e_sai_na_ordem_da_pagina():
    todos = trechos(*((f"multa atraso {n}. {ENCHE}", "a", None) for n in range(40)))
    escolhidos = escolher(todos, "multa por atraso", 2_000)
    assert 1_500 < sum(tokens_estimados(t.texto) + CABECALHO for t in escolhidos) <= 2_000
    assert numeros(escolhidos) == sorted(numeros(escolhidos))
    assert escolher(todos, "multa por atraso", 10) == []


def test_os_primeiros_levam_o_vizinho_de_cada_lado():
    """A regra que continua no pedaço seguinte."""
    fora = [(ENCHE, "a", None)] * 5
    todos = trechos(*fora, ("antes " + ENCHE, "a", None), ("multa por atraso", "a", None), ("depois " + ENCHE, "a", None), *fora)
    assert numeros(escolher(todos, "multa por atraso", 600)) == [5, 6, 7]


def test_vizinho_nao_sai_da_pagina_nem_do_documento():
    pdf = trechos((ENCHE, "a", 1), ("multa por atraso", "a", 2), (ENCHE, "a", 3))
    assert numeros(escolher(pdf, "multa por atraso", 1_000)) == [1]
    outro = trechos((ENCHE, "a", None), ("multa por atraso", "b", None), (ENCHE, "c", None))
    assert numeros(escolher(outro, "multa por atraso", 1_000)) == [1]


def test_o_que_nao_tem_nada_a_ver_nao_entra_so_para_encher():
    """Texto comprido atrapalha o modelo mesmo com a prova presente (arXiv:2510.05381)."""
    todos = trechos(*((ENCHE, f"p{n}", None) for n in range(5)), ("multa por atraso", "x", None))
    assert numeros(escolher(todos, "multa por atraso", 10_000)) == [5]


def test_sem_nenhuma_palavra_em_comum_vai_o_comeco():
    """A página pode estar em outra língua. O modelo decide se serve."""
    todos = trechos(*((ENCHE, "a", None) for _ in range(5)))
    assert numeros(escolher(todos, "multa por atraso", 450)) == [0, 1]


def test_so_os_primeiros_levam_vizinho():
    """Dar vizinho a todos ocuparia o lugar das outras provas: medido na #21."""
    todos = trechos(*(x for n in range(12) for x in ((f"multa atraso {n} {ENCHE}", f"p{n}", None), (ENCHE, f"p{n}", None))))
    cabem_quinze = 15 * (tokens_estimados(f"multa atraso 11 {ENCHE}") + CABECALHO)
    escolhidos = numeros(escolher(todos, "multa por atraso", cabem_quinze))
    assert set(range(0, 24, 2)) <= set(escolhidos) and len(escolhidos) == 15


@pytest.mark.parametrize("texto", [ENCHE, "Resultado -35.067,9 54.085,6 " * 24, "R$ 1.000, 2%; " * 50])
def test_tres_leituras_inteiras_cabem_no_limite_da_alegacao(texto):
    """O pedido de verdade: instrução, cabeçalho de cada trecho e alegação, mais a resposta do modelo."""
    limites = Limites()
    longo = "Título comprido de uma página oficial, com o nome do órgão e do documento"
    todos = [replace(t, titulo=longo, publicada_em=date(2024, 8, 7)) for t in trechos(*((f"multa {texto}"[:700], "a", 3) for _ in range(300)))]
    escolhidos = escolher(todos, "multa", limites.tokens_de_evidencia)
    pedido = PedidoDeConclusao("multa " * 50, escolhidos, date(2026, 12, 1), None, True)
    leitura = tokens_estimados(instrucoes.CONCLUIR + instrucoes.pedir_conclusao(pedido)) + RESPOSTA_DO_MODELO
    assert 3 * leitura <= limites.tokens_por_alegacao


def test_documento_enorme_nao_trava():
    todos = trechos(*((f"multa {n} atraso. {ENCHE}", "a", 1) for n in range(4_000)))
    inicio = time.perf_counter()
    escolher(todos, "multa por atraso no pagamento da conta de luz", 12_000)
    assert time.perf_counter() - inicio < 3
