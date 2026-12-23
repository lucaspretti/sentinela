import signal
import subprocess
import sys
import time
import zlib
from datetime import date, timedelta
from pathlib import Path

import pytest
from pdfs import cifrar, fazer_pdf, fluxo, interminavel, montar
from pecas import ALEGACAO, BOA, HOJE, PESSOA
from rede import HTML, Rede

from sentinela import pdf, trilha
from sentinela.config import Limites
from sentinela.leitura import PaginaRecusada
from sentinela.pdf import PdfRecusado, TextoDePdf, extrair_pdf
from sentinela.texto import cortar
from sentinela.tipos import Pagina

NOMES = {"publico.exemplo.gov.br": ["93.184.216.34"]}
URL = "http://publico.exemplo.gov.br/lei.pdf"
PDF = {"Content-Type": "application/pdf"}
LEI = "Art. 14. O voto é facultativo para os maiores de setenta anos."


def ler(corpo, cabecalhos=PDF, **limites):
    with Rede(NOMES, {URL.removeprefix("http://"): (200, cabecalhos, corpo)}) as rede:
        return rede.leitor(**limites).ler(URL)


def motivo(corpo, cabecalhos=PDF, **limites):
    with pytest.raises(PaginaRecusada) as erro:
        ler(corpo, cabecalhos, **limites)
    return erro.value.motivo


def test_le_texto_titulo_e_data_do_arquivo():
    p = ler(fazer_pdf("Primeira página.\nCom duas linhas, ação.", LEI, titulo="Lei de Teste", criado="20260506120000Z"))
    assert p.texto == f"Primeira página.\nCom duas linhas, ação.\n\f\n{LEI}"
    assert (p.titulo, p.criado_em, p.publicada_em) == ("Lei de Teste", date(2026, 5, 6), None)


@pytest.mark.parametrize("titulo", ["Microsoft Word - minuta v3.docx", "untitled", "lei_final2.pdf", ""])
def test_titulo_de_programa_nao_serve(titulo):
    assert ler(fazer_pdf(LEI, titulo=titulo)).titulo == "publico.exemplo.gov.br"


@pytest.mark.parametrize("tipo", ["application/x-pdf", "application/octet-stream", "application/pdf; qs=0.1"])
def test_outros_nomes_do_mesmo_tipo(tipo):
    assert ler(fazer_pdf(LEI), {"Content-Type": tipo}).texto == LEI


@pytest.mark.parametrize(
    ("corpo", "cabecalhos", "limites", "esperado"),
    [
        (b"MZ\x90\x00 programa", {"Content-Type": "application/octet-stream"}, {}, "tipo_nao_aceito"),
        (b"MZ\x90\x00 programa", PDF, {}, "conteudo_trocado"),
        (b"<html>erro", PDF, {}, "conteudo_trocado"),
        (fazer_pdf(LEI), HTML, {}, "conteudo_binario"),
        (b"%PDF-1.7 nada que preste", PDF, {}, "pdf_ilegivel"),
        (fazer_pdf(LEI)[:300], PDF, {}, "pdf_ilegivel"),
        (fazer_pdf(""), PDF, {}, "pdf_sem_texto"),
        (cifrar(fazer_pdf(LEI), "senha"), PDF, {}, "pdf_protegido"),
        (fazer_pdf(*["a"] * 6), PDF, {"paginas_por_pdf": 5}, "pdf_grande"),
        (fazer_pdf("a" * 60), PDF, {"letras_por_pdf": 50}, "pdf_grande"),
        (fazer_pdf(LEI), PDF, {"bytes_por_pdf": 100}, "pagina_grande"),
        (fazer_pdf(LEI), PDF, {"megabytes_por_pdf": 1}, "pdf_pesado"),
    ],
)
def test_recusa(corpo, cabecalhos, limites, esperado):
    assert motivo(corpo, cabecalhos, **limites) == esperado


def test_cifra_que_a_biblioteca_nao_abre_tem_motivo_proprio():
    """O documento não tem senha, mas abrir AES pediria mais uma dependência. Assim dá para contar quantos são."""
    assert motivo((Path(__file__).parent / "dados/cifra-aes.pdf").read_bytes()) == "pdf_cifra_moderna"


