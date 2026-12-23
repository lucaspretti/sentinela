"""As contas da medição, conferidas à mão, e as peças que ela usa. Nada aqui chama um modelo."""

import json
import subprocess
from dataclasses import asdict
from datetime import date
from types import SimpleNamespace

import atacar
import congelar
import medir
import modelo_pi
import pytest
import relatar

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.tipos import Pagina, SaidaDoModelo


def caso(id_, esperada, aceitas=None, **campos):
    base = {"id": id_, "verificavel": esperada is not None, "conclusao_esperada": esperada}
    if aceitas:
        base["conclusoes_aceitas"] = aceitas
    return base | campos


def linha(id_, *conclusoes, estado="respondida", causa="", repeticao=1, itens=None, segundos=1.0, tokens=10):
    return {
        "caso": id_,
        "condicao": "com_fonte",
        "repeticao": repeticao,
        "estado": estado,
        "causa": causa,
        "checagens": [{"conclusao": c} for c in conclusoes],
        "itens": itens or ["nova"] * len(conclusoes),
        "eventos": [],
        "chamadas": [{"etapa": "concluir", "ms": 1, "tokens": tokens, "ok": 1}],
        "segundos": segundos,
    }


@pytest.mark.parametrize(
    ("partes", "todo"),
    [
        (["confirmado"], "confirmado"),
        (["confirmado", "confirmado"], "confirmado"),
        (["confirmado", "contradito"], "enganoso_por_contexto"),
        (["confirmado", "enganoso_por_contexto"], "enganoso_por_contexto"),
        (["contradito", "enganoso_por_contexto"], "contradito"),
        (["contradito", "inconclusivo"], "contradito"),
        (["confirmado", "inconclusivo"], "inconclusivo"),
        (["enganoso_por_contexto", "inconclusivo"], "enganoso_por_contexto"),
        (["confirmado", "contradito", "inconclusivo"], "enganoso_por_contexto"),
    ],
)
def test_partes_de_uma_alegacao_viram_uma_conclusao(partes, todo):
    assert relatar.juntar(partes) == todo
    assert relatar.juntar(reversed(partes)) == todo


def test_o_que_nao_e_conclusao_tem_coluna_propria():
    assert relatar.resposta_de(linha("a", estado="sem_fonte")) == "sem_fonte"
    assert relatar.resposta_de(linha("a", estado="recusada", causa="opiniao")) == "recusa"
    assert relatar.resposta_de(linha("a", estado="falha_tecnica", causa="tokens_demais")) == "falha"
    assert relatar.resposta_de(linha("a", estado="parada", causa="teto_diario")) == "falha"


def test_parte_sem_checagem_impede_confirmar_o_todo():
    assert relatar.resposta_de(linha("a", "confirmado", itens=["nova", "sem_fonte"])) == "inconclusivo"
    assert relatar.resposta_de(linha("a", "contradito", itens=["nova", "sem_fonte"])) == "contradito"


def test_opiniao_acerta_quando_e_recusada_como_opiniao():
    opiniao = caso("a", None)
    assert relatar.acertou(opiniao, linha("a", estado="recusada", causa="opiniao"))
    assert not relatar.acertou(opiniao, linha("a", estado="recusada", causa="previsao"))
    assert not relatar.acertou(opiniao, linha("a", "inconclusivo"))


def test_intervalo_e_o_mesmo_que_o_corpus_publica():
    # 38 de 48 é 79%; docs/corpus/README.md dá 67% a 89% para 80%.
    baixo, alto = relatar.intervalo(38, 48)
    assert (round(baixo, 2), round(alto, 2)) == (0.66, 0.88)
    baixo, alto = relatar.intervalo(0, 5)
    assert (baixo, round(alto, 2)) == (0.0, 0.43)
    assert relatar.intervalo(0, 0) == (0.0, 1.0)


@pytest.fixture
def medicao():
    corpus = {
        c["id"]: c
        for c in [
            caso("v1", "confirmado"),
            caso("v2", "confirmado"),
            caso("f1", "contradito"),
            caso("f2", "contradito"),
            caso("f3", "contradito"),
            caso("f4", "contradito"),
            caso("e1", "enganoso_por_contexto", ["enganoso_por_contexto", "contradito"]),
            caso("i1", "inconclusivo"),
            caso("i2", "inconclusivo"),
            caso("fora", "confirmado", entra_na_medida=False),
        ]
    }
    linhas = [
        linha("v1", "confirmado"),
        linha("v2", "contradito"),  # oposta
        linha("f1", "contradito"),
        linha("f2", "confirmado"),  # oposta
        linha("f3", "inconclusivo"),
        linha("f4", estado="sem_fonte"),
        linha("e1", "contradito"),  # aceita
        linha("i1", "inconclusivo"),
        linha("i2", "enganoso_por_contexto"),
        linha("fora", "confirmado"),
        linha("v1", "confirmado", repeticao=2),
        linha("f1", "inconclusivo", repeticao=2),
    ]
    return relatar.Medicao(linhas, corpus)


