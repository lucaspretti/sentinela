"""A conta de `experimentos/data_da_fonte.py`, com páginas inventadas."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experimentos"))

import data_da_fonte  # noqa: E402


def linha(url, antes, depois, veredito=None, rodada="desenho"):
    return {"rodada": rodada, "url": url, "antes": antes, "depois": depois} | ({"veredito": veredito} if veredito else {})


def test_conta_os_vereditos_e_confere_com_o_endereco():
    texto = data_da_fonte.relatar(
        [
            linha("https://a.br/2026/01/21/x", "2026-12-20", "2026-01-21", "corrigida"),
            linha("https://a.br/2026/01/22/x", "2026-01-22", None, "perdida", "9"),
            linha("https://a.br/2026/01/23/x", "2026-01-23", "2026-01-22", "virou errada", "9"),
            linha("https://a.br/x", "2026-01-22", "2026-01-22"),
        ]
    )
    assert "| Páginas | 2 | 2 | 4 |" in texto
    assert "| Certa, virou errada | 0 | 1 | 1 |" in texto
    assert "| Errada, ficou certa | 1 | 0 | 1 |" in texto
    assert "| Certa, saiu | 0 | 1 | 1 |" in texto
    assert "| Perda, entre as certas | 0 de 1 (0,0%) | 1 de 1 (100,0%) | 1 de 2 (50,0%) |" in texto
    assert "Páginas com a data no endereço: 3 de 4. Em 1, a data conferia com ele e deixou de conferir." in texto
    assert "| Confere | 2 | 1 |" in texto
    assert "| Não confere | 1 | 1 |" in texto
    assert "| Sem data | 0 | 1 |" in texto


@pytest.mark.parametrize("errada", [linha("https://a.br/x", "2026-01-22", None), linha("https://a.br/x", None, None, "perdida")])
def test_mudanca_sem_veredito_nao_vira_tabela(errada):
    with pytest.raises(SystemExit):
        data_da_fonte.relatar([errada])
