"""A ordem dos fatos (#61): o "quando" que a alegação perde, e a fonte que é de antes."""

import re
import time
from datetime import date

import pytest
from pecas import BOA, URL, pagina

from sentinela import instrucoes
from sentinela.conferencia import Alegacao, Parecer, fonte_velha, sem_o_quando, so_acrescenta
from sentinela.config import Limites
from sentinela.nucleo import _textos
from sentinela.tempo import FOLGA, ordem_de
from sentinela.tipos import Conclusao, PedidoDeConclusao, RespostaRecusada, SemQuando, Trecho

DIA = date(2026, 12, 23)
PRIMEIRO_TURNO = date(2026, 10, 4)


# O que a alegação diz que veio antes


@pytest.mark.parametrize(
    ("alegacao", "marco"),
    [
        ("Depois da eleição de 2026, o ministério avisou.", PRIMEIRO_TURNO),
        ("Depois da eleição de 2026, governo corta verba.", PRIMEIRO_TURNO),  # manchete, no presente
        ("O ministério avisou após as eleições de 2022.", date(2022, 10, 2)),
        ("Depois das eleições presidenciais de 2022, o governo cortou a verba.", date(2022, 10, 2)),
        ("Depois do segundo turno de 2026, o governo cortou a verba.", date(2026, 10, 25)),
        ("Depois do primeiro turno das eleições de 2026, o governo cortou a verba.", PRIMEIRO_TURNO),
        ("DEPOIS DO 2º TURNO DE 2022 O GOVERNO CORTOU A VERBA", date(2022, 10, 30)),
        ("Após 16/10/2026, a regra mudou.", date(2026, 10, 16)),
        ("Após 16.10.2026, a regra mudou.", date(2026, 10, 16)),
        ("Depois do dia 1º de outubro de 2026, a regra mudou.", date(2026, 10, 1)),
        ("Depois de outubro de 2026, a regra mudou.", date(2026, 10, 1)),
        ("Depois de 2024, a regra mudou.", date(2024, 1, 1)),
        # O código não sabe quando foi, e conta a partir da data de referência.
        ("Depois de reeleito, o governo cortou o benefício.", DIA),
        ("O governo cortou a verba depois da eleição.", DIA),
        ("Depois dessa eleição o governo cortou a verba.", DIA),
        ("dps da eleição o governo cortou a verba", DIA),
        ("Hoje o tribunal anulou a lei.", DIA),
        ("O tribunal decidiu ontem.", DIA),
        ("Nesta semana, governo corta verba.", DIA),
        ("Governo acaba de liberar os gastos.", DIA),
        ("Depois de 31/02/2024, a regra mudou.", DIA),  # o dia não existe
        # O ano é de outra coisa, e não de quando foi o marco.
        ("Depois da eleição o governo voltou a cobrar o imposto criado em 1996.", DIA),
        ("Após a eleição o INSS cortou 2000 benefícios.", DIA),
        ("Após a eleição da mesa da Câmara em fevereiro de 2025, a pauta mudou.", DIA),
        ("Depois da eleição de 2025, o conselho mudou a regra.", DIA),  # ano ímpar: não é a eleição de outubro
    ],
)
def test_fonte_velha_e_a_de_noventa_dias_antes_do_marco(alegacao, marco):
    assert ordem_de(alegacao, DIA) == (None if marco == DIA else marco, marco - FOLGA)


@pytest.mark.parametrize(
    "alegacao",
    [
        "Quem tem mais de 70 anos não é obrigado a votar.",
        "Depois dos 70 anos, o voto é facultativo.",  # regra, não acontecimento
        "Depois disso, o museu europeu vai cobrar.",  # terminam em "eu" e "ou", e não são verbo
        "Depois da eleição de 2028, o governo cortou a verba.",  # ainda não houve
        "O governo acabou de vez com o horário de verão em 2019.",
        "O governo cortou a verba em 2024.",
        "",
    ],
)
def test_sem_ordem_de_fatos_nao_ha_o_que_conferir(alegacao):
    assert ordem_de(alegacao, DIA) is None


# O "quando" que a alegação perdeu

