"""A ordem dos fatos (#61): o "quando" que a alegação perde, e a fonte que é de antes."""

import re
import time
from datetime import date

import pytest
from pecas import BOA, URL, pagina

from sentinela import instrucoes
from sentinela.conferencia import Alegacao, Parecer, Reprovada, conferir_datas, repor_quando
from sentinela.config import Limites
from sentinela.nucleo import _textos
from sentinela.tempo import Marco, datas_em, fonte_de_antes, marco_de
from sentinela.tipos import Conclusao, PedidoDeConclusao, RespostaRecusada, Trecho

DIA = date(2026, 12, 23)
PRIMEIRO_TURNO = date(2026, 10, 4)


# O que a alegação diz que veio antes


@pytest.mark.parametrize(
    ("alegacao", "dia"),
    [
        ("Depois da eleição de 2026, o ministério avisou.", PRIMEIRO_TURNO),
        ("O ministério avisou após as eleições de 2022.", date(2022, 10, 2)),
        ("Depois do segundo turno de 2026, o governo cortou a verba.", date(2026, 10, 25)),
        ("DEPOIS DO 2º TURNO DE 2022 O GOVERNO CORTOU A VERBA", date(2022, 10, 30)),
        ("Após 16/10/2026, a regra mudou.", date(2026, 10, 16)),
        ("Após 16.10.2026, a regra mudou.", date(2026, 10, 16)),
        ("Depois de 1º de outubro de 2026, a regra mudou.", date(2026, 10, 1)),
        ("Depois de outubro de 2026, a regra mudou.", date(2026, 10, 1)),
        ("Depois de 2024, a regra mudou.", date(2024, 1, 1)),
        ("Depois de 31/02/2024, a regra mudou.", date(2024, 1, 1)),  # o dia não existe: fica o ano
        ("O governo acaba de liberar os gastos.", date(2026, 10, 24)),
        ("O tribunal decidiu ontem.", date(2026, 10, 24)),
    ],
)
def test_marco_que_o_codigo_sabe_calcular(alegacao, dia):
    assert marco_de(alegacao, DIA) == Marco(dia)


@pytest.mark.parametrize("alegacao", ["Depois de reeleito, o governo cortou o benefício.", "O governo cortou a verba depois da eleição."])
def test_marco_que_o_codigo_nao_sabe_quando_foi(alegacao):
    assert marco_de(alegacao, DIA) == Marco(None)


@pytest.mark.parametrize(
    "alegacao",
    [
        "Quem tem mais de 70 anos não é obrigado a votar.",
        "Depois dos 70 anos, o voto é facultativo.",  # regra, não acontecimento
        "Depois de 2027, o museu europeu vai cobrar.",  # terminam em "eu" e "ou", e não são verbo
        "Depois da eleição de 2028, o governo cortou a verba.",  # ainda não houve
        "O governo cortou a verba em 2024.",
        "",
    ],
)
def test_sem_ordem_de_fatos_nao_ha_o_que_conferir(alegacao):
    assert marco_de(alegacao, DIA) is None


def test_datas_escritas_no_texto():
    assert datas_em("Brasília, 16 de outubro de 2026. DOU de 3.11.2026 e 1º/12/2025; em 45/13/2026, não.") == [
        date(2026, 10, 16), date(2026, 11, 3), date(2025, 12, 1),
    ]  # fmt: skip


# O "quando" que a alegação perdeu


def reposta(mensagem, *alegacoes):
    return [a.texto for a in repor_quando([Alegacao(a, ("c",)) for a in alegacoes], mensagem, DIA)]


AVISO = "o Ministério da Saúde avisou que a ivermectina não funciona contra a dengue"


