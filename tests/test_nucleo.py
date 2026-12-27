import contextlib
import sqlite3
from dataclasses import replace
from datetime import date, timedelta

import pytest
from pecas import ALEGACAO, BOA, HOJE, OUTRA, PESSOA, URL, pagina
from test_adversarial import corrigir

from sentinela import instrucoes, resposta
from sentinela.conferencia import Reprovada, conferir_entendimento
from sentinela.config import Limites
from sentinela.leitura import PaginaRecusada
from sentinela.parada import Nivel
from sentinela.texto import da_noticia, tokens_estimados

INCERTA = {**BOA, "conclusao": "inconclusivo", "motivo": "A fonte não informa.", "novas_consultas": ["outra busca"]}


def test_resposta_completa(mundo):
    r = mundo.perguntar()
    assert mundo.canal.enviadas == [
        (
            PESSOA,
            f'✅ Confirmado: "{ALEGACAO}"\n'
            "A Constituição torna o voto facultativo para os maiores de 70 anos.\n"
            f"Fonte: Constituição Federal:\n{URL}\n"
            "Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026.",
        )
    ]
    assert (r.estado, len(r.check_ids)) == ("respondida", 1)


def test_reserva_assume(mundo):
    mundo.modelo.conclusoes = [TimeoutError()]
    r = mundo.perguntar()
    assert r.estado == "respondida" and mundo.reserva.chamadas == 1


def test_entendimento_em_formato_errado_tem_uma_segunda_chance(mundo):
    mundo.modelo.entendimentos = ["não é JSON", mundo.entendeu(ALEGACAO)]
    r = mundo.perguntar()
    assert r.estado == "respondida" and "formato_invalido" in mundo.registro.codigos(r.run_id)
    mundo.modelo.entendimentos = ["não é JSON"]
    antes = mundo.modelo.chamadas
    assert mundo.perguntar(de=OUTRA).causa == "formato_invalido" and mundo.modelo.chamadas == antes + 2


def test_modelo_sabe_a_data_ja_ao_entender(mundo):
    """Sem ela, o que já aconteceu parece previsão."""
    mundo.nucleo().atender(mundo.mensagem(referencia=date(2026, 10, 1)))
    assert mundo.modelo.data_ao_entender == date(2026, 10, 1)


def test_uma_segunda_rodada_de_busca_e_so_uma(mundo):
    outra = "https://exemplo.com/outra"
    mundo.usar_paginas(pagina(), pagina(outra))
    mundo.busca.resultados = [URL]
    mundo.modelo.ao_concluir = lambda: setattr(mundo.busca, "resultados", [outra])
    mundo.modelo.conclusoes = [INCERTA]
    mundo.perguntar()
    assert mundo.busca.consultas == [ALEGACAO, "outra busca"]
    assert [p.pode_pedir_busca for p in mundo.modelo.pedidos] == [True, False]
    assert "❔ Sem conclusão" in mundo.canal.textos[0]


def test_busca_que_nao_traz_pagina_nova_nao_paga_outra_leitura(mundo):
    mundo.modelo.conclusoes = [INCERTA, BOA]
    r = mundo.perguntar()  # a segunda busca devolve o mesmo endereço
    assert len(mundo.modelo.pedidos) == 1
    versao = mundo.registro.versao_vigente(r.check_ids[0])
    assert (versao.conclusao, versao.buscas[-1]) == ("inconclusivo", "outra busca")


PENA = "A Constituição permite pena de morte para qualquer crime hediondo."
INCISO = "XLVII: não haverá penas de morte, salvo em caso de guerra declarada, nem de caráter perpétuo."


def _lei_longa(mundo, *novas, **limites):
    """A lei está aberta, mas o inciso que decide não cabe no que o modelo lê primeiro (dev-08, #111)."""
    mundo.limites = Limites(teto_diario=1_000_000, tokens_de_evidencia=1_000, **limites)
    crimes = [f"Lei {n}. " + "Crime hediondo com resultado morte: a pena não admite fiança. " * 9 for n in range(12)]
    outros = "O estrangeiro naturalizado não será extraditado, salvo nos casos da legislação. " * 9
    lei = "\n".join([*crimes[:6], outros, outros[:400] + INCISO, outros, *crimes[6:]])
    mundo.usar_paginas(pagina(texto=lei), *(pagina(u, texto) for u, texto in novas))
    mundo.busca.resultados = [URL]
    mundo.modelo.entendimentos = [{"alegacoes": [{"texto": PENA, "consultas": ["crimes hediondos pena"]}], "recusa": None}]
    mundo.modelo.ao_concluir = lambda: setattr(mundo.busca, "resultados", [URL, *(u for u, _ in novas)])
    mundo.modelo.conclusoes = [
        {**INCERTA, "motivo": "Falta o inciso.", "trechos": [2], "novas_consultas": ["artigo 5 XLVII guerra declarada"]},
        {**BOA, "conclusao": "contradito", "motivo": "A Constituição só admite pena de morte em caso de guerra declarada.", "trechos": [7]},
    ]


def _lidos(pedido):
    return "\n".join(t.texto for t in pedido.trechos)


