"""Várias páginas ao mesmo tempo, e tempo guardado para concluir (#99)."""

import random
import threading
import time
from contextlib import contextmanager
from dataclasses import replace

import pytest
from pecas import ALEGACAO, BOA, URL, LeitorFalso, Mundo, pagina
from rede import Rede

from sentinela import leitura, pdf, resposta
from sentinela.config import Limites
from sentinela.enderecos import host_de
from sentinela.leitura import PaginaRecusada
from sentinela.parada import Nivel

LIMITES = Limites(teto_diario=1_000_000)
TRES = [f"https://site{n}.exemplo.org/noticia" for n in range(3)]


class LeitorVigiado(LeitorFalso):
    """Anota quem estava aberto junto com quem. `segura` diz quem só abre quando o teste mandar."""

    def __init__(self, paginas, segura=(), demora=0.0):
        super().__init__(paginas)
        self.segura, self.soltar, self.pausa = set(segura), threading.Event(), demora
        self.abrindo: list[str] = []
        self.juntas: list[tuple[str, ...]] = []
        self._trava = threading.Lock()

    def ler(self, url):
        with self._trava:
            self.abrindo.append(url)
            self.juntas.append(tuple(self.abrindo))
        try:
            time.sleep(self.pausa)
            if url in self.segura:
                self.soltar.wait(10)
            return super().ler(url)
        finally:
            with self._trava:
                self.abrindo.remove(url)


def usar(mundo, paginas, **como):
    mundo.leitor = LeitorVigiado(paginas, **como)
    mundo.busca.resultados = [p.url for p in paginas]
    return mundo.leitor


@contextmanager
def travadas(leitor):
    try:
        yield
    finally:
        leitor.soltar.set()


def guardadas(mundo, run_id):
    """Os endereços que viraram fonte, na ordem em que os trechos foram numerados."""
    return list(dict.fromkeys(t.url for t in mundo.registro.trechos_da_execucao(run_id)))


def test_sites_diferentes_abrem_juntos(mundo):
    leitor = usar(mundo, [pagina(u) for u in TRES])
    encontro = threading.Barrier(3, timeout=5)  # só passa se as três leituras acontecerem ao mesmo tempo
    leitor.demora = encontro.wait
    r = mundo.perguntar()
    assert r.estado == "respondida" and guardadas(mundo, r.run_id) == TRES


@pytest.mark.parametrize("casa", ["https://www.exemplo.org/", "https://exemplo.org/"])
def test_nunca_duas_paginas_do_mesmo_site(mundo, casa):
    """Com ou sem o `www`, é o mesmo servidor atendendo."""
    leitor = usar(mundo, [pagina("https://exemplo.org/a"), pagina(TRES[0]), pagina(f"{casa}b"), pagina(f"{casa}c")], demora=0.02)
    mundo.perguntar()
    do_site = [[u for u in juntas if host_de(u) in {"exemplo.org", "www.exemplo.org"}] for juntas in leitor.juntas]
    assert max(map(len, do_site)) == 1 and len(leitor.abertas) == 4
    assert max(map(len, leitor.juntas)) == 2


def test_com_um_no_limite_volta_a_abrir_uma_de_cada_vez(mundo):
    mundo.limites = replace(LIMITES, paginas_ao_mesmo_tempo=1)
    leitor = usar(mundo, [pagina(u) for u in TRES], demora=0.01)
    mundo.perguntar()
    assert leitor.abertas == TRES and max(map(len, leitor.juntas)) == 1


def test_a_ordem_e_a_da_busca_e_nao_a_de_quem_abriu_antes(mundo):
    leitor = usar(mundo, [pagina(u) for u in TRES], segura=TRES[:1])

    def soltar_no_fim():
        while len(leitor.abertas) < 2:
            time.sleep(0.005)
        leitor.soltar.set()

    threading.Thread(target=soltar_no_fim, daemon=True).start()
    r = mundo.perguntar()
    assert leitor.abertas[-1] == TRES[0]
    assert guardadas(mundo, r.run_id) == TRES


