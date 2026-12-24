"""A ordem dos fatos (#61): o "quando" que a alegação perde, e a fonte que é de antes."""

import re
import time
from datetime import date

import pytest
from pecas import BOA, URL, pagina

from sentinela import instrucoes
from sentinela.conferencia import Alegacao, Parecer, Reprovada, conferir_datas, sem_o_quando, so_acrescenta
from sentinela.config import Limites
from sentinela.nucleo import _textos
from sentinela.tempo import Marco, fontes_de_antes, marco_de
from sentinela.tipos import Conclusao, PedidoDeConclusao, RespostaRecusada, SemQuando, Trecho

DIA = date(2026, 12, 23)
PRIMEIRO_TURNO = date(2026, 10, 4)


# O que a alegação diz que veio antes


@pytest.mark.parametrize(
    ("alegacao", "dia"),
    [
        ("Depois da eleição de 2026, o ministério avisou.", PRIMEIRO_TURNO),
        ("Após as eleições de 2022, o ministério avisou.", date(2022, 10, 2)),
        ("Depois das eleições presidenciais de 2022, o governo cortou a verba.", date(2022, 10, 2)),
        ("Depois do segundo turno de 2026, o governo cortou a verba.", date(2026, 10, 25)),
        ("Depois do primeiro turno das eleições de 2026, o governo cortou a verba.", PRIMEIRO_TURNO),
        ("DEPOIS DO 2º TURNO DE 2022, O GOVERNO CORTOU A VERBA", date(2022, 10, 30)),
        ("Após 16/10/2026, a regra mudou.", date(2026, 10, 16)),
        ("Depois do dia 1º de outubro de 2026, a regra mudou.", date(2026, 10, 1)),
        ("Depois de outubro de 2026, a regra mudou.", date(2026, 10, 1)),
        ("Depois de 2024, a regra mudou.", date(2024, 1, 1)),
        ("Depois da eleição de 2026, o governo não cortou a verba.", PRIMEIRO_TURNO),
    ],
)
def test_marco_certo(alegacao, dia):
    assert marco_de(alegacao, DIA) == Marco(dia, True)


# Quase todos vêm das duas revisões independentes de 24/12/2026: com certeza, uma verdade sairia "sem conclusão".
@pytest.mark.parametrize(
    ("alegacao", "dia"),
    [
        ("Depois de reeleito, o governo cortou o benefício.", None),
        ("O governo cortou a verba depois da eleição.", None),
        ("Depois dessa eleição o governo cortou a verba.", None),
        ("dps da eleição o governo cortou a verba", None),
        ("Hoje o tribunal anulou a lei.", None),
        ("O tribunal decidiu ontem.", None),
        ("O governo acaba de liberar os gastos.", None),
        ("O Brasil acabou de pagar a dívida com o FMI em 2005.", None),
        ("O salário que o governo reajustou em janeiro é o que vale neste mês.", None),
        ("Depois de 31/02/2024, a regra mudou.", None),  # o dia não existe
        # O ano é de outra coisa, e não de quando foi o marco.
        ("Depois da eleição o governo voltou a cobrar o imposto criado em 1996.", None),
        ("Após a eleição o INSS cortou 2000 benefícios.", None),
        ("Após a eleição da mesa da Câmara em fevereiro de 2025, a pauta mudou.", None),
        ("Depois da eleição de 2025, o conselho mudou a regra.", None),  # ano ímpar: não é a eleição de outubro
        # Sabe a data, mas ela pode não datar o fato.
        ("O ministério avisou após as eleições de 2022.", date(2022, 10, 2)),
        ("Depois da eleição de 2026 o governo cortou a verba.", PRIMEIRO_TURNO),
        ("Depois da eleição de 2026, governo corta verba.", PRIMEIRO_TURNO),
        ("Não foi depois da eleição de 2026 que o governo cortou a verba.", PRIMEIRO_TURNO),
        ("Antes, e não depois da eleição de 2026, o governo cortou a verba.", PRIMEIRO_TURNO),
        ("O Congresso aprovou que o eleito após as eleições de 2026 toma posse em 5 de janeiro.", PRIMEIRO_TURNO),
        ("Depois da eleição de 2026 em Portugal, o presidente tomou posse e mudou a lei.", PRIMEIRO_TURNO),
        ("Depois da eleição de 2026, o governo citou a lei de 2003.", PRIMEIRO_TURNO),
    ],
)
def test_marco_em_duvida(alegacao, dia):
    assert marco_de(alegacao, DIA) == Marco(dia, False)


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
    assert marco_de(alegacao, DIA) is None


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
    ],
)  # fmt: skip
def test_o_sentido_nao_se_inverte(mensagem, velha, nova, aceita):
    assert so_acrescenta([Alegacao(nova, ("c",))], [Alegacao(velha, ("c",))], mensagem) is aceita


