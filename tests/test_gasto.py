"""A conta de quanto cada modelo gastaria (#107). Nada aqui chama modelo."""

import gasto
import modelo_agy
import pytest


def test_o_peso_do_agy_sai_e_a_saida_custa_mais():
    # Duas frases, uma chamada cada: 1.000 de entrada e 200 de saída por frase, sem o que é do `agy`.
    linhas = [{"modelo": m, "casos": ["a", "b"], "chamadas": [[modelo_agy.PESO_DO_AGY[m] + 1_000, 200]] * 2} for m in gasto.PRECOS]
    texto = gasto.relatar(linhas)
    assert "| Tokens de entrada por frase | 1.000 | 1.000 |" in texto and "| 200 | 200 |" in texto
    assert "| Mil frases custariam | US$ 6 | US$ 3 |" in texto  # 1.000 x 3 + 200 x 15, por milhão, vezes mil


def test_frase_sem_resposta_nao_entra_na_conta(monkeypatch):
    monkeypatch.setattr(gasto, "Acervo", lambda *_: type("A", (), {"fontes": lambda *_: []})())
    monkeypatch.setattr(gasto, "medir", lambda c, *_: {"estado": "falha" if c["id"] == "dev-08" else "respondida"})
    with pytest.raises(SystemExit, match="dev-08"):
        gasto.medir_gasto("gemini-4-neon")


def test_so_ha_preco_de_modelo_com_peso_conhecido():
    assert set(gasto.PRECOS) == set(modelo_agy.PESO_DO_AGY)
