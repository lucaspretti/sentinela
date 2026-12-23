"""Lê um PDF num processo à parte. Quem chama é `pdf.py`; ninguém mais importa este arquivo.

Um PDF pode ser feito para travar o programa ou encher a memória. Aqui isso derruba só este
processo, que nasce sem as chaves do projeto e tem tempo, memória e páginas contados. O PDF entra
pela entrada padrão e o resultado sai em JSON.
"""

from __future__ import annotations

import io
import json
import logging
import os
import resource
import sys
import threading
import time

SEM_MEMORIA = 77  # código de saída
MAX_TITULO = 1_000  # o resto do texto já é contado em letras

# Pedidos ao sistema que ler um PDF nunca precisa fazer.
_PROIBIDO = ("socket.", "subprocess.", "os.exec", "os.fork", "os.posix_spawn", "os.spawn", "os.system", "ctypes.")
_ESCREVE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def _memoria_usada() -> int:
    """O máximo que este processo já ocupou, em bytes."""
    if sys.platform == "linux":  # aqui `ru_maxrss` começa com a marca de quem criou o processo
        with open("/proc/self/status", encoding="ascii") as estado:
            return next(int(linha.split()[1]) * 1024 for linha in estado if linha.startswith("VmHWM"))
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def limitar(segundos: int, megabytes: int) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (segundos, segundos + 1))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    teto = megabytes * 2**20
    if sys.platform == "linux":  # segura até um pedido único e gigante; o macOS não oferece isto
        enderecos = max(teto * 2, 2**30)  # o Python sozinho já reserva muito mais do que usa
        resource.setrlimit(resource.RLIMIT_AS, (enderecos, enderecos))

    def vigiar() -> None:
        while _memoria_usada() < teto:
            time.sleep(0.02)
        os._exit(SEM_MEMORIA)

    threading.Thread(target=vigiar, daemon=True).start()


def trancar() -> None:
    """Recusa rede, outros programas e arquivos que não sejam do próprio Python.

    Não segura código malicioso rodando aqui dentro, e a `pypdf` não roda o que vem no PDF. Serve
    para que um defeito dela não vire leitura de arquivo nem conexão.
    """
    raizes = tuple(os.path.join(p, "") for p in {*sys.path, sys.prefix, sys.base_prefix} if p)

    def porteiro(evento: str, argumentos: tuple) -> None:
        if evento.startswith(_PROIBIDO):
            raise PermissionError(evento)
        if evento == "open":
            caminho, modo, sinais = argumentos
            escreve = set(modo or "") & set("wax+") or (sinais or 0) & _ESCREVE
            de_leitura = caminho == "/proc/self/status" or os.path.abspath(str(caminho)).startswith(raizes)
            if escreve or not de_leitura:
                raise PermissionError(evento)

    sys.addaudithook(porteiro)


class _Avisos(logging.Handler):
    """Conta os avisos da `pypdf`. O texto deles não sai daqui: pode trazer pedaços do arquivo."""

    quantos = 0

    def emit(self, record: logging.LogRecord) -> None:
        self.quantos += 1


def ler(corpo: bytes, max_paginas: int, max_letras: int) -> dict:
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    try:
        documento = PdfReader(io.BytesIO(corpo))
        if documento.is_encrypted and not documento.decrypt(""):
            return {"erro": "pdf_protegido"}
        if len(documento.pages) > max_paginas:
            return {"erro": "pdf_grande"}
    except DependencyError:  # cifra que pediria mais uma biblioteca
        return {"erro": "pdf_cifra_moderna"}

    avisos = _Avisos()
    logging.getLogger("pypdf").addHandler(avisos)
    paginas: list[str] = []
    letras = perdidas = 0
    for pagina in documento.pages:
        avisos.quantos = 0
        try:
            texto = pagina.extract_text()
        except MemoryError:
            raise
        except Exception:  # uma página estragada não impede as outras
            texto, avisos.quantos = "", 1
        perdidas += not texto.strip() and avisos.quantos > 0  # vazia com aviso é página perdida, não em branco
        letras += len(texto)
        if letras > max_letras:
            return {"erro": "pdf_grande"}
        paginas.append(texto)
    return {"paginas": paginas, "perdidas": perdidas, **_ficha(documento)}


def _ficha(documento) -> dict:
    """Título e data em que o arquivo foi criado, se o documento trouxer."""
    try:
        ficha = documento.metadata
        criado = ficha.creation_date if ficha else None
        return {"titulo": str(ficha.title or "")[:MAX_TITULO] if ficha else "", "criado_em": criado and criado.date().isoformat()}
    except Exception:
        return {"titulo": "", "criado_em": None}


def principal() -> None:
    segundos, megabytes, max_paginas, max_letras = map(int, sys.argv[1:])
    limitar(segundos, megabytes)
    try:
        corpo = sys.stdin.buffer.read()
        import pypdf  # noqa: F401  antes de trancar, para o grosso já estar carregado

        trancar()
        resultado = ler(corpo, max_paginas, max_letras)
    except MemoryError:
        os._exit(SEM_MEMORIA)
    except Exception:  # a mensagem pode trazer pedaços do arquivo
        resultado = {"erro": "pdf_ilegivel"}
    sys.stdout.write(json.dumps(resultado))
    sys.stdout.flush()


if __name__ == "__main__":
    principal()