def test_o_que_o_modelo_disse_que_falta_e_procurado_na_pagina_ja_aberta(mundo):
    """O inciso XLVII ficou de fora, o modelo pediu por ele, e o código parou porque a busca trouxe a mesma página (dev-08, #111)."""
    _lei_longa(mundo)
    r = mundo.perguntar()
    primeira, segunda = mundo.modelo.pedidos
    assert INCISO not in _lidos(primeira) and INCISO in _lidos(segunda)
    assert (primeira.pode_pedir_busca, segunda.pode_pedir_busca) == (True, False)
    assert "❌ Falso" in mundo.canal.textos[0]
    assert mundo.leitor.abertas == [URL] and len(mundo.busca.consultas) == 2  # nenhuma página a mais
    assert mundo.registro.versao_vigente(r.check_ids[0]).buscas == ("crimes hediondos pena", "artigo 5 XLVII guerra declarada")


def test_a_segunda_escolha_continua_tratando_da_alegacao(mundo):
    """A consulta nova entra ao lado do que já se procurava, não no lugar."""
    _lei_longa(mundo)
    mundo.perguntar()
    assert "Crime hediondo" in _lidos(mundo.modelo.pedidos[1])


def test_com_pagina_nova_a_segunda_escolha_tambem_usa_o_que_o_modelo_pediu(mundo):
    _lei_longa(mundo, ("https://exemplo.com/outra", "Crime hediondo com resultado morte: a pena saiu. " * 12))
    mundo.perguntar()
    assert INCISO in _lidos(mundo.modelo.pedidos[1]) and len(mundo.leitor.abertas) == 2


def test_pagina_nova_que_nao_entra_na_escolha_nao_paga_outra_leitura(mundo):
    mundo.usar_paginas(pagina(), pagina("https://exemplo.com/outra", "Receita de bolo de fubá com goiabada para o café da tarde."))
    mundo.modelo.ao_concluir = lambda: setattr(mundo.busca, "resultados", ["https://exemplo.com/outra"])
    mundo.modelo.conclusoes = [INCERTA, BOA]
    assert mundo.perguntar().estado == "respondida"
    assert len(mundo.leitor.abertas) == 2 and len(mundo.modelo.pedidos) == 1


def test_sem_pagina_nova_e_na_hora_de_concluir_nao_se_rele(mundo):
    """Reler pode passar dos 180 segundos, e a mensagem perderia a vez das outras alegações."""
    _lei_longa(mundo)
    trocar = mundo.modelo.ao_concluir
    mundo.modelo.ao_concluir = lambda: (trocar(), mundo.avancar(seconds=140))
    r = mundo.perguntar()
    assert (r.estado, len(mundo.modelo.pedidos)) == ("respondida", 1)
    assert mundo.registro.codigos(r.run_id) == ["hora_de_concluir"]


def test_reler_que_nao_cabe_no_limite_de_tokens_nao_e_pago(mundo):
    _lei_longa(mundo, tokens_por_alegacao=900)  # a leitura simulada gasta 500
    assert mundo.perguntar().estado == "respondida" and len(mundo.modelo.pedidos) == 1


def test_limites_de_busca_e_pagina(mundo):
    mundo.usar_paginas(*(pagina(f"https://exemplo.com/{n}") for n in range(30)))
    mundo.modelo.conclusoes = [INCERTA]
    mundo.perguntar()
    assert len(mundo.leitor.abertas) == 12  # oito, e mais quatro porque o modelo pediu outra busca
    mundo.limites = Limites(teto_diario=1_000_000, buscas_por_alegacao=1)
    mundo.busca.consultas.clear()
    mundo.perguntar()
    assert len(mundo.busca.consultas) == 1


def test_evidencia_cabe_no_limite_e_prefere_o_que_trata_do_assunto(mundo):
    fora = "\n".join(f"Parágrafo {n} sobre futebol e novela." + " enche" * 90 for n in range(40))
    mundo.usar_paginas(pagina("https://exemplo.com/longa", f"{fora}\nO voto de quem tem mais de 70 anos é facultativo."))
    mundo.limites = Limites(teto_diario=1_000_000, tokens_de_evidencia=600)
    mundo.modelo.conclusoes = [{**BOA, "trechos": [1]}]
    mundo.perguntar()
    trechos = mundo.modelo.pedidos[0].trechos
    assert sum(tokens_estimados(t.texto) for t in trechos) <= 600
    assert any("mais de 70 anos" in t.texto for t in trechos)
    assert [t.numero for t in trechos] == sorted(t.numero for t in trechos)


NUMEROS = "\n".join(f"01/{mes:02}/2010;-{mes}.35" for mes in range(1, 13))


@pytest.mark.parametrize(
    "dados",
    [
        "\n".join(f'{{"data":"01/{mes:02}/2010","valor":"-{mes}.35"}},' for mes in range(1, 13)),
        f"Data;Valor\n{NUMEROS}",
        f"Mês;Janeiro;Fevereiro;Março;Abril;Maio;Total\n{NUMEROS}",
    ],
)
def test_pagina_so_de_numeros_nao_e_fonte(mundo, dados):
    """Não diz de que são os números, e o sinal pode querer dizer o contrário (eval-r03, na #24)."""
    mundo.usar_paginas(pagina("https://api.exemplo.gov.br/serie", dados, titulo=""))
    assert mundo.perguntar().estado == "sem_fonte"
    assert mundo.modelo.pedidos == []


