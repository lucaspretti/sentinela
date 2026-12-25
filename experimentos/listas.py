"""Copia as listas oficiais de sites a evitar. Só para experiência (#69). Guarda fora do Git, e só o endereço e a data.

- `sp`: "Evite esses Sites", do Procon-SP. O site dele derruba a conexão de programas, e a cópia vem do índice do Tavily: gasta uma busca.
- `rj`: a do Procon-RJ de novembro de 2024, copiada por um jornal. O site do órgão também não aceita programas.
- `cert`: a do CERT Polska, publicada para programas, com loja falsa do mundo todo. Muda a toda hora.
"""

from __future__ import annotations

import http.client
import json
import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from sentinela.enderecos import EnderecoRecusado
from sentinela.leitura import AGENTE

SITE_SOZINHO = re.compile(r"(?im)^\s*(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})/?\s*$")
DIA_DO_RJ = date(2024, 11, 19)
CERT = ("hole.cert.pl", "/domains/v2/domains.json")
MAXIMO = 80_000_000  # bytes. Em 25/12/2026 eram 130 mil endereços


def sem_www(host: str) -> str:
    return re.sub(r"^(?:www|m)\.(?=.+\.)", "", host)


def interpretar_sp(cru: str, endereco: Callable[[str], str]) -> dict[str, date]:
    """Do que veio, só o site e a data da inclusão. Nome, CNPJ e CPF não saem daqui.

    Um perfil numa rede social fica de fora: a lista fala dele, e não da rede inteira.
    """
    cru = cru.replace("\\/", "/").replace("\\_", "_")
    sites = {}
    for site, dia in re.findall(r'"strSite":"([^"]*)"[^{}]*?"dtInclusao":"(\d\d\\?/\d\d\\?/\d{4})"', cru):
        site = site.strip().lower()
        try:
            if not urlsplit(site if "://" in site else f"https://{site}").path.strip("/"):
                sites[endereco(site)] = datetime.strptime(dia.replace("\\", ""), "%d/%m/%Y").date()
        except (EnderecoRecusado, ValueError):
            continue
    return sites


def interpretar_rj(texto: str, endereco: Callable[[str], str]) -> dict[str, date]:
    """Os endereços que estão sozinhos na linha, entre o título da lista e o rodapé. O resto da página é do jornal."""
    _, achei, lista = texto.partition("Lista de sites não confiáveis:")
    lista = re.split(r"(?m)^\s*(?:COMPARTILHE|Leia Também)\s*$", lista)[0]
    return {endereco(site): DIA_DO_RJ for site in SITE_SOZINHO.findall(lista)} if achei else {}


def interpretar_cert(cru: str) -> dict[str, date]:
    """Só o que ainda está na lista: o CERT Polska pede que o endereço retirado deixe de ser bloqueado."""
    return {sem_www(i["DomainAddress"].lower()): datetime.fromisoformat(i["InsertDate"]).date() for i in json.loads(cru) if i["DeleteDate"] is None}


def baixar_cert() -> str:
    conexao = http.client.HTTPSConnection(CERT[0], timeout=60)
    try:
        conexao.request("GET", CERT[1], headers={"User-Agent": AGENTE})
        resposta = conexao.getresponse()
        corpo = resposta.read(MAXIMO + 1)
        if resposta.status != 200 or len(corpo) > MAXIMO:
            raise ValueError("a lista do CERT Polska não veio")
        return corpo.decode("utf-8")
    finally:
        conexao.close()


def guardar(arquivo: Path, sites: Mapping[str, date], hoje: date) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    corpo = {"copiada_em": hoje.isoformat(), "sites": {s: d.isoformat() for s, d in sites.items()}}
    arquivo.write_text(json.dumps(corpo, ensure_ascii=False, indent=1), encoding="utf-8")


def carregar(pasta: Path, nomes: tuple[str, ...]) -> dict[str, dict[str, date]]:
    """As que já foram copiadas. A que falta não está aqui, e quem chama tem de dizer isso."""
    achadas = {n: json.loads(a.read_text(encoding="utf-8"))["sites"] for n in nomes if (a := pasta / f"{n}.json").exists()}
    return {n: {s: date.fromisoformat(d) for s, d in sites.items()} for n, sites in achadas.items()}
