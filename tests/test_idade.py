"""A conta do aviso de página antiga em páginas de verdade (#96)."""

from datetime import date
from pathlib import Path

import idade
import pytest
from relatar import ler_linhas

LIDAS = ler_linhas(idade.GUARDADO)


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://a.br/noticia/2026/01/21/x.ghtml", (date(2026, 1, 21), date(2026, 1, 21))),
        ("https://a.br/noticia/2024-02/x", (date(2024, 2, 1), date(2024, 2, 29))),
        ("https://a.br/noticias/2026/marco/x", (date(2026, 3, 1), date(2026, 3, 31))),
        ("https://a.br/noticias/2022/Outubro/x", (date(2022, 10, 1), date(2022, 10, 31))),
        ("https://a.br/2026/bolsa-familia/x", None),
        ("https://a.br/2026/13/x", None),
        ("https://a.br/2026/02/30/x", None),
        ("https://a.br/x", None),
    ],
)
def test_a_data_que_o_endereco_traz(url, esperado):
    assert idade.do_endereco(url) == esperado


def test_conta_o_aviso_que_faltou_e_o_que_sobrou():
    lida = {"lida_em": "2026-12-26"}
    relato = idade.relatar(
        [
            lida | {"url": "https://a.br/2020/06/29/x", "publicada_em": "2020-06-29"},
            lida | {"url": "https://a.br/2020/06/30/x", "publicada_em": None},
            lida | {"url": "https://b.br/2026/12/20/x", "publicada_em": "2019-01-01"},
            lida | {"url": "https://b.br/2026/09/x", "publicada_em": "2026-09-10"},
            lida | {"url": "https://c.br/2026/09/01/x", "recusa": "pagina_indisponivel"},
        ]
    )
    assert "5 endereços com data, de 3 sites. 4 páginas abriram. Em 1," in relato
    assert [li.split(" | ")[1].strip(" |") for li in relato.split("\n") if " de " in li and li.startswith("|")] == ["3 de 4", "2 de 3", "1 de 2", "1 de 1"]


def test_nenhum_endereco_veio_da_avaliacao_nem_da_reserva():
    """`enderecos` já tira os dois conjuntos. Uma medição nova pode trazer mais endereços, e o arquivo guardado fica como está."""
    assert {li["url"] for li in LIDAS} <= set(idade.enderecos())


def test_a_tabela_do_documento_sai_do_resultado():
    """Se falhar: uv run python experimentos/idade.py relatar"""
    assert idade.relatar(LIDAS) in (Path(__file__).parent.parent / "docs/avaliacao.md").read_text("utf-8")
