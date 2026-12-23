import contextlib
import sqlite3
from datetime import date, timedelta

import pytest
from pecas import ALEGACAO, BOA, HOJE, OUTRA, PESSOA, URL, pagina

from sentinela import resposta
from sentinela.config import Limites
from sentinela.nucleo import _contexto
from sentinela.parada import Nivel
from sentinela.texto import tokens_estimados
from sentinela.tipos import Trecho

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


def test_limites_de_busca_e_pagina(mundo):
    mundo.usar_paginas(*(pagina(f"https://exemplo.com/{n}") for n in range(30)))
    mundo.modelo.conclusoes = [INCERTA]
    mundo.perguntar()
    assert len(mundo.leitor.abertas) == 8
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


def _mostrados(mundo, texto, limite=1_800):
    mundo.usar_paginas(pagina("https://exemplo.com/longa", texto))
    mundo.limites = Limites(teto_diario=1_000_000, tokens_de_evidencia=limite)
    mundo.modelo.conclusoes = [INCERTA | {"novas_consultas": []}]
    mundo.perguntar()
    trechos = mundo.modelo.pedidos[-1].trechos
    assert sum(tokens_estimados(t.texto) for t in trechos) <= limite
    return "\n".join(t.texto for t in trechos)


def test_linha_no_meio_da_tabela_chega_com_o_titulo_dela(mundo):
    """No PDF, a linha do estado não repete o assunto: quem trata dele é o título, vários pedaços antes."""
    linhas = [f"Estado{n} " + " ".join(f"{n}.{ano}" for ano in range(100, 190)) for n in range(5)]
    tabela = "Voto de maiores de 70 anos, por estado, obrigado ou não\n" + "\n".join(linhas)
    outras = [f"Página {n}. " + "Assunto sem relação nenhuma. " * 90 for n in range(8)]
    mostrado = _mostrados(mundo, "\f".join([*outras, tabela]), limite=5_000)
    assert all(li in mostrado.replace("\n", " ") for li in linhas)


def test_prova_que_continua_no_pedaco_vizinho_chega_junto(mundo):
    longe = "Outra coisa qualquer. " * 200
    meio = "Enchimento sem assunto. " * 27
    texto = f"{longe}\nVale o que vem abaixo. {meio}\nQuem tem mais de 70 anos não é obrigado a votar. {meio}Salvo o disposto a seguir.\n{longe}"
    mostrado = _mostrados(mundo, texto, limite=1_400)
    assert "Vale o que vem abaixo." in mostrado and "Salvo o disposto a seguir." in mostrado


def test_contexto_nao_sai_da_pagina_nem_do_documento():
    def trechos(*onde):
        return [Trecho(n, "x", url, "t", None, HOJE.date(), False, pag) for n, (url, pag) in enumerate(onde)]

    pdf = trechos(("a", 1), ("a", 2), ("a", 2), ("a", 2), ("a", 2), ("a", 3))
    assert _contexto(pdf, 2) == [3, 1, 4]
    assert _contexto(pdf, 0) == []
    comum = trechos(("a", None), ("a", None), ("a", None), ("b", None))
    assert _contexto(comum, 1) == [2, 0]
    assert _contexto(comum, 3) == []


def test_contexto_cabe_no_que_sobrou(mundo):
    """Oito páginas curtas do assunto quase enchem o espaço. O contexto da nona não pode passar do limite."""
    curtas = [f"Votar com mais de 70 anos: quem não é obrigado, caso {n}. " + "Votar anos obrigado. " * 29 for n in range(8)]
    comprida = "Mais de 70 anos. " + "Enchimento sem assunto. " * 120
    _mostrados(mundo, "\f".join([*curtas, comprida]))


def test_contexto_nao_expulsa_os_outros_trechos_do_assunto(mundo):
    """Metade do espaço continua sendo da ordem por assunto."""
    paginas = [f"Fato{n}: voto de quem tem mais de 70 anos. " + f"Enchimento{n} longo e sem assunto. " * 100 for n in range(6)]
    mostrado = _mostrados(mundo, "\f".join(paginas), limite=2_300)
    assert all(f"Fato{n}:" in mostrado for n in range(6))


def test_leitura_mais_cara_possivel_cabe_no_limite_de_tokens():
    """Duas rodadas de busca, com uma correção: três leituras, cada uma com a instrução e a resposta."""
    limites = Limites()
    assert 3 * (limites.tokens_de_evidencia + 1_300) <= limites.tokens_por_alegacao


def test_tabela_de_numeros_ocupa_mais_espaco_que_prosa(mundo):
    """Medido na #24: a mesma quantidade de letras custou quase o dobro num boletim cheio de números."""
    prosa = "Quem tem mais de setenta anos não é obrigado a votar, segundo a regra geral. " * 200
    numeros = "Mais de 70 anos obrigado votar 35.067,9 54.085,6 89.153,5 19,7% 9,7% 353.546,8 457.222,0 " * 170
    assert len(_mostrados(mundo, numeros)) < 0.7 * len(_mostrados(mundo, prosa))


def test_link_da_mensagem_vira_texto_filtrado_e_nao_vira_fonte(mundo):
    link = "https://boato.exemplo.com/x"
    mundo.usar_paginas(pagina(), pagina(link, "Maior de 70 não vota. Fale com (11) 98765-4321"))
    mundo.busca.resultados = [URL]
    mundo.perguntar(link)
    assert mundo.modelo.recebido[:2] == ["[link 1]", "Maior de 70 não vota. Fale com [telefone removido]"]
    assert {t.url for t in mundo.modelo.pedidos[0].trechos} == {URL}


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
    def quebra(*_):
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
