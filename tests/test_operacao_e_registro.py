import json
import sqlite3
import stat
from datetime import datetime, timedelta

import pytest
from pecas import ALEGACAO, HOJE, OUTRA, PESSOA, URL, pagina

from sentinela import avisos, operacao
from sentinela.conferencia import Reprovada
from sentinela.correcao import AvaliacaoPendente, Correcoes
from sentinela.parada import ChaveDeParada, Nivel
from sentinela.tipos import Conclusao
from test_adversarial import corrigir

HOJE_DIA = HOJE.date()


# Comando de operação


def comando(mundo, *argumentos):
    return operacao.principal([argumentos[0], "--arquivo", str(mundo.arquivo_de_parada), *argumentos[1:]])


def test_ver_parar_e_religar(mundo, monkeypatch, capsys):
    assert comando(mundo, "ver") == 0
    assert comando(mundo, "parar", "--causa", "fonte invadida") == 0
    assert mundo.parada.estado().nivel == Nivel.RESPOSTAS and mundo.parada.estado().causa == "fonte_invadida"
    assert comando(mundo, "parar", "--causa", "vazamento", "--tudo") == 0
    assert "nível 4 (tudo) vazamento" in capsys.readouterr().out

    monkeypatch.setattr(operacao, "ha_pessoa_no_terminal", lambda: True)
    respostas = iter(["Fulana", "vazamento", "teste 2", "sim"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))
    assert comando(mundo, "religar") == 1  # faltou digitar a confirmação
    assert mundo.parada.estado().nivel == Nivel.TUDO
    respostas = iter(["Fulana", "vazamento", "teste-inicial", "RELIGAR"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))
    assert comando(mundo, "religar") == 1  # o teste não é novo
    assert "NÃO RELIGOU: o teste precisa ser novo" in capsys.readouterr().err
    respostas = iter(["Fulana", "vazamento", "teste 2", "RELIGAR"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))
    assert comando(mundo, "religar") == 0
    assert mundo.parada.estado().nivel == Nivel.LIGADO
    historico = json.loads(mundo.arquivo_de_parada.read_text())["historico"]
    assert [next(iter(e)) for e in historico] == ["religou", "parou", "parou", "religou"]


def disco_cheio(*_):
    raise OSError("disco cheio")


def test_parada_com_disco_cheio_vale_para_o_proximo_processo(mundo, monkeypatch):
    mundo.parada.suspender_fonte("exemplo.com")
    monkeypatch.setattr("sentinela.parada.gravar_arquivo", disco_cheio)
    mundo.parada.parar(Nivel.RESPOSTAS, "x")
    monkeypatch.undo()
    assert mundo.parada.estado().nivel == Nivel.TUDO  # outra instância, lendo o disco
    with pytest.raises(ValueError, match="teste"):
        mundo.religar("teste-inicial")  # o histórico não se perdeu
    mundo.religar("outro")
    assert mundo.parada.estado().fontes_suspensas == {"exemplo.com"}


def test_suspender_aceita_link_e_recusa_o_que_nao_entende(mundo, capsys):
    assert comando(mundo, "suspender", "--fonte", "https://www.exemplo.com/pagina") == 0
    assert mundo.parada.estado().fontes_suspensas == {"www.exemplo.com"}
    assert comando(mundo, "suspender", "--fonte", "exemplo") == 1
    assert "NÃO SUSPENDEU" in capsys.readouterr().err


def test_parar_no_caminho_errado_nao_diz_que_parou(mundo, capsys):
    errado = mundo.pasta / "parda.json"
    assert operacao.principal(["parar", "--arquivo", str(errado), "--causa", "x"]) == 1
    saida = capsys.readouterr()
    assert "nível" not in saida.out and "NÃO PAROU" in saida.err and "parda.json" in saida.err
    assert mundo.parada.estado().nivel == Nivel.LIGADO
    assert not list(mundo.pasta.glob("parda*"))  # nem um arquivo de sobra, que depois passaria por certo


