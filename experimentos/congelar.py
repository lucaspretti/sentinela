"""Lê uma vez as fontes registradas no corpus e guarda o texto, para todo teste usar a mesma evidência.

    uv run python experimentos/congelar.py

Só lê o endereço original, com o leitor do próprio Sentinela. Site que recusa programas fica de fora, e o
motivo aparece em `fontes.json`. O texto das páginas fica em `experimentos/cache/`, fora do Git, porque é
de terceiros. O que vai para o repositório é endereço, resumo do texto, tamanho e motivo.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path

from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro, PaginaRecusada
from sentinela.tipos import Pagina

AQUI = Path(__file__).resolve().parent
CACHE = AQUI / "cache"
INDICE = AQUI / "fontes.json"
CORPUS = AQUI.parent / "docs/corpus"
CONJUNTOS = ("desenvolvimento", "avaliacao")


def casos(conjunto: str) -> list[dict]:
    return [json.loads(li) for li in (CORPUS / f"{conjunto}.jsonl").read_text("utf-8").splitlines()]


def arquivo_de(url: str) -> Path:
    return CACHE / f"{hashlib.sha256(url.encode()).hexdigest()[:20]}.json"


def carregar(url: str) -> Pagina | None:
    """A página congelada, ou nada se ela não abriu."""
    arquivo = arquivo_de(url)
    if not arquivo.exists():
        return None
    dados = json.loads(arquivo.read_text("utf-8"))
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


def principal() -> None:
    urls = {f["url"] for conjunto in CONJUNTOS for caso in casos(conjunto) for f in caso["fontes"]}
    with ThreadPoolExecutor(6) as varios:
        indice = dict(sorted(varios.map(ler, urls)))
    INDICE.write_text(json.dumps(indice, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"{sum(d['aberta'] for d in indice.values())} de {len(indice)} fontes congeladas")
    for url, dados in indice.items():
        if not dados["aberta"]:
            print("não abriu:", dados["motivo"], url[:110])


if __name__ == "__main__":
    principal()