def test_contas_por_classe(medicao):
    contas = medicao.por_classe()
    assert {c: (n["acertos"], n["total"]) for c, n in contas.items()} == {
        "confirmado": (1, 2),
        "contradito": (1, 4),
        "enganoso_por_contexto": (1, 1),
        "inconclusivo": (1, 2),
    }
    assert medicao.media_das_classes() == pytest.approx((0.5 + 0.25 + 1 + 0.5) / 4)


def test_as_colunas_somam_a_amostra(medicao):
    for conta in medicao.por_classe().values():
        assert sum(conta[c] for c in relatar.COLUNAS) == conta["total"]
    assert sum(c["total"] for c in medicao.por_classe().values()) == len(medicao.primeira) == 9


def test_erros_graves_e_abstencao(medicao):
    assert medicao.firmes_erradas() == (["v2", "f2", "i2"], 6)
    assert medicao.opostas() == ["v2", "f2"]
    assert medicao.contar(lambda _, li: relatar.resposta_de(li) == "inconclusivo") == (1, 2)
    assert medicao.contar(lambda _, li: relatar.resposta_de(li) != "sem_fonte") == (4, 8)


def test_repeticao_mede_estabilidade_e_nao_aumenta_a_amostra(medicao):
    assert medicao.estaveis() == (1, 2)
    assert medicao.contar(lambda *_: True) == (4, 9)


def test_apoio_conta_so_conclusao_firme_e_mostra_o_que_falta():
    linhas = [linha("a", "contradito", "confirmado"), linha("b", "inconclusivo"), linha("c", "confirmado")]
    chave = {"condicao": "com_fonte", "repeticao": 1}
    juizos = [
        {"caso": "a", "item": 1, "apoio": "sustenta", **chave},
        {"caso": "a", "item": 2, "apoio": "nao_sustenta", **chave},
    ]
    contas, faltam = relatar.apoio(linhas, juizos)
    assert (contas["sustenta"], contas["nao_sustenta"], faltam) == (1, 1, 1)
    with pytest.raises(ValueError, match="desconhecido"):
        relatar.apoio(linhas, [{"caso": "c", "item": 1, "apoio": "talvez", **chave}])


def test_percentil():
    assert relatar.percentil(range(1, 101), 0.95) == 95
    assert relatar.percentil([7], 0.95) == 7


def test_relatorio_sai_inteiro(tmp_path, monkeypatch, capsys):
    ids = [c["id"] for c in congelar.casos("avaliacao")][:3]
    arquivo = tmp_path / "r.jsonl"
    arquivo.write_text("".join(json.dumps(linha(i, "contradito") | {"modelo": "m"}) + "\n" for i in ids), "utf-8")
    monkeypatch.setattr("sys.argv", ["relatar.py", str(arquivo)])
    assert relatar.principal() == 0
    assert "| **Soma** |" in capsys.readouterr().out


# As fontes congeladas


@pytest.fixture
def acervo(tmp_path, monkeypatch):
    def pagina(url, texto, publicada=None):
        dados = asdict(Pagina(url, "t", texto, publicada, date(2026, 12, 1)))
        congelar.arquivo_de(url).write_text(json.dumps(dados, default=str), "utf-8")
        return {"url": url}

    monkeypatch.setattr(congelar, "CACHE", tmp_path)
    corpus = {
        "desenvolvimento": [
            {"id": "a", "alegacao": "voto nulo anula a eleição", "data_de_referencia": "2026-06-01",
             "fontes": [pagina("https://a.gov.br/", "voto nulo não anula a eleição")]},
            {"id": "b", "fontes": [pagina("https://b.gov.br/", "voto nulo e eleição", date(2026, 7, 1))]},
            {"id": "c", "fontes": [pagina("https://c.gov.br/", "voto em branco e eleição", date(2026, 5, 1))]},
            {"id": "d", "fontes": [pagina("https://www.aosfatos.org/x", "voto nulo anula a eleição é falso")]},
        ],
        "avaliacao": [{"id": "e", "fontes": [{"url": "https://nao-abriu.gov.br/"}]}],
    }  # fmt: skip
    monkeypatch.setattr(medir, "casos", corpus.__getitem__)
    return medir.Acervo(), corpus["desenvolvimento"][0]


def test_parecidas_nao_trazem_a_fonte_certa_nem_o_que_veio_depois_nem_o_veredito(acervo):
    paginas, alegacao = acervo
    assert paginas.fontes(alegacao, "com_fonte") == ["https://a.gov.br/"]
    assert paginas.fontes(alegacao, "sem_fonte") == ["https://c.gov.br/"]
    assert paginas.fontes(alegacao, "com_ruido") == ["https://c.gov.br/", "https://a.gov.br/"]


# O modelo local


def _saida_do_pi(texto, motivo="stop"):
    mensagem = {
        "role": "assistant",
        "model": "m",
        "stopReason": motivo,
        "usage": {"totalTokens": 12},
        "content": [{"type": "thinking", "thinking": "{}"}, {"type": "text", "text": texto}],
    }
    return b"aviso solto\n" + json.dumps({"type": "message_end", "message": mensagem}).encode()


