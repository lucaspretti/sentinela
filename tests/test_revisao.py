"""Contestar e corrigir pelo terminal, do jeito que a pessoa faz: um comando e as respostas, na ordem."""

import sqlite3
from contextlib import closing

import pytest
from demonstracao import ensaio
from pecas import ALEGACAO, HOJE, OUTRA, PESSOA, LeitorFalso, pagina

from sentinela import operacao, revisao
from sentinela.leitura import PaginaRecusada
from sentinela.registro import Registro
from sentinela.tipos import Conclusao

CHAVE = "segredo-de-teste-pseudonimo"
NOVA = "https://www.tse.jus.br/voto-facultativo"
ERRADA = {
    "conclusao": "contradito",
    "motivo": "O voto é obrigatório para todos.",
    "trechos": [1],
    "limite": "Vale para a regra geral.",
}


@pytest.fixture
def terminal(mundo, monkeypatch, capsys):
    """Roda um comando conferindo cada pergunta. Sobra ou falta de resposta é erro."""
    monkeypatch.setattr(operacao, "ha_pessoa_no_terminal", lambda: True)
    monkeypatch.setattr(operacao, "agora_aqui", lambda: mundo.agora.astimezone(mundo.fuso))
    monkeypatch.setattr(revisao, "leitor_de_paginas", lambda hoje: LeitorFalso([pagina(NOVA, "Aos 70 anos, votar é facultativo.", "TSE")]))
    monkeypatch.setenv("SENTINELA_CHAVE_DE_PSEUDONIMO", CHAVE)

    def rodar(comando, *conversa, saida=0):
        falta = list(conversa)
        perguntas = []

        def responder(pergunta):
            assert falta, f"pergunta a mais: {pergunta}"
            esperada, resposta = falta.pop(0)
            assert esperada in pergunta, f"esperava {esperada!r}, veio {pergunta!r}"
            perguntas.append(pergunta)
            if isinstance(resposta, type):
                raise resposta
            return resposta

        monkeypatch.setattr("builtins.input", responder)
        capsys.readouterr()
        codigo = operacao.principal([*comando, "--banco", str(mundo.banco)])
        assert not falta, f"sobraram: {falta}"
        texto = capsys.readouterr()
        assert codigo == saida, texto.err
        return texto.out + texto.err

    return rodar


@pytest.fixture
def errada(mundo):
    mundo.modelo.conclusoes = [ERRADA]
    return mundo.perguntar().check_ids[0]


CONTESTAR = (
    ("está errado", "A Constituição diz que é facultativo."),
    ("como prova", ""),
    ("Contato", "maria@exemplo.org"),
    ("Tirar do ar", "s"),
)
AVALIAR = (("certa ou errada", "O trecho diz facultativo, e a checagem disse obrigatório."), ("erro procede", "s"))
CORRECAO = (
    ("fonte nova", ""),
    ("trechos", ""),
    ("Conclusão certa", "1"),
    ("Motivo", "A Constituição torna o voto facultativo para os maiores de 70 anos."),
    ("Limite", ""),
    ("o que estava errado", "O trecho foi lido errado."),
    ("Quem é você", "Pessoa de Teste"),
    ("guarda este erro", "issue 999"),
)


def aberta(mundo):
    return mundo.registro.banco.execute("SELECT * FROM contestacoes ORDER BY rowid DESC").fetchone()


