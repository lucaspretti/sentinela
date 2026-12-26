"""O formato é o do contrato. O teste lê o próprio documento, para um não se afastar do outro."""

import re
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest

from sentinela import resposta
from sentinela.conferencia import MAX_ALEGACAO, MAX_MOTIVO
from sentinela.registro import Mudanca, Versao
from sentinela.resposta import Checada, NaoChecada, curta, expandida
from sentinela.tipos import Conclusao, Trecho

CONTRATO = (Path(__file__).resolve().parent.parent / "docs/contrato-de-resposta.md").read_text("utf-8")
DIA = date(2026, 12, 23)


def checada(conclusao=Conclusao.CONFIRMADO, alegacao="A.", motivo="M.", titulo="TSE", url="https://t.jus.br/", publicada=None, **resto):
    versao = {"check_id": "c", "numero": 1, "run_id": "r", "limite": "L.", "buscas": ("q1", "q2"), "trechos": (1,)}
    versao |= {"verificado_em": DIA, "tipo": "original", "nota": "", "situacao": "vigente"}
    versao |= {"checada_em": DIA, "mudancas": ()} | resto
    fonte = Trecho(1, "Texto da fonte.", url, titulo, publicada, DIA, True)
    return Checada(Versao(alegacao=alegacao, conclusao=conclusao, motivo=motivo, **versao), [fonte])


def corrigida(*mudancas, **resto):
    """Cada mudança é (tipo, dia de dezembro, nota)."""
    feitas = tuple(Mudanca(tipo, date(2026, 12, dia), nota) for tipo, dia, nota in mudancas)
    return checada(numero=len(feitas) + 1, verificado_em=feitas[-1].em, tipo=feitas[-1].tipo, mudancas=feitas, **resto)


def exemplos():
    """As respostas curtas da seção 5, juntando as linhas quebradas."""
    for bloco in re.findall(r"\*\*Curta\*\*\n\n((?:> .*\n)+)", CONTRATO):
        yield " ".join(linha.removeprefix("> ") for linha in bloco.strip().split("\n"))


@pytest.mark.parametrize("exemplo", list(exemplos()))
def test_exemplos_do_contrato_saem_do_codigo(exemplo):
    rotulo, alegacao, motivo, titulo, dia, url, mudou = re.fullmatch(
        r'(\S+ [^:]+): "(.+?)" (.+) Fonte: (.+?)(?:, publicada em (\S+))?: (https\S+)'
        r"( Versão 2, corrigida por uma pessoa em 26/12/2026\.)? Checagem feita .+ 23/12/2026\.", exemplo
    ).groups()
    publicada = datetime.strptime(dia, "%d/%m/%Y").date() if dia else None
    (conclusao,) = (c for c, r in resposta.ROTULOS.items() if r == rotulo)
    campos = {"conclusao": conclusao, "alegacao": alegacao, "motivo": motivo, "titulo": titulo, "url": url, "publicada": publicada}
    item = corrigida(("substancial", 26, "n"), **campos) if mudou else checada(**campos)
    assert " ".join(curta([item]).split()) == exemplo


def test_data_da_fonte_aparece_so_quando_a_pagina_informa():
    assert "\nFonte: TSE, publicada em 07/08/2024:\nhttps://t.jus.br/\n" in curta([checada(publicada=date(2024, 8, 7))])
    assert "\nFonte: TSE:\nhttps://t.jus.br/\n" in curta([checada()])


def test_o_contrato_tem_um_exemplo_de_cada_conclusao():
    assert {e.split(":")[0] for e in exemplos()} == set(resposta.ROTULOS.values())
    assert sum("por uma pessoa" in e for e in exemplos()) == 1


def test_textos_fixos_estao_no_contrato():
    contrato = " ".join(CONTRATO.split())
    textos = [resposta.PAUSA, resposta.FALHA, resposta.MENSAGEM_GRANDE, resposta.LIMITE, resposta.LINK_NAO_ABERTO]
    textos += [*resposta.RECUSAS.values(), resposta.SEM_FONTE, resposta.FALHA_NO_ITEM, resposta.EM_REVISAO]
    textos += [resposta.SEM_LIGACAO, *(a.replace("{data}", "<data>") for a in (resposta.AVISO, resposta.AVISO_DA_CORRIGIDA))]
    textos += [f"Versão 2, {feito} por uma pessoa em <data>." for feito in resposta.MUDANCAS.values()]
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
        mudancas=(Mudanca("forma", DIA, ""),),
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


ORIGINAL = "Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026."
CORRIGIDA = "Checagem feita por inteligência artificial, sem outra revisão humana, 23/12/2026."


@pytest.mark.parametrize(
    ("tipo", "linha"),
    [
        ("substancial", "Versão 2, corrigida por uma pessoa em 26/12/2026."),
        ("acrescimo", "Versão 2, atualizada por uma pessoa em 26/12/2026."),
        ("forma", "Versão 2, com texto ajustado por uma pessoa em 26/12/2026."),
    ],
)
def test_corrigida_diz_o_que_a_pessoa_fez_e_so_isso(tipo, linha):
    """A data do aviso é a da checagem pela inteligência artificial; a da pessoa vem na linha de cima."""
    assert curta([corrigida((tipo, 26, "n"))]).endswith(f"https://t.jus.br/\n{linha}\n{CORRIGIDA}")
    assert curta([checada()]).endswith(f"https://t.jus.br/\n{ORIGINAL}")


def test_ajuste_de_texto_nao_esconde_a_correcao_de_antes():
    texto = curta([corrigida(("substancial", 24, "Dizia X."), ("acrescimo", 25, "Fonte."), ("forma", 26, ""))])
    assert "\nVersão 4, corrigida por uma pessoa em 24/12/2026.\n" in texto and texto.count("por uma pessoa") == 1


def test_so_a_parte_corrigida_e_marcada():
    texto = curta([checada(), corrigida(("substancial", 26, "n")), NaoChecada("B.", resposta.SEM_FONTE)])
    um, dois, tres = texto.split("\n\n")
    assert "por uma pessoa" in dois and "por uma pessoa" not in um + tres
    assert texto.endswith(CORRIGIDA) and texto.count("inteligência artificial") == 1


def test_o_detalhe_conta_o_que_mudou():
    feitas = ("substancial", 24, 'Dizia "X". Era Y.'), ("acrescimo", 25, "Fonte nova."), ("forma", 26, "")
    texto = expandida(corrigida(*feitas))
    assert "\n- Correção de 24/12/2026: Dizia 'X'. Era Y.\n- Atualização de 25/12/2026: Fonte nova.\n- TSE (" in texto
    assert "26/12/2026" not in texto and "Correção" not in expandida(checada())