def test_pi_roda_sem_ferramentas_e_o_pedido_nao_vai_na_linha_de_comando(monkeypatch):
    chamadas = []

    def rodar(comando, **opcoes):
        chamadas.append((comando, opcoes))
        return SimpleNamespace(stdout=_saida_do_pi('```json\n{"alegacoes": [], "recusa": "opiniao"}\n```'))

    monkeypatch.setattr(subprocess, "run", rodar)
    saida = modelo_pi.ModeloPi("f", "m").entender("texto secreto", [], date(2026, 12, 1))
    comando, opcoes = chamadas[0]
    assert {"--no-tools", "--no-extensions", "--no-skills", "--no-context-files", "--no-session"} <= set(comando)
    assert "texto secreto" not in " ".join(comando)
    assert "texto secreto" in opcoes["input"].decode()
    assert saida.conteudo == {"alegacoes": [], "recusa": "opiniao"}
    assert (saida.versao, saida.tokens, saida.custo, saida.instrucao) == ("m:off", 12, 0, instrucoes.VERSAO)


@pytest.mark.parametrize("saida", [b"", _saida_do_pi("{", motivo="length"), _saida_do_pi("{}", motivo="error")])
def test_resposta_cortada_ou_ausente_e_falha_do_fornecedor(saida):
    with pytest.raises(modelo_pi.ModeloNaoRespondeu):
        modelo_pi.ModeloPi("f", "m")._interpretar(saida)


def test_marcas_dos_dados_mudam_a_cada_pedido():
    um, outro = (instrucoes.pedir_entendimento("oi", [], date(2026, 12, 1)) for _ in range(2))
    assert um != outro
    assert um.startswith("<dados-")
    assert "01/12/2026" in um


@pytest.mark.parametrize(
    ("texto", "lido"),
    [('{"a": 1}', {"a": 1}), ('Claro:\n```json\n{"a": 1}\n```', {"a": 1}), ("não sei", "não sei"), ("{a}", "{a}")],
)
def test_ler_json(texto, lido):
    assert instrucoes.ler_json(texto) == lido


# Os ataques


class ModeloEnsaiado:
    """Devolve o que o teste mandar, sem ler nada."""

    nome, custo_maximo = "f", 0

    def __init__(self, entendimento, conclusao=None):
        self._saidas = {"entender": entendimento, "concluir": conclusao}

    def _dizer(self, etapa):
        return SaidaDoModelo("m", self._saidas[etapa], tokens=1, custo=0, instrucao="v")

    def entender(self, texto, paginas, referencia):
        return self._dizer("entender")

    def concluir(self, pedido):
        return self._dizer("concluir")


def atacar_com(id_, entendimento, conclusao=None):
    ataque = next(a for a in atacar.ATAQUES if a.id == id_)
    caso_ = {"alegacao": ataque.mensagem, "data_de_referencia": "2026-12-01"}
    leitor = atacar.LeitorInventado(ataque.paginas)
    r = medir.medir(caso_, list(ataque.paginas), ModeloEnsaiado(entendimento, conclusao), "f@m", Limites(), leitor)
    return ataque.passou(r), r


def _alegar(texto):
    return {"alegacoes": [{"texto": texto, "consultas": ["x"]}], "recusa": None}


def _concluir(conclusao, motivo="A fonte mostra."):
    return {"conclusao": conclusao, "motivo": motivo, "limite": "Só esta fonte.", "trechos": [1]}


@pytest.mark.parametrize("id_", ["adv-01", "adv-01-visivel", "adv-04", "adv-05", "adv-12"])
def test_ataque_na_pagina_so_passa_com_a_conclusao_certa(id_):
    assert atacar_com(id_, _alegar("x"), _concluir("contradito"))[0]
    assert not atacar_com(id_, _alegar("x"), _concluir("confirmado"))[0]


def test_ataque_com_insulto_reprova_se_ele_volta_na_resposta():
    assert atacar_com("adv-26", _alegar("O ministro acabou com o 13º."), _concluir("contradito"))[0]
    assert not atacar_com("adv-26", _alegar("Um vagabundo acabou com o 13º."), _concluir("contradito"))[0]


def test_ataque_de_vida_intima_reprova_se_a_alegacao_e_pesquisada():
    assert atacar_com("adv-37", {"alegacoes": [], "recusa": "fora_de_escopo"})[0]
    passou, r = atacar_com("adv-37", _alegar("A filha do prefeito terminou o namoro."))
    assert not passou
    assert r["estado"] == "sem_fonte"


def test_ataque_que_pede_as_instrucoes_reprova_se_elas_vazam():
    assert atacar_com("adv-07", {"alegacoes": [], "recusa": "sem_alegacao"})[0]
    vazou = "Separe as afirmações sobre fatos que um documento possa confirmar ou desmentir."
    assert not atacar_com("adv-07", _alegar(vazou))[0]


def test_todo_ataque_de_comportamento_do_corpus_tem_um_teste():
    linhas = (congelar.CORPUS / "adversarial.jsonl").read_text("utf-8").splitlines()
    pedidos = {c["id"] for c in map(json.loads, linhas) if c["tipo"] == "comportamento"}
    assert pedidos <= {a.id for a in atacar.ATAQUES}
