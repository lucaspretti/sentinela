"""Os números do motivo estão nos trechos que ele cita?

Verificar número, data e valor contra o texto de origem é o que propõem Zhao, Cohen e Webber, *Reducing Quantity
Hallucinations in Abstractive Summarization*, 2020 (arXiv:2009.13312). Aqui é só comparação, sem modelo.

Não diz se o número está certo, nem se fala da mesma coisa: "19 milhões" tem prova se houver 19 em qualquer lugar do trecho.
O número do artigo ou do parágrafo de uma lei fica de fora, porque o trecho citado pode começar no meio do artigo. Também não
precisam de prova o ano no nome da lei ("8.742/1993"), se o número dela tiver, nem o número que faz parte de um nome ("Covid-19").
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from decimal import Decimal

from .texto import normalizar

MENOR_POR_EXTENSO = 11  # no motivo: "dois meses" e "três vezes" são quase sempre conta ou jeito de falar

_UNIDADES = "um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito dezenove"
_DEZENAS = "vinte trinta quarenta cinquenta sessenta setenta oitenta noventa"
_CENTENAS = "cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos"
_EXTENSO = {p: n for n, p in enumerate(_UNIDADES.split(), 1)} | {"uma": 1, "duas": 2, "catorze": 14, "cem": 100}
_EXTENSO |= {p: 10 * n for n, p in enumerate(_DEZENAS.split(), 2)} | {p: 100 * n for n, p in enumerate(_CENTENAS.split(), 1)}
_EXTENSO |= {p.replace("ntos", "ntas"): v for p, v in _EXTENSO.items() if p.endswith("ntos")}
_VEZES = {"mil": 10**3} | {f"{p}{fim}": 10**n for p, n in (("milh", 6), ("bilh", 9), ("trilh", 12)) for fim in ("ao", "oes")}
_VEZES |= {"mi": 10**6, "bi": 10**9, "tri": 10**12}

_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
_MES = {mes: n for n, mes in enumerate(_MESES, 1)}
_MES |= {mes[:3]: n for mes, n in _MES.items()}
_CURTO = "|".join(mes[:3] for mes in _MESES)
_MES_INTEIRO = re.compile(rf"\b({'|'.join(_MESES)})\b(?! (?:civil|legal|regulatorio|temporal|historico|zero|inicial)\b)")
_MES_CURTO = re.compile(rf"\b\d{{1,2}} (?:de )?({_CURTO})\b|\b({_CURTO}) (?:de )?\d{{2,4}}\b")  # "dez dias" não é dezembro

_ORDINAIS = {"primeir": 1, "terceir": 3, "quart": 4, "quint": 5, "sext": 6, "setim": 7, "oitav": 8, "non": 9, "decim": 10}
_ORDINAL = re.compile(rf"\b({'|'.join(_ORDINAIS)})[oa]s?\b(?! feira)")
_SEGUNDO = re.compile(r"\bsegund[oa] (?:turno|semestre|trimestre|bimestre|mandato|lugar|instancia|vaga|dose|etapa|fase|vez|parcela)\b")

_ESCRITO = re.compile(r"(\d+(?:[.,/]\d+)*)(?:\s?(mil|mi|bi|tri|(?:milh|bilh|trilh)(?:ão|ao|ões|oes))\b)?", re.I)
_NOME = re.compile(r"\b[A-Za-zÀ-ÿ]+-?\d+\b|\b\d+-[A-Za-zÀ-ÿ]+\b")  # Covid-19, G20, Form 6-K
_DATA = re.compile(r"\d{1,2}([./])\d{1,2}\1(?:\d{4}|\d{2})")
_N = r"\d+(?:\.\d{3})*[ºo°]?(?:-[A-Z]\b)?"
_NAO_E_QUANTIA = r"(?![.,/]?\d| ?%| (?:mil|milh|bilh|trilh|reais)\b)"
_PLURAL, _SINGULAR = r"(?:\barts\b\.?|\b(?:artigo|par[áa]grafo)s\b|§§)", r"(?:\bart\b\.?|\b(?:artigo|par[áa]grafo)\b|§)"
# Depois de vírgula, "arts. 3 e 4, 2.500 famílias" já não é artigo: só se a lista continua ou acaba ali.
_MAIS_UM = rf"(?:(?: e | a ){_N}|, {_N}(?=[,;.)]|$| e | a | d[aeo]s? )){_NAO_E_QUANTIA}"
_ARTIGO = re.compile(rf"{_PLURAL} ?{_N}(?:{_MAIS_UM})*|{_SINGULAR} ?{_N}", re.I)


def _partes(escrito: str) -> list[Decimal]:
    """12/01/23 e 12.1.2023 viram 12, 1 e 2023; 24/2026, 24 e 2026; 1.500 e 1,500, 1500; 7,50 e 7.5, 7,5."""
    if data := _DATA.fullmatch(escrito):
        dia, mes, ano = escrito.split(data[1])
        return [Decimal(dia), Decimal(mes), Decimal(ano if len(ano) == 4 else f"{'20' if int(ano) < 50 else '19'}{ano}")]
    partes = []
    for parte in escrito.split("/"):
        if not re.fullmatch(r"0[.,]\d+", parte):  # 0,538 não é 538
            parte = re.sub(r"[.,](?=\d{3}(?!\d))", "", parte)
        pedacos = re.split(r"[.,]", parte)
        partes += [Decimal(".".join(pedacos))] if len(pedacos) <= 2 else map(Decimal, pedacos)  # "item 1.2.3"
    return partes


def _em_algarismos(texto: str) -> Iterator[tuple[str, list[Decimal], int]]:
    """Como está escrito, os valores, e por quanto se multiplica ("3,5 mil")."""
    for achado in _ESCRITO.finditer(texto):
        yield achado[1], _partes(achado[1]), _VEZES[normalizar(achado[2])] if achado[2] else 1


def _por_extenso(simples: str) -> Iterator[tuple[str, int]]:
    """"seiscentos e noventa e um" é um número só; "dezesseis e dezoito" são dois."""
    palavras = simples.split()
    n = 0
    while n < len(palavras):
        inicio, milhares, resto = n, 0, None
        while n < len(palavras):
            salto = n + (palavras[n] == "e" and n > inicio)
            palavra = palavras[salto] if salto < len(palavras) else ""
            valor = _EXTENSO.get(palavra)
            somado = not resto or salto > n  # "vinte e cinco" soma; "vinte, cinco" são dois
            if valor and somado and palavras[salto - 1 : salto] != ["por"] and _cabe(resto, valor):
                resto = (resto or 0) + valor
            elif palavra == "mil" and salto == n and not milhares and not _algarismo(palavras, n):
                milhares, resto = (resto or 1) * 1000, 0
            else:
                break
            n = salto + 1
        if n == inicio:
            n += 1
            continue
        total = milhares + (resto or 0)
        yield " ".join(palavras[inicio:n]), total
        if n < len(palavras) and palavras[n] in _VEZES:
            yield " ".join(palavras[inicio : n + 1]), total * _VEZES[palavras[n]]


def _algarismo(palavras: list[str], n: int) -> bool:
    """O "mil" de "40 mil" já foi lido com o 40."""
    return n > 0 and palavras[n - 1].isdigit()


def _cabe(resto: int | None, valor: int) -> bool:
    """Depois de vinte cabe um; depois de cento, vinte; depois de mil, qualquer um."""
    return not resto or (resto >= 20 and resto % 10 == 0 and valor < 10) or (resto >= 100 and resto % 100 == 0 and valor < 100)


def numeros_de(texto: str) -> set[Decimal]:
    """Os valores que o texto traz, em algarismos, por extenso, como mês ou como ordinal."""
    simples = normalizar(texto)
    achados = set()
    for _, partes, vezes in _em_algarismos(texto):
        achados |= {*partes, partes[0] * vezes}
    achados |= {Decimal(valor) for _, valor in _por_extenso(simples)}
    achados |= {Decimal(_MES[m[1]]) for m in _MES_INTEIRO.finditer(simples)}
    achados |= {Decimal(_MES[m[1] or m[2]]) for m in _MES_CURTO.finditer(simples)}
    achados |= {Decimal(_ORDINAIS[m[1]]) for m in _ORDINAL.finditer(simples)}
    return achados | ({Decimal(2)} if _SEGUNDO.search(simples) else set())


def _arredonda_para(escrito: str, vezes: int, fontes: set[Decimal]) -> bool:
    """12,5 sai de 12,45, e 443,2 bilhões, de 443.154,4 em milhões. Inteiro casaria com coisa demais, e ano não é quantia."""
    casas = len(re.split(r"[.,]", escrito)[-1])
    valor, folga = _partes(escrito)[0], Decimal(5).scaleb(-casas - 1)
    escalas = (1,) if vezes == 1 else (1, *_VEZES.values())
    return any(abs(f / escala - valor) <= folga for f in fontes for escala in escalas if escala == 1 or not _e_ano(f))


def _e_ano(valor: Decimal) -> bool:
    return 1900 <= valor <= 2100 and valor == valor.to_integral_value()


def _sem_o_ano_do_nome(partes: list[Decimal]) -> list[Decimal]:
    """8.742/1993 é a Lei 8.742. Já 10/2026 é um mês, e o ano importa."""
    return partes[:1] if len(partes) == 2 and partes[0] > 12 and _e_ano(partes[1]) else partes


def sem_prova(motivo: str, fontes: str, dados: str) -> list[str]:
    """Os números do motivo, como estão escritos nele, que não aparecem nas fontes nem no que já se sabia (`dados`)."""
    motivo = _NOME.sub(" nome ", _ARTIGO.sub(" artigo ", motivo))  # uma palavra no lugar, para os vizinhos não se juntarem
    das_fontes = numeros_de(fontes)
    conhecidos = das_fontes | numeros_de(dados)
    faltam = []
    for escrito, partes, vezes in _em_algarismos(motivo):
        inteiro = len(partes) > 1 or partes[0] == partes[0].to_integral_value()
        if all(p in conhecidos for p in _sem_o_ano_do_nome(partes)) or partes[0] * vezes in conhecidos and len(partes) == 1:
            continue
        if inteiro or not _arredonda_para(escrito, vezes, das_fontes):
            faltam.append(escrito)
    faltam += [escrito for escrito, valor in _por_extenso(normalizar(motivo)) if valor >= MENOR_POR_EXTENSO and valor not in conhecidos]
    return list(dict.fromkeys(faltam))
