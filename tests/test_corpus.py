"""O conjunto reserva serve de prova só se for novo, real e conferível. Estes testes guardam essas três coisas."""

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

RAIZ = Path(__file__).resolve().parents[1]
AGENCIAS = {"www.agencialupa.org", "www.aosfatos.org", "apublica.org"}
CONCLUSOES = {"confirmado", "contradito", "enganoso_por_contexto", "inconclusivo"}


def linhas(nome):
    return [json.loads(li) for li in (RAIZ / f"docs/corpus/{nome}.jsonl").read_text("utf-8").splitlines()]


RESERVA = linhas("reserva")
USADAS = linhas("avaliacao") + linhas("desenvolvimento")
WHATSAPP = linhas("whatsapp") + linhas("whatsapp-2")
INDICE = json.loads((RAIZ / "experimentos/fontes.json").read_text("utf-8"))


def norma(frase):
    return "".join(c for c in frase.casefold() if c.isalnum())


def test_nenhuma_alegacao_da_reserva_ja_foi_usada():
    assert not {c["id"] for c in RESERVA} & {c["id"] for c in USADAS}
    assert not {norma(c["alegacao"]) for c in RESERVA} & {norma(c["alegacao"]) for c in USADAS}
    assert len({norma(c["alegacao"]) for c in RESERVA}) == len(RESERVA)


@pytest.mark.parametrize("caso", RESERVA, ids=lambda c: c["id"])
def test_todo_caso_da_reserva_tem_agencia_fonte_que_abre_e_data_coerente(caso):
    (agencia,) = caso["referencia_externa"]
    assert urlsplit(agencia["url"]).hostname in AGENCIAS
    assert agencia["data"] == caso["data_de_referencia"]
    assert caso["conclusao_esperada"] in caso["conclusoes_aceitas"]
    assert set(caso["conclusoes_aceitas"]) <= CONCLUSOES
    assert caso["entra_na_medida"] == (caso["conferencia"] != "contesta")
    assert caso["fontes"]
    for fonte in caso["fontes"]:
        lida = INDICE[fonte["url"]]
        assert lida["aberta"]
        for data in (fonte["data_da_fonte"], lida["publicada_em"], lida["criado_em"]):
            assert data is None or data <= caso["data_de_referencia"], (fonte["url"], data)


def test_nenhuma_frase_do_whatsapp_repete_outro_conjunto():
    outras = {norma(c["alegacao"]) for c in USADAS + RESERVA}
    novas = [norma(c[campo]) for c in WHATSAPP for campo in ("alegacao", "mensagem")]
    assert len(set(novas)) == len(novas) == 96 and not set(novas) & outras


@pytest.mark.parametrize("caso", WHATSAPP, ids=lambda c: c["id"])
def test_todo_caso_do_whatsapp_tem_os_dois_jeitos_e_fonte_que_abre(caso):
    assert caso["conclusao_esperada"] == caso["conclusoes_aceitas"][0] and set(caso["conclusoes_aceitas"]) <= CONCLUSOES
    assert caso["fontes"] or (caso["conclusao_esperada"] == "inconclusivo" and caso["busca"])
    for fonte in caso["fontes"]:
        assert INDICE[fonte["url"]]["aberta"]
        assert fonte["data_da_fonte"] is None or fonte["data_da_fonte"] <= caso["data_de_referencia"]


def test_a_reserva_e_equilibrada():
    """Responder sempre a mesma coisa não pode render mais que um terço dos casos."""
    na_medida = [c for c in RESERVA if c["entra_na_medida"]]
    assert max(sum(c["conclusao_esperada"] == x for c in na_medida) for x in CONCLUSOES) <= len(na_medida) / 3