def test_memoria_de_quem_chama_nao_conta():
    """No Linux, o processo novo herda a marca de memória de quem o criou."""
    cheio = b"x" * (400 * 2**20)
    assert extrair_pdf(fazer_pdf(LEI), Limites(megabytes_por_pdf=300)).texto == LEI
    assert len(cheio) > 300 * 2**20


def test_titulo_gigante_nao_chega_inteiro_a_quem_chama(monkeypatch):
    vistos = []
    original = subprocess.run
    monkeypatch.setattr(pdf.subprocess, "run", lambda *a, **k: vistos.append(original(*a, **k)) or vistos[-1])
    extrair_pdf(fazer_pdf(LEI, titulo="t" * 3_000_000), Limites())
    assert len(vistos[0].stdout) < 5_000


@pytest.mark.parametrize(
    ("sinal", "esperado"),
    [(signal.SIGXCPU, "pdf_demorado"), (signal.SIGKILL, "pdf_pesado"), (signal.SIGSEGV, "pdf_ilegivel")],
)
def test_o_motivo_segue_o_sinal(monkeypatch, sinal, esperado):
    monkeypatch.setattr(pdf.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, -sinal, b""))
    with pytest.raises(PdfRecusado, match=esperado):
        extrair_pdf(b"%PDF-", Limites())


def test_senha_vazia_abre():
    """Muito documento público vem cifrado só para impedir edição."""
    assert ler(cifrar(fazer_pdf(LEI), "")).texto == LEI


def test_pdf_maior_que_o_limite_de_uma_pagina_comum():
    assert ler(fazer_pdf(LEI), bytes_por_pagina=100).texto == LEI


def test_pdf_interminavel_para_no_limite():
    inicio = time.monotonic()
    assert motivo(interminavel(), segundos_por_pdf=1) in ("pdf_demorado", "pdf_pesado")
    assert time.monotonic() - inicio < 8


def test_o_tempo_do_pdf_nao_conta_no_prazo_do_download(monkeypatch):
    def devagar(*argumentos):
        time.sleep(1.5)
        return TextoDePdf("", LEI, None, 0)

    monkeypatch.setattr("sentinela.leitura.extrair_pdf", devagar)
    assert ler(fazer_pdf(LEI), segundos_por_pagina=1).texto == LEI


# O isolamento


def test_o_processo_nasce_sem_as_chaves(monkeypatch):
    visto = {}

    def espiar(comando, **resto):
        visto.update(resto, comando=comando)
        return original(comando, **resto)

    original = subprocess.run
    monkeypatch.setenv("ANTHROPIC_API_KEY", "uma-chave-qualquer")
    monkeypatch.setattr(pdf.subprocess, "run", espiar)
    assert extrair_pdf(fazer_pdf(LEI), Limites()).texto == LEI
    assert visto["env"] == {} and "-I" in visto["comando"]


@pytest.mark.parametrize(
    "tentativa",
    [
        "open('/etc/hosts').read()",
        "open('/private/tmp/x' if sys.platform == 'darwin' else '/tmp/x', 'w')",
        "open(sys.prefix + '/novo', 'w')",
        "os.open('/etc/hosts', os.O_RDONLY)",
        "socket.create_connection(('127.0.0.1', 9))",
        "subprocess.run(['true'])",
        "os.system('true')",
        "os.fork()",
    ],
)
def test_depois_de_trancado_nao_le_grava_nem_conecta(tentativa):
    codigo = (
        "import os, socket, subprocess, sys\n"
        "from sentinela.pdf_isolado import trancar\n"
        "trancar()\n"
        f"try:\n    {tentativa}\n"
        "except PermissionError:\n    print('recusado')\n"
    )
    saida = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True, text=True, timeout=20)
    assert saida.stdout == "recusado\n", saida.stderr


@pytest.mark.parametrize("saida", [b"", b"[]", b'{"erro": "<script>"}', b'{"paginas": 1}', b'{"paginas": [1], "perdidas": 0, "titulo": "", "criado_em": null}'])
def test_saida_estranha_do_processo_vira_ilegivel(monkeypatch, saida):
    monkeypatch.setattr(pdf.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, saida))
    with pytest.raises(PdfRecusado, match="pdf_ilegivel"):
        extrair_pdf(b"%PDF-", Limites())


# No fluxo


