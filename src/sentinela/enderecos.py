"""O que o programa pode abrir e em que endereço pode confiar.

A regra que vale é a do IP: um nome público pode apontar para dentro. Por isso a conferência
devolve os IPs aprovados, e a conexão é feita neles, sem perguntar o nome de novo.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import SplitResult, quote, urlsplit, urlunsplit

# Finais reservados a órgãos públicos pela resolução CGI.br/RES/2008/008 e pela lista de
# categorias do Registro.br. Qualquer pessoa registra .com.br ou .org.br.
FINAIS_OFICIAIS = (".gov.br", ".jus.br", ".leg.br", ".mp.br", ".def.br", ".mil.br")

# A Meta proíbe programa de coletar o que está nestes sites, mesmo com alguém logado. O oEmbed dela só serve para exibir o post (#73):
# https://developers.facebook.com/docs/development/terms-and-policies/automated-data-collection/
PROIBEM_PROGRAMAS = ("instagram.com", "facebook.com", "fb.watch", "threads.com", "threads.net")

_PORTAS = {"http": 80, "https": 443}
_NOME = re.compile(r"(?=.{4,253}$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]*[a-z0-9])?")
_INTERNOS = (".local", ".localhost", ".internal", ".lan", ".home.arpa")
_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"“”]+", re.I)
_IPV6_PUBLICO = ipaddress.ip_network("2000::/3")

Resolvedor = Callable[[str, int], Sequence[str]]


class EnderecoRecusado(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True)
class Alvo:
    url: str
    esquema: str
    host: str
    porta: int
    pedido: str  # caminho e consulta, como vão na primeira linha do HTTP


def analisar(url: str) -> Alvo:
    """Lê o endereço por inteiro e recusa o que tiver mais de uma leitura."""
    if len(url) > 2_000 or re.search(r"[\x00-\x20\x7f\\]", url):
        raise EnderecoRecusado("endereco_malformado")
    try:
        partes = urlsplit(url)
        porta = partes.port
    except ValueError:
        raise EnderecoRecusado("endereco_malformado") from None
    esquema = partes.scheme.lower()
    if esquema not in _PORTAS:
        raise EnderecoRecusado("esquema_nao_aceito")
    if partes.username is not None or partes.password is not None:
        raise EnderecoRecusado("endereco_com_usuario")
    if porta not in (None, _PORTAS[esquema]):
        raise EnderecoRecusado("porta_nao_aceita")
    host = _host(partes)
    caminho = quote(partes.path or "/", safe="/%:@!$&'()*+,;=~-._")
    consulta = quote(partes.query, safe="/%:@!$&'()*+,;=~-._?")
    pedido = f"{caminho}?{consulta}" if consulta else caminho
    return Alvo(urlunsplit((esquema, host, caminho, consulta, "")), esquema, host, _PORTAS[esquema], pedido)


def _host(partes: SplitResult) -> str:
    try:
        host = (partes.hostname or "").encode("idna").decode("ascii").lower().removesuffix(".")
    except UnicodeError:
        raise EnderecoRecusado("endereco_malformado") from None
    # Um site público tem nome. IP escrito direto, em qualquer notação, não passa daqui.
    if not _NOME.fullmatch(host):
        raise EnderecoRecusado("endereco_sem_nome")
    if host.endswith(_INTERNOS):
        raise EnderecoRecusado("endereco_interno")
    return host


def ip_publico(texto: str) -> bool:
    """`is_global` sozinho não basta: aceita multicast, NAT64 e IPv4 embutido em IPv6."""
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return False
    if ip.version == 6 and ip not in _IPV6_PUBLICO:
        return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def ips_aprovados(alvo: Alvo, resolver: Resolvedor) -> tuple[str, ...]:
    """Todos os IPs do nome precisam ser públicos. Um interno no meio recusa o endereço."""
    try:
        ips = tuple(dict.fromkeys(resolver(alvo.host, alvo.porta)))
    except OSError:
        raise EnderecoRecusado("nome_nao_encontrado") from None
    if not ips:
        raise EnderecoRecusado("nome_nao_encontrado")
    if not all(map(ip_publico, ips)):
        raise EnderecoRecusado("endereco_interno")
    return ips


def host_de(url: str) -> str:
    return analisar(url).host


def proibe_programas(host: str) -> bool:
    return any(host == site or host.endswith(f".{site}") for site in PROIBEM_PROGRAMAS)


def orgao_oficial(url: str) -> bool:
    try:
        alvo = analisar(url)
    except EnderecoRecusado:
        return False
    return alvo.esquema == "https" and alvo.host.endswith(FINAIS_OFICIAIS)


def separar_links(texto: str) -> tuple[str, list[str]]:
    """Troca cada link por uma marca, para o modelo não receber endereço nenhum."""
    links: list[str] = []

    def trocar(achado: re.Match[str]) -> str:
        cru = achado[0]
        link = cru.rstrip(".,;:!?)]}'*_~»")
        links.append(link if link.lower().startswith("http") else f"https://{link}")
        return f"[link {len(links)}]{cru[len(link):]}"

    return _LINK.sub(trocar, texto), links
