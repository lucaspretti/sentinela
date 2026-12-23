"""Monta PDFs pequenos, com texto de verdade, sem depender de outro programa."""

from __future__ import annotations

import io

from pypdf import PdfReader, PdfWriter


def montar(objetos: list[bytes], ficha: str = "") -> bytes:
    """Um PDF a partir dos objetos numerados. O primeiro é o catálogo."""
    corpo = bytearray(b"%PDF-1.7\n")
    posicoes = []
    for n, objeto in enumerate(objetos, 1):
        posicoes.append(len(corpo))
        corpo += b"%d 0 obj\n%s\nendobj\n" % (n, objeto)
    inicio = len(corpo)
    corpo += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    corpo += b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    corpo += b"trailer\n<< /Size %d /Root 1 0 R %s >>\nstartxref\n%d\n%%%%EOF" % (
        len(objetos) + 1, ficha.encode(), inicio,
    )  # fmt: skip
    return bytes(corpo)


def fluxo(conteudo: bytes, extra: bytes = b"") -> bytes:
    return b"<< /Length %d %s >>\nstream\n%s\nendstream" % (len(conteudo), extra, conteudo)


def fazer_pdf(*paginas: str, titulo: str = "", criado: str = "") -> bytes:
    """Cada texto é uma página; cada linha do texto, uma linha do PDF."""
    objetos = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    filhos = []
    for texto in paginas:
        linhas = "".join(
            f"({linha.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')}) Tj T* "
            for linha in texto.split("\n")
        )
        objetos.append(fluxo(f"BT /F1 12 Tf 14 TL 50 750 Td {linhas}ET".encode("cp1252")))
        objetos.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R"
            b" /Resources << /Font << /F1 3 0 R >> >> >>" % len(objetos)
        )
        filhos.append(b"%d 0 R" % len(objetos))
    objetos[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objetos[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(filhos), len(filhos))
    ficha = f"/Info << {f'/Title ({titulo})' if titulo else ''} {f'/CreationDate (D:{criado})' if criado else ''} >>"
    return montar(objetos, ficha)


def cifrar(pdf: bytes, senha: str) -> bytes:
    escritor = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    escritor.encrypt(user_password=senha, owner_password="dono", algorithm="RC4-128")
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue()


def interminavel() -> bytes:
    """Uma página com milhões de comandos de texto: legítima no formato, e lenta para qualquer leitor."""
    import zlib

    comandos = zlib.compress(b"BT /F1 12 Tf " + b"1 0 0 1 5 5 Tm (a) Tj " * 1_500_000 + b"ET")
    pagina = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 3 0 R >> >> >>"
    return montar(
        [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            fluxo(comandos, b"/Filter /FlateDecode"),
            pagina,
        ]
    )
