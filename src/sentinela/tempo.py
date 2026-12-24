"""A ordem dos fatos: o que a alegação diz que veio depois, e se a fonte é de antes disso.

"Depois da eleição de 2026, o ministério avisou" não se confirma com um aviso de 2024. Conferir os fatos sem olhar a ordem
deles leva a dar a frase como verdadeira por engano (Barik, Hsu e Lee, *ChronoFact*, 2024, arXiv:2410.14964).

Fonte anterior nem sempre é fonte velha: o que foi anunciado em setembro para outubro vale. Por isso há uma folga. E o código
só tem certeza da frase que começa por "Depois de" uma data que ele sabe calcular. No resto, quem decide é o modelo, avisado.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from .texto import normalizar

FOLGA = timedelta(days=90)  # bom senso, não vem de fonte: anúncio costuma sair semanas antes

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
# Só "Depois da eleição de 2026, ...", no começo. Em "Não foi depois de..." e "eleição de 2026 em Portugal", a data não serve.
_ABRE_A_FRASE = re.compile(r"\W*(?:depois|ap[óo]s)\b[^,;:.!?\n]*(?:19|20)\d\d\s*,", re.I)
_ACABA_DE = r"acab(?:a|am|ou|aram) de \w+r"
_QUANDO = re.compile(
    rf"\b(?:(depois|dps|apos)|{_ACABA_DE}|(?:ante)?ontem|n?esta semana|semana passada|na ultima semana|n?este mes|mes passado|hoje|agora)\b"
)
_ATE_A_PAUSA = re.compile(r"[^,;:!?\n]{0,60}(?!\w)")
# Verbo no passado, do tipo "avisou", "recompôs", "foi": a alegação conta algo que aconteceu.
_PASSADO = re.compile(
    r"\b(?:\w{2,}(?:ou|eu|iu|aram|eram|iram)|foi|foram|fez|quis|disse|deu|teve|veio|houve|trouxe"
    r"|(?:re|com|recom|pro|im|ex|dis|su|o)?pos)\b"
)
_NAO_E_VERBO = frozenset("seu meu teu ateu museu europeu judeu plebeu chapeu ceu reu veu sou dou vou estou grou".split())


@dataclass(frozen=True)
class Marco:
    """A alegação diz que algo aconteceu depois disto. Sem `dia`, o código não sabe quando foi ("depois de reeleito", "ontem")."""

    dia: date | None
    certo: bool  # sem dúvida sobre a data nem sobre o que ela data


def _domingo_de_outubro(ano: int, ultimo: bool) -> date:
    """O primeiro turno é no primeiro domingo de outubro, e o segundo, no último (Constituição, art. 28 e 29)."""
    domingos = [d for semana in calendar.monthcalendar(ano, 10) if (d := semana[calendar.SUNDAY])]
    return date(ano, 10, domingos[-1 if ultimo else 0])


def _dia_do_marco(simples: str) -> date | None:
    """O começo do período: na dúvida, a data mais antiga, para não recusar a mais."""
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


def marco_de(alegacao: str, referencia: date) -> Marco | None:
    """O que a alegação diz que veio antes do fato. Nada, se ela não conta uma ordem, ou se fala do futuro."""
    simples = normalizar(alegacao)
    passado = any(m[0] not in _NAO_E_VERBO for m in _PASSADO.finditer(simples))
    if dia := _dia_do_marco(simples):
        so_um_ano = len(re.findall(rf"\b{_ANO}", simples)) == 1
        certo = passado and so_um_ano and bool(_ABRE_A_FRASE.match(alegacao))
        return Marco(dia, certo) if dia <= referencia else None
    if re.search(_ACABA_DE, simples) or (passado and _QUANDO.search(simples)):
        return Marco(None, False)
    return None


def diz_quando(plana: str, inicio: int, fim: int) -> dict[str, tuple[int, int]]:
    """As expressões de tempo da frase, e onde está cada uma, até a primeira pausa. Recebe o texto sem acento nem maiúscula."""
    achadas: dict[str, tuple[int, int]] = {}
    for m in _QUANDO.finditer(plana, inicio, fim):
        achadas.setdefault("depois" if m[1] else m[0].split()[0], (m.start(), _ATE_A_PAUSA.match(plana, m.end(), fim).end()))
    return achadas


def fontes_de_antes(marco: Marco, publicadas: Iterable[date | None], referencia: date) -> tuple[list[date], bool]:
    """As datas de bem antes do marco, e se são todas. Página sem data não conta, e tira a certeza."""
    limite = (marco.dia or referencia) - FOLGA
    todas = list(publicadas)
    velhas = sorted({d for d in todas if d and d < limite})
    return velhas, all(d in velhas for d in todas)
