"""O que páginas abertas dizem de uma loja, sem buscador pago. Só para experiência (#69).

A busca do Google, pelo `agy`, só aponta endereços. Quem pergunta se pode entrar, abre a página e copia o trecho é o nosso programa, com
o nome dele. Página que recusa programas, no robots.txt ou na porta, fica de fora, e ninguém é mandado no lugar.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from http.client import HTTPResponse
from pathlib import Path
from urllib.parse import urlsplit

from busca_agy import BuscaAgy, BuscaFalhou
from busca_tavily import Achado, _limpar, _serve

from sentinela.config import Limites
from sentinela.enderecos import Alvo
from sentinela.leitura import LeitorSeguro, PaginaRecusada

NOSSO_NOME = "sentinela"
# O ScamAdviser monta a nota no navegador. O texto que chega a um programa era igual para uma loja boa e uma da lista do Procon-SP.
SEM_TEXTO_UTIL = re.compile(r"(?:^|\.)(?:scamadviser\.com|youtube\.com|instagram\.com|facebook\.com|tiktok\.com)$")
LADO, PEDACOS = 350, 5  # letras em volta de cada menção à loja, e quantas menções
MUITAS_LOJAS = 10  # endereços diferentes numa página: é uma lista, e não a história de uma loja
ENDERECO = re.compile(r"\b(?:www\.)?((?:[a-z0-9-]+\.)+(?:com|net|shop|store|online|site)(?:\.br)?)\b", re.IGNORECASE)


class LeitorDeRegras(LeitorSeguro):
    """Site sem robots.txt não proíbe nada. Com erro no servidor não se sabe, e a página fica fechada (RFC 9309, 2.3.1)."""

    def _interpretar(self, resposta: HTTPResponse):
        if resposta.status in (404, 410):
            raise PaginaRecusada("sem_regras")
        return super()._interpretar(resposta)


class LeitorDePaginas(LeitorSeguro):
    """Pergunta se pode entrar antes de cada pedido, também quando uma página manda para outra."""

    def __init__(self, pode: Callable[[str], bool], hoje: Callable[[], date]):
        super().__init__(Limites(), hoje=hoje)
        self._pode = pode

    def _pedir(self, alvo: Alvo, ip: str):
        if not self._pode(alvo.url):
            raise PaginaRecusada("fechada")
        return super()._pedir(alvo, ip)


def regras(robots: str) -> list[tuple[int, bool, re.Pattern]]:
    """O que o robots.txt diz ao nosso programa ou, se não fala dele, a todos."""
    grupos: dict[str, list] = {}
    agentes: list[str] = []
    comecou = False
    for linha in robots.splitlines():
        campo, _, valor = (p.strip() for p in linha.partition("#")[0].partition(":"))
        if campo.lower() == "user-agent":
            agentes = [valor.lower()] if comecou else [*agentes, valor.lower()]
            comecou = False
            grupos.setdefault(valor.lower(), [])
        elif campo.lower() in ("allow", "disallow"):
            comecou = True
            if valor:
                fim = "$" if valor.endswith("$") else ""
                padrao = re.compile(".*".join(map(re.escape, valor.removesuffix("$").split("*"))) + fim)
                for agente in agentes:
                    grupos[agente].append((len(valor), campo.lower() == "allow", padrao))
    return grupos.get(NOSSO_NOME, grupos.get("*", []))


def permite(ditas: list[tuple[int, bool, re.Pattern]], caminho: str) -> bool:
    """Vale a regra mais comprida. No empate, a que deixa."""
    return max(((n, sim) for n, sim, padrao in ditas if padrao.match(caminho)), default=(0, True))[1]


def mencao(loja: str) -> re.Pattern:
    """`petz.com` dentro de `petz.com.br`, ou de `outra-petz.com`, não conta."""
    return re.compile(rf"(?<![\w-]){'[._-]'.join(map(re.escape, loja.split('.')))}(?![\w-]|\.\w)", re.IGNORECASE)


def e_da_loja(loja: str, host: str) -> bool:
    """O site da loja, um pedaço dele, ou o site maior de que ela é um pedaço."""
    return host == loja or host.endswith(f".{loja}") or loja.endswith(f".{host.removeprefix('www.')}")


def recortar(loja: str, titulo: str, texto: str) -> str:
    """O que está em volta de cada menção à loja. Se só o título ou o endereço da página fala dela, o começo do texto."""
    faixas: list[list[int]] = []
    for m in mencao(loja).finditer(texto):
        inicio, fim = max(0, m.start() - LADO), min(len(texto), m.end() + LADO)
        if faixas and inicio <= faixas[-1][1]:
            faixas[-1][1] = fim
        elif len(faixas) < PEDACOS:
            faixas.append([inicio, fim])
    return " [...] ".join(texto[i:f] for i, f in faixas or [[0, 3 * LADO]])


def e_lista(texto: str) -> bool:
    return len({e.lower() for e in ENDERECO.findall(texto)}) >= MUITAS_LOJAS


@dataclass
class BuscaAberta:
    guardadas: Path  # o que cada loja teve de resultado: repetir não gasta cota, e a prova pode ser refeita com as mesmas páginas
    hoje: Callable[[], date] = date.today
    apontar: BuscaAgy = field(default_factory=lambda: BuscaAgy(quantos=10))
    _regras: dict = field(default_factory=dict, repr=False)
    gastos: int = 0

    def sobre(self, loja: str, consultas: tuple[str, ...], *, listas: bool = True) -> list[Achado]:
        """As páginas abertas que falam da loja. `listas=False` esconde as que só repetem uma lista de sites a evitar, para medir o resto."""
        guardada = self.guardadas / f"{loja}.json"
        if guardada.exists():
            lidas = json.loads(guardada.read_text(encoding="utf-8"))
        else:
            enderecos = [r.url for c in consultas for r in self._apontar(c)]
            lidas = [p for u in dict.fromkeys(enderecos) if (p := self._abrir(loja, u))]
            self.guardadas.mkdir(parents=True, exist_ok=True)
            guardada.write_text(json.dumps(lidas, ensure_ascii=False), encoding="utf-8")
        return [Achado(p["url"], p["title"], p["content"]) for p in lidas if listas or not p["lista"]]

    def _apontar(self, consulta: str) -> list:
        """Busca fora do ar não é loja sem queixa: na segunda falha, o erro sobe."""
        try:
            return self.apontar.buscar(consulta, self.hoje()).resultados
        except BuscaFalhou:
            return self.apontar.buscar(consulta, self.hoje()).resultados

    def _abrir(self, loja: str, url: str) -> dict | None:
        try:
            pagina = LeitorDePaginas(lambda u: self._entra(loja, u), self.hoje).ler(url)
        except PaginaRecusada:
            return None
        limpa = _limpar({"url": pagina.url, "title": pagina.titulo, "content": recortar(loja, pagina.titulo, pagina.texto)})
        return limpa | {"lista": e_lista(pagina.texto)}

    def _entra(self, loja: str, url: str) -> bool:
        """O site da loja não é aberto, nem para perguntar se pode."""
        host = urlsplit(url).hostname or ""
        return _serve(url) and not e_da_loja(loja, host) and not SEM_TEXTO_UTIL.search(host) and self.pode(url)

    def pode(self, url: str) -> bool:
        partes = urlsplit(url)
        casa = f"{partes.scheme}://{partes.netloc}"
        if casa not in self._regras:
            try:
                self._regras[casa] = regras(LeitorDeRegras(Limites(), hoje=self.hoje).ler(f"{casa}/robots.txt").texto)
            except PaginaRecusada as recusa:
                self._regras[casa] = [] if recusa.motivo == "sem_regras" else None
        ditas = self._regras[casa]
        return ditas is not None and permite(ditas, (partes.path or "/") + (f"?{partes.query}" if partes.query else ""))
