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
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urljoin

from .config import Limites
from .enderecos import Alvo, EnderecoRecusado, Resolvedor, analisar, ips_aprovados, proibe_programas
from .pdf import PdfRecusado, extrair_pdf
from .texto import UTF16, dia_do_endereco, extrair
from .tipos import Pagina

TIPOS_SEM_MARCAS = {"text/plain", "application/json"}
TIPOS_DE_TEXTO = {"text/html", "application/xhtml+xml"} | TIPOS_SEM_MARCAS
TIPOS_DE_PDF = {"application/pdf", "application/x-pdf"}
TIPO_GENERICO = "application/octet-stream"  # muito site manda PDF assim; só passa se for mesmo
# O formato usual de robô que se identifica. O Planalto derruba a conexão sem o "Mozilla/5.0".
AGENTE = "Mozilla/5.0 (compatible; Sentinela/0.1)"

Conector = Callable[[str, int, float], socket.socket]


class PaginaRecusada(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True)
class _Corpo:
    """O que veio do site, antes de virar texto."""

    tipo: str
    conjunto: str | None
    corpo: bytes = field(repr=False)

    @property
    def pdf(self) -> bool:
        return self.tipo not in TIPOS_DE_TEXTO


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
        self._um_pdf = threading.Lock()  # cada PDF pode usar 512 MB: páginas abrem juntas, e PDF é lido um por vez
        self.bytes_lidos = 0

    def ler(self, url: str) -> Pagina:
        try:
            for _ in range(self._limites.redirecionamentos + 1):
                alvo = analisar(url)
                if proibe_programas(alvo.host):
                    raise PaginaRecusada("site_proibe_programas")
                resposta = self._pedir(alvo, ips_aprovados(alvo, self._resolver)[0])
                if isinstance(resposta, _Corpo):
                    return self._pagina(alvo, resposta)  # com a conexão já fechada
                url = urljoin(alvo.url, resposta)
        except EnderecoRecusado as erro:
            raise PaginaRecusada(erro.motivo) from None
        raise PaginaRecusada("redirecionamentos_demais")

    def _pagina(self, alvo: Alvo, recebido: _Corpo) -> Pagina:
        if recebido.pdf:
            try:
                with self._um_pdf:
                    p = extrair_pdf(recebido.corpo, self._limites)
            except PdfRecusado as erro:
                raise PaginaRecusada(erro.motivo) from None
            return Pagina(
                alvo.url, p.titulo or alvo.host, p.texto, None, self._hoje(), p.criado_em, p.paginas_perdidas
            )
        hoje = self._hoje()
        titulo, texto, publicada_em = extrair(
            recebido.corpo,
            recebido.conjunto,
            html=recebido.tipo not in TIPOS_SEM_MARCAS,
            do_endereco=dia_do_endereco(alvo.url, ate=hoje),
        )
        return Pagina(alvo.url, titulo or alvo.host, texto, publicada_em, hoje)

    def _pedir(self, alvo: Alvo, ip: str) -> str | _Corpo:
        """O corpo da página, ou o endereço para onde ela manda ir."""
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
            # Um site mudo não pode gastar o prazo inteiro: as outras páginas esperam por ele.
            conexao = self._conectar(ip, alvo.porta, min(prazo, self._limites.segundos_para_conectar))
            if alvo.esquema == "https":
                conexao = self._tls.wrap_socket(conexao, server_hostname=alvo.host, do_handshake_on_connect=False)
                conexao.do_handshake()
            conexao.settimeout(prazo)  # atendeu: agora vale o prazo da página
            resultado = self._conversar(alvo, conexao)
            if esgotou.is_set():  # cortada no meio, a página parece completa
                raise PaginaRecusada("tempo_esgotado")
            return resultado
        except PaginaRecusada:
            if esgotou.is_set():  # o corte por tempo deixa a página curta, e o motivo parece outro
                raise PaginaRecusada("tempo_esgotado") from None
            raise
        except ssl.SSLError:
            raise PaginaRecusada("certificado_recusado" if not esgotou.is_set() else "tempo_esgotado") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise PaginaRecusada("tempo_esgotado" if esgotou.is_set() else "conexao_falhou") from None
        finally:
            relogio.cancel()
            if conexao:
                conexao.close()

    def _conversar(self, alvo: Alvo, conexao: socket.socket) -> str | _Corpo:
        http_ = http.client.HTTPConnection(alvo.host, alvo.porta)
        http_.sock = conexao  # já aberta no IP aprovado; o http.client não conecta sozinho
        http_.request(
            "GET",
            alvo.pedido,
            headers={
                "Host": alvo.host,
                "User-Agent": AGENTE,
                "Accept": "text/html, application/pdf;q=0.9, text/plain;q=0.8",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        with http_.getresponse() as resposta:  # fecha a conexão também quando a página é recusada
            return self._interpretar(resposta)

    def _interpretar(self, resposta: http.client.HTTPResponse) -> str | _Corpo:
        if resposta.status in (301, 302, 303, 307, 308):
            destino = resposta.getheader("Location")
            if not destino:
                raise PaginaRecusada("redirecionamento_vazio")
            return destino
        if resposta.status != 200:
            raise PaginaRecusada("pagina_indisponivel")
        tipo = resposta.headers.get_content_type()
        if tipo not in TIPOS_DE_TEXTO | TIPOS_DE_PDF | {TIPO_GENERICO}:
            raise PaginaRecusada("tipo_nao_aceito")
        if resposta.getheader("Content-Encoding", "identity").strip().lower() != "identity":
            raise PaginaRecusada("conteudo_comprimido")
        return _Corpo(tipo, resposta.headers.get_content_charset(), self._corpo(resposta, tipo))

    def _corpo(self, resposta: http.client.HTTPResponse, tipo: str) -> bytes:
        pdf = tipo not in TIPOS_DE_TEXTO
        limite = self._limites.bytes_por_pdf if pdf else self._limites.bytes_por_pagina
        if resposta.length is not None and resposta.length > limite:
            raise PaginaRecusada("pagina_grande")
        comeco = resposta.read(5)
        self.bytes_lidos = len(comeco)
        if pdf and comeco != b"%PDF-":  # decide antes de baixar o resto
            raise PaginaRecusada("tipo_nao_aceito" if tipo == TIPO_GENERICO else "conteudo_trocado")
        corpo = comeco + resposta.read(limite + 1 - len(comeco))
        self.bytes_lidos = len(corpo)
        if len(corpo) > limite:
            raise PaginaRecusada("pagina_grande")
        if resposta.length:  # faltou parte do que o servidor anunciou
            raise PaginaRecusada("conexao_falhou")
        if pdf:
            return corpo
        if (b"\x00" in corpo[:4096] and not corpo.startswith(UTF16)) or corpo.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04", b"%PDF")):
            raise PaginaRecusada("conteudo_binario")
        return corpo
