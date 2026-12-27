"""As alegações de uma mensagem checadas ao mesmo tempo (#102)."""

import random
import threading
import time
from collections import Counter
from dataclasses import replace
from datetime import timedelta

import pytest
from pecas import BOA, HOJE, BuscaFalsa, LeitorFalso, ModeloFalso, Mundo, pagina

from sentinela import resposta, trilha
from sentinela.config import Limites
from sentinela.enderecos import host_de
from sentinela.parada import Nivel
from sentinela.tipos import RespostaDaBusca, ResultadoDeBusca

LIMITES = Limites(teto_diario=1_000_000)
UMA_POR_VEZ = replace(LIMITES, alegacoes_ao_mesmo_tempo=1)
TRES = ("A ponte caiu.", "O imposto subiu.", "A vacina acabou.")


def endereco(alegacao):
    return f"https://{alegacao.split()[1]}.exemplo.org/noticia"


def dizer(alegacao, numero, **resto):
    return {**BOA, "motivo": f"A página conta o que houve: {alegacao}", "trechos": [numero], **resto}


class ModeloDeVarias(ModeloFalso):
    """Responde pelo que foi perguntado, não pela ordem em que perguntaram."""

    def __init__(self, alegacoes=TRES, concluir=None):
        super().__init__("simulado/a", "2026-12-01", [Mundo.entendeu(*alegacoes)], [BOA])
        self.responder = concluir or (lambda pedido: dizer(pedido.alegacao, pedido.trechos[0].numero))

    def concluir(self, pedido):
        with _TRAVA:
            self.pedidos.append(pedido)
        self.ao_concluir()
        with _TRAVA:
            self.conclusoes = [self.responder(pedido)]
            return self._proxima(self.conclusoes)


class BuscaDeVarias(BuscaFalsa):
    """Cada alegação tem os seus endereços. `ao_buscar` recebe a consulta, para o teste segurar ou derrubar uma só."""

    def __init__(self, enderecos=None, ao_buscar=lambda consulta: None):
        super().__init__([])
        self.enderecos = enderecos or {a: [endereco(a)] for a in TRES}
        self.ao_buscar = ao_buscar
        self.custo = self.custo_maximo

    def buscar(self, consulta, ate):
        with _TRAVA:
            self.consultas.append(consulta)
        self.ao_buscar(consulta)
        return RespostaDaBusca([ResultadoDeBusca(u) for u in self.enderecos[consulta]], self.custo)


_TRAVA = threading.Lock()


def preparar(mundo, ao_buscar=lambda consulta: None, concluir=None, limites=LIMITES):
    mundo.limites = limites
    mundo.modelo = ModeloDeVarias(concluir=concluir)
    mundo.busca = BuscaDeVarias(ao_buscar=ao_buscar)
    mundo.leitor = LeitorFalso([pagina(endereco(a), f"{a} Foi o que disse a prefeitura da cidade.") for a in TRES])
    return mundo


def alegacoes_na_resposta(texto):
    return sorted(TRES, key=texto.index)


# O que muda: a espera acontece junto


def test_as_tres_sao_checadas_juntas(mundo):
    encontro = threading.Barrier(3, timeout=5)  # só passa se as três buscas acontecerem ao mesmo tempo
    preparar(mundo, lambda _: encontro.wait())
    r = mundo.perguntar()
    assert r.estado == "respondida" and len(r.check_ids) == 3


def test_paginas_de_alegacoes_diferentes_abrem_juntas(mundo):
    encontro = threading.Barrier(3, timeout=5)
    preparar(mundo)
    mundo.leitor.demora = encontro.wait
    r = mundo.perguntar()
    assert r.estado == "respondida" and len(r.check_ids) == 3


def test_a_resposta_sai_na_ordem_da_mensagem(mundo):
    """A primeira só acaba depois das outras duas."""
    acabaram = threading.Semaphore(0)

    def concluir(pedido):
        return dizer(pedido.alegacao, pedido.trechos[0].numero)

    preparar(mundo, lambda c: [acabaram.acquire(timeout=5) for _ in range(2)] if c == TRES[0] else None, concluir)
    mundo.modelo.ao_concluir = acabaram.release
    r = mundo.perguntar()
    assert alegacoes_na_resposta(mundo.canal.textos[0]) == list(TRES)
    assert [mundo.registro.versao_vigente(c).alegacao for c in r.check_ids] == list(TRES)
    assert mundo.modelo.pedidos[-1].alegacao == TRES[0]