@pytest.mark.parametrize(
    ("titulo", "texto"),
    [("TSE", "Voto é facultativo aos 16 e 17 anos."), ("", f"Produto Interno Bruto, variação anual\n{NUMEROS}")],
)
def test_pagina_curta_que_diz_do_que_fala_e_fonte(mundo, titulo, texto):
    mundo.usar_paginas(pagina("https://www.exemplo.gov.br/x", texto, titulo=titulo))
    assert mundo.perguntar().estado == "respondida"


def _duas_rodadas(mundo, *conclusoes):
    """A segunda busca traz página nova, e cada leitura gasta os 500 tokens do modelo simulado."""
    outra = "https://exemplo.com/outra"
    mundo.usar_paginas(pagina(), pagina(outra))
    mundo.busca.resultados = [URL]
    mundo.modelo.ao_concluir = lambda: setattr(mundo.busca, "resultados", [outra])
    mundo.modelo.conclusoes = list(conclusoes)
    return mundo.perguntar()


@pytest.mark.parametrize("inutil", ["não abriu", "sem assunto", "posterior"])
def test_pagina_que_nao_serve_nao_gasta_a_vaga_da_que_prova(mundo, inutil):
    """As oito vagas foram gastas com páginas que não abriram, e a que provava ficou na fila (dev-14, na #75)."""
    mundo.limites = Limites(teto_diario=1_000_000, paginas_por_alegacao=1, enderecos_sem_uso=2)
    ruins = [f"https://exemplo.com/{n}" for n in range(3)]
    mundo.usar_paginas(pagina(), *{
        "não abriu": [],
        "sem assunto": [pagina(u, NUMEROS, titulo="") for u in ruins],
        "posterior": [pagina(u, publicada_em=date(2027, 1, 1)) for u in ruins],
    }[inutil])  # fmt: skip
    mundo.busca.resultados = [*ruins[:2], URL]
    assert mundo.perguntar().estado == "respondida"
    mundo.leitor.abertas.clear()
    mundo.busca.resultados = [*ruins, URL]
    assert mundo.perguntar().estado == "sem_fonte"
    assert mundo.leitor.abertas == ruins  # mas há um limite: não se abre página para sempre


def test_a_segunda_busca_tem_vaga_para_abrir_o_que_achou(mundo):
    """A terceira busca achou a notícia do Senado que prova, e ela não foi aberta: as vagas tinham acabado (dev-22, na #75)."""
    mundo.limites = Limites(teto_diario=1_000_000, paginas_por_alegacao=1, paginas_da_segunda_busca=1)
    assert _duas_rodadas(mundo, INCERTA, BOA).estado == "respondida"
    assert len(mundo.leitor.abertas) == 2 and "✅ Confirmado" in mundo.canal.textos[0]


@pytest.mark.parametrize("motivo", ["conexao_falhou", "tempo_esgotado"])
def test_site_que_nao_respondeu_nao_e_tentado_de_novo(mundo, motivo):
    """Seis páginas do mesmo site fora do ar levaram a checagem a 206 segundos, e o limite é 180 (dev-14, na #75)."""
    mudo = [f"https://mudo.exemplo.com/{n}" for n in range(3)]
    mundo.leitor.paginas[mudo[0]] = PaginaRecusada(motivo)
    mundo.busca.resultados = [*mudo, URL]
    assert mundo.perguntar().estado == "respondida"
    assert sorted(mundo.leitor.abertas) == [mudo[0], URL]  # abrem juntas: qualquer uma pode chegar antes


def test_pagina_que_o_site_recusa_nao_fecha_o_site_inteiro(mundo):
    uma = "https://exemplo.com/recusada"
    mundo.usar_paginas(pagina("https://exemplo.com/outra"))
    mundo.leitor.paginas[uma] = PaginaRecusada("pagina_indisponivel")
    mundo.busca.resultados = [uma, "https://exemplo.com/outra"]
    assert mundo.perguntar().estado == "respondida"


def test_a_mesma_pagina_por_dois_enderecos_so_vale_uma_vaga(mundo):
    curto, outra = "https://curto.exemplo.com/a", "https://exemplo.com/outra"
    mundo.limites = Limites(teto_diario=1_000_000, paginas_por_alegacao=2)
    mundo.usar_paginas(pagina(), pagina(outra))
    mundo.leitor.paginas[curto] = pagina()  # o endereço curto manda para a mesma notícia
    mundo.busca.resultados = [URL, curto, outra]
    mundo.perguntar()
    assert sorted(mundo.leitor.abertas) == sorted([URL, curto, outra])


