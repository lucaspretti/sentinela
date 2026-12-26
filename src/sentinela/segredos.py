"""Chaves de acesso: como carregar uma sem mostrar, e como reconhecer uma perdida num texto."""

from __future__ import annotations

import os
import re

# Formatos públicos das chaves dos serviços previstos e dos mais comuns.
FORMATO_DE_CHAVE = re.compile(
    r"""
      \bsk-[A-Za-z0-9_-]{20,}                # Anthropic e OpenAI
    | \btvly-[A-Za-z0-9_-]{16,}              # Tavily
    | \bAIza[0-9A-Za-z_-]{35}                # Google
    | \bEAA[A-Za-z0-9]{60,}                  # Meta
    | \bgh[pousr]_[A-Za-z0-9]{36,}           # GitHub
    | \bgithub_pat_[A-Za-z0-9_]{40,}
    | \bAKIA[0-9A-Z]{16}\b                   # AWS
    | \bxox[abeoprs]-[A-Za-z0-9-]{10,}       # Slack
    | \beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]+ # JWT
    | -----BEGIN\ [A-Z ]*PRIVATE\ KEY-----
    """,
    re.VERBOSE,
)


def tem_chave(texto: str) -> bool:
    return FORMATO_DE_CHAVE.search(texto) is not None


class Segredo:
    """Um valor que não aparece em `repr`, `str` nem em mensagens de erro."""

    __slots__ = ("_valor",)

    def __init__(self, valor: str):
        if len(valor) < 16:
            raise ValueError("segredo curto demais")
        self._valor = valor

    def revelar(self) -> str:
        return self._valor

    def esta_em(self, texto: str) -> bool:
        return self._valor in texto

    def __repr__(self) -> str:
        return "Segredo(***)"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("um segredo não é serializado")


def do_ambiente(nome: str) -> Segredo | None:
    """Nunca por argumento de comando: ficaria no histórico do terminal e na lista de processos."""
    valor = os.environ.get(nome)
    return Segredo(valor) if valor else None
