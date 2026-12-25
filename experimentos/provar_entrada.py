"""A regra de `entrada.py` escolhe a checagem certa? Prova com links que ninguém viu ao escrever a regra (#73).

    uv run python experimentos/provar_entrada.py --colher experimentos/resultados/entrada.jsonl
    uv run python experimentos/provar_entrada.py --relatar experimentos/resultados/entrada.jsonl

O tipo vem de como o link foi achado: no RSS de um veículo, é notícia; numa busca por um produto à venda, é loja. Quem roda confere um a um
e apaga a linha que não for uma coisa nem outra. Nenhuma página é aberta: só o robots.txt e o RSS.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from busca_aberta import BuscaAberta
from busca_agy import BuscaAgy, BuscaFalhou
from entrada import PERGUNTAS, Caminho, escolher
from listas import carregar, sem_www
from loja import ABERTAS, LISTAS, OFICIAIS, achar_nas_listas
from relatar import ler_linhas, tabela, taxa

from sentinela.enderecos import host_de
from sentinela.leitura import AGENTE

# Escolhidos antes de olhar qualquer link. Valem os dez primeiros que deixam programas e respondem
RSS = (
    "https://g1.globo.com/rss/g1/",
    "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml",
    "https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml",
    "https://www.camara.leg.br/noticias/rss/ultimas-noticias",
    "https://feeds.bbci.co.uk/portuguese/rss.xml",
    "https://www.cnnbrasil.com.br/feed/",
    "https://www.poder360.com.br/feed/",
    "https://olhardigital.com.br/feed/",
    "https://www.cartacapital.com.br/feed/",
    "https://www.metropoles.com/feed",
    "https://www.infomoney.com.br/feed/",
    "https://www.intercept.com.br/feed/",
    "https://www.gazetadopovo.com.br/feed/rss/republica.xml",
    "https://tecnoblog.net/feed/",
)
PRODUTOS = (
    "Tapete higiênico lavável para cachorro", "Cafeteira italiana Bialetti 6 xícaras", "Parafusadeira a bateria Bosch", "Sandália anabela feminina",
    "Perfume masculino Natura Kaiak", "Creatina monohidratada", "Luminária de mesa articulada", "Quebra-cabeça de 1000 peças",
    "Jogo de lençol de casal", "Relógio masculino Casio",
)  # fmt: skip
USADAS_NO_AJUSTE = {
    "sestini.com.br", "bagaggio.com.br", "puket.com.br", "lepostiche.com.br", "kalunga.com.br", "riachuelo.com.br", "lista.mercadolivre.com.br",
    "americanas.com.br", "kabum.com.br", "site.fastshop.com.br", "qcy.com.br", "worten.pt", "martinsfontespaulista.com.br",
    "livrariadavila.com.br", "loja.leiturinha.com.br", "todolivro.com.br", "cirandacultural.com.br", "olympikus.com.br", "centauro.com.br",
    "netshoes.com.br", "authenticfeet.com.br", "idealo.de", "globetrotter.de", "magazineluiza.com.br", "novomundo.com.br", "popme.com.br",
    "mangooutlet.com", "laredoute.pt",
}  # fmt: skip
POR_ORIGEM, VEICULOS = 3, 10


def do_rss(url: str) -> list[str]:
    if not BuscaAberta(ABERTAS).pode(url):
        return []
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE}), timeout=20) as resposta:
            cru = resposta.read(3_000_000).decode("utf-8", "replace")
    except OSError:
        return []
    itens = re.findall(r"<item[ >].*?<link>\s*(?:<!\[CDATA\[)?\s*(https?://[^\s<\]]+)", cru, re.S)
    return [html.unescape(u) for u in dict.fromkeys(itens)][:POR_ORIGEM]


def da_busca(produto: str) -> list[str]:
    for _ in range(2):
        try:
            return [r.url for r in BuscaAgy(quantos=10).buscar(f"{produto}, página do produto em lojas online", date.today()).resultados]
        except BuscaFalhou:
            continue
    return []


def colher() -> list[dict]:
    with ThreadPoolExecutor(5) as juntos:
        noticias, lojas = juntos.map(do_rss, RSS), list(juntos.map(da_busca, PRODUTOS))
        linhas = [{"tipo": "noticia", "de": url, "link": u} for url, achados in [p for p in zip(RSS, noticias, strict=True) if p[1]][:VEICULOS] for u in achados]
    vistas = set(USADAS_NO_AJUSTE)
    for produto, achados in zip(PRODUTOS, lojas, strict=True):
        novas = {sem_www(host_de(u)): u for u in reversed(achados) if sem_www(host_de(u)) not in vistas}  # vale o primeiro link de cada loja
        escolhidas = list(reversed(novas.items()))[:POR_ORIGEM]
        vistas |= {host for host, _ in escolhidas}
        linhas += [{"tipo": "loja", "de": produto, "link": u} for _, u in escolhidas]
    listas = carregar(OFICIAIS, tuple(LISTAS))
    return [li | {"caminho": escolher(li["link"], lambda host: bool(achar_nas_listas(host, listas))).caminho} for li in linhas]


def relatar(linhas: Sequence[dict]) -> str:
    def conta(tipos: Iterable[str]) -> list[str]:
        delas = [li for li in linhas if li["tipo"] in tipos]
        perguntou = sum(li["caminho"] in PERGUNTAS for li in delas)
        certas = sum(li["caminho"] == li["tipo"] for li in delas)
        return [taxa(n, len(delas)) for n in (certas, perguntou, len(delas) - certas - perguntou)]

    partes = {"Notícia": [Caminho.NOTICIA], "Loja": [Caminho.LOJA], "Os dois": [Caminho.NOTICIA, Caminho.LOJA]}
    return tabela(["Link de", "Escolheu certo", "Perguntou", "Escolheu errado"], [[nome, *conta(tipos)] for nome, tipos in partes.items()])


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("--colher", type=Path)
    leitor.add_argument("--relatar", type=Path)
    op = leitor.parse_args()
    if op.colher:
        op.colher.write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in colher()), encoding="utf-8")
    print(relatar(ler_linhas(op.relatar or op.colher)))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