def test_dois_enderecos_da_mesma_pagina_na_mesma_leva_contam_uma_vez(mundo):
    """O endereço curto só mostra para onde vai depois de aberto. A página é pedida duas vezes, e só uma vira fonte."""
    curto = "https://curto.exemplo.com/a"
    usar(mundo, [pagina(), pagina(TRES[0])])
    mundo.leitor.paginas[curto] = pagina()
    mundo.busca.resultados = [curto, URL, TRES[0]]
    r = mundo.perguntar()
    assert guardadas(mundo, r.run_id) == [URL, TRES[0]]
    assert mundo.registro.codigos(r.run_id).count("pagina_repetida") == 1


@pytest.mark.parametrize("semente", range(40))
def test_abrir_juntas_nao_muda_o_que_e_aberto_nem_o_que_vale(tmp_path, semente):
    """Listas sorteadas, com sites repetidos, fora do ar, que recusam e sem assunto: igual a abrir uma de cada vez."""
    sorte = random.Random(semente)
    enderecos = [f"https://s{sorte.randrange(9)}.exemplo.org/{n}" for n in range(sorte.randrange(1, 26))]
    paginas = {}
    for url in enderecos:
        jeito = sorte.choices(["boa", "conexao_falhou", "pagina_indisponivel", "numeros"], [6, 1, 2, 1])[0]
        boas = {"boa": pagina(url), "numeros": pagina(url, "1 2 3", titulo="")}
        paginas[url] = boas.get(jeito) or PaginaRecusada(jeito)
    buscas = [sorte.sample(enderecos, sorte.randrange(len(enderecos) + 1)) for _ in range(2)]

    def rodar(quantas):
        pasta = tmp_path / str(quantas)
        pasta.mkdir()
        mundo = Mundo(pasta)
        mundo.limites = replace(LIMITES, paginas_ao_mesmo_tempo=quantas)
        mundo.leitor.paginas = paginas
        mundo.modelo.entendimentos = [{"alegacoes": [{"texto": ALEGACAO, "consultas": ["uma", "duas"]}], "recusa": None}]
        fila = iter(buscas)
        mundo.busca.demora = lambda: setattr(mundo.busca, "resultados", next(fila))
        r = mundo.perguntar()
        visto = (r.estado, r.causa, guardadas(mundo, r.run_id), sorted(mundo.registro.codigos(r.run_id)), sorted(mundo.leitor.abertas))
        mundo.fechar()
        return visto

    assert rodar(6) == rodar(1)


# O tempo de concluir


def test_pagina_que_nao_chega_a_tempo_nao_tira_a_resposta(mundo):
    """A abertura levou uma checagem a 206 segundos (dev-14). No produto, a pessoa receberia só o aviso de falha."""
    mundo.limites = replace(LIMITES, segundos_por_mensagem=45)  # tudo fica para concluir: não se espera por mais nenhuma
    leitor = usar(mundo, [pagina(u) for u in TRES], segura=TRES[1:], demora=0.05)
    with travadas(leitor):
        r = mundo.perguntar()
        assert r.estado == "respondida" and "✅ Confirmado" in mundo.canal.textos[0]
        assert guardadas(mundo, r.run_id) == TRES[:1]
        assert mundo.registro.codigos(r.run_id) == ["largada", "largada", "hora_de_concluir"]
        assert sorted(leitor.abrindo) == TRES[1:]  # a resposta saiu sem esperar por elas


def test_enquanto_nenhuma_abriu_a_hora_de_concluir_espera(mundo):
    mundo.limites = replace(LIMITES, segundos_por_mensagem=45)
    usar(mundo, [pagina(u) for u in TRES[:1]], demora=0.05)
    assert mundo.perguntar().estado == "respondida"


