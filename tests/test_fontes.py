"""O encaixe das fontes: o que entra por ele, o que o agente vê e o que acontece quando uma fonte não responde (#69)."""

import json
from dataclasses import dataclass

import pytest
from fontes import Fonte, FonteFalhou, consultar_todas, ferramentas, registrar, usar


@dataclass(frozen=True)
class Achou:
    texto: str


def fonte(nome, consultar=lambda alvo, meios: Achou(f"{alvo} {meios}"), **resto):
    return Fonte(nome, f"a {nome}", f"Diz o que sabe a {nome}.", consultar, **resto)


def cai(alvo, meios):
    raise FonteFalhou


def pedir(fontes, nome, argumentos, conferir=str.lower):
    r = usar(fontes, nome, argumentos, "alvo", conferir, "m")
    assert set(r) == {"content", "isError"} and [c["type"] for c in r["content"]] == ["text"]
    return r["isError"], r["content"][0]["text"]


def test_a_que_nao_respondeu_fica_anotada_e_as_outras_seguem():
    fontes = registrar(fonte("primeira"), fonte("caida", cai), fonte("ultima"), fonte("sem_acesso", None, falta="conta"))
    vieram, mudas = consultar_todas(fontes, "x", "m")
    assert vieram == [Achou("x m")] * 2 and [f.nome for f in mudas] == ["caida"]


def test_sem_a_fonte_necessaria_nao_ha_resposta():
    with pytest.raises(FonteFalhou):
        consultar_todas(registrar(fonte("caida", cai, necessaria=True)), "x", "m")


def test_defeito_no_plugin_nao_passa_por_fonte_muda():
    def quebra(alvo, meios):
        raise KeyError("campo")

    with pytest.raises(KeyError):
        consultar_todas(registrar(fonte("quebrada", quebra)), "x", "m")


@pytest.mark.parametrize("descrita", [{"consultar": None}, {"falta": "conta"}, {"nome": "Com Espaço"}])
def test_fonte_mal_descrita_nao_entra(descrita):
    with pytest.raises(ValueError):
        fonte(**({"nome": "uma_fonte"} | descrita))
    with pytest.raises(ValueError):
        registrar(fonte("igual"), fonte("igual"))


def test_a_ferramenta_sai_no_formato_do_mcp_e_so_com_as_ligadas():
    (dela,) = ferramentas([fonte("primeira"), fonte("sem_acesso", None, falta="conta")], "alvo", "O que procurar.")
    assert dela["name"] == "primeira" and dela["description"] == "Diz o que sabe a primeira."
    assert dela["inputSchema"]["required"] == ["alvo"] and dela["inputSchema"]["additionalProperties"] is False


def test_a_chamada_do_agente_e_conferida_e_o_erro_diz_o_que_houve():
    fontes = registrar(fonte("primeira"), fonte("caida", cai, necessaria=True), fonte("sem_acesso", None, falta="conta na casa"))
    erro, texto = pedir(fontes, "primeira", {"alvo": "X"})
    assert not erro and json.loads(texto) == {"texto": "x m"}
    assert pedir(fontes, "inventada", {"alvo": "x"}) == (True, "Não existe ferramenta com esse nome.")
    assert "conta na casa" in pedir(fontes, "sem_acesso", {"alvo": "x"})[1]
    assert "não quer dizer que nada consta" in pedir(fontes, "caida", {"alvo": "x"})[1]
    for errado in ({}, {"alvo": 1}, {"alvo": "x", "mais": "y"}, "x", None):
        assert pedir(fontes, "primeira", errado)[0]
    assert pedir(fontes, ["primeira"], {"alvo": "x"})[0]


def test_endereco_recusado_nao_volta_no_erro():
    def recusa(texto):
        raise ValueError(texto)

    erro, texto = pedir(registrar(fonte("primeira")), "primeira", {"alvo": "segredo"}, recusa)
    assert erro and "segredo" not in texto
