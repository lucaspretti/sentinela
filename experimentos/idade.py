"""O aviso de página antiga sai quando devia, em páginas de verdade?

    uv run python experimentos/idade.py ler
    uv run python experimentos/idade.py relatar

A resposta avisa quando a página do link tem mais de 90 dias (#96), e a data vem do que a página informa. Para conferir essa
data é preciso outra, que não saia da mesma leitura: a que muitos sites escrevem no endereço, como `/2026/01/21/`.

Entram todos os endereços com data que as medições guardaram, menos os da avaliação e os da reserva. `ler` abre cada página
com o leitor do núcleo, uma por vez em cada site. Nenhum modelo é chamado.
"""

from __future__ import annotations

import argparse
import calendar
import json
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from relatar import ler_linhas, tabela

from sentinela.config import Limites
from sentinela.enderecos import host_de
from sentinela.leitura import LeitorSeguro, PaginaRecusada
from sentinela.tempo import IDADE_DO_AVISO, antiga
from sentinela.texto import normalizar

RESULTADOS = Path(__file__).with_name("resultados")
GUARDADO = RESULTADOS / "idade.jsonl"
MESES = {m: n for n, m in enumerate("janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split(), 1)}


def do_endereco(url: str) -> tuple[date, date] | None:
    """O primeiro e o último dia que o endereço permite. São o mesmo quando ele traz o dia."""
    achado = re.search(r"/(20\d\d)[/-](\d\d?|[A-Za-zç]+)(?:/(\d\d?))?/", url)
    if not achado:
        return None
    mes = int(achado[2]) if achado[2].isdigit() else MESES.get(normalizar(achado[2]).strip())
    if not mes or mes > 12:
        return None
    ano, ultimo = int(achado[1]), calendar.monthrange(int(achado[1]), mes)[1]
    dia = int(achado[3]) if achado[3] else 0
    return (date(ano, mes, dia or 1), date(ano, mes, dia or ultimo)) if dia <= ultimo else None


def enderecos(pasta: Path = RESULTADOS) -> list[str]:
    urls = set()
    for arquivo in sorted(pasta.glob("*.jsonl")):
        if arquivo == GUARDADO:
            continue
        for li in ler_linhas(arquivo):
            if li.get("conjunto") in ("avaliacao", "reserva"):
                continue
            urls |= {c["url"] for checagem in li.get("checagens") or () for c in checagem.get("citacoes", ())}
            urls |= {li["link"]} if li.get("tipo") == "noticia" and "link" in li else set()
    return sorted(url for url in urls if do_endereco(url))


def ler(urls: Sequence[str], hoje: date) -> list[dict]:
    leitor = LeitorSeguro(Limites(), hoje=lambda: hoje)

    def abrir(url: str) -> dict:
        try:
            publicada = leitor.ler(url).publicada_em
        except PaginaRecusada as recusada:
            return {"url": url, "lida_em": hoje.isoformat(), "recusa": recusada.motivo}
        return {"url": url, "lida_em": hoje.isoformat(), "publicada_em": publicada and publicada.isoformat()}

    por_site = defaultdict(list)
    for url in urls:
        por_site[host_de(url)].append(url)
    with ThreadPoolExecutor(12) as sites:
        lidas = [linha for site in sites.map(lambda us: [abrir(u) for u in us], por_site.values()) for linha in site]
    return sorted(lidas, key=lambda li: li["url"])


def relatar(lidas: Sequence[dict]) -> str:
    abertas = [li for li in lidas if "recusa" not in li]
    com_data, batem, velhas, recentes, na_divisa = [], [], [], [], 0
    for li in abertas:
        inicio, fim = do_endereco(li["url"])
        hoje, achada = date.fromisoformat(li["lida_em"]), li["publicada_em"] and date.fromisoformat(li["publicada_em"])
        com_data += [li] if achada else []
        batem += [li] if achada and inicio <= achada <= fim else []
        if antiga(inicio, hoje) == antiga(fim, hoje):  # só com o mês, a página pode estar dos dois lados do prazo
            (velhas if antiga(fim, hoje) else recentes).append(antiga(achada, hoje))
        else:
            na_divisa += 1
    prazo = f"mais de {IDADE_DO_AVISO.days} dias"
    return "\n\n".join(
        (
            f"São {len(lidas)} endereços com data, de {len({host_de(li['url']) for li in lidas})} sites. {len(abertas)} páginas abriram. "
            f"Em {na_divisa}, o endereço só traz o mês, e o prazo cai no meio dele: ficaram fora das duas últimas linhas.",
            tabela(
                ("O que se mediu", "Resultado"),
                [
                    ("O leitor achou uma data na página", f"{len(com_data)} de {len(abertas)}"),
                    ("A data achada é a do endereço", f"{len(batem)} de {len(com_data)}"),
                    (f"**Página de {prazo}: o aviso sai**", f"{sum(velhas)} de {len(velhas)}"),
                    ("**Página mais nova que isso: o aviso sai, e não devia**", f"{sum(recentes)} de {len(recentes)}"),
                ],
            ),
        )
    )


def main() -> None:
    partes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    partes.add_argument("acao", choices=("ler", "relatar"))
    if partes.parse_args().acao == "ler":
        lidas = ler(enderecos(), date.today())
        GUARDADO.write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in lidas), "utf-8")
    sys.stdout.write(relatar(ler_linhas(GUARDADO)) + "\n")


if __name__ == "__main__":
    main()