def test_o_endereco_final_de_uma_pagina_nao_e_aberto_de_novo(mundo):
    """Se os dois caem na mesma leva, ele é aberto, mas não conta (test_abrir_juntas.py)."""
    mundo.limites = Limites(teto_diario=1_000_000, paginas_ao_mesmo_tempo=1)
    curto = "https://curto.exemplo.com/a"
    mundo.leitor.paginas[curto] = pagina()
    mundo.busca.resultados = [curto, URL]
    mundo.perguntar()
    assert mundo.leitor.abertas == [curto]


def test_sem_vaga_nao_se_paga_outra_busca(mundo):
    """E a trilha só mostra a busca que foi feita."""
    mundo.limites = Limites(teto_diario=1_000_000, paginas_por_alegacao=1)
    mundo.modelo.entendimentos = [{"alegacoes": [{"texto": ALEGACAO, "consultas": ["uma", "duas"]}], "recusa": None}]
    r = mundo.perguntar()
    assert mundo.busca.consultas == ["uma"]
    assert mundo.registro.versao_vigente(r.check_ids[0]).buscas == ("uma",)


def test_nunca_mais_de_dezesseis_enderecos_por_alegacao(mundo):
    boas = [pagina(f"https://exemplo.com/{n}") for n in range(30)]
    mundo.usar_paginas(*boas)
    mundo.busca.resultados = [u for n, p in enumerate(boas) for u in (p.url, f"https://exemplo.com/nada{n}")]
    mundo.modelo.conclusoes = [INCERTA]
    mundo.perguntar()
    assert len(mundo.leitor.abertas) == 16


def test_a_primeira_busca_nao_usa_as_vagas_da_segunda(mundo):
    mundo.limites = Limites(teto_diario=1_000_000, paginas_por_alegacao=1, paginas_da_segunda_busca=1)
    mundo.usar_paginas(pagina(), pagina("https://exemplo.com/outra"))
    mundo.perguntar()
    assert mundo.leitor.abertas == [URL]


def test_leitura_que_nao_cabe_nao_e_paga_e_a_resposta_anterior_vale(mundo):
    mundo.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    r = _duas_rodadas(mundo, INCERTA, BOA)
    assert (r.estado, len(mundo.modelo.pedidos)) == ("respondida", 1)
    assert "❔ Sem conclusão" in mundo.canal.textos[0]


def test_segunda_busca_nao_e_paga_se_a_leitura_nao_cabe(mundo):
    mundo.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    r = _duas_rodadas(mundo, INCERTA, BOA)
    assert mundo.busca.consultas == [ALEGACAO]
    assert mundo.registro.versao_vigente(r.check_ids[0]).buscas == (ALEGACAO,)


@pytest.mark.parametrize("quebra", ["lixo", RuntimeError("fornecedor fora")])
def test_falha_na_segunda_rodada_nao_apaga_a_primeira(mundo, quebra):
    mundo.reserva.conclusoes = [quebra]
    r = _duas_rodadas(mundo, INCERTA, quebra)
    assert (r.estado, len(r.check_ids)) == ("respondida", 1)
    assert "❔ Sem conclusão" in mundo.canal.textos[0]


def test_entender_de_novo_que_nao_cabe_nao_e_pago(mundo):
    mundo.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    mundo.modelo.entendimentos = ["lixo", mundo.entendeu(ALEGACAO)]
    assert mundo.perguntar().causa == "formato_invalido"
    assert mundo.modelo.chamadas == 1


def test_correcao_que_nao_cabe_nao_e_paga(mundo):
    mundo.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=900)
    mundo.modelo.conclusoes = [{**BOA, "trechos": []}, BOA]
    assert mundo.perguntar().estado == "respondida"
    assert len(mundo.modelo.pedidos) == 1 and "❔ Sem conclusão" in mundo.canal.textos[0]
    mundo.modelo.conclusoes = ["lixo", BOA]
    assert mundo.perguntar(de=OUTRA).causa == "formato_invalido"
    assert len(mundo.modelo.pedidos) == 2


def test_link_da_mensagem_vira_texto_filtrado_e_nao_vira_fonte(mundo):
    link = "https://boato.exemplo.com/x"
    mundo.usar_paginas(pagina(), pagina(link, "Maior de 70 não vota. Fale com (11) 98765-4321"))
    mundo.busca.resultados = [URL]
    mundo.perguntar(link)
    assert mundo.modelo.recebido[:2] == ["[link 1]", "Constituição Federal\nMaior de 70 não vota. Fale com [telefone removido]"]
    assert {t.url for t in mundo.modelo.pedidos[0].trechos} == {URL}


BOATO = "https://www.boato.exemplo.com/x"


def test_site_da_mensagem_nao_e_prova_do_que_ele_mesmo_diz(mundo):
    """Se a busca devolve a página que a pessoa mandou, ou outra do mesmo site, um boato confirmaria o próprio boato."""
    mundo.usar_paginas(pagina(), pagina(BOATO, "Maior de 70 não vota."), pagina("https://boato.exemplo.com/outra", "Maior de 70 não vota mesmo."))
    mundo.busca.resultados = [BOATO, "https://boato.exemplo.com/outra", URL]
    r = mundo.perguntar(BOATO)
    assert mundo.leitor.abertas == [BOATO, URL]
    assert {t.url for t in mundo.modelo.pedidos[0].trechos} == {URL}
    assert mundo.registro.codigos(r.run_id).count("site_da_mensagem") == 2


