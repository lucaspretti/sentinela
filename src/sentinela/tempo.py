"""A ordem dos fatos: o que a alegação diz que veio depois, e se a fonte é de antes disso.

"Depois da eleição de 2026, o ministério avisou" não se confirma com um aviso de 2024. Conferir os fatos sem olhar a ordem
deles leva a dar a frase como verdadeira por engano (Barik, Hsu e Lee, *ChronoFact*, 2024, arXiv:2410.14964).

O código só aponta, e quem decide é o modelo. Data em português tem armadilha demais para uma regra barrar sozinha: em "Depois
da eleição de 2026, o novo presidente de Portugal tomou posse", a eleição é outra.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import NamedTuple

from .texto import normalizar

# Bom senso, não vem de fonte: anúncio costuma sair semanas antes. Sem folga, o aviso de setembro sobre outubro seria velho.
FOLGA = timedelta(days=90)

_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
_MES = "|".join(_MESES)
_ANO = r"((?:19|20)\d\d)\b"
# Procurados no texto normalizado: sem acento, maiúscula nem pontuação. "16/10/2026" vira "16 10 2026".
_DEPOIS = r"\b(?:depois d[aeo]s?|apos(?: [ao]s?)?)"
_DEPOIS_DA_DATA = re.compile(
    rf"{_DEPOIS}(?: dia| mes de| ano de)? (?:(?:(\d{{1,2}})o? (?:de )?)?({_MES}|\d{{1,2}}) (?:de )?)?{_ANO}"
)
_DEPOIS_DA_ELEICAO = re.compile(
    rf"{_DEPOIS} (?:(?:(primeiro|1o?)|(segundo|2o?)) turno)?(?: ?(?:d[ae]s? )?(?:eleicao|eleicoes))?"
    rf"(?: (?:presidencia|gera|municipa)(?:l|is))? (?:d[eo] |em )?{_ANO}"
)
_HA_POUCO = r"acab(?:a|am|ou|aram) de \w+r|(?:ante)?ontem|n?esta semana|semana passada|na ultima semana|n?este mes|mes passado"
_DEPOIS_DE_ALGO = r"depois|dps|apos|hoje|agora"
# "depois da eleição" e "após a eleição" dizem o mesmo: o que identifica é a primeira palavra comprida que vem depois.
_QUANDO = re.compile(rf"\b(?:(?:depois|dps|apos)\b(?:\W+\w{{1,3}}\b)*(?:\W+(\w+))?|{_HA_POUCO}|hoje|agora)\b")
_ATE_A_PAUSA = re.compile(r"[^,;:!?\n]{0,60}(?!\w)")
# Verbo no passado, do tipo "avisou", "recompôs", "foi": a alegação conta algo que aconteceu.
_PASSADO = re.compile(
    r"\b(?:\w{2,}(?:ou|eu|iu|aram|eram|iram)|foi|foram|fez|quis|disse|deu|teve|veio|houve|trouxe"
    r"|(?:re|com|recom|pro|im|ex|dis|su|o)?pos)\b"
)
_NAO_E_VERBO = frozenset("seu meu teu ateu museu europeu judeu plebeu chapeu ceu reu veu sou dou vou estou grou".split())


class Ordem(NamedTuple):
    marco: date | None  # quando foi o que veio antes, no calendário do Brasil, se o código sabe calcular
    limite: date  # fonte publicada antes deste dia não prova sozinha o que veio depois


def _domingo_de_outubro(ano: int, ultimo: bool) -> date:
    """O primeiro turno é no primeiro domingo de outubro, e o segundo, no último (Constituição, art. 28 e 29)."""
    domingos = [d for semana in calendar.monthcalendar(ano, 10) if (d := semana[calendar.SUNDAY])]
    return date(ano, 10, domingos[-1 if ultimo else 0])


def _dia_do_marco(simples: str) -> date | None:
    """O começo do período: na dúvida, a data mais antiga, para não avisar a mais."""
    if achada := _DEPOIS_DA_DATA.search(simples):
        dia, mes, ano = achada.groups()
        numero = 1 if not mes else int(mes) if mes.isdigit() else _MESES.index(mes) + 1
        try:
            return date(int(ano), numero, int(dia or 1))
        except ValueError:
            return None
    if (achada := _DEPOIS_DA_ELEICAO.search(simples)) and int(achada[3]) % 2 == 0:  # em ano ímpar é outra eleição
        return _domingo_de_outubro(int(achada[3]), bool(achada[2]))
    return None


def ordem_de(alegacao: str, referencia: date) -> Ordem | None:
    """O que a alegação diz que veio antes do fato. Nada, se ela não conta uma ordem, ou se fala do futuro."""
    simples = normalizar(alegacao)
    if dia := _dia_do_marco(simples):
        return Ordem(dia, dia - FOLGA) if dia <= referencia else None
    passado = any(m[0] not in _NAO_E_VERBO for m in _PASSADO.finditer(simples))
    if re.search(rf"\b(?:{_HA_POUCO})\b", simples) or (passado and re.search(rf"\b(?:{_DEPOIS_DE_ALGO})\b", simples)):
        return Ordem(None, referencia - FOLGA)  # "depois de reeleito", "ontem"
    return None


def diz_quando(plana: str, inicio: int = 0, fim: int | None = None) -> dict[str, tuple[int, int]]:
    """As expressões de tempo da frase, e onde está cada uma, até a primeira pausa. Recebe o texto sem acento nem maiúscula."""
    fim = len(plana) if fim is None else fim
    achadas: dict[str, tuple[int, int]] = {}
    for m in _QUANDO.finditer(plana, inicio, fim):
        achadas.setdefault(m[1] or m[0].split()[0], (m.start(), _ATE_A_PAUSA.match(plana, m.end(), fim).end()))
    return achadas
