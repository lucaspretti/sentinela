"""Quem pode ser aberto, o que é copiado e o que fica guardado. Nada sai para a internet (#69)."""

import json
from datetime import date
from types import SimpleNamespace

import pytest
from busca_aberta import BuscaAberta, LeitorDeRegras, e_lista, permite, recortar, regras
from busca_agy import BuscaFalhou

from sentinela import leitura
from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro, PaginaRecusada, _Corpo

DIA = date(2026, 12, 25)
ROBOTS = """
User-agent: Googlebot
User-agent: Bingbot
Disallow: /so-buscador
# comentário
User-agent: *
Disallow: /privado/
Allow: /privado/aberto
Disallow: /*?busca=
Disallow: /*.pdf$
Disallow:
"""


@pytest.mark.parametrize(
    ("caminho", "pode"),
    [
        ("/", True),
        ("/so-buscador", True),
        ("/privado/x", False),
        ("/privado/aberto/x", True),
        ("/lojas?busca=x", False),
        ("/a.pdf", False),
        ("/a.pdf.html", True),
    ],
)
def test_o_robots_txt_e_obedecido(caminho, pode):
    assert permite(regras(ROBOTS), caminho) is pode


def test_o_que_o_site_diz_so_para_nos_vale_mais_do_que_o_dito_a_todos():
    assert not permite(regras("User-agent: *\nAllow: /\n\nUser-agent: Sentinela\nDisallow: /"), "/x")
    assert permite(regras("User-agent: *\nDisallow: /\n\nUser-agent: sentinela\nAllow: /"), "/x")
    assert not permite(regras("User-agent: *\nDisallow: /"), "/") and permite(regras(""), "/x")
    assert permite(regras("User-agent: *\nDisallow: /pasta\nAllow: /pasta"), "/pasta")  # no empate, vale a que deixa


@pytest.mark.parametrize(("status", "motivo"), [(404, "sem_regras"), (403, "pagina_indisponivel"), (500, "pagina_indisponivel")])
def test_so_a_falta_do_robots_txt_deixa_entrar(status, motivo):
    with pytest.raises(PaginaRecusada) as recusa:
        LeitorDeRegras(Limites(), hoje=lambda: DIA)._interpretar(SimpleNamespace(status=status))
    assert recusa.value.motivo == motivo


@pytest.fixture
def web(monkeypatch):
    """Sites de mentira: endereço para texto, para o motivo da recusa ou, com `->`, para onde ele manda ir. Guarda o que foi pedido."""
    pedidos, paginas = [], {}

    def pedir(leitor, alvo, ip):
        pedidos.append(alvo.url)
        achada = paginas.get(alvo.url, PaginaRecusada("sem_regras" if alvo.url.endswith("/robots.txt") else "pagina_indisponivel"))
        if isinstance(achada, Exception):
            raise achada
        return achada.removeprefix("->") if achada.startswith("->") else _Corpo("text/plain", "utf-8", achada.encode())

    monkeypatch.setattr(leitura, "ips_aprovados", lambda alvo, resolver: ("203.0.113.1",))
    monkeypatch.setattr(LeitorSeguro, "_pedir", pedir)
    return SimpleNamespace(pedidos=pedidos, paginas=paginas)


class Aponta:
    def __init__(self, *urls, falhas=0):
        self.urls, self.falhas, self.consultas = urls, falhas, []

    def buscar(self, consulta, ate):
        self.consultas.append(consulta)
        if self.falhas:
            self.falhas -= 1
            raise BuscaFalhou("não terminou")
        return SimpleNamespace(resultados=[SimpleNamespace(url=u) for u in self.urls])


def test_pagina_que_nao_aceita_programa_nao_e_aberta(web, tmp_path):
    fechado, aberto, caiu = "https://fechado.example/x", "https://aberto.example/x", "https://caiu.example/x"
    web.paginas |= {"https://fechado.example/robots.txt": "User-agent: *\nDisallow: /", aberto: "A loja.example não entregou."}
    web.paginas["https://caiu.example/robots.txt"] = PaginaRecusada("pagina_indisponivel")
    busca = BuscaAberta(tmp_path, lambda: DIA, Aponta(fechado, aberto, caiu, "https://www.youtube.com/watch?v=1"))
    assert [a.url for a in busca.sobre("loja.example", ("q",))] == [aberto]
    assert fechado not in web.pedidos and caiu not in web.pedidos and not any("youtube" in u for u in web.pedidos)


