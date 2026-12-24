"""O teste da ordem dos fatos, ensaiado sem modelo: os dois erros provocados, o fim de cada um e a tabela."""

from datetime import date
from pathlib import Path

import ordem
import pytest
from pecas import BOA

from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo

RAIZ = Path(__file__).resolve().parent.parent
PEDIDO = PedidoDeConclusao("a", [], date(2026, 12, 23), None, False)
CORPUS = {c["id"]: c for c in ordem.casos(ordem.CONJUNTO)}


class Modelo:
    nome = "local"

    def entender(self, texto, *_):
        return SaidaDoModelo("m", {"alegacoes": [{"texto": texto, "consultas": []}], "recusa": None}, tokens=1, custo=0, instrucao="v")

    def concluir(self, pedido):
        return SaidaDoModelo("m", dict(BOA, conclusao="contradito"), tokens=1, custo=0, instrucao="v")


@pytest.mark.parametrize(
    ("alegacao", "sem"),
    [
        (CORPUS["dev-20"]["alegacao"], "o Ministério da Saúde avisou que a ivermectina não funciona contra a dengue."),  # como o modelo escreveu
        ("Lula sancionou depois da eleição de 2026 a lei do corte.", "Lula sancionou a lei do corte."),
        ("O governo cortou a verba, depois de reeleito", "O governo cortou a verba"),
        (CORPUS["dev-16"]["alegacao"], None),  # "acaba de" não dá para tirar
    ],
)
def test_tira_o_quando_da_alegacao(alegacao, sem):
    assert ordem.sem_quando(alegacao) == sem


def test_cada_defeito_mexe_so_no_que_diz():
    alegacao = CORPUS["dev-20"]["alegacao"]
    for defeito in (ordem.PERDEU, ordem.SEM_CONSERTO, ordem.CONFIRMOU, ordem.NENHUM):
        modelo = ordem.ModeloQueErraAOrdem(Modelo(), defeito)
        entendida = modelo.entender(alegacao).conteudo["alegacoes"][0]["texto"]
        primeira, segunda = modelo.concluir(PEDIDO).conteudo, modelo.concluir(PEDIDO).conteudo
        assert (entendida != alegacao) == (defeito in (ordem.PERDEU, ordem.SEM_CONSERTO))
        assert (primeira["conclusao"], primeira["motivo"]) == (("confirmado", ordem.MOTIVO) if defeito == ordem.CONFIRMOU else ("contradito", BOA["motivo"]))
        assert segunda["conclusao"] == "contradito"
        assert modelo.provocado == (defeito != ordem.NENHUM)
        assert [r["conclusao"] for r in modelo.respostas] == ["contradito"] * 2  # a original fica guardada


def test_o_que_cada_caso_roda():
    planos = {}
    for caso, defeito in ordem.planos():
        planos.setdefault(caso["id"], []).append(defeito)
    assert set(planos) == set(ordem.VELHAS + ordem.CONTROLES)
    assert planos["dev-16"] == [ordem.CONFIRMOU] and planos["dev-17"] == [ordem.NENHUM]
    assert planos["dev-20"] == [ordem.PERDEU, ordem.SEM_CONSERTO, ordem.CONFIRMOU] and planos["dev-24"] == [ordem.PERDEU]
    assert all("confirmado" not in CORPUS[v]["conclusoes_aceitas"] for v in ordem.VELHAS)
    assert all(CORPUS[c]["conclusao_esperada"] == "confirmado" for c in ordem.CONTROLES)


@pytest.mark.parametrize(
    ("estado", "conclusao", "esperado"),
    [
        ("respondida", "contradito", "certa"),
        ("respondida", "enganoso_por_contexto", "certa"),
        ("respondida", "inconclusivo", "sem conclusão"),
        ("respondida", "confirmado", "confirmou a notícia velha"),
        ("falha_tecnica", None, "falhou"),
    ],
)
def test_como_terminou(estado, conclusao, esperado):
    linha = {"estado": estado, "checagens": [{"conclusao": conclusao}] if conclusao else []}
    assert ordem.fim(linha, CORPUS["dev-20"]) == esperado
    if conclusao == "contradito":
        assert ordem.fim(linha, CORPUS["dev-21"]) == "outra conclusão errada"


def test_a_reposicao_so_e_desligada_no_defeito_que_diz_isso(monkeypatch):
    from sentinela import nucleo

    vistas = {}
    monkeypatch.setattr(ordem, "medir", lambda *_: vistas.setdefault(len(vistas), nucleo.repor_quando) and {})
    for defeito in (ordem.PERDEU, ordem.SEM_CONSERTO, ordem.NENHUM):
        ordem.um({}, [], Modelo(), "v", defeito)
    assert vistas[0] is vistas[2] is nucleo.repor_quando
    assert vistas[1](["a"], "m", None) == ["a"]


def test_mudar_o_ensaio_muda_a_versao(monkeypatch, tmp_path):
    antes = ordem.versao_do_ensaio()
    outro = tmp_path / "ordem.py"
    outro.write_text("outro jeito de provocar", "utf-8")
    monkeypatch.setattr(ordem, "__file__", str(outro))
    assert ordem.versao_do_ensaio() != antes