def test_corrigir_de_ponta_a_ponta(mundo, terminal, errada):
    mundo.registro.pedir_aviso(errada, PESSOA)
    texto = terminal(["contestar", "70 anos", "votar"], *CONTESTAR)
    assert ALEGACAO in texto and "Fora do ar" in texto and "26/12/2026" in texto
    mundo.perguntar(de=OUTRA)
    assert "em revisão" in mundo.canal.textos[-1]

    contestacao = aberta(mundo)["contestacao_id"]
    texto = terminal(["contestacoes"])
    assert contestacao[:8] in texto and ALEGACAO in texto and "maria" not in texto

    texto = terminal(["analisar", contestacao[:8]], *AVALIAR, *CORRECAO, ("CORRIGIR", "CORRIGIR"))
    antes, depois = texto.split("Corrigida.")
    assert "Versão 2, corrigida por uma pessoa em 23/12/2026" in antes and 'O que mudou: a resposta era "Falso". O trecho foi lido errado.' in antes and "✅ Confirmado" in antes  # viu antes de publicar
    assert "maria@exemplo.org" not in antes and PESSOA not in antes
    assert "maria@exemplo.org" in depois and PESSOA in depois

    antiga, nova = mundo.registro.historico(errada)
    assert (antiga.conclusao, nova.conclusao) == (Conclusao.CONTRADITO, Conclusao.CONFIRMADO)
    assert (nova.tipo, nova.limite, nova.trechos) == ("substancial", antiga.limite, antiga.trechos)
    mundo.perguntar(de="BR.777")
    assert "✅ Confirmado" in mundo.canal.textos[-1] and "Versão 2" in mundo.canal.textos[-1]
    assert mundo.canal.textos[-1] in antes  # o que saiu é o que a pessoa viu
    assert "Não cite quem avisou" in antes and 'já vai escrito: a resposta era "Falso".' in antes
    assert "Nenhuma contestação aberta" in terminal(["contestacoes"])


def test_quem_analisa_nao_ve_quantos_pediram_antes_de_decidir(mundo, terminal, errada):
    """A decisão é pela evidência, não pelo volume (docs/seguranca-e-privacidade.md, seção 6)."""
    for _ in range(7):
        terminal(["contestar", errada[:8]], *CONTESTAR[:3], *(CONTESTAR[3:] if not mundo.registro.em_revisao(errada) else ()))
    assert "7" not in terminal(["contestacoes"]).replace(ALEGACAO, "").replace(aberta(mundo)["contestacao_id"][:8], "")
    texto = terminal(
        ["analisar"], ("certa ou errada", "A fonte sustenta."), ("erro procede", "n"), ("MANTER", "MANTER")
    )
    antes, depois = texto.split("Mantida.")
    assert "7 pedidos" not in antes and "7 pedidos" in depois
    assert not mundo.registro.em_revisao(errada) and mundo.registro.versao_vigente(errada).numero == 1


@pytest.mark.parametrize("parar_em", ["não", EOFError, KeyboardInterrupt])
def test_sem_a_palavra_nada_sai(mundo, terminal, errada, parar_em):
    terminal(["contestar", errada], *CONTESTAR)
    resto = (("Mudar", "n"),) if parar_em == "não" else ()
    texto = terminal(["analisar"], *AVALIAR, *CORRECAO, ("CORRIGIR", parar_em), *resto, saida=1)
    assert "Nada foi publicado" in texto and "maria" not in texto
    assert len(mundo.registro.historico(errada)) == 1 and aberta(mundo)["estado"] == "aberta"
    assert mundo.registro.em_revisao(errada)  # a dúvida continua: segue fora do ar


def test_mudar_depois_da_previa_nao_perde_o_que_ja_escreveu(mundo, terminal, errada):
    terminal(["contestar", errada], *CONTESTAR)
    terminal(
        ["analisar"], *AVALIAR, *CORRECAO, ("CORRIGIR", ""), ("Mudar", "s"),
        ("fonte nova", ""), ("trechos", "1"), ("Conclusão certa", ""), ("Motivo", ""), ("Limite", "Só vale para o voto."),
        ("o que estava errado", ""), ("Quem é você", ""), ("guarda este erro", ""), ("CORRIGIR", "CORRIGIR"),
    )  # fmt: skip
    nova = mundo.registro.versao_vigente(errada)
    assert nova.conclusao == Conclusao.CONFIRMADO and nova.limite == "Só vale para o voto." and "lido errado" in nova.nota


