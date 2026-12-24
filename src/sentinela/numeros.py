"""Os números do motivo estão nos trechos que ele cita?

Verificar número, data e valor contra o texto de origem é o que propõem Zhao, Cohen e Webber, *Reducing Quantity
Hallucinations in Abstractive Summarization*, 2020 (arXiv:2009.13312). Aqui é só comparação, sem modelo.

Não diz se o número está certo, nem se fala da mesma coisa: "19 milhões" tem prova se houver 19 em qualquer lugar do trecho.
O número do artigo ou do parágrafo de uma lei fica de fora, porque o trecho citado pode começar no meio do artigo.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .texto import normalizar

_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
_EXTENSO = dict(zip("um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze".split(), range(1, 16), strict=True))
_EXTENSO |= {"uma": 1, "duas": 2, "catorze": 14, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19}
_EXTENSO |= dict(zip("vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split(), range(20, 100, 10), strict=True))
_EXTENSO |= {"cem": 100, "cento": 100, "duzentos": 200, "trezentos": 300, "quinhentos": 500}
_POR_EXTENSO = re.compile(rf"\b(?:{'|'.join(_EXTENSO)})(?: e (?:{'|'.join(_EXTENSO)}))*\b")
_NUMERO = re.compile(r"\d+(?:[.,/]\d+)*")
_N = r"\d+(?:\.\d{3})*[ºo°]?(?:-[A-Z]\b)?"
# "art. 198, 45% dos inscritos": depois da vírgula, só é outro artigo se a palavra estiver no plural.
_PLURAL, _SINGULAR = r"(?:\barts\b\.?|\b(?:artigo|par[áa]grafo)s\b|§§)", r"(?:\bart\b\.?|\b(?:artigo|par[áa]grafo)\b|§)"
_ARTIGO = re.compile(rf"{_PLURAL} ?{_N}(?:(?:, | e | a ){_N}(?! ?[%\d]))*|{_SINGULAR} ?{_N}", re.I)


def _partes(numero: str) -> list[str]:
    """Num formato só: 01/2026, 7,50, 853.2 e 1.500 viram 1 e 2026, 7,5, 853,2 e 1500."""
    partes = [re.sub(r"[.,](?=\d{3}(?!\d))", "", parte).replace(".", ",") for parte in numero.split("/")]
    partes = [parte.rstrip("0").rstrip(",") if "," in parte else parte for parte in partes]
    return [parte.lstrip("0") or "0" for parte in partes]


def em_algarismos(texto: str) -> set[str]:
    return {parte for numero in _NUMERO.findall(texto) for parte in _partes(numero)}


def numeros_de(texto: str) -> set[str]:
    """Comparáveis entre "12/01/2023" e "12 de janeiro de 2023", ou entre "21" e "vinte e um"."""
    simples = normalizar(texto)
    achados = em_algarismos(texto)
    achados |= {str(n) for n, mes in enumerate(_MESES, 1) if re.search(rf"\b{mes[:3]}(?:{mes[3:]})?\b", simples)}
    return achados | {str(sum(_EXTENSO[p] for p in junto.split(" e "))) for junto in _POR_EXTENSO.findall(simples)}


def _valor(numero: str) -> float:
    return float(numero.replace(",", ".", 1).replace(",", ""))


def _arredonda_para(numero: str, fontes: Iterable[float]) -> bool:
    """Só número com vírgula: 443,2 (bilhões) sai de 443.154,4 (milhões). Inteiro casaria com coisa demais."""
    if "," not in numero:
        return False
    casas, valor = len(numero.split(",")[1]), _valor(numero)
    return any(round(fonte / escala, casas) == valor for fonte in fontes for escala in (1, 1e3, 1e6, 1e9))


def sem_prova(motivo: str, fontes: str, dados: str) -> list[str]:
    """Os números do motivo, como estão escritos nele, que não aparecem nas fontes nem no que já se sabia (`dados`)."""
    conhecidos = numeros_de(f"{fontes} {dados}")
    valores = [_valor(n) for n in em_algarismos(fontes)]
    faltam = [
        numero
        for numero in _NUMERO.findall(_ARTIGO.sub(" ", motivo))
        if any(parte not in conhecidos and not _arredonda_para(parte, valores) for parte in _partes(numero))
    ]
    return list(dict.fromkeys(faltam))