# A fonte de antes


@pytest.mark.parametrize(
    ("publicadas", "velhas", "todas"),
    [
        ([date(2024, 2, 5)], [date(2024, 2, 5)], True),
        ([date(2024, 2, 5), date(2026, 11, 3)], [date(2024, 2, 5)], False),
        ([date(2024, 2, 5), None], [date(2024, 2, 5)], False),  # página sem data tira a certeza
        ([date(2024, 2, 5), date(2023, 1, 1), date(2024, 2, 5)], [date(2023, 1, 1), date(2024, 2, 5)], True),
        ([date(2026, 9, 17)], [], False),  # anúncio de pouco antes
        ([date(2026, 7, 6)], [], False),  # 90 dias justos
        ([date(2026, 7, 5)], [date(2026, 7, 5)], True),
        ([None], [], False),
    ],
)
def test_fontes_de_antes(publicadas, velhas, todas):
    assert fontes_de_antes(Marco(PRIMEIRO_TURNO, True), publicadas, DIA) == (velhas, todas)


def test_sem_saber_quando_foi_o_marco_conta_ate_a_data_de_referencia():
    assert fontes_de_antes(Marco(None, False), [date(2024, 8, 7)], DIA) == ([date(2024, 8, 7)], True)
    assert fontes_de_antes(Marco(None, False), [date(2026, 11, 3)], DIA)[0] == []


def fonte(numero, publicada):
    return Trecho(numero, "A pasta avisou.", URL, "Saúde", publicada, DIA, True)


VELHA, NOVA, SEM_DATA = fonte(1, date(2024, 2, 5)), fonte(2, date(2026, 11, 3)), fonte(3, None)


@pytest.mark.parametrize(
    ("citados", "alegacao", "aviso"),
    [
        ([VELHA], DEPOIS, False),
        ([VELHA, NOVA], DEPOIS, True),
        ([VELHA, SEM_DATA], DEPOIS, True),
        ([VELHA], f"Depois de reeleito, {AVISO}", True),
        ([VELHA], "Depois da eleição de 2026, governo corta verba", True),
        ([NOVA], DEPOIS, None),
        ([SEM_DATA], DEPOIS, None),
        ([VELHA], SEM, None),
    ],
)
def test_barra_com_certeza_e_avisa_na_duvida(citados, alegacao, aviso):
    parecer = Parecer(Conclusao.CONFIRMADO, "A pasta avisou.", "limite", (1,), ())
    if aviso is None:
        assert conferir_datas(parecer, citados, alegacao, DIA) is parecer
        return
    with pytest.raises(Reprovada, match="fonte_de_antes") as erro:
        conferir_datas(parecer, citados, alegacao, DIA)
    assert erro.value.sem_sustento
    marco = PRIMEIRO_TURNO if alegacao == DEPOIS else None
    recusada = erro.value.recusada
    assert recusada == RespostaRecusada(parecer.conclusao, parecer.motivo, (1,), (), (date(2024, 2, 5),), marco, aviso)
    if aviso:  # já avisado, a resposta que ele mantém vale
        assert conferir_datas(parecer, citados, alegacao, DIA, recusada) is parecer
    else:
        with pytest.raises(Reprovada):
            conferir_datas(parecer, citados, alegacao, DIA, recusada)


@pytest.mark.parametrize("conclusao", [c for c in Conclusao if c is not Conclusao.CONFIRMADO])
def test_so_confirmado_e_conferido(conclusao):
    parecer = Parecer(conclusao, "A pasta avisou.", "limite", (1,), ())
    assert conferir_datas(parecer, [VELHA], DEPOIS, DIA) is parecer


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


def test_o_modelo_sabe_de_quando_e_a_fonte_e_refaz_uma_vez(velho):
    r = velho.perguntar(DEPOIS)
    primeiro, segundo = velho.modelo.pedidos
    assert primeiro.recusada is None
    assert segundo.problema_anterior == "fonte_de_antes"
    assert segundo.recusada == RespostaRecusada(Conclusao.CONFIRMADO, CONFIRMA["motivo"], (1,), (), (date(2024, 2, 5),), PRIMEIRO_TURNO)
    assert velho.registro.codigos(r.run_id).count("fonte_de_antes") == 1
    assert "sem_o_quando" not in velho.registro.codigos(r.run_id)
    assert "Enganoso" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_se_confirma_de_novo_sai_sem_conclusao(velho):
    velho.modelo.conclusoes = [CONFIRMA]
    r = velho.perguntar(DEPOIS)
    assert velho.modelo.chamadas == 1 + 2
    assert r.estado == "respondida"
    assert "Sem conclusão" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_na_duvida_avisa_uma_vez_e_a_resposta_mantida_vale(velho):
    velho.modelo.entendimentos, velho.modelo.conclusoes = [velho.entendeu(REELEITO)], [CONFIRMA]
    velho.perguntar(REELEITO)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "fonte_de_antes"]
    assert "Confirmado" in velho.canal.textos[0]


