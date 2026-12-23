"""Abre uma página pública e devolve o texto. Não executa nada e não entra na rede interna.

A cada endereço, inclusive depois de um redirecionamento: conferir, resolver o nome uma vez,
aprovar os IPs e conectar no IP aprovado. O nome não é resolvido de novo na conexão, porque a
segunda resposta poderia ser outra.
"""

from __future__ import annotations

import http.client
import socket
import ssl
import threading
from collections.abc import Callable
from datetime import date
from urllib.parse import urljoin

from .config import Limites
from .enderecos import Alvo, EnderecoRecusado, Resolvedor, analisar, ips_aprovados
from .texto import extrair
from .tipos import Pagina

TIPOS_ACEITOS = {"text/html", "application/xhtml+xml", "text/plain"}
# O formato usual de robô que se identifica. O Planalto derruba a conexão sem o "Mozilla/5.0".
AGENTE = "Mozilla/5.0 (compatible; Sentinela/0.1)"

Conector = Callable[[str, int, float], socket.socket]


class PaginaRecusada(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def _resolver(host: str, porta: int) -> list[str]:
    return [str(r[4][0]) for r in socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM)]


def _conectar(ip: str, porta: int, prazo: float) -> socket.socket:
    return socket.create_connection((ip, porta), prazo)


class LeitorSeguro:
    def __init__(
        self,
        limites: Limites,
        *,
        resolver: Resolvedor = _resolver,
        conectar: Conector = _conectar,
        hoje: Callable[[], date],
    ):
        self._limites = limites
        self._resolver = resolver
        self._conectar = conectar
        self._hoje = hoje
        self._tls = ssl.create_default_context()
        self.bytes_lidos = 0

    def ler(self, url: str) -> Pagina:
        try:
            for _ in range(self._limites.redirecionamentos + 1):
                alvo = analisar(url)
                proximo, pagina = self._pedir(alvo, ips_aprovados(alvo, self._resolver)[0])
                if pagina:
                    return pagina
                url = urljoin(alvo.url, proximo)
        except EnderecoRecusado as erro:
            raise PaginaRecusada(erro.motivo) from None
        raise PaginaRecusada("redirecionamentos_demais")

    def _pedir(self, alvo: Alvo, ip: str) -> tuple[str, Pagina | None]:
        prazo = self._limites.segundos_por_pagina
        conexao: socket.socket | None = None
        esgotou = threading.Event()

        def cortar() -> None:
            # O prazo por leitura não basta: um servidor que manda um byte por vez o renova.
            esgotou.set()
            if conexao:
                try:
                    conexao.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        relogio = threading.Timer(prazo, cortar)
        relogio.daemon = True
        relogio.start()
        try:
            conexao = self._conectar(ip, alvo.porta, prazo)
            if alvo.esquema == "https":
                conexao = self._tls.wrap_socket(conexao, server_hostname=alvo.host, do_handshake_on_connect=False)
                conexao.do_handshake()
            resultado = self._conversar(alvo, conexao)
            if esgotou.is_set():  # cortada no meio, a página parece completa
                raise PaginaRecusada("tempo_esgotado")
            return resultado
        except ssl.SSLError:
            raise PaginaRecusada("certificado_recusado" if not esgotou.is_set() else "tempo_esgotado") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise PaginaRecusada("tempo_esgotado" if esgotou.is_set() else "conexao_falhou") from None
        finally:
            relogio.cancel()
            if conexao:
                conexao.close()

    def _conversar(self, alvo: Alvo, conexao: socket.socket) -> tuple[str, Pagina | None]:
        http_ = http.client.HTTPConnection(alvo.host, alvo.porta)
        http_.sock = conexao  # já aberta no IP aprovado; o http.client não conecta sozinho
        http_.request(
            "GET",
            alvo.pedido,
            headers={
                "Host": alvo.host,
                "User-Agent": AGENTE,
                "Accept": "text/html, text/plain;q=0.8",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        with http_.getresponse() as resposta:  # fecha a conexão também quando a página é recusada
            return self._interpretar(alvo, resposta)

    def _interpretar(self, alvo: Alvo, resposta: http.client.HTTPResponse) -> tuple[str, Pagina | None]:
        if resposta.status in (301, 302, 303, 307, 308):
            destino = resposta.getheader("Location")
            if not destino:
                raise PaginaRecusada("redirecionamento_vazio")
            return destino, None
        if resposta.status != 200:
            raise PaginaRecusada("pagina_indisponivel")
        if resposta.headers.get_content_type() not in TIPOS_ACEITOS:
            raise PaginaRecusada("tipo_nao_aceito")
        if resposta.getheader("Content-Encoding", "identity").strip().lower() != "identity":
            raise PaginaRecusada("conteudo_comprimido")
        corpo = self._corpo(resposta)
        titulo, texto, publicada_em = extrair(
            corpo, resposta.headers.get_content_charset(), html=resposta.headers.get_content_type() != "text/plain"
        )
        return "", Pagina(alvo.url, titulo or alvo.host, texto, publicada_em, self._hoje())

    def _corpo(self, resposta: http.client.HTTPResponse) -> bytes:
        limite = self._limites.bytes_por_pagina
        if resposta.length is not None and resposta.length > limite:
            raise PaginaRecusada("pagina_grande")
        corpo = resposta.read(limite + 1)
        self.bytes_lidos = len(corpo)
        if len(corpo) > limite:
            raise PaginaRecusada("pagina_grande")
        if resposta.length:  # faltou parte do que o servidor anunciou
            raise PaginaRecusada("conexao_falhou")
        if b"\x00" in corpo[:4096] or corpo.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04", b"%PDF")):
            raise PaginaRecusada("conteudo_binario")
        return corpo
