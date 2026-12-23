import json
import stat
from datetime import timedelta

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
    respostas = iter(["Fulana", "vazamento", "teste 2", "RELIGAR"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))
    assert comando(mundo, "religar") == 0
    assert mundo.parada.estado().nivel == Nivel.LIGADO
    historico = json.loads(mundo.arquivo_de_parada.read_text())["historico"]
    assert [next(iter(e)) for e in historico] == ["religou", "parou", "parou", "religou"]


def test_parar_que_nao_gravou_avisa(mundo, monkeypatch, capsys):
    monkeypatch.setattr("sentinela.parada.gravar_arquivo", lambda *_: (_ for _ in ()).throw(OSError("disco cheio")))
    assert comando(mundo, "parar", "--causa", "x") == 1
    assert "NÃO PAROU" in capsys.readouterr().err


def test_parada_sem_poder_gravar_prende_o_processo(mundo, monkeypatch):
    chave = mundo.parada
    monkeypatch.setattr("sentinela.parada.gravar_arquivo", lambda *_: (_ for _ in ()).throw(OSError("disco cheio")))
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
    mundo.registro.chamada(run, "x", "modelo ç", "v1", 1, 1)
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


def test_o_id_da_mensagem_nao_fica_no_banco(mundo):
    """O id do WhatsApp traz o telefone de quem escreveu, em base64."""
    mundo.perguntar(id="wamid.HBgLMTY1MDM4Nzk0MzkVAgASGBQzQUFERjg0")
    assert b"HBgLMTY1MDM4Nzk0Mzk" not in mundo.bytes_guardados()


# Correção


@pytest.fixture
def contestada(mundo):
    check = mundo.perguntar().check_ids[0]
    correcoes = Correcoes(mundo.registro)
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
    assert "Versão 2, corrigida em 23/12/2026." in mundo.canal.textos[-1]


@pytest.mark.parametrize(
    ("mudancas", "erro"),
    [
        ({"trechos": [99]}, Reprovada),
        ({"motivo": "Revisado por humanos."}, Reprovada),
        ({"tipo": "forma"}, ValueError),  # mudar a conclusão não é forma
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
        ("concluir", "simulado/a@2026-12-01", 1000),
    ]
    assert isinstance(ChaveDeParada(mundo.arquivo_de_parada).estado().nivel, Nivel)
