"""A ordem dos fatos (#61): o "quando" que a alegação perde, e a fonte que é de antes."""

import re
import time
from datetime import date

import pytest
from pecas import BOA, URL, pagina

from sentinela import instrucoes
from sentinela.conferencia import Alegacao, Parecer, fonte_velha, numeros_sem_trecho, sem_o_quando, so_acrescenta
from sentinela.config import Limites
from sentinela.nucleo import _textos
from sentinela.tempo import FOLGA, turnos, velha_antes_de
from sentinela.tipos import Conclusao, PaginaDoLink, PedidoDeConclusao, RespostaRecusada, SemQuando, Trecho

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
    assert velha_antes_de(alegacao, DIA) == marco - FOLGA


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
    assert velha_antes_de(alegacao, DIA) is None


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
        aviso = RespostaRecusada(conclusao, "motivo", (1,), (), velhas)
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
    assert segundo.recusada == RespostaRecusada(Conclusao.CONFIRMADO, CONFIRMA["motivo"], (1,), (), (date(2024, 2, 5),))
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
        ({**ENGANOSO, "motivo": "O aviso é de 05/02/2024, antes da eleição de 04/10/2026."}, "Enganoso"),  # a data está no calendário do pedido
        # Mudou de ideia, mas a resposta tem defeito: o "confirmado" que ele abandonou não volta.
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


@pytest.mark.parametrize(
    ("conserto", "rotulo"),
    [(ENGANOSO, "Enganoso"), ({**ENGANOSO, "motivo": "O aviso é de 77/88."}, "Sem conclusão"), (NUMERO, "Sem conclusão"), (RuntimeError(), "Sem conclusão")],
)
def test_quem_mudou_de_ideia_pode_consertar_um_numero(conserto, rotulo, velho):
    """O caso da `dev-16`: "ocorreu em 12/01/2023, há quase 4 anos", e o 4 não está em trecho nenhum."""
    velho.modelo.conclusoes = [CONFIRMA, {**ENGANOSO, "motivo": "O aviso é de 77/88."}, conserto]
    velho.reserva.conclusoes = [conserto]
    velho.perguntar(DEPOIS)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "fonte_de_antes", "numero_fora_do_trecho"]
    assert velho.modelo.pedidos[2].recusada.conclusao == Conclusao.ENGANOSO
    assert rotulo in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_o_aviso_nao_gasta_a_chance_de_consertar_um_defeito(velho):
    velho.modelo.conclusoes = [NUMERO, CONFIRMA, ENGANOSO]
    velho.perguntar(DEPOIS)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "numero_fora_do_trecho", "fonte_de_antes"]
    assert velho.modelo.pedidos[2].recusada.numeros == ()
    assert "Enganoso" in velho.canal.textos[0]


@pytest.mark.parametrize("limite", [900, 1_999])  # cada leitura gasta 500, e o aviso leva também a resposta anterior
def test_sem_verba_para_outra_leitura_nao_avisa(limite, velho):
    velho.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=limite)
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


def test_o_pedido_mostra_as_palavras_e_as_datas_e_nao_diz_que_recusou():
    recusada = RespostaRecusada(Conclusao.CONFIRMADO, "motivo do modelo", (1,), velhas=(date(2023, 1, 12), date(2024, 2, 5)))
    pedido = PedidoDeConclusao(REELEITO, [fonte(None)], DIA, "fonte_de_antes", False, recusada)
    texto = re.sub(r"dados-\w+", "dados", instrucoes.pedir_conclusao(pedido))
    assert "Sua resposta anterior:\n<dados>\nconclusao: confirmado\ntrechos: [1]\nmotivo: motivo do modelo\n</dados>" in texto
    assert "Confira a ordem dos fatos" in texto and "A alegação diz quando aconteceu:\n<dados>\nDepois de reeleito\n</dados>" in texto
    assert "você citou fonte de 12/01/2023, 05/02/2024." in texto and 'mantenha "confirmado"' in texto
    assert '"enganoso_por_contexto"' in texto and "recusada" not in texto
    assert "motivo do modelo" not in repr(pedido) and "motivo do modelo" in _textos([pedido])


# O calendário das eleições: o modelo não sabe quando foi, e a página quase nunca diz


def test_datas_dos_turnos_que_ja_houve():
    """De 1998 a 2024, escritas à mão, sem usar a conta. Em 2020 a pandemia adiou (Emenda Constitucional 107)."""
    dias = "4/10 25/10, 1/10 29/10, 6/10 27/10, 3/10 31/10, 1/10 29/10, 5/10 26/10, 3/10 31/10, 7/10 28/10, 5/10 26/10, 2/10 30/10, 7/10 28/10, 15/11 29/11, 2/10 30/10, 6/10 27/10"
    esperadas = [tuple(date(1998 + 2 * n, *map(int, reversed(d.split("/")))) for d in par.split()) for n, par in enumerate(dias.split(", "))]
    assert [turnos(ano) for ano in range(1998, 2026, 2)] == esperadas