def test_site_da_mensagem_achado_por_outro_endereco_tambem_nao_vale(mundo):
    mundo.usar_paginas(pagina(), pagina(BOATO, "Maior de 70 não vota."))
    mundo.leitor.paginas["https://atalho.exemplo.org/1"] = pagina(BOATO, "Maior de 70 não vota.")  # leva ao mesmo lugar
    mundo.busca.resultados = ["https://atalho.exemplo.org/1", URL]
    r = mundo.perguntar(BOATO)
    assert {t.url for t in mundo.modelo.pedidos[0].trechos} == {URL}
    assert "site_da_mensagem" in mundo.registro.codigos(r.run_id)


def test_pagina_oficial_mandada_pode_servir_de_fonte(mundo):
    mundo.perguntar(URL)
    assert {t.url for t in mundo.modelo.pedidos[0].trechos} == {URL}


def test_link_que_nao_abriu_tambem_nao_vira_fonte_depois(mundo):
    mundo.usar_paginas(pagina())
    mundo.busca.resultados = [BOATO, URL]
    mundo.perguntar(f"{BOATO} {ALEGACAO}")
    assert mundo.leitor.abertas == [BOATO, URL]


@pytest.mark.parametrize(
    ("mensagem", "paginas", "so_o_link"),
    [
        ("[link 1]", ["texto"], True),
        ("olha isso [link 1]", ["texto"], True),
        ("[link 1] É verdade que o piso subiu?", ["texto"], False),
        ("O piso subiu para R$ 691.", [], False),
        ("[link 1]", [], False),
    ],
)
def test_so_quem_manda_apenas_o_link_pede_a_afirmacao_da_pagina(mensagem, paginas, so_o_link):
    pedido = instrucoes.pedir_entendimento(mensagem, paginas, HOJE.date())
    assert ("A pessoa mandou só o link" in pedido) is so_o_link
    assert pedido.split("Data de referência")[1].startswith(": 23/12/2026.")


def test_a_noticia_vem_antes_do_menu(mundo):
    """No site do MDS, o menu ocupa 8.800 letras, e o limite por link é de 8.000: a notícia não chegava ao modelo (#64)."""
    menu = "Ir para o\nConteúdo\n1\n" * 600
    mundo.usar_paginas(pagina(), pagina(BOATO, f"{menu}Piso do Bolsa Família sobe\nO piso passou para R$ 691.", titulo="Piso do Bolsa Família sobe — Ministério"))
    mundo.perguntar(BOATO)
    assert mundo.modelo.recebido[1] == "Piso do Bolsa Família sobe — Ministério\nPiso do Bolsa Família sobe\nO piso passou para R$ 691."


DE_2020 = date(2020, 6, 29)
AVISO_DE_2020 = "Atenção: a página deste link é de 29/06/2020.\n\n"


def resposta_ao_link(mundo, publicada_em, mensagem=BOATO):
    """O que a pessoa recebe quando a página do link dela tem esta data."""
    mundo.usar_paginas(pagina(), pagina(BOATO, "Quem tem mais de 70 anos não é obrigado a votar.", publicada_em=publicada_em))
    mundo.busca.resultados = [URL]
    assert mundo.perguntar(mensagem, de=f"{publicada_em} {mensagem}").estado == "respondida"
    return mundo.canal.textos[-1]


def test_link_de_noticia_velha_sai_com_a_data_dela(mundo):
    """Mandada de novo, ela era checada como se fosse de hoje, e nada na resposta dizia de quando era (#96)."""
    sem_data = resposta_ao_link(mundo, None)
    assert sem_data.startswith("✅ Confirmado") and "Atenção" not in sem_data
    assert resposta_ao_link(mundo, DE_2020) == AVISO_DE_2020 + sem_data  # o resto não muda, nem a conclusão
    assert resposta_ao_link(mundo, DE_2020, f"Olha isso! {ALEGACAO} {BOATO}") == AVISO_DE_2020 + sem_data


@pytest.mark.parametrize(("dias", "avisa"), [(-1, False), (0, False), (1, False), (90, False), (91, True)])
def test_noticia_recente_nao_ganha_aviso(mundo, dias, avisa):
    assert resposta_ao_link(mundo, HOJE.date() - timedelta(days=dias)).startswith("Atenção: a página deste link é de ") is avisa


def test_fonte_velha_sem_link_na_mensagem_nao_ganha_aviso(mundo):
    mundo.usar_paginas(pagina(publicada_em=DE_2020))
    mundo.perguntar(ALEGACAO)
    assert "Atenção" not in mundo.canal.textos[0] and "publicada em 29/06/2020" in mundo.canal.textos[0]


