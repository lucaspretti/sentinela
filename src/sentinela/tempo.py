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

from .texto import normalizar

# Bom senso, não vem de fonte: anúncio costuma sair semanas antes. Sem folga, o aviso de setembro sobre outubro seria velho.
FOLGA = timedelta(days=90)
# A partir daqui, a resposta diz de quando é a página que a pessoa mandou. É o prazo do aviso do Facebook, de 2020.
IDADE_DO_AVISO = timedelta(days=90)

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
_FALA_DE_ELEICAO = re.compile(r"\b(?:eleic\w+|eleit\w+|reele\w+|pleitos?|urnas?|(?:primeiro|segundo|[12]o) turno)\b")
_FORA_DE_OUTUBRO = {2020: (date(2020, 11, 15), date(2020, 11, 29))}  # Emenda Constitucional 107, de 2020: pandemia
_HA_POUCO = r"acab(?:a|am|ou|aram) de \w+r|(?:ante)?ontem|n?esta semana|semana passada|na ultima semana|n?este mes|mes passado"
_DEPOIS_DE_ALGO = r"depois|dps|apos|hoje|agora"
# "depois da eleição" e "após a eleição" dizem o mesmo: o que identifica é a primeira palavra comprida que vem depois.
_QUANDO = re.compile(rf"\b(?:(?:depois|dps|apos)\b(?:\W+\w{{1,3}}\b)*(?:\W+(\w+))?|{_HA_POUCO}|hoje|agora)\b")
# Num recado curto demais para ser checado, como "é hoje!" ou "saiu agora", já basta para a pessoa estar contando o link como novidade.
_COMO_NOVIDADE = re.compile(rf"\b(?:{_HA_POUCO}|hoje|agora|amanha|urgente|ja|saiu|nov[oa]s?)\b")
_ATE_A_PAUSA = re.compile(r"[^,;:!?\n]{0,60}(?!\w)")
# Verbo no passado, do tipo "avisou", "recompôs", "foi": a alegação conta algo que aconteceu.
_PASSADO = re.compile(
    r"\b(?:\w{2,}(?:ou|eu|iu|aram|eram|iram)|foi|foram|fez|quis|disse|deu|teve|veio|houve|trouxe"
    r"|(?:re|com|recom|pro|im|ex|dis|su|o)?pos)\b"
)
_NAO_E_VERBO = frozenset("seu meu teu ateu museu europeu judeu plebeu chapeu ceu reu veu sou dou vou estou grou".split())


def turnos(ano: int) -> tuple[date, date]:
    """Primeiro e último domingo de outubro (Constituição, art. 28, 29 e 77, desde a Emenda 16, de 1997)."""
    domingos = [d for semana in calendar.monthcalendar(ano, 10) if (d := semana[calendar.SUNDAY])]
    return _FORA_DE_OUTUBRO.get(ano) or (date(ano, 10, domingos[0]), date(ano, 10, domingos[-1]))


def eleicoes(alegacao: str, referencia: date) -> list[tuple[date, date]]:
    """Os turnos das eleições brasileiras que a alegação cita, e das duas últimas que já houve: uma geral e uma municipal.

    Nada, se ela não fala de eleição. Modelo treinado antes não sabe quando foi, e a página quase nunca diz.
    """
    simples = normalizar(alegacao)
    if not _FALA_DE_ELEICAO.search(simples):
        return []
    ja_houve = [a for a in range(referencia.year - 4, referencia.year + 1) if a % 2 == 0 and turnos(a)[0] <= referencia]
    citadas = [a for a in map(int, re.findall(rf"\b{_ANO}", simples)) if a % 2 == 0 and 1998 <= a <= referencia.year]
    return [turnos(a) for a in sorted({*ja_houve[-2:], *citadas})]


def sem_datas_de_eleicao(motivo: str, alegacao: str, referencia: date) -> str:
    """O motivo sem as datas do calendário, que não precisam de trecho. Só a data inteira ou o ano: "6%" continua a precisar."""
    for dia in (d for turno in eleicoes(alegacao, referencia) for d in turno):
        mes = _MESES[dia.month - 1]
        motivo = re.sub(
            rf"(?<![\d/.,])(?:0?{dia.day}(?P<sinal>[/.]){dia.month}(?P=sinal){dia.year}|0?{dia.day}º? de {mes}(?: de {dia.year})?"
            rf"|(?:{mes}|(?:eleiç(?:ão|ões)|turno)(?: [^\W\d]+){{0,3}}) de {dia.year})(?![\d/%])",
            " ", motivo, flags=re.I,
        )  # fmt: skip
    return motivo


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
        return turnos(int(achada[3]))[bool(achada[2])]
    return None


def velha_antes_de(alegacao: str, referencia: date) -> date | None:
    """Fonte publicada antes deste dia não prova sozinha a ordem que a alegação conta. Nada, se ela não conta uma, ou se é futuro."""
    simples = normalizar(alegacao)
    if dia := _dia_do_marco(simples):
        return dia - FOLGA if dia <= referencia else None
    passado = any(m[0] not in _NAO_E_VERBO for m in _PASSADO.finditer(simples))
    if re.search(rf"\b(?:{_HA_POUCO})\b", simples) or (passado and re.search(rf"\b(?:{_DEPOIS_DE_ALGO})\b", simples)):
        return referencia - FOLGA  # "depois de reeleito", "ontem": o código não sabe a data, e conta a partir de hoje
    return None


def como_novidade(recado: str) -> bool:
    return bool(_COMO_NOVIDADE.search(normalizar(recado)))


def antiga(publicada_em: date | None, referencia: date) -> bool:
    """Página sem data não conta: o código não adivinha a idade dela."""
    return publicada_em is not None and referencia - publicada_em > IDADE_DO_AVISO


def diz_quando(plana: str, inicio: int = 0, fim: int | None = None) -> dict[str, tuple[int, int]]:
    """As expressões de tempo da frase, e onde está cada uma, até a primeira pausa. Recebe o texto sem acento nem maiúscula."""
    fim = len(plana) if fim is None else fim
    achadas: dict[str, tuple[int, int]] = {}
    for m in _QUANDO.finditer(plana, inicio, fim):
        achadas.setdefault(m[1] or m[0].split()[0], (m.start(), _ATE_A_PAUSA.match(plana, m.end(), fim).end()))
    return achadas