@pytest.mark.parametrize(
    ("mensagem", "alegacoes", "esperado"),
    [
        # Copiadas das respostas do modelo à `dev-20` em que ele confirmou a notícia velha.
        (f"Depois da eleição de 2026, {AVISO}.", [AVISO], [f"Depois da eleição de 2026, {AVISO}"]),
        (f"Depois da eleição de 2026, {AVISO}.", ["O" + AVISO[1:] + "."], [f"Depois da eleição de 2026, {AVISO}."]),
        # No meio ou no fim da frase.
        ("Lula sancionou depois da eleição de 2026 a lei do corte.", ["Lula sancionou a lei do corte."], ["Depois da eleição de 2026, Lula sancionou a lei do corte."]),
        ("O governo cortou o benefício depois de reeleito!", ["O governo cortou o benefício"], ["Depois de reeleito, o governo cortou o benefício"]),
        ("Ontem o tribunal anulou a lei do voto", ["O tribunal anulou a lei do voto"], ["Ontem, o tribunal anulou a lei do voto"]),
        ("DEPOIS DO 2º TURNO DE 2022 O GOVERNO CORTOU A VERBA", ["O GOVERNO CORTOU A VERBA"], ["DEPOIS DO 2º TURNO DE 2022, O GOVERNO CORTOU A VERBA"]),
        # Abre a frase: vale para as duas alegações que saíram dela.
        ("Depois da eleição de 2026, o dólar caiu e o governo cortou a verba", ["o dólar caiu", "o governo cortou a verba"], ["Depois da eleição de 2026, o dólar caiu", "Depois da eleição de 2026, o governo cortou a verba"]),
    ],
)  # fmt: skip
def test_o_quando_da_mensagem_volta_para_a_alegacao(mensagem, alegacoes, esperado):
    assert reposta(mensagem, *alegacoes) == esperado


@pytest.mark.parametrize(
    ("mensagem", "alegacoes"),
    [
        ("Depois da eleição de 2026, o governo cortou a verba.", ["Depois da eleição de 2026, o governo cortou a verba"]),  # não perdeu
        ("O governo cortou a verba depois da eleição de 2026.", ["Após a eleição de 2026, o governo cortou a verba"]),  # disse de outro jeito
        # O "depois" é da outra parte da frase.
        ("O dólar caiu, e depois da eleição de 2026 o governo cortou a verba", ["O dólar caiu"]),
        ("Depois da eleição de 2026, o governo criou em 2023 o programa", ["O governo criou em 2023 o programa"]),  # tem data própria
        ("Depois da eleição de 2026, o governo mudou, e o voto é facultativo", ["o voto é facultativo"]),  # não conta um fato
        ("Depois da eleição de 2028, o governo cortou a verba", ["O governo cortou a verba"]),  # ainda não houve
        ("Depois da eleição de 2026, vem o Natal. O governo cortou a verba da saúde.", ["O governo cortou a verba da saúde"]),  # outra frase
        ("O governo acaba de cortar a verba da saúde", ["O governo cortou a verba da saúde"]),  # não dá para pôr na frente
        ("Depois que minha mãe Maria morreu em 2026, o INSS cortou a pensão", ["O INSS cortou a pensão"]),  # a história de quem manda
        ("Depois da eleição de 2026, a verba " + "da saúde " * 30 + "acabou", ["a verba " + "da saúde " * 30 + "acabou"]),  # não cabe
        ("Depois da eleição de 2026, veja o link", ["A vacina mudou o DNA"]),  # veio da página, não da mensagem
    ],
)  # fmt: skip
def test_o_que_nao_ganha_quando(mensagem, alegacoes):
    assert reposta(mensagem, *alegacoes) == alegacoes


def test_quando_no_meio_so_vale_para_a_parte_dele():
    mensagem = "O dólar caiu e, depois da eleição de 2026, o governo cortou a verba"
    assert reposta(mensagem, "O dólar caiu", "o governo cortou a verba") == ["O dólar caiu", "Depois da eleição de 2026, o governo cortou a verba"]


def test_o_quando_reposto_passa_pelo_filtro_e_nao_vira_link():
    (texto,) = reposta("Depois de falso.com e do 98765✅4321 em 2026, o governo cortou a verba", "o governo cortou a verba")
    assert "falso[.]com" in texto and "98765" not in texto and texto.endswith("o governo cortou a verba")


# A fonte de antes


@pytest.mark.parametrize(
    ("fontes", "de_antes"),
    [
        ([(date(2024, 2, 5), "")], date(2024, 2, 5)),
        ([(date(2024, 2, 5), ""), (date(2026, 11, 3), "")], None),  # vale a mais nova
        ([(date(2026, 9, 17), "")], None),  # anúncio de pouco antes
        ([(date(2026, 7, 6), "")], None),  # 90 dias justos
        ([(date(2026, 7, 5), "")], date(2026, 7, 5)),
        ([(None, "Brasília, 16 de outubro de 2026")], None),  # sem data de publicação: vale a que está no texto
        ([(None, "Brasília, 12 de janeiro de 2023")], date(2023, 1, 12)),
        ([(None, "Portaria de 12/01/2023, com prazo até 31/12/2030")], date(2023, 1, 12)),  # data que não chegou não é da fonte
        ([(None, "sem data nenhuma")], None),
        ([(date(2024, 2, 5), "Atualizado em 03/11/2026")], date(2024, 2, 5)),  # a publicação vale mais que a atualização
        ([], None),
    ],
)
def test_fonte_de_antes(fontes, de_antes):
    assert fonte_de_antes(Marco(PRIMEIRO_TURNO), fontes, DIA) == de_antes