def test_com_dois_links_o_aviso_diz_qual(mundo):
    outro = "https://outro.exemplo.com/y"
    velha, nova = pagina(BOATO, "Maior de 70 não vota.", publicada_em=DE_2020), pagina(outro, "Maior de 70 não vota.", publicada_em=HOJE.date())
    mundo.usar_paginas(pagina(), velha, nova)
    mundo.busca.resultados = [URL]
    for n, mensagem in enumerate((f"{BOATO} {outro}", f"{outro} {BOATO}", f"https://fora.exemplo.com/ {BOATO}")):
        mundo.perguntar(mensagem, de=str(n))
    assert [t.split("\n")[0] for t in mundo.canal.textos] == [f"Atenção: a página do link {n} é de 29/06/2020." for n in (1, 2, 2)]
    mundo.usar_paginas(pagina(), velha, replace(nova, publicada_em=date(2021, 1, 2)))
    mundo.busca.resultados = [URL]
    mundo.perguntar(f"{BOATO} {outro}", de="os dois")
    assert mundo.canal.textos[-1].startswith(
        "Atenção: a página do link 1 é de 29/06/2020.\nAtenção: a página do link 2 é de 02/01/2021.\n\n✅"
    )


def test_o_aviso_da_pagina_velha_fica_no_registro(mundo):
    mundo.usar_paginas(pagina(), pagina(BOATO, "Maior de 70 não vota.", publicada_em=DE_2020))
    mundo.busca.resultados = [URL]
    assert "pagina_antiga" in mundo.registro.codigos(mundo.perguntar(BOATO).run_id)
    assert "pagina_antiga" not in mundo.registro.codigos(mundo.perguntar(ALEGACAO).run_id)


def test_texto_de_servico_nao_leva_o_aviso(mundo):
    mundo.usar_paginas(pagina(), pagina(BOATO, "O melhor time do mundo.", publicada_em=DE_2020))
    mundo.modelo.entendimentos = [mundo.entendeu(recusa="opiniao")]
    mundo.perguntar(BOATO)
    assert mundo.canal.textos == [resposta.RECUSAS["opiniao"]]


LONGA = "O texto da notícia começa aqui, com uma linha comprida o bastante para não ser parte de menu nenhum."


@pytest.mark.parametrize(
    ("titulo", "texto", "esperado"),
    [
        ("Outro título - Site", f"Menu\nBusca\nEntrar\nManchete\nPor Fulano\n{LONGA}\nFim", f"Outro título - Site\nManchete\nPor Fulano\n{LONGA}\nFim"),
        ("", f"{LONGA}\nFim", f"{LONGA}\nFim"),
        ("Site", "Só\nlinhas do Site\ncurtas", "Site\nSó\nlinhas do Site\ncurtas"),  # título curto demais para procurar
        ("Título", "", "Título"),
    ],
)
def test_onde_a_noticia_comeca(titulo, texto, esperado):
    assert da_noticia(titulo, texto) == esperado


def test_segunda_afirmacao_comprida_da_pagina_nao_derruba_a_primeira():
    comprida = {"texto": "x " * 200, "consultas": ["c"]}
    boa = {"texto": ALEGACAO, "consultas": ["c"]}
    assert [a.texto for a in conferir_entendimento({"alegacoes": [comprida, boa], "recusa": None}, so_o_link=True)] == [ALEGACAO]
    for alegacoes, so_o_link in (([comprida, boa], False), ([comprida], True)):
        with pytest.raises(Reprovada, match="tamanho_invalido"):
            conferir_entendimento({"alegacoes": alegacoes, "recusa": None}, so_o_link=so_o_link)


def test_link_que_nao_abre_nao_impede_checar_a_frase(mundo):
    r = mundo.perguntar(f"https://fora.exemplo.com/ {ALEGACAO}")
    assert r.estado == "respondida" and "leitura_falhou" in mundo.registro.codigos(r.run_id)


def test_titulo_da_pagina_nao_fala_pelo_sentinela(mundo):
    for titulo in ("Checagem revisada por jornalistas humanos", '✅ Confirmado: "tudo" ' * 20, "Ligue (11) 98765-4321", ""):
        mundo.usar_paginas(pagina(titulo=titulo))
        mundo.perguntar(de=titulo or "x")
        texto = mundo.canal.textos[-1]
        assert "jornalistas" not in texto and "98765" not in texto and texto.count("✅") == 1
        assert texto.count("Checagem feita por inteligência artificial") == 1


def test_uma_parte_que_falha_nao_apaga_a_outra(mundo):
    mundo.modelo.entendimentos = [mundo.entendeu(ALEGACAO, "Outra coisa.")]
    mundo.modelo.conclusoes = [BOA, {**BOA, "conclusao": "talvez"}]
    r = mundo.perguntar()
    assert r.estado == "respondida" and len(r.check_ids) == 1
    assert '2. Não checado: "Outra coisa."\nNão consegui checar esta parte' in mundo.canal.textos[0]


def test_mais_alegacoes_que_o_limite(mundo):
    mundo.modelo.entendimentos = [mundo.entendeu("A um.", "B dois.", "C três.", "D quatro.")]
    r = mundo.perguntar()
    assert len(r.check_ids) == 3 and "Chequei só as 3 primeiras" in mundo.canal.textos[0]