@pytest.mark.parametrize("segunda", [ENGANOSO, {**ENGANOSO, "motivo": "O aviso é de 77/88."}, {**CONFIRMA, "conclusao": "talvez"}, RuntimeError()])
def test_na_duvida_so_vale_o_confirmado_que_o_modelo_manteve(segunda, velho):
    velho.modelo.entendimentos, velho.modelo.conclusoes = [velho.entendeu(REELEITO)], [CONFIRMA, segunda]
    velho.reserva.conclusoes = [segunda]
    velho.perguntar(REELEITO)
    assert "Confirmado" not in "".join(velho.canal.textos)
    assert ("Enganoso" in "".join(velho.canal.textos)) == (segunda is ENGANOSO)


def test_a_data_que_o_pedido_diz_pode_ir_para_o_motivo(velho):
    velho.modelo.conclusoes = [CONFIRMA, {**ENGANOSO, "motivo": "O aviso é de 05/02/2024, antes da eleição de 04/10/2026."}]
    velho.perguntar(DEPOIS)
    assert "Enganoso" in velho.canal.textos[0] and "04/10/2026" in velho.canal.textos[0]


def test_se_na_segunda_so_sobra_a_fonte_velha_a_primeira_nao_vale_mais(velho):
    outra = "https://www.gov.br/saude/outra"
    velho.usar_paginas(saude(date(2024, 2, 5)), pagina(url=outra, texto=f"{SEM}, disse a pasta outra vez.", titulo="Saúde", publicada_em=date(2026, 11, 3)))
    velho.busca.resultados = [URL, outra]
    velho.modelo.conclusoes = [{**CONFIRMA, "trechos": [1, 2]}, CONFIRMA]
    velho.perguntar(DEPOIS)
    assert [p.recusada and p.recusada.aviso for p in velho.modelo.pedidos] == [None, True]
    assert "Sem conclusão" in velho.canal.textos[0]


def test_sem_verba_para_outra_leitura(velho):
    velho.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    velho.modelo.conclusoes = [CONFIRMA]
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 1 and "Sem conclusão" in velho.canal.textos[0]
    velho.modelo.entendimentos = [velho.entendeu(REELEITO)]
    velho.perguntar(REELEITO)
    assert len(velho.modelo.pedidos) == 2 and "Sem conclusão" in velho.canal.textos[1]  # a dúvida não foi tirada


@pytest.mark.parametrize("alegacao", [DEPOIS, REELEITO])
def test_numero_e_data_dividem_a_mesma_segunda_chance(alegacao, velho):
    velho.modelo.entendimentos = [velho.entendeu(alegacao)]
    velho.modelo.conclusoes = [{**CONFIRMA, "motivo": "A pasta avisou em 77 cidades."}, CONFIRMA]
    velho.perguntar(alegacao)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "numero_fora_do_trecho"]
    assert "Sem conclusão" in velho.canal.textos[0]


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


def pedir(**campos):
    recusada = RespostaRecusada(Conclusao.CONFIRMADO, "motivo do modelo", (1,), velhas=(date(2023, 1, 12), date(2024, 2, 5)), **campos)
    return PedidoDeConclusao("a", [VELHA], DIA, "fonte_de_antes", False, recusada)


def test_o_pedido_diz_as_datas_e_o_que_fazer():
    pedido = pedir(marco=PRIMEIRO_TURNO)
    texto = instrucoes.pedir_conclusao(pedido)
    assert re.search(r"Sua resposta anterior:\n<(dados-\w+)>\nconclusao: confirmado\ntrechos: \[1\]\nmotivo: motivo do modelo\n</\1>", texto)
    assert "Ela foi recusada porque a alegação conta algo de depois de 04/10/2026, e o que você citou é de 12/01/2023, 05/02/2024." in texto
    assert '"enganoso_por_contexto"' in texto
    assert "motivo do modelo" not in repr(pedido) and "motivo do modelo" in _textos([pedido])


@pytest.mark.parametrize(("marco", "depois"), [(None, "depois de outro fato, ou há pouco tempo"), (PRIMEIRO_TURNO, "depois de 04/10/2026")])
def test_na_duvida_o_pedido_nao_diz_que_recusou(marco, depois):
    texto = instrucoes.pedir_conclusao(pedir(marco=marco, aviso=True))
    assert "Confira a ordem dos fatos" in texto and depois in texto and "05/02/2024" in texto and "mantenha a resposta" in texto
    assert "recusada" not in texto and "None" not in texto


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
        marco_de(texto, DIA)
        falta(texto, "o governo cortou a verba", texto[:300])
    assert time.perf_counter() - inicio < 5
