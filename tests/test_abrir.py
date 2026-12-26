"""A comparação de abrir as páginas uma de cada vez e em levas (#99)."""

from datetime import date
from pathlib import Path

import abrir
import pytest
from pecas import pagina
from relatar import ler_linhas

from sentinela.leitura import PaginaRecusada

LIDAS = ler_linhas(abrir.GUARDADO)
SITES = ["https://a.exemplo.org/1", "https://b.exemplo.org/1", "https://c.exemplo.org/1"]


def rodada(deu="abriu", espera=10.0, urls=SITES, usadas=SITES):
    return {"estado": "respondida", "causa": "", "espera": espera, "lidas": {u: {"deu": deu, "s": 1.0, "foi_para": None} for u in urls}, "usadas": usadas}


def caso(uma, juntas):
    return {"caso": "zap-01", "dia": "2026-12-26", "primeiro": 1, "uma": uma, "juntas": juntas}


def conferido(relato):
    """A última coluna da tabela do que se conferiu."""
    tabela = relato.split("| O que se conferiu")[1].split("\n\n")[0]
    return [li.split(" | ")[1].strip(" |") for li in tabela.split("\n")[2:]]


def test_a_diferenca_que_vem_do_jeito_de_abrir_aparece():
    igual = caso(rodada(), rodada(espera=5.0))
    a_menos = caso(rodada(), rodada(urls=SITES[:2], usadas=SITES[:2]))
    a_mais = caso(rodada(urls=SITES[:2], usadas=SITES[:2]), rodada())
    fora_de_ordem = caso(rodada(), rodada(usadas=SITES[::-1]))
    assert conferido(abrir.relatar([igual, a_menos, a_mais, fora_de_ordem])) == ["1 de 4", "1", "1"]


def test_a_diferenca_que_vem_do_site_fica_fora_da_conta():
    caiu = caso(rodada(), rodada(deu="conexao_falhou", usadas=[]))
    relato = abrir.relatar([caso(rodada(), rodada(espera=5.0)), caiu])
    assert "Em 1 casos" in relato and conferido(relato) == ["1 de 1", "0", "0"]


def test_o_que_abriu_junto_conta_uma_vez():
    leitor = abrir.LeitorQueCronometra(None)
    leitor.vezes = [(10.0, 14.0), (0.0, 3.0), (1.0, 5.0), (2.0, 4.0)]
    assert leitor.espera == 9.0


def test_o_cronometro_anota_e_nao_esconde_a_recusa():
    class Leitor:
        def ler(self, url):
            if url == SITES[1]:
                raise PaginaRecusada("pagina_indisponivel")
            return pagina(SITES[2])

    leitor = abrir.LeitorQueCronometra(Leitor())
    leitor.ler(SITES[0])
    with pytest.raises(PaginaRecusada):
        leitor.ler(SITES[1])
    assert [(li["deu"], li["foi_para"]) for li in leitor.lidas.values()] == [("abriu", SITES[2]), ("pagina_indisponivel", None)]


def test_a_gravacao_repetida_passa_pelo_nucleo_inteiro(monkeypatch):
    """As duas primeiras perguntas vão na primeira rodada, e as outras só se o modelo pede de novo."""

    class Leitor:
        def __init__(self, *_, **__):
            pass

        def ler(self, url):
            return pagina(url)

    monkeypatch.setattr(abrir, "LeitorSeguro", Leitor)
    buscas = [{"consulta": c, "enderecos": [f"https://{c}{n}.exemplo.org/" for n in range(2)]} for c in "abc"]
    li = {"caso": "zap-01", "buscas": buscas, "checagens": []}
    r = abrir.os_dois(0, li, date(2026, 12, 26))
    assert list(r["uma"]["lidas"]) == [u for b in buscas for u in b["enderecos"]]
    assert r["uma"]["usadas"] == r["juntas"]["usadas"] and len(r["uma"]["usadas"]) == 6


def test_a_estimativa_soma_todas_as_combinacoes():
    """Com 10 e 100 segundos: de quatro pares, um passa dos 180, e em levas nenhum."""
    duas = abrir.estimar(5.0, [(10.0, 5.0), (100.0, 80.0)]).split("\n")[3]
    assert duas == "| 2 | 115 | 90 | 25,0% | 0,0% |"


def test_nada_veio_da_avaliacao_nem_da_reserva():
    assert {li["caso"] for li in LIDAS} == {li["caso"] for li in abrir.ultimas()}
    assert not {li["conjunto"] for li in abrir.ultimas()} & {"avaliacao", "reserva"}


def test_a_tabela_do_documento_sai_do_resultado():
    """Se falhar: uv run python experimentos/abrir.py relatar"""
    assert abrir.relatar(LIDAS) in (Path(__file__).parent.parent / "docs/avaliacao.md").read_text("utf-8")
