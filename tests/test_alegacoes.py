"""A comparação de checar as três alegações uma depois da outra e juntas (#102)."""

import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import abrir
import alegacoes
import pytest
from relatar import ler_linhas

from sentinela.leitura import PaginaRecusada

GRUPOS = alegacoes.grupos(abrir.ultimas(), ler_linhas(abrir.GUARDADO))
MEDIDAS = ler_linhas(alegacoes.GUARDADO)


@pytest.fixture
def sem_espera(monkeypatch):
    de_verdade = time.sleep
    monkeypatch.setattr(alegacoes.time, "sleep", lambda s: de_verdade(s / 1000))


def rodada(**muda):
    fez = {"segundos": 100.0, "itens": ["nova"] * 3, "faltou_tempo": [], "resposta": "a", "pico": 1, "buscas": 6, "modelo": 4, "enderecos": 20}
    return fez | {"checagens": [["confirmado", "x"]] * 3} | muda


def relato(*pares):
    return alegacoes.relatar([{"casos": ["a", "b", "c"], "uma": uma, "juntas": juntas} for uma, juntas in pares * 2])


def linha(texto, comeco):
    return re.search(rf"^\| {re.escape(comeco)}[^|]*\| (.*) \|$", texto, re.M)[1]


def test_cada_checagem_passa_pelos_tres_lugares():
    for lugar in range(3):
        assert set(Counter(g[lugar].caso for g in GRUPOS).values()) == {1}
    assert all(len({g.caso for g in grupo}) == 3 for grupo in GRUPOS)


def test_os_dois_jeitos_passam_pelo_nucleo_e_dao_a_mesma_resposta(sem_espera):
    r = alegacoes.os_dois(GRUPOS[0])
    assert r["uma"]["itens"] == ["nova"] * 3 and r["uma"]["resposta"] == r["juntas"]["resposta"]
    assert [c[0] for c in r["juntas"]["checagens"]] == [g.conclusao["conclusao"] for g in GRUPOS[0]]
    assert {k: r["uma"][k] for k in ("buscas", "modelo", "enderecos")} == {k: r["juntas"][k] for k in ("buscas", "modelo", "enderecos")}


def test_o_pico_conta_visitas_juntas_ao_mesmo_site():
    tudo = alegacoes.TudoGravado(GRUPOS[0])
    encontro = threading.Barrier(2, timeout=5)
    paginas = {u: {"s": 0, "deu": "404", "foi_para": ""} for u in ("https://www.a.org/1", "https://a.org/2")}
    tudo.grupo[0].paginas.update(paginas)

    def ler(url):
        with pytest.raises(PaginaRecusada, match="404"):
            tudo.ler(url)

    with pytest.MonkeyPatch.context() as troca, ThreadPoolExecutor(2) as juntas:
        troca.setattr(alegacoes.time, "sleep", lambda _: encontro.wait())
        list(juntas.map(ler, paginas))
    for url in paginas:
        del tudo.grupo[0].paginas[url]
    assert tudo.pico == 2


def test_o_relato_mostra_a_resposta_que_mudou_e_a_alegacao_que_se_perdeu():
    outra = rodada(resposta="b", checagens=[["contradito", "x"], ["confirmado", "y"], ["confirmado", "x"]])
    perdeu = rodada(resposta="c", itens=["nova", "nova", "falha"], checagens=[["confirmado", "x"]] * 2, segundos=190.0, enderecos=23)
    texto = relato((rodada(), rodada(segundos=50.0)), (rodada(), outra))
    assert linha(texto, "Iguais, letra por letra, quando as três") == "2 de 4"
    assert (linha(texto, "Alegações em que a conclusão"), linha(texto, "Alegações em que a página")) == ("2", "2")
    texto = relato((perdeu, rodada(segundos=95.0)))
    assert linha(texto, "Alegações sem checagem") == "2 | 0" and linha(texto, "Mensagens que passaram") == "2 | 0"
    assert linha(texto, "Iguais, letra por letra, quando as três") == "0 de 0" and linha(texto, "A pior") == "190 | 95 | 50%"
    texto = relato((rodada(faltou_tempo=["fonte:largada"]), rodada(buscas=8)), (rodada(), rodada(enderecos=21)))
    assert linha(texto, "Buscas") == "0 | 4" and linha(texto, "Endereços") == "2 | 0"


def test_os_resultados_guardados_sao_dos_grupos_de_hoje():
    assert [li["casos"] for li in MEDIDAS] == [[g.caso for g in grupo] for grupo in GRUPOS]


def test_a_tabela_do_documento_e_a_do_programa():
    """Se falhar: uv run python experimentos/alegacoes.py relatar"""
    assert alegacoes.relatar(MEDIDAS) in (Path(__file__).parent.parent / "docs/avaliacao.md").read_text("utf-8")