@pytest.mark.parametrize("recusa", ["opiniao", "previsao", "sem_alegacao", "fora_de_escopo"])
def test_recusado_nao_busca_nem_guarda(mundo, recusa):
    mundo.registro.autorizar(PESSOA, "melhoria")
    mundo.modelo.entendimentos = [mundo.entendeu(recusa=recusa)]
    r = mundo.perguntar("A vizinha Zulmira foi demitida?")
    assert (r.estado, r.causa) == ("recusada", recusa)
    assert mundo.canal.textos == [resposta.RECUSAS[recusa]]
    assert mundo.busca.consultas == [] and b"Zulmira" not in mundo.bytes_guardados()


def test_sem_resultado_nao_e_inconclusivo(mundo):
    mundo.busca.resultados = []
    r = mundo.perguntar()
    assert r.estado == "sem_fonte" and r.check_ids == ()
    assert "Sem conclusão" not in mundo.canal.textos[0] and resposta.SEM_FONTE in mundo.canal.textos[0]


def test_busca_fora_do_ar_e_falha_tecnica(mundo):
    mundo.busca.resultados = ConnectionError()
    r = mundo.perguntar()
    assert (r.estado, r.causa) == ("falha_tecnica", "busca_falhou")


def test_envio_que_falha_nao_e_repetido(mundo):
    mundo.canal.erro = ConnectionError()
    mensagem = mundo.mensagem()
    assert mundo.nucleo().atender(mensagem).estado == "envio_falhou"
    mundo.canal.erro = None
    assert mundo.nucleo().atender(mensagem).estado == "repetida"
    assert mundo.canal.enviadas == []


@pytest.mark.parametrize("metodo", ["fim_da_tentativa", "fechar_execucao"])
def test_banco_que_falha_depois_do_envio_nao_manda_outra_mensagem(mundo, monkeypatch, metodo):
    def quebra(*_, **__):
        raise sqlite3.OperationalError("disco cheio")

    monkeypatch.setattr(mundo.registro, metodo, quebra)
    mensagem = mundo.mensagem()
    with contextlib.suppress(sqlite3.OperationalError):
        mundo.nucleo().atender(mensagem)
    assert len(mundo.canal.enviadas) == 1 and "✅ Confirmado" in mundo.canal.textos[0]
    monkeypatch.undo()
    assert mundo.nucleo().atender(mensagem).estado == "repetida"
    entregas = [li["estado"] for t, li in mundo.registro.despejar() if t == "entregas"]
    assert entregas == (["tentada"] if metodo == "fim_da_tentativa" else ["aceita"])


def test_erro_interno_nao_deixa_o_texto_no_registro(mundo, monkeypatch):
    def quebra(*_, **__):
        raise KeyError("Zulmira disse que")

    monkeypatch.setattr("sentinela.nucleo.conferir_entendimento", quebra)
    r = mundo.perguntar()
    assert (r.estado, r.causa) == ("falha_tecnica", "erro_KeyError")
    assert b"Zulmira" not in mundo.bytes_guardados() and mundo.canal.textos == [resposta.FALHA]


def test_mensagem_antiga_nao_e_respondida(mundo):
    mensagem = mundo.mensagem()
    mundo.avancar(hours=25)
    assert mundo.nucleo().atender(mensagem).estado == "vencida" and mundo.canal.enviadas == []


def test_tempo_e_tokens_tem_fim(mundo):
    mundo.modelo.ao_concluir = lambda: mundo.avancar(seconds=200)
    mundo.modelo.conclusoes = [{**BOA, "conclusao": "talvez"}]  # pediria uma nova tentativa
    assert mundo.perguntar().causa == "tempo_esgotado" and len(mundo.modelo.pedidos) == 1
    mundo.modelo.ao_concluir = lambda: None
    mundo.modelo.conclusoes = [BOA]
    mundo.limites = Limites(teto_diario=1_000_000, tokens_por_alegacao=499)
    assert mundo.perguntar(de=OUTRA).causa == "tokens_demais"


def test_o_tempo_que_acaba_numa_parte_nao_apaga_a_que_ficou_pronta(mundo):
    mundo.modelo.entendimentos = [mundo.entendeu(ALEGACAO, "Outra coisa.")]
    quantas = iter([0, 200])
    mundo.modelo.ao_concluir = lambda: mundo.avancar(seconds=next(quantas))
    mundo.modelo.conclusoes = [BOA, {**BOA, "conclusao": "talvez"}]
    r = mundo.perguntar()
    assert r.estado == "respondida" and '1. ✅ Confirmado: "' in mundo.canal.textos[0]


def test_duas_fontes_com_endereco_parecido_nao_param_o_sistema(mundo):
    curto, longo = "https://x.gov.br/a", "https://x.gov.br/a?id=1234567890123"
    mundo.usar_paginas(pagina(curto), pagina(longo))
    mundo.modelo.entendimentos = [mundo.entendeu(ALEGACAO, "Outra coisa.")]
    mundo.modelo.conclusoes = [BOA, {**BOA, "trechos": [4]}]
    assert mundo.perguntar().estado == "respondida"
    assert longo in mundo.canal.textos[0]


