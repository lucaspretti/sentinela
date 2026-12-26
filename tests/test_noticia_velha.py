"""A pessoa mandou só o link de uma página antiga: a alegação vale para o dia da página, e não para hoje (#104)."""

import re
from datetime import date, timedelta

import pytest
from pecas import ALEGACAO, BOA, HOJE, URL, pagina

from sentinela import instrucoes
from sentinela.tipos import Conclusao, PedidoDeConclusao, RespostaRecusada, Trecho

LINK = "https://jornal.exemplo.com/fgts"
OUTRO = "https://outro.exemplo.com/y"
DIA = date(2022, 12, 15)
SAQUE = "Trabalhadores podem solicitar o saque de até R$ 1 mil do FGTS até 15 de dezembro de 2022."  # o caso `ve-09`, resumido
HOJE_A_ALEGACAO = "A alegação vale para essa data."


def da_pagina(dia=DIA, url=LINK):
    return pagina(url, "O prazo para sacar até R$ 1 mil do FGTS termina hoje.", publicada_em=dia)


def fonte(texto="O prazo do saque de até R$ 1 mil acaba em 15 de dezembro.", publicada_em=DIA):
    return Trecho(1, texto, URL, "Caixa", publicada_em, HOJE.date(), True)


def pedido_de(mundo, mensagem, *paginas):
    mundo.usar_paginas(pagina(), *paginas)
    mundo.busca.resultados = [URL]
    mundo.modelo.pedidos.clear()
    mundo.perguntar(mensagem, de=mensagem)
    return mundo.modelo.pedidos[0]


def texto_do_pedido(pedido):
    return re.sub(r"dados-\w+", "dados", instrucoes.pedir_conclusao(pedido))


@pytest.mark.parametrize("mensagem", [LINK, f"olha isso {LINK}", f"É verdade? {LINK}"])
def test_so_o_link_de_pagina_antiga_leva_o_dia_dela(mundo, mensagem):
    assert pedido_de(mundo, mensagem, da_pagina()).pagina_de == DIA


@pytest.mark.parametrize(
    ("mensagem", "paginas"),
    [
        (f"é hoje o último dia pra sacar até mil reais do FGTS!! {LINK}", [da_pagina()]),  # quem diz que é de hoje é a pessoa
        *((f"{curta} {LINK}", [da_pagina()]) for curta in ("É hoje!", "URGENTE", "saiu agora", "já começou", "novo prazo", "Só até amanhã!")),
        (ALEGACAO, []),
        (LINK, [da_pagina(HOJE.date() - timedelta(days=90))]),
        (LINK, [da_pagina(None)]),
        (f"{LINK} {OUTRO}", [da_pagina(), da_pagina(date(2020, 1, 2), OUTRO)]),  # não dá para saber de qual saiu
    ],
)
def test_nos_outros_casos_o_pedido_e_o_de_sempre(mundo, mensagem, paginas):
    pedido = pedido_de(mundo, mensagem, *paginas)
    assert pedido.pagina_de is None
    texto = texto_do_pedido(pedido)
    assert f"Data de referência: 23/12/2026. {HOJE_A_ALEGACAO}\n\n" in texto and "só o link" not in texto


def test_com_dois_links_vale_o_unico_que_abriu(mundo):
    assert pedido_de(mundo, f"{LINK} https://fora.exemplo.com/", da_pagina()).pagina_de == DIA


def test_o_pedido_diz_de_quando_e_a_pagina_e_nao_que_a_alegacao_vale_para_hoje():
    texto = texto_do_pedido(PedidoDeConclusao(SAQUE, [fonte()], HOJE.date(), None, False, pagina_de=DIA))
    assert "Data de referência: 23/12/2026. A pessoa mandou só o link de uma página publicada em 15/12/2022, 4 anos antes" in texto
    assert HOJE_A_ALEGACAO not in texto
    # Fato de um momento vale no dia da página. Regra e saúde, ditas sem data, se conferem com o que se sabe agora.
    assert "confira se era verdade no dia da página" in texto and "Se ela diz, sem data, algo que valeria até hoje" in texto


def test_o_motivo_pode_dizer_a_data_da_pagina(mundo):
    """O código deu a data ao modelo, então ela não é número sem trecho."""
    mundo.modelo.conclusoes = [{**BOA, "motivo": "Em 15/12/2022, o prazo ainda estava aberto."}]
    mundo.usar_paginas(pagina(), da_pagina())
    mundo.busca.resultados = [URL]
    assert mundo.perguntar(LINK, de="a").estado == "respondida"
    assert "Em 15/12/2022, o prazo ainda estava aberto." in mundo.canal.textos[-1] and len(mundo.modelo.pedidos) == 1
    mundo.perguntar(f"{ALEGACAO} {LINK}", de="b")
    assert len(mundo.modelo.pedidos) == 3  # aqui o pedido não dizia a data: foi recusado, e o modelo tentou outra vez


@pytest.mark.parametrize(("publicada_em", "avisa"), [(DIA - timedelta(days=30), False), (DIA - timedelta(days=200), True)])
def test_agora_na_pagina_velha_e_o_dia_da_pagina(mundo, publicada_em, avisa):
    """A fonte do mês da notícia não é velha para ela. Contando de hoje, toda fonte seria."""
    mundo.usar_paginas(pagina(publicada_em=publicada_em), da_pagina())
    mundo.busca.resultados = [URL]
    mundo.modelo.entendimentos = [mundo.entendeu("O governo liberou agora o saque do FGTS.")]
    r = mundo.perguntar(LINK)
    assert ("fonte_de_antes" in mundo.registro.codigos(r.run_id)) is avisa


def test_o_aviso_da_ordem_compara_com_o_dia_da_pagina():
    recusada = RespostaRecusada(Conclusao.CONFIRMADO, "motivo", (1,), velhas=(date(2022, 1, 2),))
    pedido = PedidoDeConclusao("O governo liberou agora o saque.", [fonte()], HOJE.date(), "fonte_de_antes", False, recusada)
    assert "compare a data do fato com a data de referência" in texto_do_pedido(pedido)
    antigo = PedidoDeConclusao(pedido.alegacao, pedido.trechos, pedido.referencia, pedido.problema_anterior, False, recusada, DIA)
    assert "compare a data do fato com a data da página" in texto_do_pedido(antigo)