AVISO = "o Ministério da Saúde avisou que a ivermectina não funciona contra a dengue"
DEPOIS = f"Depois da eleição de 2026, {AVISO}"
SEM = "O" + AVISO[1:]


def falta(mensagem, *alegacoes):
    return sem_o_quando([Alegacao(a, ("c",)) for a in alegacoes], mensagem)


@pytest.mark.parametrize(
    ("mensagem", "alegacoes", "palavras"),
    [
        # Copiadas das respostas do modelo à `dev-20` em que ele confirmou a notícia velha.
        (f"{DEPOIS}.", [AVISO], ("Depois da eleição de 2026",)),
        (f"{DEPOIS}.", [f"{SEM}."], ("Depois da eleição de 2026",)),
        ("Oi! O governo cortou o benefício depois de reeleito!", ["O governo cortou o benefício"], ("depois de reeleito",)),
        ("Vi ontem que o governo cortou a verba", ["O governo cortou a verba"], ("ontem que o governo cortou a verba",)),  # quem decide é o modelo
        ("Depois da eleição de 2026 o governo cortou a verba depois de muita pressão", ["O governo cortou a verba depois de muita pressão"], ("Depois da eleição de 2026 o governo cortou a verba depois de muita pressão",)),
        ("Depois da eleição de 2026, o governo agora cortou a verba", ["O governo agora cortou a verba"], ("Depois da eleição de 2026",)),
        ("DPS DA ELEIÇÃO O GOVERNO CORTOU A VERBA DA SAÚDE", ["O GOVERNO CORTOU A VERBA DA SAÚDE"], ("DPS DA ELEIÇÃO O GOVERNO CORTOU A VERBA DA SAÚDE",)),
        ("O governo acaba de cortar a verba da saúde", ["O governo cortou a verba da saúde"], ("acaba de cortar a verba da saúde",)),
        ("Hoje o dólar caiu. Depois da eleição, o governo cortou a verba.", ["o dólar caiu", "o governo cortou a verba"], ("Hoje o dólar caiu.", "Depois da eleição")),
    ],
)  # fmt: skip
def test_o_codigo_acha_as_palavras_que_faltam(mensagem, alegacoes, palavras):
    assert falta(mensagem, *alegacoes) == palavras


@pytest.mark.parametrize(
    ("mensagem", "alegacoes"),
    [
        (DEPOIS, [DEPOIS]),
        ("O governo cortou a verba depois da eleição de 2026.", ["Após a eleição de 2026, o governo cortou a verba"]),  # disse de outro jeito
        ("O dólar caiu e, depois da eleição, o governo cortou a verba", ["O dólar caiu", "depois da eleição, o governo cortou a verba"]),
        ("Quem tem mais de 70 anos não é obrigado a votar", ["Quem tem mais de 70 anos não é obrigado a votar"]),
        ("Depois me conta. O governo cortou a verba da saúde.", ["O governo cortou a verba da saúde"]),  # outra frase
        ("Olha isso, depois me conta", ["A vacina mudou o DNA"]),  # veio da página, não da mensagem
        (DEPOIS, []),
    ],
)
def test_quando_nao_falta_nada(mensagem, alegacoes):
    assert falta(mensagem, *alegacoes) == ()


@pytest.mark.parametrize(
    ("novas", "aceita"),
    [
        ([DEPOIS], True),
        ([SEM], True),  # olhou de novo e manteve
        (["O Ministério da Saúde avisou, depois da eleição de 2026, que a ivermectina não funciona contra a dengue"], True),  # noutro lugar da frase
        (["Depois da eleição de 2026, o Ministério da Saúde avisou"], False),  # perdeu o resto
        ([f"Depois da vitória de 2026, {AVISO}"], False),  # palavra que a mensagem não traz
        ([DEPOIS, SEM], False),
        ([], False),
    ],
)
def test_so_entra_um_pedaco_copiado_da_mensagem(novas, aceita):
    assert so_acrescenta([Alegacao(n, ("c",)) for n in novas], [Alegacao(SEM, ("c",))], f"{DEPOIS}!") is aceita