def test_resposta_que_nao_serve_e_perguntada_de_novo(mundo, terminal, errada):
    terminal(["contestar", errada], ("está errado", "  "), ("está errado", "x"), ("como prova", "http://10.0.0.1/x"),
             ("como prova", "https://a.gov.br/1"), ("como prova", ""), *CONTESTAR[2:3], ("Tirar do ar", "talvez"), ("Tirar do ar", "s"))  # fmt: skip
    texto = terminal(
        ["analisar"], ("certa ou errada", ""), *AVALIAR,
        ("fonte nova", ""), ("trechos", "99"), ("trechos", "um"), ("trechos", "1, 1"), ("Conclusão certa", "7"), ("Conclusão certa", "1"),
        ("Motivo", "Veja exemplo.com/x"), ("Motivo", "Checagem revisada por uma pessoa."), ("Motivo", "Aos 88 anos o voto é facultativo."), ("Limite", ""),
        ("o que estava errado", ""), ("o que estava errado", "Avisou maria@exemplo.org"), ("o que estava errado", "n" * 301),
        ("o que estava errado", "x"), ("Quem é você", "Fulana"), ("guarda este erro", "y"), ("CORRIGIR", "CORRIGIR"),
    )  # fmt: skip
    assert "https://a.gov.br/1" in texto
    assert "Atenção" in texto and "88" in texto  # o número não está no trecho citado: avisa, e a pessoa decide


def test_corrigir_com_fonte_nova(mundo, terminal, errada, monkeypatch):
    paginas = LeitorFalso([pagina(NOVA, "Aos 70 anos, votar é facultativo.", "TSE")])
    paginas.paginas["https://fechado.gov.br/"] = PaginaRecusada("http_403")
    monkeypatch.setattr(revisao, "leitor_de_paginas", lambda hoje: paginas)
    terminal(["contestar", errada], ("está errado", "x"), ("como prova", NOVA), ("como prova", ""), *CONTESTAR[2:])
    assert paginas.abertas == []  # o endereço que a pessoa mandou não é aberto sozinho
    texto = terminal(
        ["analisar"], *AVALIAR, ("fonte nova", "https://fechado.gov.br/"), ("fonte nova", NOVA), ("fonte nova", ""),
        ("trechos", "2"), *CORRECAO[2:], ("CORRIGIR", "CORRIGIR"),
    )  # fmt: skip
    assert "http_403" in texto and "[2]" in texto
    nova = mundo.registro.versao_vigente(errada)
    assert [t.url for t in mundo.registro.trechos(nova.run_id, nova.trechos)] == [NOVA]


def test_sem_mudar_a_conclusao_pergunta_o_tipo(mundo, terminal, errada):
    terminal(["contestar", errada], *CONTESTAR)
    terminal(
        ["analisar"], *AVALIAR, ("fonte nova", ""), ("trechos", ""), ("Conclusão certa", ""), ("Motivo", "Facultativo."),
        ("Limite", ""), ("Tipo", "1"), ("Quem é você", "Fulana"), ("guarda este erro", "y"), ("CORRIGIR", "CORRIGIR"),
    )  # fmt: skip
    nova = mundo.registro.versao_vigente(errada)
    assert nova.tipo == "forma" and nova.nota == ""


def test_fonte_nova_com_a_mesma_conclusao_e_atualizacao(mundo, terminal, errada):
    terminal(["contestar", errada], *CONTESTAR)
    texto = terminal(
        ["analisar"], *AVALIAR, ("fonte nova", ""), ("trechos", ""), ("Conclusão certa", ""), ("Motivo", ""), ("Limite", ""),
        ("Tipo", "2"), ("a fonte nova acrescenta", "O TSE repete a regra."), ("Quem é você", "Fulana"), ("guarda este erro", "y"),
        ("CORRIGIR", "CORRIGIR"),
    )  # fmt: skip
    assert "Não cite quem avisou" in texto and "já vai escrito" not in texto
    mundo.perguntar(de=OUTRA)
    assert "atualizada por uma pessoa em 23/12/2026.\nO que mudou: O TSE repete a regra.\nChecagem" in mundo.canal.textos[-1]


