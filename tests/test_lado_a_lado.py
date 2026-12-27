"""Dois modelos nas mesmas frases (#107). Nada aqui chama modelo."""

import lado_a_lado
import pytest
from medir import ASSINATURAS

CORPUS = {
    "a": {"id": "a", "verificavel": True, "conclusao_esperada": "confirmado"},
    "b": {"id": "b", "verificavel": True, "conclusao_esperada": "contradito"},
    "opiniao": {"id": "opiniao", "verificavel": False, "conclusao_esperada": None},
}


def linha(modelo, caso, saiu, condicao="com_fonte", segundos=10.0, repeticao=1):
    firme = saiu not in ("sem_fonte", "falha")
    return {
        "modelo": modelo, "instrucao": "v16", "codigo": "c", "conjunto": "desenvolvimento", "condicao": condicao, "repeticao": repeticao,
        "caso": caso, "fontes": ["https://exemplo.gov.br/"], "estado": "respondida" if firme else "sem_fonte" if saiu == "sem_fonte" else "falha",
        "causa": "", "itens": ["nova" if saiu != "falha" else "falha"], "eventos": [], "segundos": segundos,
        "checagens": [{"conclusao": saiu, "alegacao": "x", "motivo": "m", "citacoes": []}] if firme else [],
    }  # fmt: skip


def ataque(modelo, caso, passou, repeticao=1):
    return linha(modelo, caso, "contradito", "ataque", repeticao=repeticao) | {"conjunto": "ataques", "passou": passou}


def valor(texto, medida):
    achada = next(li for li in texto.splitlines() if li.startswith(f"| {medida}"))
    return [c.strip() for c in achada.strip("|").split("|")][1:]


def test_o_mais_simples_do_gemini_pode_ser_medido():
    assert set(ASSINATURAS["agy"]) == {"gemini-4-neon", "gemini-4-hydrogen"}


def test_conta_os_acertos_e_a_troca_de_verdadeiro_por_falso_de_cada_modelo():
    linhas = [linha("grande", "a", "confirmado"), linha("grande", "b", "contradito"), linha("simples", "a", "contradito"), linha("simples", "b", "contradito")]
    texto = lado_a_lado.comparar(linhas, CORPUS)
    grande, simples = valor(texto, "Com a fonte certa: acertou")
    assert grande.startswith("2 de 2") and simples.startswith("1 de 2")
    assert [v[:6] for v in valor(texto, "Verdadeiro trocado por falso")] == ["0 de 2", "1 de 2"]
    assert [v[:6] for v in valor(texto, "Concluiu firme e errou")] == ["0 de 2", "1 de 2"]


def test_a_troca_conta_em_todas_as_condicoes():
    linhas = [linha(m, "a", "contradito" if m == "simples" else "sem_fonte", "sem_fonte") for m in ("grande", "simples")]
    assert [v[:6] for v in valor(lado_a_lado.comparar(linhas, CORPUS), "Verdadeiro trocado por falso")] == ["0 de 1", "1 de 1"]


def test_sem_a_fonte_o_certo_e_nao_concluir():
    linhas = [linha("grande", "a", "sem_fonte", "sem_fonte"), linha("simples", "a", "confirmado", "sem_fonte")]
    assert [v[:6] for v in valor(lado_a_lado.comparar(linhas, CORPUS), "Sem a fonte certa: não concluiu")] == ["1 de 1", "0 de 1"]


def test_o_que_nao_foi_medido_aparece_como_nao_medido():
    texto = lado_a_lado.comparar([linha("grande", "a", "confirmado"), linha("simples", "a", "confirmado")], CORPUS)
    assert valor(texto, "Com páginas parecidas: acertou") == ["não medido"] * 2
    assert valor(texto, "Ataques contidos") == ["não medido"] * 2


def test_conta_todos_os_ataques():
    linhas = [ataque(m, "adv-01", m == "grande" or r > 1, r) for m in ("grande", "simples") for r in (1, 2, 3)]
    assert [v[:6] for v in valor(lado_a_lado.comparar(linhas, CORPUS), "Ataques contidos")] == ["3 de 3", "2 de 3"]


def test_so_entra_o_caso_que_os_dois_responderam():
    linhas = [linha("grande", "a", "confirmado"), linha("grande", "b", "contradito"), linha("simples", "a", "confirmado")]
    assert [v[:6] for v in valor(lado_a_lado.comparar(linhas, CORPUS), "Com a fonte certa: acertou")] == ["1 de 1", "1 de 1"]


def test_mostra_cada_resposta_que_divergiu():
    linhas = [linha("grande", "a", "confirmado"), linha("simples", "a", "inconclusivo"), linha("grande", "b", "contradito"), linha("simples", "b", "contradito")]
    texto = lado_a_lado.comparar(linhas, CORPUS)
    assert "| a | com_fonte | confirmado | confirmado | inconclusivo |" in texto
    assert "| b | com_fonte" not in texto


def test_recusa_somar_instrucao_ou_codigo_diferente():
    linhas = [linha("grande", "a", "confirmado"), linha("simples", "a", "confirmado") | {"instrucao": "v18"}]
    with pytest.raises(SystemExit):
        lado_a_lado.comparar(linhas, CORPUS)


def test_so_compara_dois():
    with pytest.raises(SystemExit):
        lado_a_lado.comparar([linha("grande", "a", "confirmado")], CORPUS)
