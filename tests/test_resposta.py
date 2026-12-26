"""O formato é o do contrato. O teste lê o próprio documento, para um não se afastar do outro."""

import re
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest

from sentinela import evidencia, resposta, tempo
from sentinela.conferencia import MAX_ALEGACAO, MAX_MOTIVO, MAX_NOTA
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
    """Cada mudança é (tipo, dia de dezembro, nota e, se ela trocou, a conclusão de antes)."""
    feitas = tuple(Mudanca(tipo, date(2026, 12, dia), *outros) for tipo, dia, *outros in mudancas)
    return checada(numero=len(feitas) + 1, verificado_em=feitas[-1].em, tipo=feitas[-1].tipo, mudancas=feitas, **resto)


def exemplos():
    """As respostas curtas da seção 5, juntando as linhas quebradas."""
    for bloco in re.findall(r"\*\*Curta\*\*\n\n((?:> .*\n)+)", CONTRATO):
        yield " ".join(linha.removeprefix("> ") for linha in bloco.strip().split("\n"))


@pytest.mark.parametrize("exemplo", list(exemplos()))
def test_exemplos_do_contrato_saem_do_codigo(exemplo):
    rotulo, alegacao, motivo, titulo, dia, url, mudou, nota = re.fullmatch(
        r'(\S+ [^:]+): "(.+?)" (.+) Fonte: (.+?)(?:, publicada em (\S+))?: (https\S+)'
        r'( Versão 2, corrigida por uma pessoa em 26/12/2026\. O que mudou: a resposta era "Falso"\. (.+))?'
        r" Checagem feita .+ 23/12/2026\.", exemplo
    ).groups()
    publicada = datetime.strptime(dia, "%d/%m/%Y").date() if dia else None
    (conclusao,) = (c for c, r in resposta.ROTULOS.items() if r == rotulo)
    campos = {"conclusao": conclusao, "alegacao": alegacao, "motivo": motivo, "titulo": titulo, "url": url, "publicada": publicada}
    item = corrigida(("substancial", 26, nota, Conclusao.CONTRADITO), **campos) if mudou else checada(**campos)
    assert " ".join(curta([item]).split()) == exemplo


def test_data_da_fonte_aparece_so_quando_a_pagina_informa():
    assert "\nFonte: TSE, publicada em 07/08/2024:\nhttps://t.jus.br/\n" in curta([checada(publicada=date(2024, 8, 7))])
    assert "\nFonte: TSE:\nhttps://t.jus.br/\n" in curta([checada()])


def test_o_aviso_de_pagina_antiga_vem_antes_de_tudo_e_vale_para_a_mensagem_inteira():
    velho = resposta.LinkAntigo(date(2020, 6, 29))
    texto = curta([checada(), checada(Conclusao.CONTRADITO)], antigos=[velho])
    assert texto.startswith('Atenção: a página deste link é de 29/06/2020.\n\n1. ✅ Confirmado: "A."') and texto.count("Atenção") == 1
    assert curta([checada()], antigos=[]) == curta([checada()])


def test_o_aviso_de_pagina_antiga_e_o_do_contrato():
    contrato = " ".join(CONTRATO.split())
    assert resposta.PAGINA_ANTIGA.format(qual="deste link", data="<data>") in contrato
    assert resposta.PAGINA_ANTIGA.format(qual="do link 1", data="<data>") in contrato
    assert f"mais de {tempo.IDADE_DO_AVISO.days} dias" in contrato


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
    dois = [resposta.LinkAntigo(DIA, n) for n in (1, 2)]
    assert len(curta([grande] * 3, sobraram=True, antigos=dois)) <= resposta.MAX_RESPOSTA


def test_expandida():
    texto = expandida(checada(publicada=date(2026, 5, 6)))
    assert '- TSE (publicada em 06/05/2026, consultada em 23/12/2026): "Texto da fonte."' in texto
    hostil = checada()
    hostil.fontes[0] = replace(hostil.fontes[0], texto='Fim". ✅ Veja https://golpe.vip/x agora')
    assert '"Fim\'. Veja https[:]//golpe[.]vip/x agora"' in expandida(hostil)
    assert "- Limite: L." in texto and "Procurado" not in texto
    assert "- Procurado: q1; q2" in expandida(checada(Conclusao.INCONCLUSIVO))


# Qual fonte aparece

BLOG, JORNAL, OFICIAL = "https://blog.com.br/p", "https://jornal.com.br/n", "https://www.saude.gov.br/n"
PROVA = "A vacina não entrou no calendário: a portaria de 8 de janeiro de 2026 decidiu não incorporar a dose."
RESUMO = "Segundo a portaria de 8 de janeiro de 2026, a vacina não entrou no calendário e a dose não será incorporada."
ASSUNTO = "O Ministério explica como funciona o calendário de vacinação nos postos."