@pytest.mark.parametrize(("limite", "pico"), [(1, 1), (2, 2), (3, 3)])
def test_o_limite_diz_quantas_vao_juntas(mundo, limite, pico):
    dentro, vistas = [], []

    def buscar(consulta):
        with _TRAVA:
            dentro.append(consulta)
            vistas.append(len(dentro))
        time.sleep(0.05)
        with _TRAVA:
            dentro.remove(consulta)

    preparar(mundo, buscar, limites=replace(LIMITES, alegacoes_ao_mesmo_tempo=limite))
    assert mundo.perguntar().estado == "respondida"
    assert max(vistas) == pico and len(vistas) == 3


@pytest.mark.parametrize(("limites", "sem_checagem"), [(UMA_POR_VEZ, 1), (LIMITES, 0)])
def test_alegacao_demorada_nao_tira_o_tempo_das_outras(mundo, limites, sem_checagem):
    """Cada busca leva 80 dos 180 segundos. Uma depois da outra, a terceira não cabe.

    Só a busca faz o relógio andar: a pressa da máquina não entra na conta (#113)."""
    saem_juntas = threading.Barrier(limites.alegacoes_ao_mesmo_tempo, timeout=5)

    def buscar(_):
        comecou = mundo.agora
        saem_juntas.wait()
        mundo.agora = comecou + timedelta(seconds=80)

    r = preparar(mundo, buscar, limites=limites).perguntar()
    assert len(r.check_ids) == 3 - sem_checagem
    assert mundo.canal.textos[0].count(resposta.FALHA_NO_ITEM) == sem_checagem


def test_quem_espera_a_vez_do_site_nao_abre_depois_que_a_mensagem_acabou(mundo):
    """As três fontes são do mesmo site, e a primeira página não abre a tempo."""
    site_travado = threading.Event()
    preparar(mundo, limites=replace(LIMITES, segundos_por_mensagem=1, segundos_para_concluir=0))
    um_site_so(mundo)
    mundo.leitor.demora = site_travado.wait
    zero = time.monotonic()
    nucleo = mundo.nucleo()
    nucleo._agora = lambda: HOJE + timedelta(seconds=time.monotonic() - zero)
    try:
        assert nucleo.atender(mundo.mensagem()).estado == "falha_tecnica"
    finally:
        site_travado.set()
    time.sleep(0.2)
    assert len(mundo.leitor.abertas) == 1


# O que não muda


@pytest.mark.parametrize("semente", range(40))
def test_juntas_ou_uma_por_vez_a_resposta_e_a_mesma(tmp_path, semente):
    """Buscas vazias ou fora do ar, páginas que faltam, sites em comum e respostas recusadas, tudo sorteado."""
    sorte = random.Random(semente)
    enderecos = {a: [f"https://s{sorte.randrange(6)}.exemplo.org/{sorte.randrange(4)}" for _ in range(sorte.randrange(9))] for a in TRES}
    fora = {a for a in TRES if sorte.random() < 0.15}
    conclusao = {a: sorte.choice(["confirmado", "contradito", "inconclusivo", "inventada"]) for a in TRES}
    paginas = [pagina(u, f"{' '.join(TRES)} Página {u[-1]} do site.") for us in enderecos.values() for u in us if sorte.random() < 0.8]

    def buscar(consulta):
        time.sleep(random.random() / 100)
        if consulta in fora:
            raise RuntimeError("fora do ar")

    def rodar(limites):
        pasta = tmp_path / str(limites.alegacoes_ao_mesmo_tempo)
        pasta.mkdir()
        mundo = preparar(Mundo(pasta), buscar, lambda p: dizer(p.alegacao, p.trechos[0].numero, conclusao=conclusao[p.alegacao]), limites)
        mundo.busca.enderecos = enderecos
        mundo.leitor = LeitorFalso(paginas)
        r = mundo.perguntar()
        guardado = list(mundo.registro.despejar())
        fontes = [[t.url for t in mundo.registro.trechos(r.run_id, mundo.registro.versao_vigente(c).trechos)] for c in r.check_ids]
        por_alegacao = {
            tabela: sorted((li["alegacao"] or 0, li["etapa"], li.get("codigo", ""), li.get("ok", 1)) for t, li in guardado if t == tabela)
            for tabela in ("eventos", "chamadas")
        }
        itens = sorted((li["ordem"], li["resultado"]) for t, li in guardado if t == "itens")
        gasto = mundo.registro.gasto_do_dia(HOJE.date())
        visto = (r.estado, r.causa, mundo.canal.textos, itens, por_alegacao, fontes, Counter(mundo.leitor.abertas), gasto)
        mundo.fechar()
        return visto

    assert rodar(LIMITES) == rodar(UMA_POR_VEZ)