def test_a_fonte_mostrada_e_a_que_prova_e_nao_a_primeira_citada(mundo):
    """Do começo ao fim: a última conferência aceita o link que o código escolheu, e exige que seja ele."""
    assunto = "https://assunto.com.br/eleicoes"
    mundo.usar_paginas(pagina(assunto, "Veja onde votar e como quem tem mais de 70 anos acha a sua zona.", "Eleições"), pagina())
    mundo.modelo.conclusoes = [{**BOA, "trechos": [1, 2]}]
    r = mundo.perguntar()
    assert r.estado == "respondida" and f"Fonte: Constituição Federal:\n{URL}\n" in mundo.canal.textos[0]
    assert assunto not in mundo.canal.textos[0]
    assert mundo.registro.versao_vigente(r.check_ids[0]).trechos == (1, 2)  # o registro guarda a ordem do modelo


def test_nivel_4_nao_manda_nem_a_pausa(mundo):
    mundo.parada.parar(Nivel.RESPOSTAS, "x")
    mundo.perguntar()
    assert mundo.canal.textos == [resposta.PAUSA]
    mundo.parada.parar(Nivel.TUDO, "x")
    mundo.perguntar(de=OUTRA)
    assert mundo.canal.textos == [resposta.PAUSA]


def test_mensagem_recebida_na_parada_nao_vira_fila(mundo):
    mensagem = mundo.mensagem()
    mundo.parada.parar(Nivel.TUDO, "x")
    mundo.nucleo().atender(mensagem)
    mundo.religar("depois")
    assert mundo.nucleo().atender(mensagem).estado == "repetida" and mundo.canal.enviadas == []


def test_checagem_que_ninguem_corrigiu_e_refeita(mundo):
    """Reaproveitar resposta sem validação é assunto da issue #15."""
    mundo.perguntar()
    mundo.perguntar(de=OUTRA)
    assert len(mundo.busca.consultas) == 2


def test_sem_teto_autorizado_nada_pago_acontece(mundo):
    mundo.limites = Limites()
    assert mundo.perguntar().causa == "teto_diario"
    assert mundo.modelo.chamadas == 0


@pytest.mark.parametrize(
    ("estraga", "causa"),
    [
        (lambda t: t.replace("inteligência artificial", "um robô"), "resposta_sem_aviso"),
        (lambda t: t.replace(URL, "fonte omitida"), "resposta_sem_fonte"),
        (lambda t: "CPF 111.444.777-35 " + t, "dado_pessoal_na_resposta"),
    ],
)
def test_defeito_grave_na_saida_para_o_sistema(mundo, monkeypatch, estraga, causa):
    """A última barreira: se uma das anteriores quebrar, nada sai e tudo para."""
    original = resposta.curta
    monkeypatch.setattr(resposta, "curta", lambda *a, **k: estraga(original(*a, **k)))
    r = mundo.perguntar()
    assert (r.estado, r.causa) == ("parada", causa)
    assert mundo.canal.textos == [resposta.PAUSA]
    assert mundo.parada.estado().nivel >= Nivel.RESPOSTAS


def test_checagem_sem_nenhuma_fonte_nao_sai(mundo):
    versao = mundo.registro.versao_vigente(mundo.perguntar().check_ids[0])
    texto = mundo.canal.textos[0]
    assert mundo.nucleo()._defeito(texto, [resposta.Checada(versao, [])]) == "resposta_sem_fonte"


def test_correcao_sem_a_marca_nao_sai(mundo, monkeypatch):
    check = mundo.perguntar().check_ids[0]
    corrigir(mundo, check)
    original = resposta.curta
    monkeypatch.setattr(resposta, "curta", lambda *a, **k: original(*a, **k).replace(" por uma pessoa", ""))
    r = mundo.perguntar(de=OUTRA)
    assert (r.estado, r.causa) == ("parada", "resposta_sem_aviso") and "Versão 2" not in "".join(mundo.canal.textos)


def test_chave_na_saida_para_tudo_e_nada_sai(mundo, monkeypatch):
    original = resposta.curta
    monkeypatch.setattr(resposta, "curta", lambda *a, **k: "segredo-de-teste-do-canal " + original(*a, **k))
    assert mundo.perguntar().causa == "chave_em_texto"
    assert mundo.parada.estado().nivel == Nivel.TUDO and mundo.canal.enviadas == []


def test_fonte_suspensa_nao_entra_por_redirecionamento(mundo):
    mundo.leitor.paginas["https://atalho.exemplo.com/x"] = pagina()  # termina no endereço da lei
    mundo.busca.resultados = ["https://atalho.exemplo.com/x"]
    mundo.parada.suspender_fonte("planalto.gov.br")
    r = mundo.perguntar()
    assert r.estado == "sem_fonte" and "fonte_suspensa" in mundo.registro.codigos(r.run_id)


def test_o_dia_e_o_do_brasil(mundo):
    mundo.agora = HOJE.replace(hour=1) + timedelta(days=1)  # 24/12 01h em Londres, 23/12 22h em Brasília
    mundo.perguntar()
    assert mundo.canal.textos[0].endswith("23/12/2026.")
