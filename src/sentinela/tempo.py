"""A ordem dos fatos: o que a mensagem diz que veio depois, e se a fonte é de antes disso.

"Depois da eleição de 2026, o ministério avisou" não se confirma com um aviso de 2024. Conferir os fatos sem olhar a ordem
deles leva a dar a frase como verdadeira por engano (Barik, Hsu e Lee, *ChronoFact*, 2024, arXiv:2410.14964).

Fonte anterior nem sempre é fonte velha: o que foi anunciado em setembro para outubro vale. Por isso há uma folga, e só
entra aqui a alegação que conta algo já acontecido.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from .texto import normalizar

FOLGA = timedelta(days=90)  # bom senso, não vem de fonte: anúncio costuma sair semanas antes
RECENTE = timedelta(days=60)  # o que "acaba de" acontecer

_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
_MES = "|".join(_MESES)
# Procurados no texto normalizado: sem acento, maiúscula nem pontuação. "16/10/2026" vira "16 10 2026".
_DIA_MES_ANO = re.compile(rf"\b(\d{{1,2}})o? (?:de )?({_MES}|\d{{1,2}}) (?:de )?((?:19|20)\d\d)\b")
_MES_ANO = re.compile(rf"\b({_MES}) (?:de )?((?:19|20)\d\d)\b")
_ANO = re.compile(r"\b((?:19|20)\d\d)\b")
_SEGUNDO_TURNO = re.compile(r"\b(?:segundo|2o?) turno\b")
_VOTACAO = re.compile(r"\b(?:eleicao|eleicoes|turno)\b")

_DEPOIS = re.compile(r"\b(?:depois d[aeo]s?|depois que|ap[óo]s)\b((?:[^,;.!?]|(?<=\d)\.(?=\d)){0,100})", re.I)
_AGORA = re.compile(r"\b(?:acab(?:a|am|ou|aram) de|ontem|nesta semana|esta semana|neste mes|este mes)\b")
# Verbo no passado, do tipo "avisou", "recompôs", "foi": a alegação conta algo que aconteceu.
_PASSADO = re.compile(r"\b(?:\w{2,}(?:ou|eu|iu|aram|eram|iram)|foi|foram|fez|quis|disse|deu|teve|veio|(?:re|com|recom|pro|im|ex|dis|su|o)?pos)\b")
_NAO_E_VERBO = frozenset("seu meu teu ateu museu europeu judeu plebeu chapeu ceu reu veu sou dou vou estou grou".split())
# As palavras que dizem quando foi: até o ano, ou até a primeira pausa. Procuradas na frase sem acento nem maiúscula.
_QUANDO = re.compile(
    r"\b(?:depois d[aeo]s?|depois que|apos)\b(?:[^,;!?]{0,80}?\b(?:19|20)\d\d\b|(?: [\w-]+){1,5}(?=[,;:]|[.!?]*$))"
    r"|\b(?:ontem|nesta semana|esta semana|neste mes|este mes)\b"
)
_DATA_PROPRIA = re.compile(
    rf"\b(?:em|desde|ate|no ano de|antes d[aeo]) (?:\d{{1,2}}o? (?:de )?)?(?:(?:{_MES}|\d{{1,2}}) (?:de )?)?(?:19|20)\d\d\b"
)


@dataclass(frozen=True)
class Marco:
    """A alegação diz que algo aconteceu depois disto. Sem `dia`, o código não sabe quando foi ("depois de reeleito")."""

    dia: date | None


def datas_em(texto: str) -> list[date]:
    """As datas completas escritas no texto."""
    achadas = (_data(int(d), m, int(a)) for d, m, a in _DIA_MES_ANO.findall(normalizar(texto)))
    return [d for d in achadas if d]


def _data(dia: int, mes: str, ano: int) -> date | None:
    try:
        return date(ano, int(mes) if mes.isdigit() else _MESES.index(mes) + 1, dia)
    except ValueError:
        return None


def _domingo_de_outubro(ano: int, ultimo: bool) -> date:
    """O primeiro turno é no primeiro domingo de outubro, e o segundo, no último (Constituição, art. 28)."""
    domingos = [d for semana in calendar.monthcalendar(ano, 10) if (d := semana[calendar.SUNDAY])]
    return date(ano, 10, domingos[-1 if ultimo else 0])


def _dia_do_marco(simples: str) -> date | None:
    """O começo do período: na dúvida, a data mais antiga, para não recusar a mais."""
    if inteira := datas_em(simples):
        return inteira[0]
    ano = _ANO.search(simples)
    if ano and _VOTACAO.search(simples):
        return _domingo_de_outubro(int(ano[1]), bool(_SEGUNDO_TURNO.search(simples)))
    if mes := _MES_ANO.search(simples):
        return date(int(mes[2]), _MESES.index(mes[1]) + 1, 1)
    return date(int(ano[1]), 1, 1) if ano else None


def conta_o_passado(simples: str) -> bool:
    return any(m[0] not in _NAO_E_VERBO for m in _PASSADO.finditer(simples))


def marco_de(alegacao: str, referencia: date) -> Marco | None:
    """O que a alegação diz que veio antes do fato. Nada, se ela não conta uma ordem, ou se fala do futuro."""
    simples = normalizar(alegacao)
    if not conta_o_passado(simples) and not _AGORA.search(simples):
        return None
    if depois := _DEPOIS.search(alegacao):
        dia = _dia_do_marco(normalizar(depois[1]))
        return None if dia and dia > referencia else Marco(dia)
    return Marco(referencia - RECENTE) if _AGORA.search(simples) else None


def onde_diz_quando(plana: str, inicio: int, fim: int) -> tuple[int, int] | None:
    """Onde a frase traz "depois da eleição de 2026" ou "ontem". "Acaba de" não entra: não dá para pôr em outra frase."""
    achado = _QUANDO.search(plana, inicio, fim)
    return achado.span() if achado else None


def perdeu_o_quando(alegacao: str, reposta: str, referencia: date) -> bool:
    """Ela conta algo que aconteceu, não diz quando foi, e com aquelas palavras passa a dizer."""
    simples = normalizar(alegacao)
    if not conta_o_passado(simples) or _DATA_PROPRIA.search(simples) or marco_de(alegacao, referencia):
        return False
    return marco_de(reposta, referencia) is not None


def fonte_de_antes(marco: Marco, fontes: Iterable[tuple[date | None, str]], referencia: date) -> date | None:
    """A data da fonte mais nova, se até ela é de bem antes do marco. Página sem data vale pelas datas escritas no trecho."""
    datas = [d for publicada, texto in fontes for d in ([publicada] if publicada else datas_em(texto)) if d <= referencia]
    limite = (marco.dia or referencia) - FOLGA
    return max(datas) if datas and max(datas) < limite else None
