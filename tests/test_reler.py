"""A segunda leitura, com a primeira já gravada (#111). Nada aqui chama modelo."""

import hashlib

import medir
import reler
from pecas import pagina
from test_nucleo import INCISO, PENA, _lei_longa

from sentinela.config import Limites
from sentinela.texto import cortar
from sentinela.tipos import SaidaDoModelo

LEI = "https://www.planalto.gov.br/lei"
VERSAO = "agy@gemini-4-neon:low"
CASO = {"id": "a", "alegacao": PENA, "data_de_referencia": "2026-12-23", "conclusao_esperada": "contradito", "verificavel": True}


class SoASegunda:
    """No lugar do modelo de verdade: anota o que leu e cita o inciso, se ele veio."""

    nome, custo_maximo, verba = "agy", 0, 0

    def __init__(self):
        self.pedidos = []

    def concluir(self, pedido):
        self.pedidos.append(pedido)
        numero = next(t.numero for t in pedido.trechos if INCISO in t.texto)
        conteudo = {"conclusao": "contradito", "motivo": "Só em caso de guerra declarada.", "trechos": [numero], "limite": "Só a Constituição."}
        return SaidaDoModelo("gemini-4-neon:low", conteudo, tokens=10, custo=0, instrucao="v")


def gravada(texto, consultas):
    inicio, fim = cortar(texto)[1]
    citacao = {"url": LEI, "resumo": hashlib.sha256(texto[inicio:fim].strip().encode()).hexdigest()[:16]}
    return {
        "modelo": VERSAO, "conjunto": "desenvolvimento", "condicao": "com_ruido", "caso": "a", "repeticao": 1, "fontes": [LEI],
        "estado": "respondida", "itens": ["nova"], "chamadas": [{"etapa": e} for e in ("entender", "buscar", "concluir", "buscar")],
        "checagens": [{"alegacao": PENA, "conclusao": "inconclusivo", "motivo": "Falta o inciso.", "limite": "Só a Constituição.", "buscas": consultas, "citacoes": [citacao]}],
    }  # fmt: skip


def _reler(mundo, monkeypatch, consultas):
    _lei_longa(mundo)
    texto = mundo.leitor.paginas["https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm"].texto
    monkeypatch.setattr(medir, "carregar", lambda url: pagina(url, texto))
    monkeypatch.setattr(reler, "Limites", lambda: Limites(tokens_de_evidencia=1_000))
    modelo = SoASegunda()
    return reler.reler(gravada(texto, consultas), CASO, modelo, 1), modelo


def test_so_a_segunda_leitura_chama_o_modelo(mundo, monkeypatch):
    r, modelo = _reler(mundo, monkeypatch, ["crimes hediondos pena", "artigo 5 XLVII guerra declarada"])
    assert (r["releituras"], len(modelo.pedidos), reler.resposta_de(r)) == (1, 1, "contradito")
    assert not modelo.pedidos[0].pode_pedir_busca


def test_sem_trecho_novo_o_modelo_nao_e_chamado_e_a_resposta_e_a_de_antes(mundo, monkeypatch):
    r, modelo = _reler(mundo, monkeypatch, ["crimes hediondos pena", "crime hediondo"])
    assert (r["releituras"], modelo.pedidos, reler.resposta_de(r)) == (0, [], "inconclusivo")


def linha(saiu, modelo=VERSAO, releituras=1, repeticao=1, caso="a"):
    chamadas = [{"etapa": "concluir", "ms": 1, "tokens": 1}, {"etapa": "concluir", "ms": 4_000, "tokens": 9_000}]
    return {
        "modelo": modelo, "caso": caso, "condicao": "com_fonte", "repeticao": repeticao, "releituras": releituras, "estado": "respondida",
        "itens": ["nova"], "checagens": [{"conclusao": saiu}], "chamadas": chamadas,
    }  # fmt: skip


def test_a_tabela_separa_o_que_melhorou_do_que_piorou():
    corpus = {"a": CASO, "b": CASO | {"id": "b", "conclusao_esperada": "inconclusivo"}}
    linhas = [linha("contradito"), linha("confirmado", repeticao=2), linha("enganoso_por_contexto", caso="b"), linha("inconclusivo", releituras=0, caso="b")]
    texto = reler.relatar(linhas, corpus)
    for esperado in (
        '"Sem conclusão" na #107 | 3 |', "trecho novo para ler | 2 |", "em 2 vezes | 3 |", "corpus aceita | 1 |", "não aceita | 2 |", "o contrário | 1 |",
        "metade até | 4 s |", "Tokens a mais: metade até | 9.000 |", "| a | com_fonte | `", "| b | com_fonte |",
    ):  # fmt: skip
        assert esperado.replace("`", "") in texto, esperado
    assert "Nenhuma resposta mudou." in reler.relatar([linha("inconclusivo")], corpus)
