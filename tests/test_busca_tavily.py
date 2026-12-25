"""A busca no índice do Tavily, com um serviço e um cofre de mentira. Nada sai para a internet e nenhuma chave é lida."""

import json
import os
import subprocess
from types import SimpleNamespace

import busca_tavily
import pytest
from busca_tavily import RESERVA, BuscaFalhou, BuscaTavily, ler_chave

CHAVE = "chave-de-mentira-0123456789"


@pytest.fixture
def cofre(monkeypatch):
    chamadas = []

    def preparar(saida=f"{CHAVE}\n", codigo=0):
        def rodar(comando, **opcoes):
            chamadas.append((comando, opcoes))
            return subprocess.CompletedProcess(comando, codigo, saida, "erro com segredo dentro")

        monkeypatch.setattr(busca_tavily.subprocess, "run", rodar)
        return chamadas

    return preparar


@pytest.fixture
def tavily(monkeypatch, cofre):
    """Responde ao saldo e às buscas, e guarda cada pedido."""
    cofre()
    pedidos = []

    def preparar(resultados=(), usados=0, status=200, corpo=None):
        class Conexao:
            def __init__(self, casa, timeout):
                self.casa = casa

            def request(self, metodo, caminho, dados, cabecalhos):
                pedidos.append(SimpleNamespace(casa=self.casa, caminho=caminho, dados=json.loads(dados or "null"), cabecalhos=cabecalhos))

            def getresponse(self):
                if pedidos[-1].caminho == "/usage":
                    dito = {"account": {"plan_limit": 1000, "plan_usage": usados}}
                    return SimpleNamespace(status=200, read=lambda: json.dumps(dito).encode())
                return SimpleNamespace(status=status, read=lambda: corpo or json.dumps({"results": list(resultados)}).encode())

            def close(self):
                pass

        monkeypatch.setattr(busca_tavily.http.client, "HTTPSConnection", Conexao)
        return pedidos

    return preparar


def test_a_chave_vem_do_cofre_e_nao_aparece_em_lugar_nenhum(cofre, tavily, capfd):
    pedidos = tavily([{"url": "https://a.example/", "title": "t", "content": "c"}])
    busca = BuscaTavily()
    achados = busca.buscar("loja")
    assert pedidos[-1].cabecalhos["Authorization"] == f"Bearer {CHAVE}"
    assert CHAVE not in repr(busca) + repr(achados) + json.dumps(pedidos[-1].dados)
    assert CHAVE not in "".join(os.environ.values()) and CHAVE not in "".join(capfd.readouterr())


@pytest.mark.parametrize(("saida", "codigo"), [("", 0), ("curta", 0), (CHAVE, 1)])
def test_cofre_fechado_e_falha_sem_dizer_o_que_ele_respondeu(saida, codigo, cofre):
    chamadas = cofre(saida, codigo)
    with pytest.raises(BuscaFalhou, match=r"^sem_chave$") as erro:
        ler_chave()
    assert erro.value.__cause__ is None and erro.value.__suppress_context__
    ((comando, opcoes),) = chamadas
    assert comando == busca_tavily.COFRE and opcoes["stdin"] is subprocess.DEVNULL and opcoes["capture_output"]


def test_so_pesquisa_no_indice_e_pela_busca_barata(tavily):
    pedidos = tavily()
    BuscaTavily().buscar("loja", fora=("loja.example",), so_em=("a.example",))
    assert [(p.casa, p.caminho) for p in pedidos] == [("api.tavily.com", "/usage"), ("api.tavily.com", "/search")]
    dados = pedidos[-1].dados
    assert (dados["search_depth"], dados["auto_parameters"], dados["include_answer"]) == ("basic", False, False)
    assert dados["exclude_domains"] == ["loja.example"] and dados["include_domains"] == ["a.example"]


def test_para_antes_de_mexer_na_reserva_do_mes(tavily):
    pedidos = tavily(usados=1000 - RESERVA - 1)
    busca = BuscaTavily()
    busca.buscar("a")
    with pytest.raises(BuscaFalhou, match="cota_reservada"):
        busca.buscar("b")
    assert [p.caminho for p in pedidos] == ["/usage", "/search"] and busca.gastos == 1


def test_desconta_o_que_o_saldo_do_servico_ainda_nao_contou(tavily, tmp_path):
    tavily(usados=1000 - RESERVA - 2)
    BuscaTavily(tmp_path).buscar("a")
    BuscaTavily(tmp_path).buscar("b")  # outro programa, com o mesmo saldo atrasado
    with pytest.raises(BuscaFalhou, match="cota_reservada"):
        BuscaTavily(tmp_path).buscar("c")


def test_busca_guardada_nao_gasta_nem_pede_a_chave(tavily, cofre, tmp_path):
    tavily([{"url": "https://a.example/", "title": "t", "content": "c"}])
    primeira = BuscaTavily(tmp_path).buscar("loja")
    chamadas = cofre("", 1)
    chamadas.clear()
    de_novo = BuscaTavily(tmp_path)
    assert de_novo.buscar("loja") == primeira and de_novo.gastos == 0 and not chamadas


def test_pagina_inteira_nao_fica_guardada(tavily, tmp_path):
    tavily([{"url": "https://a.example/lista?x=1", "raw_content": "nome e CPF"}])
    assert BuscaTavily(tmp_path).pagina_guardada("lista", "https://a.example/lista") == "nome e CPF"
    assert not list(tmp_path.iterdir())
    with pytest.raises(BuscaFalhou, match="pagina_fora_do_indice"):
        BuscaTavily(tmp_path).pagina_guardada("lista", "https://b.example/lista")


def test_endereco_estranho_ou_bloqueado_fica_fora(tavily):
    tavily([{"url": u} for u in ("http://a.example/", "javascript:alert(1)", 7, "https://a.example/\x1b[31m", "https://", "https://lupa.uol.com.br/x", "https://b.example/")])
    assert [a.url for a in BuscaTavily().buscar("loja")] == ["https://b.example/"]


@pytest.mark.parametrize(
    ("resposta", "motivo"),
    [({"status": 401}, "http_401"), ({"status": 302}, "http_302"), ({"corpo": b"<html>"}, "sem_resposta"), ({"corpo": b"[]"}, "formato_invalido")],
)
def test_falha_do_servico_vira_codigo_nosso(resposta, motivo, tavily):
    tavily(**resposta)
    with pytest.raises(BuscaFalhou, match=motivo) as erro:
        BuscaTavily().buscar("loja")
    assert CHAVE not in str(erro.value)