@pytest.mark.parametrize("conteudo", [b"SQLite format 3\x00\xff\xfe", b"[]", b"{}", b'{"nivel": "0"}', b'{"nivel": 7}'])
def test_parar_noutro_arquivo_nao_mexe_nele(mundo, capsys, conteudo):
    """Antes, apontar para o banco por engano renomeava o banco e dizia que tinha parado."""
    outro = mundo.pasta / "outro.db"
    outro.write_bytes(conteudo)
    assert operacao.principal(["parar", "--arquivo", str(outro), "--causa", "x"]) == 1
    assert "NÃO PAROU" in capsys.readouterr().err
    assert outro.read_bytes() == conteudo and not outro.with_suffix(".tirado").exists()


def test_parar_de_novo_depois_do_disco_cheio(mundo, monkeypatch, capsys):
    """O arquivo já foi tirado do lugar: o sistema está parado, e o comando diz isso."""
    monkeypatch.setattr("sentinela.parada.gravar_arquivo", disco_cheio)
    assert comando(mundo, "parar", "--causa", "x") == 0
    assert comando(mundo, "parar", "--causa", "x") == 0
    assert capsys.readouterr().out.count("nível 4") == 2


def test_ver_diz_que_nao_achou_o_arquivo(mundo, capsys):
    assert operacao.principal(["ver", "--arquivo", str(mundo.pasta / "parda.json")]) == 1
    saida = capsys.readouterr()
    assert "nível 4" in saida.out and "não achei" in saida.err.lower()


def test_ver_e_suspender_mostram_as_fontes_suspensas(mundo, capsys):
    comando(mundo, "suspender", "--fonte", "exemplo.com")
    assert "fontes suspensas: exemplo.com" in capsys.readouterr().out
    comando(mundo, "suspender", "--fonte", "https://outro.org/x")
    capsys.readouterr()
    comando(mundo, "ver")
    assert capsys.readouterr().out == "nível 0 (ligado)\nfontes suspensas: exemplo.com, outro.org\n"


@pytest.mark.parametrize(
    ("suspenso", "host", "vale"),
    [
        ("exemplo.com", "exemplo.com", True),
        ("exemplo.com", "www.exemplo.com", True),
        ("www.exemplo.com", "www.exemplo.com", True),
        ("www.exemplo.com", "exemplo.com", True),  # a mesma notícia abre sem o www
        ("www.exemplo.com", "blog.exemplo.com", False),
        ("www.gov.br", "gov.br", True),
        ("www.gov.br", "www.saude.gov.br", False),  # senão um link do portal tiraria o governo inteiro
        ("exemplo.com", "outroexemplo.com", False),
    ],
)
def test_o_que_uma_suspensao_alcanca(mundo, suspenso, host, vale):
    mundo.parada.suspender_fonte(suspenso)
    assert mundo.parada.estado().suspensa(host) is vale


def test_liberar_uma_fonte_exige_pessoa_e_teste_novo(mundo, monkeypatch, capsys):
    comando(mundo, "suspender", "--fonte", "exemplo.com")
    comando(mundo, "suspender", "--fonte", "outro.org")
    assert comando(mundo, "liberar", "--fonte", "exemplo.com") == 2  # sem pessoa no terminal

    monkeypatch.setattr(operacao, "ha_pessoa_no_terminal", lambda: True)

    def tentar(fonte, *respostas):
        fila = iter(respostas)
        monkeypatch.setattr("builtins.input", lambda _: next(fila))
        return comando(mundo, "liberar", "--fonte", fonte)

    assert tentar("exemplo.com", "Fulana", "site invadido", "teste 2", "sim") == 1
    assert tentar("exemplo.com", "Fulana", "site invadido", "teste-inicial", "LIBERAR") == 1
    assert tentar("exemplo.com", "", "site invadido", "teste 2", "LIBERAR") == 1
    assert tentar("nunca.org", "Fulana", "site invadido", "teste 2", "LIBERAR") == 1
    assert "NÃO LIBEROU: nunca.org não está suspensa" in capsys.readouterr().err
    assert mundo.parada.estado().fontes_suspensas == {"exemplo.com", "outro.org"}

    assert tentar("https://exemplo.com/x", "Fulana", "site invadido", "teste 2", "LIBERAR") == 0
    assert mundo.parada.estado().fontes_suspensas == {"outro.org"}
    assert "fontes suspensas: outro.org" in capsys.readouterr().out


