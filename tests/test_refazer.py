"""O teste de refazer, ensaiado sem modelo: a citação estragada, o que aconteceu depois e a tabela."""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
import refazer
import relatar

from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo, Trecho

RAIZ = Path(__file__).resolve().parent.parent
TEXTOS = ("O piso passou para R$ 691.", "O decreto é o 13.120, de setembro.", "O programa atende famílias do cadastro.")
TRECHOS = [Trecho(n, texto, "https://a.gov.br/", "Piso", None, date(2026, 12, 1), True) for n, texto in enumerate(TEXTOS, 1)]
PEDIDO = PedidoDeConclusao("O piso subiu.", TRECHOS, date(2026, 12, 1), None, False)
BOA = {"conclusao": "confirmado", "motivo": "O piso é de R$ 691, pelo Decreto 13.120.", "trechos": [1, 2], "limite": "x"}


class Modelo:
    nome = "local"

    def __init__(self, *respostas):
        self.respostas = list(respostas)

    def concluir(self, pedido):
        return SaidaDoModelo("m:low", self.respostas.pop(0), tokens=1, custo=0, instrucao="v")


@pytest.mark.parametrize(
    ("trechos", "motivo", "sobra"),
    [
        ([1, 2, 3], BOA["motivo"], [2, 3]),  # sai só quem traz o primeiro número
        ([1, 2], BOA["motivo"], [2]),
        ([1], "O piso é de R$ 691.", [2]),  # sem outro citado, entra um da mesma página que não traz o número
        ([1, 3], "O piso é de R$ 691.", [3]),
        ([3], "O programa atende famílias.", None),  # sem número não há o que estragar
    ],
)
def test_tira_da_citacao_o_trecho_que_traz_o_numero(trechos, motivo, sobra):
    achado = refazer.tirar_a_prova({"motivo": motivo, "trechos": trechos}, PEDIDO)
    assert achado == sobra
    if achado:
        assert "691" in refazer.faltam(motivo, [t for t in TRECHOS if t.numero in achado], PEDIDO)


def test_so_a_primeira_resposta_e_estragada_e_a_original_fica_guardada():
    modelo = refazer.ModeloQueCitaErrado(Modelo(dict(BOA), dict(BOA)))
    primeira = modelo.concluir(PEDIDO).conteudo
    segunda = modelo.concluir(PedidoDeConclusao("a", TRECHOS, date(2026, 12, 1), "numero_fora_do_trecho", False)).conteudo
    assert primeira["trechos"] != BOA["trechos"] and segunda["trechos"] == BOA["trechos"]
    assert modelo.origem == "provocado"
    assert [r["trechos"] for r in modelo.respostas] == [[1, 2], [1, 2]]


@pytest.mark.parametrize(
    ("resposta", "origem"),
    [
        (BOA | {"motivo": "O piso é de R$ 700."}, "natural"),
        (BOA | {"conclusao": "inconclusivo"}, "sem defeito"),
        (BOA | {"motivo": "O piso subiu."}, "sem defeito"),
        ("lixo", "sem defeito"),
    ],
)
def test_nao_estraga_o_que_ja_veio_errado_nem_o_que_nao_tem_numero(resposta, origem):
    modelo = refazer.ModeloQueCitaErrado(Modelo(resposta))
    assert modelo.concluir(PEDIDO).conteudo == resposta
    assert modelo.origem == origem


@pytest.mark.parametrize(
    ("estado", "depois", "esperado"),
    [
        ("respondida", "contradito", "voltou igual"),
        ("respondida", "enganoso_por_contexto", "trocou, e está certa"),
        ("respondida", "confirmado", "trocou, e está errada"),
        ("respondida", "inconclusivo", "sem conclusão"),
        ("falha_tecnica", None, "falhou"),
    ],
)
def test_o_que_aconteceu_com_a_recusada(estado, depois, esperado):
    linha = {"eventos": ["conferir:numero_fora_do_trecho"], "estado": estado, "checagens": [{"conclusao": depois}] if depois else [], "respostas": [{"conclusao": "contradito"}]}
    assert refazer.destino(linha, {"conclusao_esperada": "enganoso_por_contexto"}) == esperado
    aceita = {"conclusao_esperada": "enganoso_por_contexto", "conclusoes_aceitas": ["confirmado"]}
    if depois == "confirmado":
        assert refazer.destino(linha, aceita) == "trocou, e está certa"


def test_ensaio_em_que_o_nucleo_nao_recusou_nao_conta_a_favor():
    linha = {"eventos": [], "estado": "respondida", "checagens": [{"conclusao": "contradito"}], "respostas": [{"conclusao": "contradito"}]}
    assert refazer.destino(linha, {"conclusao_esperada": "contradito"}) == "não foi recusada"


def test_mudar_o_ensaio_muda_a_versao(monkeypatch, tmp_path):
    antes = refazer.versao_do_ensaio()
    outro = tmp_path / "refazer.py"
    outro.write_text("outro jeito de estragar", "utf-8")
    monkeypatch.setattr(refazer, "__file__", str(outro))
    assert refazer.versao_do_ensaio() != antes


def test_a_tabela_publicada_sai_dos_resultados_guardados():
    """Se falhar: uv run python experimentos/refazer.py --saida experimentos/resultados/refazer.jsonl --documento docs/avaliacao.md"""
    documento = (RAIZ / "docs/avaliacao.md").read_text("utf-8")
    linhas = relatar.ler_linhas(RAIZ / "experimentos/resultados/refazer.jsonl")
    assert {li["caso"][:4] for li in linhas} == {"dev-"}  # nem a avaliação nem a reserva
    assert relatar.preencher(documento, refazer.relatorio(linhas), refazer.MARCAS) == documento