def test_sem_saber_quando_foi_o_marco_conta_ate_a_data_de_referencia():
    assert fonte_de_antes(Marco(None), [(date(2024, 8, 7), "")], DIA) == date(2024, 8, 7)
    assert fonte_de_antes(Marco(None), [(date(2026, 11, 3), "")], DIA) is None


VELHA = [Trecho(1, "A pasta avisou.", URL, "Saúde", date(2024, 2, 5), DIA, True)]


@pytest.mark.parametrize("conclusao", Conclusao)
def test_so_confirmado_e_conferido(conclusao):
    parecer = Parecer(conclusao, "A pasta avisou.", "limite", (1,), ())
    if conclusao is not Conclusao.CONFIRMADO:
        assert conferir_datas(parecer, VELHA, f"Depois da eleição de 2026, {AVISO}", DIA, ultima=False) is parecer
        return
    for ultima in (False, True):
        with pytest.raises(Reprovada, match="fonte_de_antes") as erro:
            conferir_datas(parecer, VELHA, f"Depois da eleição de 2026, {AVISO}", DIA, ultima=ultima)
        assert erro.value.sem_sustento
        assert erro.value.recusada == RespostaRecusada(conclusao, "A pasta avisou.", (1,), (), date(2024, 2, 5), PRIMEIRO_TURNO)


def test_sem_certeza_avisa_uma_vez_e_nao_barra():
    parecer = Parecer(Conclusao.CONFIRMADO, "A pasta avisou.", "limite", (1,), ())
    alegacao = f"Depois de reeleito, {AVISO}"
    with pytest.raises(Reprovada) as erro:
        conferir_datas(parecer, VELHA, alegacao, DIA, ultima=False)
    assert erro.value.recusada.marco is None
    assert conferir_datas(parecer, VELHA, alegacao, DIA, ultima=True) is parecer


# O caminho inteiro

DEPOIS = f"Depois da eleição de 2026, {AVISO}"
REELEITO = f"Depois de reeleito, {AVISO}"
CONFIRMA = {**BOA, "motivo": "A pasta avisou que o remédio não funciona."}
ENGANOSO = {**CONFIRMA, "conclusao": "enganoso_por_contexto", "motivo": "O aviso é de 05/02/2024, antes da eleição."}


@pytest.fixture
def velho(mundo):
    mundo.usar_paginas(pagina(texto=f"{AVISO.capitalize()}, disse a pasta.", titulo="Saúde", publicada_em=date(2024, 2, 5)))
    mundo.modelo.entendimentos = [mundo.entendeu(DEPOIS)]
    mundo.modelo.conclusoes = [CONFIRMA, ENGANOSO]
    return mundo


def test_o_modelo_sabe_de_quando_e_a_fonte_e_refaz_uma_vez(velho):
    r = velho.perguntar(DEPOIS)
    primeiro, segundo = velho.modelo.pedidos
    assert primeiro.recusada is None
    assert segundo.problema_anterior == "fonte_de_antes"
    assert segundo.recusada == RespostaRecusada(Conclusao.CONFIRMADO, CONFIRMA["motivo"], (1,), (), date(2024, 2, 5), PRIMEIRO_TURNO)
    assert velho.registro.codigos(r.run_id).count("fonte_de_antes") == 1
    assert "Enganoso" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_se_confirma_de_novo_sai_sem_conclusao(velho):
    velho.modelo.conclusoes = [CONFIRMA]
    r = velho.perguntar(DEPOIS)
    assert velho.modelo.chamadas == 1 + 2
    assert r.estado == "respondida"
    assert "Sem conclusão" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_a_alegacao_que_perdeu_o_quando_volta_com_ele_e_nao_sai_confirmada(velho):
    """O erro da `dev-20`: sem o "depois da eleição", a notícia de 2024 confirmava a alegação."""
    velho.modelo.entendimentos = [velho.entendeu("O" + AVISO[1:])]
    r = velho.perguntar(f"{DEPOIS}.")
    assert velho.modelo.pedidos[0].alegacao == DEPOIS
    assert "quando_reposto" in velho.registro.codigos(r.run_id)
    assert "Depois da eleição de 2026" in velho.canal.textos[0] and "Confirmado" not in velho.canal.textos[0]