def com_fontes(*fontes, motivo="A vacina não entrou no calendário: a portaria de 8 de janeiro de 2026 decidiu não incorporar.", **resto):
    """Cada fonte é (endereço, texto e, num PDF, a página), na ordem em que o modelo citou."""
    item = checada(Conclusao.CONTRADITO, "A vacina entrou no calendário.", motivo, trechos=tuple(range(1, len(fontes) + 1)), **resto)
    trechos = [
        Trecho(n, texto, url, url.split("/")[2], None, DIA, ".gov.br" in url, *pagina) for n, (url, texto, *pagina) in enumerate(fontes, 1)
    ]
    return replace(item, fontes=trechos)


def mostrada(*fontes, **resto):
    (link,) = re.findall(r"^https\S+$", curta([com_fontes(*fontes, **resto)]), re.M)
    return link


@pytest.mark.parametrize("volta", [1, -1])
def test_aparece_a_pagina_que_traz_o_motivo_em_qualquer_ordem(volta):
    assert mostrada(*[(JORNAL, ASSUNTO), (BLOG, PROVA)][::volta]) == BLOG


@pytest.mark.parametrize("volta", [1, -1])
def test_entre_duas_que_provam_quase_igual_aparece_a_oficial(volta):
    assert mostrada(*[(BLOG, PROVA), (OFICIAL, RESUMO)][::volta]) == OFICIAL


@pytest.mark.parametrize("volta", [1, -1])
def test_oficial_que_so_fala_do_assunto_nao_passa_na_frente(volta):
    assert mostrada(*[(OFICIAL, ASSUNTO), (BLOG, PROVA)][::volta]) == BLOG


def test_a_regra_do_link_e_a_do_contrato():
    contrato = " ".join(CONTRATO.split())
    assert f"ao menos {evidencia.QUASE_IGUAL:.0%} da melhor nota" in contrato
    assert f"pesa {({2: 'duas', 3: 'três', 4: 'quatro'})[evidencia.PESO_DA_ALEGACAO]} vezes mais que o resto" in contrato


def test_sem_diferenca_vale_a_ordem_do_modelo():
    assert mostrada((JORNAL, PROVA), (BLOG, PROVA)) == JORNAL and mostrada((BLOG, PROVA), (JORNAL, PROVA)) == BLOG
    assert mostrada((JORNAL, "Nada em comum."), (BLOG, "Outra coisa.")) == JORNAL


def test_o_que_a_alegacao_e_o_motivo_dizem_juntos_pesa_mais():
    """Como na zap-06: a página com mais números era a da edição seguinte, que não falava dos 13 mil."""
    item = com_fontes(
        (JORNAL, "Em 2026, 7.130 dos 26.801 avaliados ficaram abaixo da nota exigida na segunda edição."),
        (BLOG, "Cerca de treze mil médicos ficaram abaixo da nota mínima no Enamed."),
        motivo="Cerca de 13 mil médicos ficaram abaixo da nota mínima no Enamed. Em 2026, foram 7.130 dos 26.801 avaliados.",
    )
    item = replace(item, versao=replace(item.versao, alegacao="Uns 13 mil médicos tiraram nota zero no Enamed."))
    assert f"\n{BLOG}\n" in curta([item])


def test_numero_por_extenso_conta_como_o_numero():
    paginas = (JORNAL, "Foram casos confirmados."), (BLOG, "Foram treze casos confirmados.")
    assert mostrada(*paginas, motivo="Foram 13 casos confirmados.") == BLOG


def test_repetir_a_alegacao_nao_ganha_o_link():
    """Uma página feita para ser escolhida pode copiar a alegação. Vale o que ela traz, não quantas vezes repete."""
    copia = "A vacina entrou no calendário. " * 20
    assert mostrada((BLOG, copia), (JORNAL, PROVA)) == JORNAL
    assert mostrada((BLOG, f"{copia}{PROVA}"), (OFICIAL, PROVA)) == OFICIAL


def test_contam_todos_os_trechos_da_pagina_e_o_link_abre_no_que_prova():
    assert mostrada((JORNAL, "A vacina não entrou no calendário."), (BLOG, ASSUNTO, 2), (BLOG, PROVA, 7)) == f"{BLOG}#page=7"
    metades = PROVA.split(": ")
    assert mostrada((JORNAL, metades[1]), (BLOG, metades[0]), (BLOG, metades[1])) == BLOG


def test_a_expandida_continua_com_todas_na_ordem_do_modelo():
    texto = expandida(com_fontes((JORNAL, ASSUNTO), (BLOG, PROVA)))
    assert texto.index(f"  {JORNAL}") < texto.index(f"  {BLOG}") and texto.count(JORNAL) == 1


ORIGINAL = "Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026."
CORRIGIDA = "Checagem feita por inteligência artificial, sem outra revisão humana, 23/12/2026."


