"""Lê uma vez as fontes registradas no corpus e guarda o texto, para todo teste usar a mesma evidência.

    uv run python experimentos/congelar.py

Fonte que já está em `fontes.json` não é lida de novo, tenha aberto ou não: a página pode ter mudado, e as
medições deixariam de ser comparáveis. Só volta a ler a que abriu e não está mais em `cache/`.

Só lê o endereço original, com o leitor do próprio Sentinela. Site que recusa programas fica de fora, e o
motivo aparece em `fontes.json`. O texto das páginas fica em `experimentos/cache/`, fora do Git, porque é
de terceiros. O que vai para o repositório é endereço, resumo do texto, tamanho e motivo.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro, PaginaRecusada
from sentinela.tipos import Pagina

AQUI = Path(__file__).resolve().parent
CACHE = AQUI / "cache"
INDICE = AQUI / "fontes.json"
CORPUS = AQUI.parent / "docs/corpus"
PAUSA = 2  # segundos entre duas páginas do mesmo site
CONJUNTOS = ("desenvolvimento", "avaliacao", "reserva", "whatsapp", "whatsapp-2")


def casos(conjunto: str) -> list[dict]:
    return [json.loads(li) for li in (CORPUS / f"{conjunto}.jsonl").read_text("utf-8").splitlines()]


def arquivo_de(url: str) -> Path:
    return CACHE / f"{hashlib.sha256(url.encode()).hexdigest()[:20]}.json"


def carregar(url: str) -> Pagina | None:
    """A página congelada, ou nada se ela não abriu."""
    arquivo = arquivo_de(url)
    return _pagina(arquivo) if arquivo.exists() else None


def carregar_todas() -> list[Pagina]:
    """Com o endereço em que cada uma abriu, que é o citado. Pode não ser o do corpus, se o site redireciona."""
    return [_pagina(arquivo) for arquivo in sorted(CACHE.glob("*.json"))]


def _pagina(arquivo: Path) -> Pagina:
    return montar(json.loads(arquivo.read_text("utf-8")))


def montar(dados: dict) -> Pagina:
    for campo in ("publicada_em", "consultada_em", "criado_em"):
        dados[campo] = date.fromisoformat(dados[campo]) if dados[campo] else None
    return Pagina(**dados)


def ler(url: str) -> tuple[str, dict]:
    try:
        pagina = LeitorSeguro(Limites(segundos_por_pagina=40), hoje=date.today).ler(url)
    except PaginaRecusada as recusada:
        return url, {"aberta": False, "motivo": recusada.motivo}
    if not pagina.texto.strip():
        return url, {"aberta": False, "motivo": "sem_texto"}
    CACHE.mkdir(exist_ok=True)
    arquivo_de(url).write_text(json.dumps(asdict(pagina), ensure_ascii=False, default=str), "utf-8")
    return url, {
        "aberta": True,
        "resumo": hashlib.sha256(pagina.texto.encode()).hexdigest(),
        "letras": len(pagina.texto),
        "publicada_em": pagina.publicada_em and pagina.publicada_em.isoformat(),
        "criado_em": pagina.criado_em and pagina.criado_em.isoformat(),
        "consultada_em": pagina.consultada_em.isoformat(),
    }


def ler_todas(urls: Iterable[str]) -> dict[str, dict]:
    """Vários sites ao mesmo tempo, mas uma página por vez em cada um, para não pesar em ninguém nem ser recusado."""
    por_site = defaultdict(list)
    for url in urls:
        por_site[urlsplit(url).hostname].append(url)

    def um_site(dele: list[str]) -> list[tuple[str, dict]]:
        return [(time.sleep(PAUSA if i else 0), ler(u))[1] for i, u in enumerate(dele)]

    with ThreadPoolExecutor(6) as varios:
        return dict(sum(varios.map(um_site, por_site.values()), []))


def principal() -> None:
    urls = {f["url"] for conjunto in CONJUNTOS for caso in casos(conjunto) for f in caso["fontes"]}
    indice = json.loads(INDICE.read_text("utf-8")) if INDICE.exists() else {}
    guardadas = {u: d for u, d in indice.items() if u in urls and (arquivo_de(u).exists() or not d["aberta"])}
    indice = dict(sorted({**guardadas, **ler_todas(urls - guardadas.keys())}.items()))
    INDICE.write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"{sum(d['aberta'] for d in indice.values())} de {len(indice)} fontes congeladas")
    for url, dados in indice.items():
        if not dados["aberta"]:
            print("não abriu:", dados["motivo"], url[:110])


if __name__ == "__main__":
    principal()