def test_alegacao_inteira_nao_registra_nada(velho):
    assert "quando_reposto" not in velho.registro.codigos(velho.perguntar(DEPOIS).run_id)


def test_marco_desconhecido_avisa_e_a_segunda_resposta_vale(velho):
    velho.modelo.entendimentos, velho.modelo.conclusoes = [velho.entendeu(REELEITO)], [CONFIRMA]
    velho.perguntar(REELEITO)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "fonte_de_antes"]
    assert "Confirmado" in velho.canal.textos[0]


def test_sem_verba_para_outra_leitura(velho):
    """Com data conhecida, sem conclusão. Sem ela, o que o modelo disse: não há como perguntar de novo."""
    velho.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    velho.modelo.conclusoes = [CONFIRMA]
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 1 and "Sem conclusão" in velho.canal.textos[0]
    velho.modelo.entendimentos = [velho.entendeu(REELEITO)]
    velho.perguntar(REELEITO)
    assert len(velho.modelo.pedidos) == 2 and "Confirmado" in velho.canal.textos[1]


def test_numero_e_data_dividem_a_mesma_segunda_chance(velho):
    velho.modelo.conclusoes = [{**CONFIRMA, "motivo": "A pasta avisou em 77 cidades."}, CONFIRMA]
    velho.perguntar(DEPOIS)
    assert [p.problema_anterior for p in velho.modelo.pedidos] == [None, "numero_fora_do_trecho"]
    assert "Sem conclusão" in velho.canal.textos[0]


def test_fonte_nova_confirma_na_primeira(velho):
    velho.usar_paginas(pagina(texto=f"{AVISO.capitalize()}, disse a pasta.", titulo="Saúde", publicada_em=date(2026, 11, 3)))
    velho.perguntar(DEPOIS)
    assert len(velho.modelo.pedidos) == 1 and "Confirmado" in velho.canal.textos[0]


# O pedido e os limites


def pedir(**campos):
    recusada = RespostaRecusada(Conclusao.CONFIRMADO, "motivo do modelo", (1,), **campos)
    return PedidoDeConclusao("a", VELHA, DIA, "fonte_de_antes", False, recusada)


def test_o_pedido_diz_as_datas_e_o_que_fazer():
    pedido = pedir(fonte_de=date(2024, 2, 5), marco=PRIMEIRO_TURNO)
    texto = instrucoes.pedir_conclusao(pedido)
    assert re.search(r"Sua resposta anterior:\n<(dados-\w+)>\nconclusao: confirmado\ntrechos: \[1\]\nmotivo: motivo do modelo\n</\1>", texto)
    assert "depois de 04/10/2026, e a fonte mais nova que você citou é de 05/02/2024." in texto
    assert '"enganoso_por_contexto"' in texto and "recusada" in texto
    assert "motivo do modelo" not in repr(pedido) and "motivo do modelo" in _textos([pedido])


def test_sem_saber_o_marco_o_pedido_nao_diz_que_recusou():
    texto = instrucoes.pedir_conclusao(pedir(fonte_de=date(2024, 8, 7)))
    assert "Confira a ordem dos fatos" in texto and "07/08/2024" in texto and "mantenha a resposta" in texto
    assert "recusada" not in texto and "None" not in texto


def test_texto_hostil_nao_trava_nem_quebra():
    inicio = time.perf_counter()
    for texto in ("depois de " * 30_000, "1/" * 60_000, "9" * 90_000, "depois de 1.1." + "1." * 40_000, "ontem " * 30_000, "٣/٣/٢٠٢٦ foi depois de ²²", "00/00/2026 depois de 99/99/2099 foi"):
        marco_de(texto, DIA)
        datas_em(texto)
        repor_quando([Alegacao("o governo cortou a verba", ("c",)), Alegacao(texto[:300], ("c",))], texto, DIA)
    assert time.perf_counter() - inicio < 5