def test_pagina_que_manda_para_um_site_fechado_nao_vale(web, tmp_path):
    web.paginas |= {"https://ponte.example/x": "->https://fechado.example/x", "https://fechado.example/robots.txt": "User-agent: *\nDisallow: /"}
    web.paginas["https://fechado.example/x"] = "A loja.example não entregou."
    assert BuscaAberta(tmp_path, lambda: DIA, Aponta("https://ponte.example/x")).sobre("loja.example", ("q",)) == []
    assert "https://ponte.example/x" in web.pedidos and "https://fechado.example/x" not in web.pedidos


def test_o_site_da_loja_nunca_e_aberto(web, tmp_path):
    """Aconteceu em 25 das 55 lojas da segunda prova: a página era aberta, descartada, e a resposta dizia que não."""
    da_loja = ("https://loja.example/quem-somos", "https://www.loja.example/", "https://ajuda.loja.example/x")
    web.paginas |= {u: "A loja.example é ótima." for u in da_loja} | {"https://ponte.example/x": "->https://loja.example/oferta"}
    assert BuscaAberta(tmp_path, lambda: DIA, Aponta(*da_loja, "https://ponte.example/x")).sobre("loja.example", ("q",)) == []
    assert web.pedidos == ["https://ponte.example/robots.txt", "https://ponte.example/x"]  # nem o robots.txt dela
    assert BuscaAberta(tmp_path, lambda: DIA, Aponta("https://marca.example/x")).sobre("loja.marca.example", ("q",)) == []
    assert not any("marca.example" in u for u in web.pedidos)


def test_endereco_sem_caminho_tambem_segue_o_robots_txt(web, tmp_path):
    web.paginas["https://fechado.example/robots.txt"] = "User-agent: *\nDisallow: /"
    assert not BuscaAberta(tmp_path, lambda: DIA, Aponta()).pode("https://fechado.example?busca=loja")


def test_linha_que_nao_e_regra_nao_separa_os_grupos():
    """RFC 9309, 2.2.4. O Google lê igual: https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec"""
    assert not permite(regras("User-agent: *\nCrawl-delay: 10\n\nUser-agent: outro\nDisallow: /"), "/x")


def test_a_segunda_vez_sai_do_que_foi_guardado_e_sem_dado_pessoal(web, tmp_path):
    web.paginas["https://a.example/x"] = "Comprei na loja.example, meu CPF é 529.982.247-25 e nada chegou."
    aponta = Aponta("https://a.example/x")
    primeira = BuscaAberta(tmp_path, lambda: DIA, aponta).sobre("loja.example", ("q", "r"))
    web.paginas.clear()
    assert BuscaAberta(tmp_path, lambda: DIA, aponta).sobre("loja.example", ("q", "r")) == primeira and len(primeira) == 1
    assert aponta.consultas == ["q", "r"] and "529.982" not in (tmp_path / "loja.example.json").read_text()


def test_busca_fora_do_ar_nao_vira_loja_sem_queixa(web, tmp_path):
    assert BuscaAberta(tmp_path, lambda: DIA, Aponta(falhas=1)).sobre("loja.example", ("q",)) == []
    with pytest.raises(BuscaFalhou):
        BuscaAberta(tmp_path / "outra", lambda: DIA, Aponta(falhas=2)).sobre("loja.example", ("q",))
    assert not (tmp_path / "outra/loja.example.json").exists()


def test_o_recorte_fica_em_volta_da_loja():
    texto = "a" * 2000 + " a loja.example sumiu " + "b" * 2000 + " na loja.example de novo " + "c" * 2000
    recorte = recortar("loja.example", "x", texto)
    assert recorte.count("loja.example") == 2 and recorte.count("[...]") == 1 and len(recorte) < 1600
    assert recortar("loja.example", "loja.example", "d" * 5000) == "d" * 1050
    assert "outra-loja.example" not in recortar("loja.example", "x", "e" * 2000 + "outra-loja.example")


def test_pagina_com_muitas_lojas_e_uma_lista(web, tmp_path):
    lista = "Sites a evitar: " + ", ".join(f"www.loja{n}.com.br" for n in range(12))
    assert e_lista(lista) and not e_lista("www.loja1.com.br " * 30)
    web.paginas |= {"https://jornal.example/l": lista, "https://a.example/x": "A loja1.com.br não entregou."}
    busca = BuscaAberta(tmp_path, lambda: DIA, Aponta("https://jornal.example/l", "https://a.example/x"))
    assert len(busca.sobre("loja1.com.br", ("q",))) == 2
    assert [a.url for a in busca.sobre("loja1.com.br", ("q",), listas=False)] == ["https://a.example/x"]
    assert json.loads((tmp_path / "loja1.com.br.json").read_text())[0]["lista"] is True
