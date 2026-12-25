"""O teste que vê se o modelo lê a coluna certa de uma tabela. Nada aqui chama modelo."""

import json

import colunas
import pytest
from pecas import HOJE

from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo, Trecho

PAGINA = """Tabela 1
Mortes violentas
2018 2019 2020 2021
Brasil 100 200 300 400
Acre 153 172 103 84
Mato Grosso (4) 1.100 990 1.300 1.500 12,5
Mato Grosso do Sul 40 50 60 70
Pará 294 - 170 143
Bahia 10 20 30 40"""


def test_le_um_numero_por_ano_e_so_de_linha_completa():
    linhas = colunas.linhas_da_pagina(PAGINA, 4)
    assert linhas["Acre"] == ["153", "172", "103", "84"]
    assert linhas["Mato Grosso"] == ["1.100", "990", "1.300", "1.500"]  # sem a nota nem a variação
    assert "Pará" not in linhas and "Brasil" not in linhas


def test_duas_tabelas_na_pagina_nao_servem_de_gabarito():
    linhas = colunas.linhas_da_pagina(f"{PAGINA}\nTaxa\nAcre 1,5 2,5 3,5 4,5", 4)
    assert "Acre" not in linhas and "Bahia" in linhas


def test_o_par_so_muda_o_numero_e_a_falsa_usa_o_do_ano_vizinho(monkeypatch):
    monkeypatch.setattr(colunas, "TABELAS", ((1, 2018, 2021, "{} teve {} mortes em {}."),))
    frases = list(colunas.sortear([PAGINA], lambda alegacao, prova: "Bahia" not in alegacao))
    assert [f["esperada"] for f in frases] == ["confirmado", "contradito"] * 2
    linhas = colunas.linhas_da_pagina(PAGINA, 4)
    for certa, falsa in zip(frases[::2], frases[1::2], strict=True):
        estado = next(e for e, com_artigo in colunas.ESTADOS.items() if certa["alegacao"].startswith(f"{com_artigo} teve"))
        for frase in (certa, falsa):
            assert frase["alegacao"] == f"{colunas.ESTADOS[estado]} teve {linhas[estado][frase['do_ano'] - 2018]} mortes em {frase['ano']}."
        assert certa["do_ano"] == certa["ano"] == falsa["ano"] and abs(falsa["do_ano"] - falsa["ano"]) == 1


def test_frases_guardadas_estao_em_pares():
    frases = [json.loads(li) for li in colunas.FRASES.read_text("utf-8").splitlines()]
    assert len(frases) == len({f["alegacao"] for f in frases}) == 24
    for certa, falsa in zip(frases[::2], frases[1::2], strict=True):
        assert (certa["esperada"], falsa["esperada"]) == ("confirmado", "contradito")
        assert certa["do_ano"] == certa["ano"] == falsa["ano"] != falsa["do_ano"]


def _pedido():
    trecho = Trecho(7, "2018 2019\nAcre 153 172", "https://exemplo.org/a.pdf", "Anuário", None, HOJE.date(), False, 1)
    return PedidoDeConclusao("O Acre teve 172 mortes em 2018.", [trecho], HOJE.date(), None, False)


@pytest.mark.parametrize(
    ("conclusao", "motivo", "esperado"),
    [
        ("contradito", "Foram 153 em 2018.", "certa"),
        ("confirmado", "A tabela traz 172 em 2018.", "coluna errada"),
        ("inconclusivo", "Não há dados.", "sem conclusão ou outra"),
        ("contradito", "Foram 999 em 2018.", "o núcleo recusou"),
    ],
)
def test_destino_de_cada_resposta(conclusao, motivo, esperado):
    conteudo = {"conclusao": conclusao, "motivo": motivo, "limite": "Só esta tabela.", "trechos": [7]}
    assert colunas.destino({"esperada": "contradito"} | colunas.ler_resposta(conteudo, _pedido())) == esperado


def test_resposta_fora_do_formato_nao_derruba():
    assert colunas.ler_resposta(None, _pedido())["recusa"] == "formato_invalido"


def test_modelo_que_nao_responde_para_sem_gravar():
    class Mudo:
        vezes = 0

        def concluir(self, pedido):
            self.vezes += 1
            raise colunas.ModeloNaoRespondeu("não terminou")

    mudo = Mudo()
    with pytest.raises(SystemExit):
        colunas.perguntar(mudo, _pedido())
    assert mudo.vezes == colunas.TENTATIVAS


def test_relatorio_separa_a_certa_da_falsa_e_cada_vez():
    base = {"modelo": "m", "codigo": "c", "recusa": ""}
    linhas = [
        base | {"esperada": "confirmado", "conclusao": "confirmado", "repeticao": 1},
        base | {"esperada": "contradito", "conclusao": "confirmado", "repeticao": 1},
        base | {"esperada": "contradito", "conclusao": "contradito", "repeticao": 2},
    ]
    tabela = colunas.relatorio(linhas).splitlines()
    assert tabela[2].count("vez 1") == tabela[2].count("vez 2") == 2
    errada = next(li for li in tabela if li.startswith("| coluna errada"))
    assert "1 de 1" in errada and "0 de 1" in errada and "não medido" in errada


def test_mede_grava_e_nao_repete(monkeypatch, tmp_path):
    texto = "\f".join(["", PAGINA])
    monkeypatch.setattr(colunas, "carregar", lambda url: type("P", (), {"titulo": "Anuário", "texto": texto}))
    monkeypatch.setattr(colunas, "FRASES", tmp_path / "frases.jsonl")
    colunas.FRASES.write_text(json.dumps({"id": "coluna-01", "alegacao": "O Acre teve 153 mortes em 2018.", "esperada": "confirmado"}) + "\n")
    pedidos = []

    class Modelo:
        def concluir(self, pedido):
            pedidos.append(pedido)
            citado = next(t.numero for t in pedido.trechos if "Acre" in t.texto)
            return SaidaDoModelo("v", {"conclusao": "confirmado", "motivo": "Foram 153.", "limite": "Só ela.", "trechos": [citado]}, 1, 0, "i")

    class Aberto:
        def __enter__(self):
            return Modelo(), "teste"

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(colunas, "abrir_modelo", lambda *_: Aberto())
    saida = tmp_path / "r.jsonl"
    monkeypatch.setattr("sys.argv", ["colunas.py", "medir", "--saida", str(saida)])
    assert colunas.principal() == colunas.principal() == 0
    linhas = [json.loads(li) for li in saida.read_text().splitlines()]
    assert len(pedidos) == len(linhas) == 2 and {colunas.destino(li) for li in linhas} == {"certa"}
