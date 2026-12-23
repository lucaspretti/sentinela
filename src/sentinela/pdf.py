"""De PDF para texto, sem abrir o arquivo dentro do processo principal.

O que não faz: ler documento escaneado, que é só imagem, nem remontar tabelas. Uma tabela vira
linhas soltas, sem o nome das colunas.
"""

from __future__ import annotations

import json
import re
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date

from .config import Limites
from .pdf_isolado import SEM_MEMORIA
from .texto import QUEBRA_DE_PAGINA, arrumar

MOTIVOS = {"pdf_protegido", "pdf_cifra_moderna", "pdf_grande", "pdf_ilegivel"}
# Quem encerrou o processo: o limite de tempo ou o sistema, sem memória. Outro sinal é defeito.
SINAIS = {-signal.SIGXCPU: "pdf_demorado", -signal.SIGKILL: "pdf_pesado"}
# Títulos que o programa de escritório põe sozinho e não dizem nada a quem lê.
_TITULO_VAZIO = re.compile(r"microsoft|untitled|sem t[ií]tulo|\.(?:docx?|pdf|indd|xlsx?|pptx?|cdr|odt)\b", re.I)


class PdfRecusado(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True)
class TextoDePdf:
    titulo: str
    texto: str = field(repr=False)
    criado_em: date | None
    paginas_perdidas: int


def extrair_pdf(corpo: bytes, limites: Limites) -> TextoDePdf:
    contados = (limites.segundos_por_pdf, limites.megabytes_por_pdf, limites.paginas_por_pdf, limites.letras_por_pdf)
    try:
        processo = subprocess.run(
            [sys.executable, "-I", "-m", "sentinela.pdf_isolado", *map(str, contados)],
            input=corpo,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # avisos podem trazer pedaços do arquivo
            timeout=limites.segundos_por_pdf + 5,  # o limite de cima conta só o uso do processador
            env={},  # as chaves dos fornecedores ficam em variáveis de ambiente, e não vão junto
            cwd="/",
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise PdfRecusado("pdf_demorado") from None
    if processo.returncode == SEM_MEMORIA:
        raise PdfRecusado("pdf_pesado")
    if processo.returncode < 0:
        raise PdfRecusado(SINAIS.get(processo.returncode, "pdf_ilegivel"))
    try:
        resultado = json.loads(processo.stdout)
        if "erro" in resultado:
            raise PdfRecusado(resultado["erro"] if resultado["erro"] in MOTIVOS else "pdf_ilegivel")
        paginas = [arrumar(p) for p in resultado["paginas"]]
        titulo = " ".join(arrumar(resultado["titulo"]).split())
        criado_em = date.fromisoformat(resultado["criado_em"]) if resultado["criado_em"] else None
        perdidas = int(resultado["perdidas"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise PdfRecusado("pdf_ilegivel") from None
    if not any(paginas):  # sem texto e sem erro, é documento escaneado
        raise PdfRecusado("pdf_ilegivel" if perdidas else "pdf_sem_texto")
    titulo = "" if _TITULO_VAZIO.search(titulo) else titulo
    return TextoDePdf(titulo, f"\n{QUEBRA_DE_PAGINA}\n".join(paginas), criado_em, perdidas)