def test_nunca_duas_paginas_do_mesmo_site_nem_entre_alegacoes(mundo):
    """Três alegações do mesmo assunto caem nos mesmos sites. Cada servidor só vê uma visita de cada vez."""
    preparar(mundo)
    casas = ["https://www.jornal.exemplo.org", "https://jornal.exemplo.org", "https://jornal.exemplo.org"]
    mundo.busca.enderecos = {a: [f"{casa}/{n}", f"https://radio.exemplo.org/{n}"] for n, (a, casa) in enumerate(zip(TRES, casas, strict=True))}
    paginas = [pagina(u, " ".join(TRES)) for us in mundo.busca.enderecos.values() for u in us]
    abrindo, juntas = [], []

    class Vigiado(LeitorFalso):
        def ler(self, url):
            site = host_de(url).removeprefix("www.")
            with _TRAVA:
                abrindo.append(site)
                juntas.append(Counter(abrindo))
            time.sleep(0.03)
            with _TRAVA:
                abrindo.remove(site)
            return super().ler(url)

    mundo.leitor = Vigiado(paginas)
    assert mundo.perguntar().estado == "respondida"
    assert max(max(c.values()) for c in juntas) == 1 and len(juntas) == 6
    assert max(map(len, juntas)) == 2  # sites diferentes continuam abrindo juntos


def test_so_uma_mexe_no_banco_de_cada_vez(mundo):
    """O SQLite pede isso quando a conexão é uma só. Aqui o banco demora de propósito, para o encontro aparecer."""
    dentro, encontros = threading.Lock(), []

    class Vigiado:
        def __init__(self, banco):
            self._banco = banco

        def execute(self, *args):
            if not dentro.acquire(blocking=False):
                encontros.append(args[0])
                dentro.acquire()
            try:
                time.sleep(0.0005)
                return self._banco.execute(*args)
            finally:
                dentro.release()

        def __getattr__(self, nome):
            return getattr(self._banco, nome)

    preparar(mundo)
    de_verdade, mundo.registro.banco = mundo.registro.banco, Vigiado(mundo.registro.banco)
    try:
        assert mundo.perguntar().estado == "respondida"
    finally:
        mundo.registro.banco = de_verdade
    assert encontros == []


def test_trecho_de_uma_alegacao_nao_prova_a_outra(mundo):
    """Os trechos das três têm numeração em comum. Citar o que não lhe foi mostrado continua sendo citação inventada."""
    leram = threading.Barrier(3, timeout=5)

    def concluir(pedido):
        meu = pedido.trechos[0].numero
        return dizer(pedido.alegacao, meu % 3 + 1 if pedido.alegacao == TRES[1] else meu)

    preparar(mundo, concluir=concluir)
    mundo.modelo.ao_concluir = lambda: leram.wait() if len(mundo.modelo.pedidos) <= 3 else None
    r = mundo.perguntar()
    assert sorted(p.trechos[0].numero for p in mundo.modelo.pedidos[:3]) == [1, 2, 3]
    assert "citacao_inexistente" in mundo.registro.codigos(r.run_id)
    for c in r.check_ids:
        versao = mundo.registro.versao_vigente(c)
        (fonte,) = mundo.registro.trechos(r.run_id, versao.trechos)
        assert fonte.url == endereco(versao.alegacao)
    assert "✅ Confirmado" in mundo.canal.textos[0]


# Falha, gasto e parada