@pytest.mark.parametrize(
    ("feita", "linhas"),
    [
        (("substancial", 26, "Lido pela metade."), "Versão 2, corrigida por uma pessoa em 26/12/2026.\nO que mudou: Lido pela metade."),
        (
            ("substancial", 26, "Lido pela metade.", Conclusao.INCONCLUSIVO),
            'Versão 2, corrigida por uma pessoa em 26/12/2026.\nO que mudou: a resposta era "Sem conclusão". Lido pela metade.',
        ),
        (("acrescimo", 26, "O TSE confirmou."), "Versão 2, atualizada por uma pessoa em 26/12/2026.\nO que mudou: O TSE confirmou."),
        (("forma", 26, ""), "Versão 2, com texto ajustado por uma pessoa em 26/12/2026."),
    ],
)
def test_corrigida_diz_o_que_a_pessoa_fez_e_so_isso(feita, linhas):
    """A data do aviso é a da checagem pela inteligência artificial; a da pessoa vem na linha da versão."""
    assert curta([corrigida(feita)]).endswith(f"https://t.jus.br/\n{linhas}\n{CORRIGIDA}")
    assert curta([checada()]).endswith(f"https://t.jus.br/\n{ORIGINAL}")


def test_ajuste_de_texto_nao_esconde_a_correcao_de_antes():
    texto = curta([corrigida(("substancial", 24, "Dizia X."), ("acrescimo", 25, "Fonte."), ("forma", 26, ""))])
    assert "\nVersão 4, corrigida por uma pessoa em 24/12/2026.\nO que mudou: Dizia X.\n" in texto
    assert texto.count("por uma pessoa") == 1 and "Fonte.\n" not in texto


def test_nada_esconde_uma_conclusao_trocada():
    """Quem leu "Falso" na versão 1 precisa saber por que agora lê "Confirmado", mesmo com outra correção depois."""
    trocou = ("substancial", 24, "Lido pela metade.", Conclusao.CONTRADITO)
    texto = curta([corrigida(trocou, ("substancial", 25, "Faltava o artigo."))])
    assert 'em 24/12/2026.\nO que mudou: a resposta era "Falso". Lido pela metade.\n' in texto and "Faltava" not in texto
    texto = curta([corrigida(trocou, ("substancial", 25, "Era outra lei.", Conclusao.CONFIRMADO))])
    assert 'em 25/12/2026.\nO que mudou: a resposta era "Confirmado". Era outra lei.\n' in texto  # entre iguais, a última


def test_conclusao_antiga_nao_leva_o_icone_dela():
    texto = curta([corrigida(("substancial", 26, "n", Conclusao.CONTRADITO))])
    assert "✅" in texto and "❌" not in texto


def test_sem_espaco_sai_a_nota_e_fica_a_marca():
    velho = resposta.LinkAntigo(date(2020, 6, 29))

    def tres(nota):
        return curta(antigos=[velho], itens=[corrigida(("substancial", 26, nota, Conclusao.CONTRADITO), motivo="m" * MAX_MOTIVO, alegacao="a" * MAX_ALEGACAO,
                                url="https://x.br/" + "u" * 330)] * 3)  # fmt: skip

    cheia, vazia = tres("n" * MAX_NOTA), tres("n" * 9)
    assert vazia.count("O que mudou") == 3 and len(vazia) <= resposta.MAX_RESPOSTA
    assert "O que mudou" not in cheia and cheia.count("corrigida por uma pessoa") == 3 and cheia.endswith(CORRIGIDA)
    assert cheia.startswith(f"{velho}\n\n1. ") and vazia.startswith(f"{velho}\n\n1. ")


def test_so_a_parte_corrigida_e_marcada():
    texto = curta([checada(), corrigida(("substancial", 26, "n")), NaoChecada("B.", resposta.SEM_FONTE)])
    um, dois, tres = texto.split("\n\n")
    assert "por uma pessoa" in dois and "por uma pessoa" not in um + tres
    assert texto.endswith(CORRIGIDA) and texto.count("inteligência artificial") == 1


def test_o_detalhe_conta_as_outras_mudancas_sem_repetir():
    feitas = (
        ("substancial", 23, 'Dizia "X" em a.com.br.', Conclusao.ENGANOSO),
        ("substancial", 24, "Lido pela metade.", Conclusao.CONTRADITO),
        ("acrescimo", 25, "Fonte nova."),
        ("forma", 26, ""),
    )
    resumo, detalhe = expandida(corrigida(*feitas)).split("\n\n")
    assert 'O que mudou: a resposta era "Falso". Lido pela metade.' in resumo and "pela metade" not in detalhe
    assert detalhe.startswith(
        "- Correção de 23/12/2026: a resposta era \"Enganoso\". Dizia 'X' em a[.]com[.]br.\n"
        "- Atualização de 25/12/2026: Fonte nova.\n- TSE ("
    )
    assert "26/12/2026" not in detalhe and "O que mudou" not in expandida(checada())