def test_trecho_nao_atravessa_paginas():
    texto = "a" * 50 + "\n\f\n" + "b" * 50 + "\n\f\n\n\f\n" + "c" * 900
    cortes = cortar(texto, 300)
    assert "".join(texto[i:f] for i, f in cortes).replace("\f", "").replace("\n", "") == "a" * 50 + "b" * 50 + "c" * 900
    assert all(len(set(texto[i:f].split())) == 1 for i, f in cortes)


def checar_com_pdf(mundo, corpo, **mudancas):
    with Rede(NOMES, {URL.removeprefix("http://"): (200, PDF, corpo)}) as rede:
        mundo.leitor = rede.leitor(**mudancas)
        mundo.busca.resultados = [URL]
        return mundo.perguntar()


def test_a_resposta_diz_a_pagina(mundo):
    mundo.modelo.conclusoes = [{**BOA, "trechos": [3]}]
    r = checar_com_pdf(mundo, fazer_pdf("Capa", "Sumário", LEI, titulo="Lei de Teste"))
    assert f"Fonte: Lei de Teste, página 3:\n{URL}#page=3\n" in mundo.canal.textos[0]
    (trecho,) = [t for t in mundo.modelo.pedidos[0].trechos if t.numero == 3]
    assert (trecho.pagina, trecho.texto, trecho.url) == (3, LEI, URL)
    assert "[3] Lei de Teste, página 3" in trilha.seguir(mundo.banco, r.run_id)
    assert PESSOA not in trilha.seguir(mundo.banco, r.run_id)


def test_arquivo_criado_depois_da_data_nao_e_prova(mundo):
    """Um PDF criado depois da data de referência não existia nela, diga o que disser."""
    with Rede(NOMES, {URL.removeprefix("http://"): (200, PDF, fazer_pdf(LEI, criado="20261223100000Z"))}) as rede:
        mundo.leitor = rede.leitor()
        mundo.busca.resultados = [URL]
        r = mundo.perguntar(referencia=HOJE.date() - timedelta(days=1))
        assert r.estado == "sem_fonte" and "fonte_posterior" in mundo.registro.codigos(r.run_id)
        assert mundo.perguntar(referencia=HOJE.date()).estado == "respondida"


def test_pagina_que_nao_deu_para_ler_fica_registrada(mundo):
    """Uma página estragada não impede as outras, mas a falta dela não passa em silêncio."""
    estragada = fazer_pdf("Primeira", LEI, "Terceira").replace(b"(Primeira) Tj", b"(Primeira) T\xff [ <")
    inteira = extrair_pdf(estragada, Limites())
    assert LEI in inteira.texto
    mundo.leitor.paginas[URL] = Pagina(URL, "Lei", inteira.texto, None, HOJE.date(), None, 2)
    mundo.busca.resultados = [URL]
    r = mundo.perguntar()
    eventos = [li for t, li in mundo.registro.despejar() if t == "eventos" and li["codigo"] == "paginas_perdidas"]
    assert r.estado == "respondida" and [e["valor"] for e in eventos] == [2]


@pytest.mark.parametrize(
    ("conteudo", "extra", "esperado"),
    [
        (zlib.compress(b"\0" * 200_000_000, 9), b"/Filter /FlateDecode", "pdf_ilegivel"),  # a bomba dá erro
        (b"isto nunca foi comprimido", b"/Filter /FlateDecode", "pdf_ilegivel"),  # a pypdf só avisa e devolve vazio
        (b"0 0 9 9 re f", b"", "pdf_sem_texto"),  # só desenho, como num documento escaneado
    ],
    ids=["bomba", "corrompida", "so desenho"],
)
def test_pagina_quebrada_nao_se_confunde_com_escaneada(conteudo, extra, esperado):
    documento = montar(
        [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            fluxo(conteudo, extra),
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 9 9] /Contents 4 0 R /Resources << /Font << /F1 3 0 R >> >> >>",
        ]
    )
    with pytest.raises(PdfRecusado, match=esperado):
        extrair_pdf(documento, Limites())


def test_pdf_ruim_nao_derruba_a_checagem(mundo):
    r = checar_com_pdf(mundo, b"%PDF-1.7 lixo")
    assert r.estado == "sem_fonte" and "pdf_ilegivel" in mundo.registro.codigos(r.run_id)
    assert ALEGACAO in mundo.canal.textos[0]