def test_sem_nenhuma_pagina_a_tempo_nao_se_diz_que_faltou_fonte(mundo):
    mundo.limites = replace(LIMITES, segundos_por_mensagem=0)
    leitor = usar(mundo, [pagina(u) for u in TRES], segura=TRES)
    with travadas(leitor):
        r = mundo.perguntar()
    assert (r.estado, r.causa) == ("falha_tecnica", "tempo_esgotado")
    assert mundo.canal.textos == [resposta.FALHA]


def test_na_hora_de_concluir_nao_se_abre_nem_se_busca_mais(mundo):
    """A segunda página levaria a checagem aos 182 segundos e jogaria fora o que a primeira provou."""
    mundo.modelo.entendimentos = [{"alegacoes": [{"texto": ALEGACAO, "consultas": ["uma", "duas"]}], "recusa": None}]
    mundo.modelo.conclusoes = [{**BOA, "conclusao": "inconclusivo", "novas_consultas": ["três"]}]
    leitor = usar(mundo, [pagina(u) for u in TRES[:2]])
    leitor.demora = lambda: mundo.avancar(seconds=46)
    fila = iter([TRES[:1], TRES[1:2]])
    mundo.busca.demora = lambda: (mundo.avancar(seconds=45), setattr(mundo.busca, "resultados", next(fila)))
    r = mundo.perguntar()
    assert r.estado == "respondida" and leitor.abertas == TRES[:1]
    assert mundo.registro.versao_vigente(r.check_ids[0]).buscas == ("uma", "duas")
    assert mundo.registro.codigos(r.run_id) == ["hora_de_concluir"]


def test_a_parada_alcanca_a_leva_seguinte(mundo):
    """As páginas que já estavam abrindo terminam. Nenhuma outra abre, e nada é enviado."""
    leitor = usar(mundo, [pagina("https://exemplo.org/a"), pagina("https://exemplo.org/b")])
    leitor.demora = lambda: mundo.parada.parar(Nivel.TUDO, "ensaio")
    assert mundo.perguntar().estado == "parada"
    assert leitor.abertas == ["https://exemplo.org/a"] and mundo.canal.enviadas == []


def test_sem_nada_lido_vale_procurar_ate_o_fim(mundo):
    """Parar aos 135 segundos sem página nenhuma só trocaria uma resposta possível por um aviso de falha."""
    mundo.modelo.entendimentos = [{"alegacoes": [{"texto": ALEGACAO, "consultas": ["uma", "duas"]}], "recusa": None}]
    fila = iter([[], [URL]])
    mundo.busca.demora = lambda: (mundo.avancar(seconds=75), setattr(mundo.busca, "resultados", next(fila)))
    assert mundo.perguntar().estado == "respondida"


def test_pdf_e_lido_um_por_vez(monkeypatch):
    """Cada um pode usar 512 MB. Seis juntos derrubariam um servidor pequeno."""
    lendo, pico, trava = [], [], threading.Lock()

    def devagar(corpo, limites):
        with trava:
            lendo.append(1)
            pico.append(len(lendo))
        time.sleep(0.03)
        with trava:
            lendo.pop()
        return pdf.TextoDePdf("Lei", "Texto da lei.", None, 0)

    monkeypatch.setattr(leitura, "extrair_pdf", devagar)
    nomes = {f"s{n}.exemplo.gov.br": ["93.184.216.34"] for n in range(4)}
    arquivos = {f"{nome}/lei.pdf": (200, {"Content-Type": "application/pdf"}, b"%PDF-1.4") for nome in nomes}
    with Rede(nomes, arquivos) as rede:
        leitor = rede.leitor()
        fios = [threading.Thread(target=leitor.ler, args=(f"http://{nome}/lei.pdf",)) for nome in nomes]
        for fio in fios:
            fio.start()
        for fio in fios:
            fio.join()
    assert pico == [1, 1, 1, 1]