def test_uma_falha_nao_apaga_as_outras(mundo):
    def buscar(consulta):
        if consulta == TRES[1]:
            raise RuntimeError("fora do ar")

    r = preparar(mundo, buscar).perguntar()
    assert r.estado == "respondida" and len(r.check_ids) == 2
    assert mundo.canal.textos[0].count(resposta.FALHA_NO_ITEM) == 1


def test_se_as_tres_falham_sai_um_aviso_so(mundo):
    def buscar(consulta):
        raise RuntimeError("fora do ar")

    r = preparar(mundo, buscar).perguntar()
    assert (r.estado, r.causa) == ("falha_tecnica", "busca_falhou") and mundo.canal.textos == [resposta.FALHA]


@pytest.mark.parametrize("cabem", range(1, 9))
def test_o_teto_vale_para_as_tres_juntas(mundo, cabem):
    """Três reservas ao mesmo tempo não passam do teto, e a pessoa recebe um aviso só."""
    teto = 1000 + 4500 * cabem
    preparar(mundo, lambda _: time.sleep(0.01), limites=replace(LIMITES, teto_diario=teto))
    r = mundo.perguntar()
    assert mundo.registro.gasto_do_dia(HOJE.date()) <= teto
    if teto < 1000 + 3 * (8000 + 1000):
        assert (r.estado, r.causa) == ("parada", "teto_diario") and mundo.canal.textos == [resposta.PAUSA]
    else:
        assert r.estado == "respondida"


@pytest.mark.parametrize("limites", [UMA_POR_VEZ, LIMITES])
def test_reservas_juntas_nao_param_o_sistema_com_dinheiro_sobrando(mundo, limites):
    """Cada busca reserva 8.000 e custa 1.000. Quem não cabe agora espera a conta de quem já saiu."""
    preparar(mundo, lambda _: time.sleep(0.01), limites=replace(limites, teto_diario=13_000))
    mundo.busca.custo = 1000
    r = mundo.perguntar()
    assert r.estado == "respondida" and len(r.check_ids) == 3
    assert mundo.registro.gasto_do_dia(HOJE.date()) == 7000 and mundo.parada.estado().nivel == Nivel.LIGADO


def test_quem_espera_por_dinheiro_nao_passa_do_tempo(mundo):
    """Uma busca não volta. As outras não cabem no teto, e param de esperar quando o tempo acaba."""
    travada = threading.Event()
    preparar(mundo, lambda _: travada.wait(5), limites=replace(LIMITES, teto_diario=13_000, segundos_por_mensagem=1, segundos_para_concluir=0))
    zero = time.monotonic()
    nucleo = mundo.nucleo()
    nucleo._agora = lambda: HOJE + timedelta(seconds=time.monotonic() - zero)
    solta = threading.Timer(2, travada.set)
    solta.start()
    r = nucleo.atender(mundo.mensagem())
    solta.join()
    assert (r.estado, r.causa) == ("falha_tecnica", "tempo_esgotado") and len(mundo.busca.consultas) == 1


@pytest.mark.parametrize("nivel", [Nivel.RESPOSTAS, Nivel.TUDO])
def test_parada_no_meio_alcanca_as_tres(mundo, nivel):
    """As buscas que já tinham saído terminam. Nenhuma página abre, nenhum modelo é chamado, nada é enviado."""
    encontro = threading.Barrier(3, timeout=5, action=lambda: mundo.parada.parar(nivel, "ensaio"))
    r = preparar(mundo, lambda _: encontro.wait()).perguntar()
    assert (r.estado, r.causa) == ("parada", "ensaio")
    assert mundo.leitor.abertas == [] and mundo.modelo.pedidos == [] and mundo.canal.textos == []