@pytest.mark.parametrize(
    ("mensagem", "velha", "nova", "aceita"),
    [
        ("Ontem o governo aumentou o imposto e não cortou gastos", "O governo aumentou o imposto", "Ontem o governo aumentou o imposto", True),
        ("Ontem o governo aumentou o imposto e não cortou gastos", "O governo aumentou o imposto", "Ontem o governo não aumentou o imposto", False),
        ("Ontem Lula venceu Bolsonaro", "Lula venceu Bolsonaro", "Ontem Bolsonaro venceu Lula", False),
        ("O governo cortou a verba depois de reeleito", "O governo cortou a verba", "Depois de reeleito, o governo cortou a verba", True),
        ("Não foi depois da eleição que o governo cortou a verba", "O governo cortou a verba", "Não foi depois da eleição que o governo cortou a verba", True),
        ("Não foi depois da eleição que o governo cortou a verba", "O governo cortou a verba", "Foi depois da eleição que o governo cortou a verba", False),
        ("O governo não cortou a verba depois da eleição", "O governo não cortou a verba", "O governo cortou a verba depois da eleição", False),
        ("O governo não cortou a verba depois da eleição", "O governo não cortou a verba", "Depois da eleição, o governo não cortou a verba", True),
        ("Não foi depois da eleição que o governo cortou a verba", "O governo cortou a verba", "Depois da eleição, o governo cortou a verba", False),
        ("Não foi, depois da eleição, que o governo cortou a verba", "O governo cortou a verba", "Depois da eleição, o governo cortou a verba", False),
        ("O governo aumentou o imposto e não cortou gastos", "O governo aumentou o imposto", "O governo não aumentou o imposto", False),
        ("Não acredito! Depois da eleição o governo cortou a verba", "O governo cortou a verba", "Depois da eleição o governo cortou a verba", True),
        ("O governo cortou a verba federal ontem", "O governo cortou a verba ontem", "O governo cortou a verba federal ontem", False),  # não é um "quando"
    ],
)  # fmt: skip
def test_o_sentido_nao_se_inverte(mensagem, velha, nova, aceita):
    assert so_acrescenta([Alegacao(nova, ("c",))], [Alegacao(velha, ("c",))], mensagem) is aceita


# A fonte de antes


def fonte(publicada):
    return Trecho(1, "A pasta avisou.", URL, "Saúde", publicada, DIA, True)


@pytest.mark.parametrize(
    ("publicadas", "velhas"),
    [
        ([date(2024, 2, 5)], (date(2024, 2, 5),)),
        ([date(2024, 2, 5), date(2026, 11, 3), None], (date(2024, 2, 5),)),  # uma velha já basta para perguntar
        ([date(2024, 2, 5), date(2023, 1, 1), date(2024, 2, 5)], (date(2023, 1, 1), date(2024, 2, 5))),
        ([date(2026, 9, 17)], ()),  # anúncio de pouco antes
        ([date(2026, 7, 6)], ()),  # 90 dias justos
        ([date(2026, 7, 5)], (date(2026, 7, 5),)),
        ([None], ()),
        ([], ()),
    ],
)
def test_fonte_velha(publicadas, velhas):
    citados = [fonte(d) for d in publicadas]
    for conclusao in Conclusao:
        parecer = Parecer(conclusao, "motivo", "limite", (1,), ())
        aviso = RespostaRecusada(conclusao, "motivo", (1,), (), velhas, PRIMEIRO_TURNO)
        assert fonte_velha(parecer, citados, DEPOIS, DIA) == (aviso if velhas and conclusao is Conclusao.CONFIRMADO else None)
        assert fonte_velha(parecer, citados, SEM, DIA) is None


# O caminho inteiro

REELEITO = f"Depois de reeleito, {AVISO}"
CONFIRMA = {**BOA, "motivo": "A pasta avisou que o remédio não funciona."}
ENGANOSO = {**CONFIRMA, "conclusao": "enganoso_por_contexto", "motivo": "O aviso é de 05/02/2024, antes da eleição."}


def saude(publicada_em):
    return pagina(texto=f"{SEM}, disse a pasta.", titulo="Saúde", publicada_em=publicada_em)


