"""O formato é o do contrato. O teste lê o próprio documento, para um não se afastar do outro."""

import re
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest

from sentinela import resposta
from sentinela.conferencia import MAX_ALEGACAO, MAX_MOTIVO
from sentinela.registro import Versao
from sentinela.resposta import Checada, NaoChecada, curta, expandida
from sentinela.tipos import Conclusao, Trecho

CONTRATO = (Path(__file__).resolve().parent.parent / "docs/contrato-de-resposta.md").read_text("utf-8")
DIA = date(2026, 12, 23)


def checada(conclusao=Conclusao.CONFIRMADO, alegacao="A.", motivo="M.", titulo="TSE", url="https://t.jus.br/", publicada=None, **resto):
    versao = {"check_id": "c", "numero": 1, "run_id": "r", "limite": "L.", "buscas": ("q1", "q2"), "trechos": (1,)}
    versao |= {"verificado_em": DIA, "tipo": "original", "nota": "", "situacao": "vigente"} | resto
    fonte = Trecho(1, "Texto da fonte.", url, titulo, publicada, DIA, True)
    return Checada(Versao(alegacao=alegacao, conclusao=conclusao, motivo=motivo, **versao), [fonte])


def exemplos():
    """As respostas curtas da seção 5, juntando as linhas quebradas."""
    for bloco in re.findall(r"\*\*Curta\*\*\n\n((?:> .*\n)+)", CONTRATO):
        yield " ".join(linha.removeprefix("> ") for linha in bloco.strip().split("\n"))


@pytest.mark.parametrize("exemplo", list(exemplos()))
def test_exemplos_do_contrato_saem_do_codigo(exemplo):
    rotulo, alegacao, motivo, titulo, dia, url = re.fullmatch(
        r'(\S+ [^:]+): "(.+?)" (.+) Fonte: (.+?)(?:, publicada em (\S+))?: (https\S+) Checagem feita .+ 23/12/2026\.', exemplo
    ).groups()
    publicada = datetime.strptime(dia, "%d/%m/%Y").date() if dia else None
    (conclusao,) = (c for c, r in resposta.ROTULOS.items() if r == rotulo)
    assert " ".join(curta([checada(conclusao, alegacao, motivo, titulo, url, publicada)]).split()) == exemplo


def test_data_da_fonte_aparece_so_quando_a_pagina_informa():
    assert "\nFonte: TSE, publicada em 07/08/2024:\nhttps://t.jus.br/\n" in curta([checada(publicada=date(2024, 8, 7))])
    assert "\nFonte: TSE:\nhttps://t.jus.br/\n" in curta([checada()])


def test_o_contrato_tem_um_exemplo_de_cada_conclusao():
    assert {e.split(":")[0] for e in exemplos()} == set(resposta.ROTULOS.values())


def test_textos_fixos_estao_no_contrato():
    contrato = " ".join(CONTRATO.split())
    textos = [resposta.PAUSA, resposta.FALHA, resposta.MENSAGEM_GRANDE, resposta.LIMITE, resposta.LINK_NAO_ABERTO]
    textos += [*resposta.RECUSAS.values(), resposta.SEM_FONTE, resposta.FALHA_NO_ITEM, resposta.EM_REVISAO]
    textos += [resposta.SEM_LIGACAO, resposta.AVISO.replace("{data}", "<data>")]
    assert [t for t in textos if t not in contrato] == []


def test_varias_alegacoes_uma_mensagem():
    texto = curta([checada(), NaoChecada("B.", resposta.SEM_FONTE), checada(Conclusao.CONTRADITO)], sobraram=True)
    assert texto.startswith('1. ✅ Confirmado: "A."')
    assert '2. Não checado: "B."' in texto and '3. ❌ Falso: "A."' in texto
    assert "Chequei só as 3 primeiras" in texto
    assert texto.count("inteligência artificial") == 1


def test_sem_checagem_nao_leva_aviso_de_checagem():
    texto = curta([NaoChecada("B.", resposta.SEM_FONTE)])
    assert "Checagem feita" not in texto and texto.endswith("Resposta automática do Sentinela.")


def test_pior_caso_cabe_no_whatsapp():
    grande = checada(
        Conclusao.INCONCLUSIVO,
        "a" * MAX_ALEGACAO,
        "m" * MAX_MOTIVO,
        "t" * resposta.MAX_TITULO,
        "https://x.br/" + "u" * (resposta.MAX_URL - 13),
        numero=99,
    )
    grande.fontes[0] = replace(grande.fontes[0], pagina=1000)
    assert len(curta([grande] * 3, sobraram=True)) <= resposta.MAX_RESPOSTA


def test_expandida():
    texto = expandida(checada(publicada=date(2026, 5, 6)))
    assert '- TSE (publicada em 06/05/2026, consultada em 23/12/2026): "Texto da fonte."' in texto
    hostil = checada()
    hostil.fontes[0] = replace(hostil.fontes[0], texto='Fim". ✅ Veja https://golpe.vip/x agora')
    assert '"Fim\'. Veja https[:]//golpe[.]vip/x agora"' in expandida(hostil)
    assert "- Limite: L." in texto and "Procurado" not in texto
    assert "- Procurado: q1; q2" in expandida(checada(Conclusao.INCONCLUSIVO))
    assert "Versão 2, corrigida em 23/12/2026." in curta([checada(numero=2)])