def test_sem_a_chave_o_contato_nao_e_pedido(mundo, terminal, errada, monkeypatch):
    monkeypatch.delenv("SENTINELA_CHAVE_DE_PSEUDONIMO")
    texto = terminal(["contestar", errada], *CONTESTAR[:2], *CONTESTAR[3:])
    assert "contato não" in texto
    assert not mundo.registro.banco.execute("SELECT count(*) FROM contatos").fetchone()[0]


def test_sem_a_chave_nada_de_ninguem_e_guardado(mundo, errada):
    registro = Registro.existente(mundo.banco, None)
    for guardar in (lambda: registro.pedir_aviso(errada, PESSOA), lambda: registro.guardar_contato("x", PESSOA)):
        with pytest.raises(ValueError, match="sem a chave"):
            guardar()
    registro.fechar()


def test_chave_curta_e_erro_sem_mostrar_a_chave(mundo, terminal, errada, monkeypatch):
    monkeypatch.setenv("SENTINELA_CHAVE_DE_PSEUDONIMO", "curtinha")
    texto = terminal(["contestar", errada], saida=1)
    assert "NÃO DEU" in texto and "curtinha" not in texto


def test_contestar_de_novo_o_que_ja_foi_mantido(mundo, terminal, errada):
    terminal(["contestar", errada], *CONTESTAR)
    terminal(["analisar"], ("certa ou errada", "Sustenta."), ("erro procede", "n"), ("MANTER", "MANTER"))
    texto = terminal(["contestar", errada], *CONTESTAR[:3])
    assert "já foi analisada" in texto and not mundo.registro.em_revisao(errada)
    assert "NÃO DEU" in terminal(["analisar", aberta(mundo)["contestacao_id"]], saida=1)


def test_achar_pela_frase(mundo, terminal, errada):
    mundo.modelo.entendimentos = [mundo.entendeu("O voto é obrigatório aos 18 anos.")]
    outra = mundo.perguntar("O voto é obrigatório aos 18 anos.", de=OUTRA).check_ids[0]
    assert "nenhuma checagem" in terminal(["contestar", "vacina", "gripe"], saida=1)
    texto = terminal(["contestar", "anos"], ("Qual", "2"), *CONTESTAR)
    assert errada[:8] in texto and outra[:8] in texto
    assert aberta(mundo)["check_id"] == errada  # a mais nova vem primeiro
    # A mensagem inteira colada também acha, mesmo comprida.
    colada = "Bom dia, minha gente! Recebi isto no grupo da família: o voto é obrigatório aos 18 anos? Alguém sabe dizer?"
    assert outra[:8] in terminal(["contestar", colada], *CONTESTAR)


def test_banco_errado_nao_cria_nem_muda_arquivo(mundo, monkeypatch, capsys, terminal):
    falta = mundo.pasta / "sentinel.db"
    assert operacao.principal(["contestacoes", "--banco", str(falta)]) == 1 and not falta.exists()
    assert "não achei" in capsys.readouterr().err
    outro = mundo.pasta / "outro.db"
    for conteudo in (b"", b"isto nao e um banco" * 100):
        outro.write_bytes(conteudo)
        assert operacao.principal(["contestacoes", "--banco", str(outro)]) == 1
        assert "não é um banco do Sentinela" in capsys.readouterr().err
        assert outro.read_bytes() == conteudo


@pytest.mark.parametrize("comando", [["contestar", "x"], ["analisar"]])
def test_decidir_exige_pessoa(mundo, monkeypatch, capsys, comando):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("perguntou"))
    assert operacao.principal([*comando, "--banco", str(mundo.banco)]) == 2
    assert "pessoa no terminal" in capsys.readouterr().err