@pytest.fixture
def velho(mundo):
    mundo.usar_paginas(saude(date(2024, 2, 5)))
    mundo.modelo.entendimentos = [mundo.entendeu(DEPOIS)]
    mundo.modelo.conclusoes = [CONFIRMA, ENGANOSO]
    return mundo


def test_o_modelo_sabe_de_quando_e_a_fonte_e_olha_de_novo(velho):
    r = velho.perguntar(DEPOIS)
    primeiro, segundo = velho.modelo.pedidos
    assert primeiro.recusada is None
    assert segundo.problema_anterior == "fonte_de_antes"
    assert segundo.recusada == RespostaRecusada(Conclusao.CONFIRMADO, CONFIRMA["motivo"], (1,), (), (date(2024, 2, 5),), PRIMEIRO_TURNO)
    assert velho.registro.codigos(r.run_id).count("fonte_de_antes") == 1
    assert "sem_o_quando" not in velho.registro.codigos(r.run_id)
    assert "Enganoso" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_e_so_um_aviso_e_nao_conta_como_resposta_reprovada(velho):
    """A resposta que o modelo mantém vale: o código não sabe português o bastante para calar uma verdade."""
    velho.modelo.conclusoes = [CONFIRMA]
    r = velho.perguntar(DEPOIS)
    assert velho.modelo.chamadas == 1 + 2
    assert "Confirmado" in velho.canal.textos[0]
    etapas = {(e["etapa"], e["codigo"]) for t, e in velho.registro.despejar() if t == "eventos" and e["run_id"] == r.run_id}
    assert ("avisar", "fonte_de_antes") in etapas and not any(etapa == "conferir" for etapa, _ in etapas)


NUMERO = {**CONFIRMA, "motivo": "O aviso é de 77/88."}


@pytest.mark.parametrize(
    ("depois_do_aviso", "rotulo"),
    [
        (ENGANOSO, "Enganoso"),
        ({**ENGANOSO, "motivo": "O aviso é de 05/02/2024, antes da eleição de 04/10/2026."}, "Enganoso"),  # a data que o aviso disse
        # Mudou de ideia, mas a resposta tem defeito: o "confirmado" que ele abandonou não volta.
        ({**ENGANOSO, "motivo": "O aviso é de 77/88."}, "Sem conclusão"),
        ({**ENGANOSO, "trechos": [99]}, "Sem conclusão"),
        # Ninguém mudou de ideia: um aviso não barra.
        (NUMERO, "Confirmado"),
        ("lixo", "Confirmado"),
        (RuntimeError("fora do ar"), "Confirmado"),
    ],
)
def test_o_que_sai_depois_do_aviso(depois_do_aviso, rotulo, velho):
    velho.modelo.conclusoes = [CONFIRMA, depois_do_aviso]
    velho.reserva.conclusoes = [depois_do_aviso]
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 2  # um aviso só
    assert rotulo in velho.canal.textos[0] and "77" not in velho.canal.textos[0]


def test_o_aviso_nao_gasta_a_chance_de_consertar_um_defeito(velho):
    velho.modelo.conclusoes = [NUMERO, CONFIRMA, ENGANOSO]
    velho.perguntar(DEPOIS)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "numero_fora_do_trecho", "fonte_de_antes"]
    assert velho.modelo.pedidos[2].recusada.numeros == ()
    assert "Enganoso" in velho.canal.textos[0]


def test_sem_verba_para_outra_leitura_nao_avisa(velho):
    velho.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    r = velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 1 and "Confirmado" in velho.canal.textos[0]
    assert "fonte_de_antes" not in velho.registro.codigos(r.run_id)


def test_fonte_nova_confirma_na_primeira(velho):
    velho.usar_paginas(saude(date(2026, 11, 3)))
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 1 and "Confirmado" in velho.canal.textos[0]


