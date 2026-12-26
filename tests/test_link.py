"""A conta do link que a resposta curta mostra (#94)."""

import json
from pathlib import Path

import link
from relatar import ler_linhas

RAIZ = Path(__file__).parent.parent
GUARDADAS = ler_linhas(link.GUARDADO)
LIDAS = [g for g in GUARDADAS if g["tipo"] == link.LIDAS]


def lida(antes, depois, **paginas):
    return {"tipo": link.LIDAS, "caso": "x", "antes": antes, "depois": depois, "paginas": paginas}


def test_vale_a_nota_mais_baixa_das_duas_leituras():
    g = lida("a", "b", a=["tudo", "nao"], b=["principal", "tudo"])
    assert [link.nota(g, "a"), link.nota(g, "a", 0), link.nota(g, "a", 1), link.nota(g, "b")] == [0, 2, 0, 1]


def test_conta_o_link_que_nao_prova_e_o_que_havia_de_melhor():
    oficial, blog = "https://www.saude.gov.br/n", "https://blog.com.br/p"
    g = {**lida(blog, oficial), "paginas": {oficial: ["principal"] * 2, blog: ["principal"] * 2}}
    assert link.contar([g], "antes") == {"nao": 0, "tudo": 0, "havia_melhor": 0, "havia_oficial": 1}
    assert link.contar([g], "depois")["havia_oficial"] == 0
    g["paginas"][blog] = ["nao", "nao"]
    assert link.contar([g], "antes") == {"nao": 1, "tudo": 0, "havia_melhor": 1, "havia_oficial": 1}


def test_foram_lidas_todas_as_respostas_com_mais_de_uma_pagina_e_so_elas():
    """Nenhuma ficou de fora por escolha, e o link de antes é mesmo o da primeira citada."""
    esperadas = {(a, n, k): link.paginas_de(c) for a, n, k, _, c in link.com_a_busca_de_verdade() if len(link.paginas_de(c)) > 1}
    assert {(g["arquivo"], g["linha"], g["checagem"]): list(g["paginas"]) for g in LIDAS} == esperadas
    assert len(LIDAS) == len(esperadas) and all(g["antes"] == next(iter(g["paginas"])) for g in LIDAS)
    assert all(g["depois"] in g["paginas"] for g in GUARDADAS)


def test_nem_a_avaliacao_nem_a_reserva_entram():
    assert {g["caso"].split("-")[0] for g in GUARDADAS} == {"dev", "zap"}


def test_o_resultado_nao_guarda_texto_das_paginas():
    campos = {"tipo", "arquivo", "linha", "checagem", "caso", "condicao", "conclusao", "paginas", "do_caso", "antes", "depois"}
    assert set().union(*GUARDADAS) == campos
    assert " " not in json.dumps([[list(g["paginas"]), g["antes"], g["depois"]] for g in GUARDADAS], separators=(",", ":"))


def test_a_tabela_do_documento_sai_do_resultado():
    """Se falhar: uv run python experimentos/link.py relatar"""
    relato = link.relatar(GUARDADAS, len(link.com_a_busca_de_verdade()))
    assert relato in (RAIZ / "docs/avaliacao.md").read_text("utf-8")