def test_texto_de_desconhecido_nao_comanda_o_terminal(mundo, terminal):
    mundo.usar_paginas(pagina(texto="Votar é facultativo aos 70 anos.\x1b]0;x\x07\x1b[2J Fim."))
    mundo.modelo.conclusoes = [ERRADA]
    check = mundo.perguntar().check_ids[0]
    aponta, prova, _, tirar = CONTESTAR
    terminal(["contestar", check], aponta, prova, ("Contato", "maria\x1b[2J@exemplo.org"), tirar)
    analise = (("certa ou errada", "Sustenta."), ("erro procede", "n"))
    for palavra, saida in (("x", 1), ("MANTER", 0)):
        texto = terminal(["analisar"], *analise, ("MANTER", palavra), saida=saida)
        assert "Fim." in texto and "\x1b" not in texto and "\x07" not in texto
    assert "@exemplo.org" in texto


def test_analisar_com_mais_de_uma_aberta(mundo, terminal, errada):
    terminal(["contestar", errada], *CONTESTAR)
    mundo.modelo.entendimentos = [mundo.entendeu("O voto é obrigatório aos 18 anos.")]
    outra = mundo.perguntar("O voto é obrigatório aos 18 anos.", de=OUTRA).check_ids[0]
    terminal(["contestar", outra], *CONTESTAR)
    fim = (("certa ou errada", "Sustenta."), ("erro procede", "n"), ("MANTER", "MANTER"))
    terminal(["analisar"], ("Qual", "9"), ("Qual", "2"), *fim)
    assert mundo.registro.em_revisao(errada) and not mundo.registro.em_revisao(outra)


def test_prazo_vencido_aparece_primeiro(mundo, terminal, errada):
    terminal(["contestar", errada], *CONTESTAR)
    mundo.avancar(days=5)
    mundo.modelo.entendimentos = [mundo.entendeu("O voto é obrigatório aos 18 anos.")]
    outra = mundo.perguntar("O voto é obrigatório aos 18 anos.", de=OUTRA).check_ids[0]
    terminal(["contestar", outra], *CONTESTAR)
    texto = terminal(["contestacoes"])
    assert texto.index(ALEGACAO) < texto.index("18 anos") and texto.count("ATRASADA") == 1


def test_a_previa_nao_segura_o_banco(mundo, terminal, errada, monkeypatch):
    """Enquanto a pessoa pensa, o sistema continua gravando."""
    terminal(["contestar", errada], *CONTESTAR)
    original = revisao.confirmar

    def outro_programa_grava(palavra, pergunta):
        with closing(sqlite3.connect(mundo.banco, timeout=0)) as banco, banco:
            banco.execute("INSERT INTO gastos VALUES ('2000-01-01', 1)")
        return original(palavra, pergunta)

    monkeypatch.setattr(revisao, "confirmar", outro_programa_grava)
    terminal(["analisar"], *AVALIAR, *CORRECAO, ("CORRIGIR", "CORRIGIR"))
    assert mundo.registro.gasto_do_dia(HOJE.date().replace(year=2000, month=1, day=1)) == 1


def test_ensaio_do_manual(tmp_path, terminal, mundo):
    """Os comandos da tabela de docs/nucleo.md acham a resposta errada inventada."""
    pasta = tmp_path / "ensaio-sentinela"
    ensaio(pasta)
    mundo.banco = pasta / "sentinela.db"
    terminal("contestar 70 anos obrigado votar".split(), *CONTESTAR)
    texto = terminal(["analisar"], *AVALIAR, *CORRECAO, ("CORRIGIR", "CORRIGIR"))
    assert "Confirmado" in texto and "Corrigida" in texto and "pessoa-inventada-1" in texto
    assert "Nenhuma contestação aberta" in terminal(["contestacoes"])
    with pytest.raises(SystemExit, match="já existe"):
        ensaio(pasta)