def test_o_historico_diz_quando(mundo):
    mundo.parada.suspender_fonte("exemplo.com")
    mundo.parada.suspender_fonte("exemplo.com")  # já estava: não conta duas vezes
    mundo.parada.parar(Nivel.RESPOSTAS, "x")
    operacao.liberar(mundo.arquivo_de_parada, "exemplo.com", responsavel="Fulana", causa="invadido", teste="teste 2")
    historico = json.loads(mundo.arquivo_de_parada.read_text("utf-8"))["historico"]
    assert [next(iter(e)) for e in historico] == ["religou", "suspendeu", "parou", "liberou"]
    assert all(datetime.fromisoformat(e["em"]).tzinfo for e in historico)
    with pytest.raises(ValueError, match="teste"):
        mundo.religar("teste 2")  # um teste serve para uma volta só


def test_religar_avisa_quando_vai_criar_o_arquivo(mundo, monkeypatch, capsys):
    """Num caminho errado, a pessoa sairia achando que ligou o sistema."""
    monkeypatch.setattr(operacao, "ha_pessoa_no_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "não")
    assert operacao.principal(["religar", "--arquivo", str(mundo.pasta / "parda.json")]) == 1
    assert "parda.json não existe" in capsys.readouterr().out
    assert comando(mundo, "religar") == 1
    assert "não existe" not in capsys.readouterr().out


@pytest.mark.parametrize("nome", ["religar", "liberar"])
def test_voltar_nao_mexe_em_arquivo_que_nao_e_a_chave(mundo, monkeypatch, capsys, nome):
    monkeypatch.setattr(operacao, "ha_pessoa_no_terminal", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("perguntou sem ter o que mudar"))
    outro = mundo.pasta / "outro.db"
    outro.write_text("não é a chave", "utf-8")
    fonte = ["--fonte", "exemplo.com"] if nome == "liberar" else []
    assert operacao.principal([nome, "--arquivo", str(outro), *fonte]) == 1
    assert "não é um arquivo de parada" in capsys.readouterr().err
    assert outro.read_text("utf-8") == "não é a chave"


def test_parar_que_nao_gravou_avisa(mundo, monkeypatch, capsys):
    monkeypatch.setattr("sentinela.parada.gravar_arquivo", disco_cheio)
    monkeypatch.setattr("sentinela.parada.os.replace", disco_cheio)
    assert comando(mundo, "parar", "--causa", "x") == 1
    assert "NÃO PAROU" in capsys.readouterr().err


def test_parada_sem_poder_gravar_prende_o_processo(mundo, monkeypatch):
    chave = mundo.parada
    monkeypatch.setattr("sentinela.parada.gravar_arquivo", disco_cheio)
    monkeypatch.setattr("sentinela.parada.os.replace", disco_cheio)
    chave.parar(Nivel.RESPOSTAS, "x")
    assert chave.estado().nivel == Nivel.TUDO


def test_fonte_suspensa_sobrevive_ao_religar(mundo):
    comando(mundo, "suspender", "--fonte", "WWW.planalto.gov.br")
    mundo.parada.parar(Nivel.RESPOSTAS, "x")
    mundo.religar("outro")
    assert mundo.parada.estado().fontes_suspensas == {"www.planalto.gov.br"}
    assert mundo.perguntar().estado == "sem_fonte"
    assert mundo.leitor.abertas == []


def test_religar_exige_tudo_preenchido(mundo):
    with pytest.raises(ValueError):
        operacao.religar(mundo.arquivo_de_parada, responsavel=" ", causa="c", teste="t", agora=HOJE)


# Banco


def test_so_o_dono_le_o_banco(mundo):
    assert stat.S_IMODE(mundo.banco.stat().st_mode) == 0o600


def test_registro_tecnico_so_aceita_codigo(mundo):
    run = mundo.registro.abrir_execucao("canal com espaço", HOJE)
    mundo.registro.evento(run, "x", "O texto da pessoa veio parar aqui")
    mundo.registro.chamada(run, "x", "modelo ç", ms=1, ok=True)
    assert mundo.registro.codigos(run) == ["invalido"]
    assert "pessoa".encode() not in b"".join(str(li).encode() for t, li in mundo.registro.despejar() if t == "eventos")


def test_gasto_reserva_e_acerta(mundo):
    r = mundo.registro
    assert r.reservar_gasto(HOJE_DIA, 60, 100)
    assert not r.reservar_gasto(HOJE_DIA, 41, 100)
    r.acertar_gasto(HOJE_DIA, 60, 10)
    assert r.gasto_do_dia(HOJE_DIA) == 10
    assert r.reservar_gasto(HOJE_DIA, 90, 100)
    assert r.gasto_do_dia(HOJE_DIA + timedelta(days=1)) == 0


def test_o_que_e_do_dia_expira(mundo):
    mundo.perguntar(id="a")
    mundo.avancar(days=1)
    mundo.perguntar(id="b", de=OUTRA)
    tabelas = [t for t, _ in mundo.registro.despejar()]
    assert tabelas.count("contadores") == 1 and tabelas.count("mensagens_vistas") == 2
    mundo.avancar(days=9)
    mundo.perguntar(id="c")
    assert [t for t, _ in mundo.registro.despejar()].count("mensagens_vistas") == 1


def test_guardar_texto_filtra_por_conta_propria(mundo):
    assert not mundo.registro.guardar_texto(PESSOA, "sem autorização")
    mundo.registro.autorizar(PESSOA, "teste_interno")
    assert mundo.registro.guardar_texto(PESSOA, "meu CPF é 111.444.777-35")
    assert b"111.444.777-35" not in mundo.bytes_guardados()
    with pytest.raises(ValueError):
        mundo.registro.autorizar(PESSOA, "curiosidade")


def test_a_ordem_das_linhas_nao_liga_pessoa_a_execucao(mundo):
    """Com número de linha, o terceiro contador criado seria o da terceira execução."""
    mundo.perguntar()
    for tabela in ("contadores", "mensagens_vistas"):
        with pytest.raises(sqlite3.OperationalError, match="rowid"):
            mundo.registro.banco.execute(f"SELECT rowid FROM {tabela}")


def test_gravacao_que_falha_no_fim_nao_trava_o_banco(mundo):
    outro = sqlite3.connect(mundo.banco, isolation_level=None)
    outro.execute("BEGIN")
    outro.execute("SELECT * FROM gastos").fetchall()  # um leitor segurando o arquivo
    mundo.registro.banco.execute("PRAGMA busy_timeout = 10")
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        mundo.registro.reservar_gasto(HOJE_DIA, 1, 10)
    outro.close()
    assert not mundo.registro.banco.in_transaction
    assert mundo.registro.reservar_gasto(HOJE_DIA, 1, 10) and mundo.registro.gasto_do_dia(HOJE_DIA) == 1


def test_o_id_da_mensagem_nao_fica_no_banco(mundo):
    """O id do WhatsApp traz o telefone de quem escreveu, em base64."""
    mundo.perguntar(id="wamid.HBgLMTY1MDM4Nzk0MzkVAgASGBQzQUFERjg0")
    assert b"HBgLMTY1MDM4Nzk0Mzk" not in mundo.bytes_guardados()


# Correção


@pytest.fixture
def contestada(mundo):
    check = mundo.perguntar().check_ids[0]
    correcoes = Correcoes(mundo.registro, hoje=lambda: mundo.agora.date())
    return check, correcoes, correcoes.contestar(check, "Errado, me ligue: (11) 98765-4321", contato="a@exemplo.org")


def test_suspensa_nao_circula_e_volta(mundo, contestada):
    check, correcoes, analise = contestada
    correcoes.suspender(analise)
    assert mundo.perguntar(de=OUTRA).estado == "sem_fonte"
    assert "em revisão" in mundo.canal.textos[-1] and "✅" not in mundo.canal.textos[-1]
    correcoes.avaliar(analise, "Sustenta.", procede=False)
    correcoes.manter(analise)
    assert mundo.perguntar(de=OUTRA).estado == "respondida"


def test_apontamento_e_filtrado(contestada):
    _, correcoes, analise = contestada
    assert "98765" not in correcoes.abrir(analise).apontamento


def test_evidencia_nova_derruba_a_avaliacao_anterior(contestada):
    check, correcoes, analise = contestada
    correcoes.avaliar(analise, "Sustenta.", procede=False)
    assert correcoes.contestar(check, "x", contato="b@exemplo.org", evidencias=["https://a.gov.br/1"]) == analise
    with pytest.raises(AvaliacaoPendente):
        correcoes.manter(analise)
    assert correcoes.abrir(analise).evidencias == ("https://a.gov.br/1",)


def test_correcao_pode_citar_fonte_nova(mundo, contestada):
    check, _, _ = contestada
    run = mundo.registro.versao_vigente(check).run_id
    (novo,) = mundo.registro.guardar_pagina(run, pagina("https://www.tse.jus.br/nova", "O voto é obrigatório."))
    corrigir(mundo, check, trechos=[novo])
    mundo.perguntar(de=OUTRA)
    assert "https://www.tse.jus.br/nova" in mundo.canal.textos[-1]
    assert "Versão 2, corrigida por uma pessoa em 23/12/2026." in mundo.canal.textos[-1]


def test_resposta_corrigida_nao_se_diz_sem_revisao(mundo, contestada):
    """O aviso guarda o dia em que o modelo checou, e um ajuste de texto não apaga a correção de antes."""
    check, correcoes, _ = contestada
    assert mundo.canal.textos[-1].endswith("inteligência artificial, sem revisão humana, 23/12/2026.")
    mundo.avancar(days=2)
    corrigir(mundo, check)
    mundo.avancar(days=1)
    ajuste = correcoes.contestar(check, "Falta uma vírgula.", contato="d@exemplo.org")
    correcoes.avaliar(ajuste, "Falta mesmo.", procede=True)
    vigente = mundo.registro.versao_vigente(check)
    correcoes.corrigir(
        ajuste, conclusao=vigente.conclusao, motivo=vigente.motivo, limite=vigente.limite, trechos=list(vigente.trechos),
        tipo="forma", nota="", responsavel="operador", caso_de_teste="x",
    )  # fmt: skip
    mundo.perguntar(de=OUTRA)
    marca, explica, fecho = mundo.canal.textos[-1].split("\n")[-3:]
    assert marca == "Versão 3, corrigida por uma pessoa em 25/12/2026."
    assert explica.startswith('O que mudou: a resposta era "Confirmado". O trecho')
    assert fecho == "Checagem feita por inteligência artificial, sem outra revisão humana, 23/12/2026."
    primeira, segunda, _ = mundo.registro.historico(check)
    assert primeira.mudancas == () and [m.tipo for m in segunda.mudancas] == ["substancial"]  # cada versão só conta até ela


def test_versao_corrigida_tambem_pode_ser_contestada(mundo, contestada):
    check, correcoes, analise = contestada
    corrigir(mundo, check)
    nova = correcoes.contestar(check, "A versão 2 está errada.", contato="c@exemplo.org")
    assert nova != analise and "versão 2" in correcoes.abrir(nova).apontamento


def test_caso_encerrado_nao_mexe_mais_na_checagem(mundo, contestada):
    check, correcoes, antiga = contestada
    correcoes.avaliar(antiga, "Sustenta.", procede=False)
    correcoes.manter(antiga)
    nova = correcoes.contestar(check, "x", contato="b@exemplo.org", evidencias=["https://a.gov.br/1"])
    correcoes.suspender(nova)
    for acao in (correcoes.manter, correcoes.suspender):
        with pytest.raises(ValueError, match="encerrada"):
            acao(antiga)
    assert mundo.registro.em_revisao(check)


@pytest.mark.parametrize(
    ("nota", "codigo"),
    [
        ("Quem avisou foi maria@exemplo.org.", "endereco_no_texto"),
        ("Quem avisou atende no (11) 98765-4321.", "dado_pessoal_no_texto"),
        ("O certo está em golpe.vip.", "endereco_no_texto"),
        ("Esta checagem foi revisada por um jornalista.", "nega_automacao"),
        ("n" * 301, "tamanho_invalido"),
    ],
)
def test_nota_que_nao_pode_ser_publica_e_recusada(mundo, contestada, nota, codigo):
    """A nota sai na resposta: tem as mesmas travas do motivo, e recusada não publica nada."""
    with pytest.raises(Reprovada, match=codigo):
        corrigir(mundo, contestada[0], nota=nota)
    assert mundo.registro.versao_vigente(contestada[0]).numero == 1


def test_corrigida_com_fonte_suspensa_e_refeita(mundo, contestada):
    corrigir(mundo, contestada[0])
    mundo.parada.suspender_fonte("planalto.gov.br")
    assert mundo.perguntar(de=OUTRA).estado == "sem_fonte"


@pytest.mark.parametrize(
    ("mudancas", "erro"),
    [
        ({"trechos": [99]}, Reprovada),
        ({"motivo": "Revisado por humanos."}, Reprovada),
        ({"tipo": "forma", "nota": ""}, ValueError),  # mudar a conclusão não é forma
        ({"tipo": "forma", "conclusao": Conclusao.CONFIRMADO}, ValueError),  # ajuste de texto não leva nota
        ({"tipo": "outra"}, ValueError),
        ({"responsavel": ""}, ValueError),
        ({"caso_de_teste": ""}, ValueError),
    ],
)
def test_correcao_recusada_nao_publica_nada(mundo, contestada, mudancas, erro):
    check, _, _ = contestada
    with pytest.raises(erro):
        corrigir(mundo, check, **mudancas)
    assert len(mundo.registro.historico(check)) == 1


# Avisos do canal


def test_aviso_so_traz_texto_de_pessoa(mundo):
    receptor = avisos.Receptor(mundo.chave_do_canal)
    aviso = json.loads(avisos.exemplo("1", PESSOA, ALEGACAO, HOJE))
    valor = aviso["entry"][0]["changes"][0]["value"]
    texto = valor["messages"][0]
    antigo = {**texto, "id": "2", "from": "5511900000000"}
    del antigo["from_user_id"]
    valor["messages"] += [{**texto, "id": "3", "type": "image"}, antigo]
    aviso["entry"][0]["changes"] += [{"field": "account_update", "value": {}}, {"field": "messages", "value": {"statuses": []}}]
    corpo = json.dumps(aviso).encode()
    mensagens = receptor.receber(corpo, receptor.assinar(corpo))
    assert [(m.id, m.remetente) for m in mensagens] == [("1", PESSOA), ("2", "5511900000000")]
    assert mensagens[0].recebida_em == HOJE
    assert "Nome do Perfil" not in str(mensagens) and PESSOA not in str(mensagens)


@pytest.mark.parametrize("corpo", [b"", b"{", b"[]", b"null", b'{"entry": 1}', b'{"entry": [{"changes": [{"field": "messages", "value": {"messages": [{"type": "text", "from": "1"}]}}]}]}', b"[" * 100_000])
def test_aviso_assinado_mas_malformado(mundo, corpo):
    receptor = avisos.Receptor(mundo.chave_do_canal)
    with pytest.raises(avisos.AvisoRecusado):
        receptor.receber(corpo, receptor.assinar(corpo))


def test_aviso_gigante(mundo):
    receptor = avisos.Receptor(mundo.chave_do_canal)
    corpo = b" " * (avisos.MAX_BYTES + 1)
    with pytest.raises(avisos.AvisoRecusado):
        receptor.receber(corpo, receptor.assinar(corpo))


def test_checagem_guarda_de_onde_veio(mundo):
    r = mundo.perguntar()
    versao = mundo.registro.versao_vigente(r.check_ids[0])
    trecho = mundo.registro.trecho(versao.run_id, versao.trechos[0])
    assert versao.run_id == r.run_id and trecho.url == URL and trecho.oficial
    assert versao.conclusao == Conclusao.CONFIRMADO
    chamadas = [li for t, li in mundo.registro.despejar() if t == "chamadas"]
    assert [(c["etapa"], c["servico"], c["custo"]) for c in chamadas] == [
        ("entender", "simulado/a@2026-12-01", 1000),
        ("buscar", "busca", 8000),
        ("abrir", "fonte", None),
        ("concluir", "simulado/a@2026-12-01", 1000),
    ]
    assert isinstance(ChaveDeParada(mundo.arquivo_de_parada).estado().nivel, Nivel)