@pytest.mark.parametrize("onde", ["buscar", "ler"])
def test_defeito_numa_alegacao_nao_deixa_as_outras_gastando(mundo, onde):
    """Um defeito do programa acaba com a mensagem. As outras param no próximo passo, e a pessoa recebe um aviso só."""
    chegaram, quebrou = threading.Barrier(3, timeout=5), threading.Event()

    def segurar(o_que, passo):
        if passo == onde:
            chegaram.wait()
            if o_que not in (TRES[0], endereco(TRES[0])):
                assert quebrou.wait(5)
                time.sleep(0.1)

    preparar(mundo, lambda consulta: segurar(consulta, "buscar"))
    ler = mundo.leitor.ler
    mundo.leitor.ler = lambda url: (segurar(url, "ler"), ler(url))[1]
    de_verdade = mundo.registro.guardar_pagina

    def guardar(*args):
        if quebrou.is_set():
            return de_verdade(*args)
        quebrou.set()
        raise ZeroDivisionError

    mundo.registro.guardar_pagina = guardar
    r = mundo.perguntar()
    mundo.registro.guardar_pagina = de_verdade
    assert (r.estado, r.causa) == ("falha_tecnica", "erro_ZeroDivisionError")
    assert len(mundo.leitor.abertas) == (1 if onde == "buscar" else 3) and mundo.modelo.pedidos == []
    assert mundo.canal.textos == [resposta.FALHA]


def um_site_so(mundo):
    mundo.busca.enderecos = {a: [f"https://mesmo.exemplo.org/{n}"] for n, a in enumerate(TRES)}
    mundo.leitor.paginas = {us[0]: pagina(us[0], f"{a} Foi o que disse a prefeitura da cidade.") for a, us in mundo.busca.enderecos.items()}


def test_parada_alcanca_quem_espera_a_vez_do_site(mundo):
    preparar(mundo)
    um_site_so(mundo)
    mundo.leitor.demora = lambda: (time.sleep(0.05), mundo.parada.parar(Nivel.RESPOSTAS, "ensaio"))
    assert mundo.perguntar().causa == "ensaio" and len(mundo.leitor.abertas) == 1


def test_defeito_alcanca_quem_espera_a_vez_do_site(mundo):
    """A primeira página quebra o programa enquanto a segunda abre. A terceira não abre mais."""
    quebrou = threading.Event()
    preparar(mundo)
    um_site_so(mundo)

    def guardar(*args):
        quebrou.set()
        raise ZeroDivisionError

    mundo.registro.guardar_pagina = guardar
    mundo.leitor.demora = lambda: (time.sleep(0.05), mundo.leitor.abertas and quebrou.wait(5), time.sleep(0.05))
    assert mundo.perguntar().causa == "erro_ZeroDivisionError" and len(mundo.leitor.abertas) == 2


def test_depois_de_um_defeito_o_nucleo_continua_atendendo(mundo):
    """Quem quebrou não pode ficar com a vez."""
    preparar(mundo)
    nucleo = mundo.nucleo()
    mundo.modelo.responder = lambda pedido: 1 / 0
    nucleo.atender(mundo.mensagem())
    mundo.modelo.responder = lambda pedido: dizer(pedido.alegacao, pedido.trechos[0].numero)
    pronto = []
    outra = threading.Thread(target=lambda: pronto.append(nucleo.atender(mundo.mensagem()).estado), daemon=True)
    outra.start()
    outra.join(5)
    assert pronto == ["respondida"]


# A trilha


def test_a_trilha_diz_de_qual_alegacao_e_cada_passo(mundo):
    def buscar(consulta):
        if consulta == TRES[1]:
            raise RuntimeError("fora do ar")

    r = preparar(mundo, buscar).perguntar()
    linhas = [li.strip() for li in trilha.seguir(mundo.banco, r.run_id).splitlines()]
    chamadas = linhas[linhas.index("Chamadas") + 1 : linhas.index("Eventos")]
    assert [li.split(",")[0] for li in chamadas] == [
        "entender", "[1] buscar", "[1] abrir", "[1] concluir", "[2] buscar", "[3] buscar", "[3] abrir", "[3] concluir",
    ]  # fmt: skip
    assert "[2] buscar: busca_falhou" in linhas


def test_a_trilha_numera_mesmo_quando_nenhuma_alegacao_termina(mundo):
    encontro = threading.Barrier(3, timeout=5, action=lambda: mundo.parada.parar(Nivel.RESPOSTAS, "ensaio"))
    r = preparar(mundo, lambda _: encontro.wait()).perguntar()
    assert all(f"\n  [{n}] buscar, busca" in trilha.seguir(mundo.banco, r.run_id) for n in (1, 2, 3))


def test_com_uma_alegacao_a_trilha_nao_ganha_numero(mundo):
    r = mundo.perguntar()
    assert "\n  buscar, busca" in trilha.seguir(mundo.banco, r.run_id)