def test_o_modelo_poe_de_volta_o_quando_que_tirou(velho):
    """O erro da `dev-20`: sem o "depois da eleição", a notícia de 2024 confirmava a alegação."""
    velho.modelo.entendimentos = [velho.entendeu(SEM), velho.entendeu(DEPOIS)]
    r = velho.perguntar(f"{DEPOIS}.")
    assert velho.modelo.sem_quando == [None, SemQuando(("Depois da eleição de 2026",), (SEM,))]
    assert velho.modelo.pedidos[0].alegacao == DEPOIS
    assert "sem_o_quando" in velho.registro.codigos(r.run_id)
    assert "Depois da eleição de 2026" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


@pytest.mark.parametrize("segunda", ["igual", "lixo", "recusa", "fora do ar", "inventou"])
def test_se_a_segunda_separacao_nao_serve_vale_a_primeira(segunda, velho):
    respostas = {
        "igual": velho.entendeu(SEM), "lixo": "lixo", "recusa": velho.entendeu(recusa="opiniao"),
        "fora do ar": RuntimeError(), "inventou": velho.entendeu(f"Depois da vitória, {AVISO}"),
    }  # fmt: skip
    velho.modelo.entendimentos = [velho.entendeu(SEM), respostas[segunda]]
    velho.reserva.entendimentos = [RuntimeError()]
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.sem_quando) == 2  # uma vez só
    assert velho.modelo.pedidos[0].alegacao == SEM


def test_sem_verba_nao_separa_de_novo(velho):
    velho.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    velho.modelo.entendimentos = [velho.entendeu(SEM)]
    velho.perguntar(DEPOIS)
    assert velho.modelo.sem_quando == [None]


# Os pedidos e os limites


@pytest.mark.parametrize(
    ("marco", "outro"),
    [(PRIMEIRO_TURNO, "outro fato, que no calendário do Brasil é de 04/10/2026,"), (None, "outro fato, ou há pouco tempo,")],
)
def test_o_pedido_diz_as_datas_e_nao_diz_que_recusou(marco, outro):
    recusada = RespostaRecusada(Conclusao.CONFIRMADO, "motivo do modelo", (1,), velhas=(date(2023, 1, 12), date(2024, 2, 5)), marco=marco)
    pedido = PedidoDeConclusao("a", [fonte(None)], DIA, "fonte_de_antes", False, recusada)
    texto = instrucoes.pedir_conclusao(pedido)
    assert re.search(r"Sua resposta anterior:\n<(dados-\w+)>\nconclusao: confirmado\ntrechos: \[1\]\nmotivo: motivo do modelo\n</\1>", texto)
    assert f"algo aconteceu depois de {outro} e você citou fonte de 12/01/2023, 05/02/2024." in texto and "mantenha a resposta" in texto
    assert '"enganoso_por_contexto"' in texto and "recusada" not in texto
    assert "motivo do modelo" not in repr(pedido) and "motivo do modelo" in _textos([pedido])


def test_o_pedido_de_separar_de_novo_so_acrescenta_ao_primeiro():
    primeiro = instrucoes.pedir_entendimento("mensagem", ["página"], DIA)
    falta = SemQuando(("palavras da mensagem",), ("alegação separada",))
    segundo = instrucoes.pedir_entendimento("mensagem", ["página"], DIA, falta)
    sem_marca = [re.sub(r"dados-\w+", "dados", t) for t in (primeiro, segundo)]
    assert sem_marca[1].startswith(sem_marca[0])
    novo = sem_marca[1][len(sem_marca[0]) :]
    assert "<dados>\n- alegação separada\n</dados>" in novo and "<dados>\n- palavras da mensagem\n</dados>" in novo
    assert "alegação" not in repr(falta) and "palavras da" not in repr(falta)
    assert {"alegação separada", "palavras da mensagem"} <= set(_textos([falta]))


def test_texto_hostil_nao_trava_nem_quebra():
    inicio = time.perf_counter()
    for texto in ("depois de " * 30_000, "1/" * 60_000, "9" * 90_000, "depois de 1.1." + "1." * 40_000, "ontem " * 30_000, "٣/٣/٢٠٢٦ foi depois de ²²", "00/00/2026 depois de 99/99/2098 foi"):
        ordem_de(texto, DIA)
        falta(texto, "o governo cortou a verba", texto[:300])
    assert time.perf_counter() - inicio < 5