GERAL = "geral de 2026, primeiro turno em 04/10/2026 e segundo em 25/10/2026"
MUNICIPAL = "municipal de 2024, primeiro turno em 06/10/2024 e segundo em 27/10/2024"


@pytest.mark.parametrize(
    ("alegacao", "referencia", "datas"),
    [
        (DEPOIS, DIA, [MUNICIPAL, GERAL]),
        ("Depois de reeleito, o governo cortou a verba.", DIA, [MUNICIPAL, GERAL]),
        ("A eleição de 2020 foi adiada.", DIA, ["municipal de 2020, primeiro turno em 15/11/2020 e segundo em 29/11/2020", MUNICIPAL, GERAL]),
        ("O eleitor vota no primeiro turno.", date(2026, 10, 3), ["geral de 2022, primeiro turno em 02/10/2022 e segundo em 30/10/2022", MUNICIPAL]),
        ("A eleição de 2026 será em outubro.", date(2026, 3, 1), ["geral de 2022, primeiro turno em 02/10/2022 e segundo em 30/10/2022", MUNICIPAL, GERAL]),
        ("A eleição de 1994 e a de 2030.", DIA, [MUNICIPAL, GERAL]),  # antes da regra, e longe demais
    ],
)
def test_calendario_das_eleicoes(alegacao, referencia, datas):
    linha = f"Calendário das eleições do Brasil, que você pode usar: {'; '.join(datas)}. {instrucoes._QUANDO_MUDOU}"
    assert instrucoes.calendario(alegacao, referencia) == linha
    pedido = instrucoes.pedir_conclusao(PedidoDeConclusao(alegacao, [fonte(None)], referencia, None, False))
    assert f"A alegação vale para essa data.\n\n{linha}\n\nAlegação a checar" in pedido


@pytest.mark.parametrize("alegacao", ["Quem tem mais de 70 anos não é obrigado a votar.", "A escola em turno integral abriu em 2026.", ""])
def test_sem_eleicao_o_pedido_nao_muda(alegacao):
    assert instrucoes.calendario(alegacao, DIA) == ""
    pedido = instrucoes.pedir_conclusao(PedidoDeConclusao(alegacao, [fonte(None)], DIA, None, False))
    assert "A alegação vale para essa data.\n\nAlegação a checar" in pedido


@pytest.mark.parametrize(
    ("motivo", "faltam"),
    [
        ("É de antes do primeiro turno, em 04/10/2026, e do segundo, em 25/10/2026.", []),
        ("É de antes de 4 de outubro de 2026 e da eleição municipal de 2024, em 06.10.2024.", []),
        ("O turno é em 25 de outubro.", []),
        # O calendário não prova quantia nem outra data.
        ("Depois da eleição, o reajuste foi de 6% e de 4 pontos.", ["6", "4"]),
        ("São R$ 25 bilhões e 27 cidades.", ["25", "27"]),
        ("Foi em 05/10/2026.", ["05/10/2026"]),
        ("Foi em 04/10/2025.", ["04/10/2025"]),
        ("São 104/10/2026.", ["104/10/2026"]),
        ("Em 2024 foi igual.", ["2024"]),
    ],
)
def test_o_calendario_so_libera_a_data_inteira(motivo, faltam):
    assert numeros_sem_trecho(motivo, "texto", DEPOIS, DIA) == faltam


def test_a_data_do_calendario_pode_ir_para_o_motivo_sem_trecho(velho):
    velho.modelo.conclusoes = [{**ENGANOSO, "motivo": "O aviso é de 05/02/2024, antes do primeiro turno, em 04/10/2026."}]
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 1 and "04/10/2026" in velho.canal.textos[0]


def test_o_pedido_de_separar_de_novo_so_acrescenta_ao_primeiro():
    primeiro = instrucoes.pedir_entendimento("mensagem", [PaginaDoLink("página")], DIA)
    falta = SemQuando(("palavras da mensagem",), ("alegação separada",))
    segundo = instrucoes.pedir_entendimento("mensagem", [PaginaDoLink("página")], DIA, falta)
    sem_marca = [re.sub(r"dados-\w+", "dados", t) for t in (primeiro, segundo)]
    assert sem_marca[1].startswith(sem_marca[0])
    novo = sem_marca[1][len(sem_marca[0]) :]
    assert "<dados>\n- alegação separada\n</dados>" in novo and "<dados>\n- palavras da mensagem\n</dados>" in novo
    assert "alegação" not in repr(falta) and "palavras da" not in repr(falta)
    assert {"alegação separada", "palavras da mensagem"} <= set(_textos([falta]))


def test_texto_hostil_nao_trava_nem_quebra():
    inicio = time.perf_counter()
    for texto in ("depois de " * 30_000, "1/" * 60_000, "9" * 90_000, "depois de 1.1." + "1." * 40_000, "ontem " * 30_000, "٣/٣/٢٠٢٦ foi depois de ²²", "00/00/2026 depois de 99/99/2098 foi"):
        velha_antes_de(texto, DIA)
        falta(texto, "o governo cortou a verba", texto[:300])
    assert time.perf_counter() - inicio < 5
