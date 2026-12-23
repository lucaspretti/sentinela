"""Tira dado pessoal do texto antes que ele siga para modelo, busca ou registro.

Reconhece telefone, e-mail, documento, endereço, conta e chave de acesso pelo formato.
Não reconhece nome de pessoa nem número escrito por extenso. Na dúvida entre deixar passar
um dado e apagar um número inocente, apaga.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from .segredos import FORMATO_DE_CHAVE

_S = r"[-.\s\u2010-\u2015\u2212]"  # separadores, com todos os tipos de traço
_INICIO = r"(?<!\d)(?<!\d[.,/-])"
# Toda repetição tem limite: sem isso, uma mensagem feita de propósito trava a expressão.
_LIGA = r"(?:\s{0,3}(?:n[uú]mero|n[º°o]?\.?|[ée]h?|:|-|=|#)){0,4}\s{0,3}"
_ANO = re.compile(r"(?:19|20)\d{2}")
_DATA = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{1,2}(-\d{1,2})?")

_REGRAS: list[tuple[str, re.Pattern[str]]] = [
    ("chave", FORMATO_DE_CHAVE),
    ("email", re.compile(r"[\w.+%-]{1,64}\s?@\s?[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}")),
    ("conta", re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)),  # Pix aleatória
    ("documento", re.compile(r"\b[A-Z0-9]{2}\.[A-Z0-9]{3}\.[A-Z0-9]{3}/[A-Z0-9]{4}-\d{2}\b", re.I)),  # CNPJ
    ("documento", re.compile(r"(?<!\d)\d{2}[.\s]?\d{3}[.\s]?\d{3}[/\s]\d{4}[-\s]?\d{2}(?!\d)")),  # CNPJ
    ("documento", re.compile(rf"(?<!\d)\d{{3}}{_S}{{0,2}}\d{{3}}{_S}{{0,2}}\d{{3}}[/]?{_S}{{0,3}}\d{{2}}(?!\d)")),  # CPF
    ("documento", re.compile(rf"{_INICIO}\d{{1,2}}\.\d{{3}}\.\d{{3}}\s?-\s?[\dX](?![\w])", re.I)),  # RG
    ("documento", re.compile(r"(?<!\d)\d{3}\.\d{5}\.\d{2}-?\d(?!\d)")),  # PIS
    ("documento", re.compile(r"(?<!\d)\d{3}(?:\s\d{4}){3}(?!\d)")),  # cartão do SUS
    ("numero", re.compile(rf"(?<!\d)\d{{4}}(?:{_S}\d{{4}}){{2,3}}(?!\d)")),  # cartão, título de eleitor
    (
        "telefone",
        re.compile(
            rf"{_INICIO}(?!0[3589]00)(?:\+?\s?55{_S}{{0,3}})?(?:\(\s?0?\d{{2}}\s?\)|0?\d{{2}})"
            rf"(?:{_S}{{0,3}}|/)(?:9{_S}?)?\d{{4}}{_S}{{0,3}}\d{{4}}(?!\d)"
        ),
    ),
    ("telefone", re.compile(rf"{_INICIO}(?:9{_S}?\d{{4}}{_S}{{0,3}}\d{{4}}|[2-5]\d{{3}}\s?-\s?\d{{4}})(?!\d)")),
    ("numero", re.compile(r"(?<!\d)(?<!\d[.,])\d{10,}+")),
    (
        "documento",
        re.compile(
            rf"\b(?:rg|identidade|cnh|passaporte|t[ií]tulo de eleitor|pis|nis|cns|cpf){_LIGA}"
            r"[A-Z]{0,2}\d[\d.\-/]{3,30}[\dX]",
            re.I,
        ),
    ),
    (
        "conta",
        re.compile(
            rf"\b(?:ag(?:[êe]ncia)?|conta(?:\s+corrente|\s+poupan[çc]a)?|c/?c|poupan[çc]a|pix){_LIGA}"
            r"\d[\d.\-]{2,30}[\dX]?(?!\d|\s*(?:reais|mil|pessoas))",
            re.I,
        ),
    ),
    ("endereco", re.compile(r"(?<!\d)(?:\d{5}\s?-\s?|\d{2}\.\d{3}-)\d{3}(?!\d)")),  # CEP
    ("endereco", re.compile(r"\bcep\b[\s:]*\d{8}(?!\d)", re.I)),
    (
        "endereco",
        re.compile(
            r"\b(?:rua|r\.|avenida|av\.?|travessa|alameda|estrada|rodovia|pra[çc]a|largo)\s+"
            # "a estrada foi fechada, 3 feridos" não é endereço: um verbo no meio desfaz
            r"(?:(?!(?:foi|foram|est[áa]|est[ãa]o|[ée]|era|ser[áa]|vai|v[ãa]o|tem|ficou|fica)\b)[\wÀ-ÿ.']{1,30}+\s{1,3}){0,5}?[\wÀ-ÿ.']{1,30}+\s{0,3}"
            r"(?:,\s*(?:n[º°o.]*\s*)?|\bn[º°o.]+\s*)\d{1,5}\b"
            r"(?:\s*,?\s*(?:ap(?:to|artamento)?|bl(?:oco)?|casa)\.?\s*\w{1,5})*",
            re.I,
        ),
    ),
    (  # sem vírgula nem "nº", só com nome próprio: "Rua das Flores 123"
        "endereco",
        re.compile(
            r"\b(?:[Rr]ua|[Aa]venida|[Aa]v\.?|[Tt]ravessa|[Aa]lameda)\s+"
            r"(?:(?:\d{1,2}\s{1,3})?d[aeo]s?\s{1,3}|e\s{1,3}|[A-ZÀ-Ý][\wÀ-ÿ.']{0,30}+\s{1,3}){1,6}\d{1,5}\b"
        ),
    ),
]


@dataclass(frozen=True)
class Filtrado:
    texto: str = field(repr=False)
    removidos: dict[str, int]


def _so_anos_ou_data(achado: str) -> bool:
    """ "2022-2026" e "23/12/2026" têm cara de número de telefone ou documento, e não são."""
    numero = re.search(r"\d(?:.*\d)?", achado, re.S)[0]
    return all(map(_ANO.fullmatch, re.findall(r"\d+", numero))) or _DATA.fullmatch(numero) is not None


def sem_invisiveis(texto: str) -> str:
    """Remove o que não se vê e serve para quebrar um número ou esconder uma frase."""
    texto = unicodedata.normalize("NFC", texto)
    return "".join(
        c for c in texto if c in "\n\t" or (unicodedata.category(c) not in ("Cc", "Cf", "Co", "Cs", "Me") and c != "\ufe0f")
    )


def filtrar(texto: str) -> Filtrado:
    removidos: Counter[str] = Counter()
    texto = sem_invisiveis(texto)
    antes = None
    while texto != antes:  # tirar um dado pode deixar outro à mostra; cada volta tira ao menos um
        antes = texto
        for tipo, regra in _REGRAS:

            def trocar(achado: re.Match[str], tipo: str = tipo) -> str:
                if tipo not in ("chave", "email", "endereco") and _so_anos_ou_data(achado[0]):
                    return achado[0]
                removidos[tipo] += 1
                return f"[{tipo} removido]"

            texto = regra.sub(trocar, texto)
    return Filtrado(texto, dict(removidos))


def tem_dado_pessoal(texto: str) -> bool:
    return bool(filtrar(texto).removidos)
