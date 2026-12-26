"""Um servidor local no lugar da internet. Anota cada tentativa de conexão."""

from __future__ import annotations

import http.server
import socket
import threading
import time

from pecas import HOJE

from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro

HTML = {"Content-Type": "text/html; charset=utf-8"}


class Rede:
    """`nomes` faz o papel do DNS; `paginas`, o dos sites: "host/caminho" → (estado, cabeçalhos, corpo).

    `demora` é entre um byte e outro; `espera`, antes de começar a responder.
    """

    def __init__(self, nomes, paginas=None, demora=0.0, espera=0.0):
        self.nomes = nomes
        self.tentativas: list[str] = []
        self.pedidos: list[dict] = []
        rede = self

        class Pedido(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                rede.pedidos.append(dict(self.headers))
                time.sleep(espera)
                estado, cabecalhos, corpo = (paginas or {})[self.headers["Host"] + self.path]
                self.send_response(estado)
                for nome, valor in cabecalhos.items():
                    self.send_header(nome, valor)
                self.end_headers()
                try:
                    if demora:
                        for byte in corpo:
                            self.wfile.write(bytes([byte]))
                            self.wfile.flush()
                            time.sleep(demora)
                    else:
                        self.wfile.write(corpo)
                except OSError:
                    pass  # o leitor desligou no meio, como devia

            def log_message(self, *_):
                pass

        self._servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        self._servidor.daemon_threads = True
        threading.Thread(target=self._servidor.serve_forever, args=(0.01,), daemon=True).start()

    def resolver(self, host, porta):
        """Como o DNS de verdade: um IP escrito direto, em qualquer notação, responde por si."""
        try:
            return [socket.inet_ntoa(socket.inet_aton(host))]
        except OSError:
            return ["127.0.0.1"] if host == "localhost" else self.nomes[host]

    def conectar(self, ip, porta, prazo):
        self.tentativas.append(ip)
        return socket.create_connection(self._servidor.server_address, prazo)

    def leitor(self, **limites):
        return LeitorSeguro(Limites(**limites), resolver=self.resolver, conectar=self.conectar, hoje=HOJE.date)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._servidor.shutdown()
        self._servidor.server_close()
