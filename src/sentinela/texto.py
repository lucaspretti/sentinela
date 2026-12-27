"""De HTML para texto, e de texto para trechos numeráveis."""

from __future__ import annotations

import codecs
import json
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime, time
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

from .config import FUSO
from .filtro import sem_invisiveis

_SEM_FECHAMENTO = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr",
}  # fmt: skip
_IGNORADOS = {"script", "style", "noscript", "template", "svg", "iframe", "object", "select", "textarea"}
_RISCADOS = {"strike", "s", "del"}  # em lei, é o texto que foi revogado
_CELULAS = {"td", "th", "caption"}  # o navegador não leva um risco esquecido aberto para a célula seguinte
_EM_LINHA = {
    "a", "abbr", "b", "bdi", "cite", "code", "data", "del", "em", "font", "i", "mark", "q", "s", "small", "span",
    "strike", "strong", "sub", "sup", "time", "u", "var",
}  # fmt: skip
_ESCONDIDO = re.compile(r"display:none|visibility:hidden|opacity:0(?:\.0+)?(?:;|$|!)|font-size:0(?:px|em|%|;|$|!)")
_DATAS = {"article:published_time", "datepublished", "date", "dc.date", "dcterms.created", "publish-date"}

# Só os conjuntos de caracteres que páginas brasileiras usam. A página escolhe o nome, e o Python
# conhece decodificadores que não foram feitos para texto hostil.
_CONJUNTOS = {"utf-8": "utf-8-sig", "utf8": "utf-8-sig", "us-ascii": "cp1252"}
_CONJUNTOS |= dict.fromkeys(("iso-8859-1", "iso-8859-15", "latin1", "latin-1", "windows-1252", "cp1252"), "cp1252")

UTF16 = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)  # a marca que abre um texto em UTF-16

# A data que a página mostra só vale perto do título. Mais longe, pode ser a de um documento da lista ou a de uma notícia
# relacionada, e a resposta não a mostra como se fosse a da página (#116).
PERTO_DO_TITULO = 5  # linhas
PERTO_COM_ROTULO = 15  # quando ela diz "Publicado em"
_MAX_TITULOS = 20
_ROTULO = re.compile(r"(?:publicad[oa]|published(?: on)?)(?: em)?:?", re.I)
_OUTRO_ROTULO = re.compile(r"(?!compartilh).{0,40}:|data\b.{0,40}|(?:última )?(?:atualiza|modifica)\w*(?: em)?|(?:last )?updated(?: on)?", re.I)  # "Data:", "Atualizado em"
_MESES = ("jan", "fev feb", "mar", "abr apr", "mai may", "jun", "jul", "ago aug", "set sep", "out oct", "nov", "dez dec")
_NUMERO_DO_MES = {nome: n for n, nomes in enumerate(_MESES, 1) for nome in nomes.split()}
_MES = rf"((?:{'|'.join(_NUMERO_DO_MES)})[a-zç]*)\.?"
_LINHA_DE_DATA = re.compile(
    r"(?:[^\d|]* [-–—|•·] )?"  # "Da Agência Câmara - "
    rf"({_ROTULO.pattern} ?)?"
    rf"(?:(\d\d?)[/.](\d\d?)[/.](\d{{4}})|(\d\d?)º? (?:de )?{_MES},? (?:de )?(\d{{4}})|{_MES} (\d\d?),? (\d{{4}}))"
    r"(?:[ ,|–-]*(?:às |at )?\d\d?[h:]\d{0,2}(?:min|h)?)?"  # a hora
    r"(?:[ .,|•·–-]*(?:atualizad|modificad)[oa].*)?[ |]*",
    re.I,
)
_ATUALIZADA_DEPOIS = re.compile(r"atualizad[oa](?: em)?:? \d\d?[/ ].{0,40}", re.I)  # na linha de baixo, diz que a de cima é a da publicação
_SO_ATUALIZADA = re.compile(r"atualizad[oa]|updated", re.I)  # sozinha na linha de baixo, diz que a de cima é a da atualização
_MAIOR_LINHA_DE_DATA = 120
_DIA_NO_ENDERECO = re.compile(r"/(20\d\d)[/-](\d\d)[/-](\d\d)(?!\d)", re.A)

TAMANHO_DO_TRECHO = 700
_SINAIS = re.compile(r"(_|(?!\w)[!-/:-@\[-`{-~¡-¿‐-‧‰-⁞])\1*")  # o mesmo sinal repetido, contado de uma vez
QUEBRA_DE_PAGINA = "\f"  # separa as páginas de um PDF no texto guardado


class _Leitor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self.titulo: list[str] = []
        self.titulo_do_cartao: list[str] = []  # o que aparece quando alguém compartilha o link
        self.titulos: list[tuple[int, int]] = []  # onde, em `partes`, começa e acaba cada título do corpo da página
        self._comeco_do_titulo: int | None = None
        self.datas: list[str] = []
        self.json_ld: list[str] = []
        self._ocultos: list[tuple[str, bool]] = []  # pilha aberta num pedaço que ninguém vê, e se é só risco
        self._so_risco = 0  # quantos da pilha não têm outro motivo para sumir
        self._abertos: Counter[str] = Counter()  # o mesmo, contado: procurar na pilha seria lento
        self._no_titulo = False
        self._no_json = False

    def handle_starttag(self, tag, attrs):
        atributos = {nome: valor or "" for nome, valor in attrs}
        if tag == "meta":
            nome = (atributos.get("property") or atributos.get("name") or atributos.get("itemprop") or "").lower()
            if nome in _DATAS:
                self.datas.append(atributos.get("content", ""))
            if nome == "og:title":
                self.titulo_do_cartao.append(atributos.get("content", ""))
        if tag == "script" and atributos.get("type", "").lower() == "application/ld+json":
            self._no_json = True
        if tag == "title" and not self._ocultos:
            self._no_titulo = True
        if tag not in _EM_LINHA:
            self.partes.append("\n")
        if tag == "h1":
            self._comeco_do_titulo = len(self.partes)
        if tag in _SEM_FECHAMENTO:
            return
        estilo = re.sub(r"\s", "", atributos.get("style", "").lower())
        escondido = (
            tag in _IGNORADOS
            or "hidden" in atributos
            or atributos.get("aria-hidden", "").lower() == "true"
            or bool(_ESCONDIDO.search(estilo))
        )
        if self._ocultos or escondido or tag in _RISCADOS:
            self._ocultos.append((tag, not escondido))
            self._so_risco += not escondido
            self._abertos[tag] += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._no_titulo = False
        if tag == "script":
            self._no_json = False
        if tag not in _EM_LINHA:
            self.partes.append("\n")
        if tag == "h1" and self._comeco_do_titulo is not None:
            if not self._ocultos:
                self.titulos.append((self._comeco_do_titulo, len(self.partes)))
            self._comeco_do_titulo = None
        if tag in _CELULAS and not self._abertos[tag] and len(self._ocultos) == self._so_risco:
            self._ocultos.clear()  # só havia risco aberto; nada escondido por outro motivo aparece
            self._abertos.clear()
            self._so_risco = 0
        while self._abertos[tag]:
            fechada, risco = self._ocultos.pop()
            self._so_risco -= risco
            self._abertos[fechada] -= 1
            if fechada == tag:
                break

    def handle_data(self, data):
        if self._no_json:
            self.json_ld.append(data)
        elif self._no_titulo:
            self.titulo.append(data)
        elif not self._ocultos:
            self.partes.append(data)


def _data(texto: str) -> date | None:
    """No dia de Brasília: muito site escreve em hora universal, e às 21h daqui ela já é a de amanhã (#116)."""
    texto = texto.strip()
    try:
        quando = datetime.fromisoformat(texto)
        # Meia-noite em ponto é de quem só tinha o dia para escrever.
        if quando.tzinfo and not quando.utcoffset() and quando.time() != time.min:
            quando = quando.astimezone(ZoneInfo(FUSO))
        return quando.date()
    except (ValueError, OverflowError):
        pass
    try:
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None


def dia_do_endereco(url: str, ate: date) -> date | None:
    """O dia que muito site escreve no próprio endereço, como em `/2026/01/21/`, se já tiver chegado."""
    achado = _DIA_NO_ENDERECO.search(url)
    dia = _data("-".join(achado.groups())) if achado else None
    return dia if dia and dia <= ate else None


def _data_em_json(textos: list[str]) -> list[str]:
    achadas: list[str] = []
    for texto in textos:
        try:
            pendentes = [json.loads(texto)]
        except (ValueError, RecursionError):
            continue
        while pendentes:
            item = pendentes.pop()
            if isinstance(item, dict):
                if isinstance(item.get("datePublished"), str):
                    achadas.append(item["datePublished"])
                pendentes += item.values()
            elif isinstance(item, list):
                pendentes += item
    return achadas


def _data_na_linha(linha: str) -> tuple[date | None, bool]:
    """A data de uma linha que não diz mais nada além de quem assina, e se ela mesma diz que é a da publicação."""
    achado = _LINHA_DE_DATA.fullmatch(linha) if len(linha) <= _MAIOR_LINHA_DE_DATA else None
    if not achado:
        return None, False
    rotulo, d1, m1, a1, d2, m2, a2, m3, d3, a3 = achado.groups()
    mes = int(m1) if m1 else _NUMERO_DO_MES[(m2 or m3)[:3].lower()]
    try:
        return date(int(a1 or a2 or a3), mes, int(d1 or d2 or d3)), bool(rotulo)
    except ValueError:
        return None, False


def _data_abaixo(linhas: list[str], comeco: int, fim: int) -> date | None:
    """A data que a página mostra a quem lê, junto do título ou, um pouco mais longe, com "Publicado em"."""
    primeira: tuple[int, date] | None = None
    for n in range(max(comeco, fim - PERTO_DO_TITULO), min(fim + PERTO_COM_ROTULO, len(linhas))):
        dia, rotulo = _data_na_linha(linhas[n])
        antes, depois = linhas[n - 1] if n else "", "".join(linhas[n + 1 : n + 2])
        if dia and (rotulo or _ROTULO.fullmatch(antes) or _ATUALIZADA_DEPOIS.fullmatch(depois)):
            return dia
        if dia and _SO_ATUALIZADA.fullmatch(depois) and _data_na_linha("".join(linhas[n + 2 : n + 3]))[0]:
            return dia  # "Atualizado" fala da data de baixo
        if not dia or _OUTRO_ROTULO.fullmatch(antes) or _SO_ATUALIZADA.fullmatch(depois):
            continue
        if not primeira and n < fim + PERTO_DO_TITULO:
            primeira = n, dia
        elif primeira and dia != primeira[1] and n <= primeira[0] + PERTO_DO_TITULO:
            return None  # é uma lista, e o código não adivinha qual data é a da página
    return primeira and primeira[1]


def _data_acima(linhas: list[str], titulo: int) -> date | None:
    """A data nas duas linhas antes do título, se não houver outra por perto: aí é a do vizinho numa lista."""
    perto = [(n, dia) for n in range(max(0, titulo - PERTO_DO_TITULO), titulo) if (dia := _data_na_linha(linhas[n])[0])]
    if len(perto) != 1 or perto[0][0] < titulo - 2 or _OUTRO_ROTULO.fullmatch(linhas[perto[0][0] - 1]):
        return None
    return perto[0][1]


def _unica_com_rotulo(linhas: list[str]) -> date | None:
    """Para a página sem título marcado: "Publicado em", se ela só diz isso de um dia."""
    dias = set()
    for n, linha in enumerate(linhas):
        dia, rotulo = _data_na_linha(linha)
        if dia and (rotulo or (n and _ROTULO.fullmatch(linhas[n - 1]))):
            dias.add(dia)
    return dias.pop() if len(dias) == 1 else None


def _decodificar(corpo: bytes, conjunto: str | None) -> str:
    if corpo.startswith(UTF16):
        return corpo.decode("utf-16", errors="replace")
    declarado = re.search(rb"charset=[\"']?([\w-]+)", corpo[:2048])
    for nome in (conjunto, declarado and declarado[1].decode("ascii"), "utf-8"):
        if nome and nome.lower() in _CONJUNTOS:
            try:
                return corpo.decode(_CONJUNTOS[nome.lower()])
            except UnicodeDecodeError:
                continue
    return corpo.decode("cp1252", errors="replace")


def arrumar(texto: str) -> str:
    linhas = (re.sub(r"[^\S\n]+", " ", li).strip() for li in sem_invisiveis(texto).split("\n"))
    return "\n".join(filter(None, linhas))


def extrair(corpo: bytes, conjunto: str | None, *, html: bool = True, do_endereco: date | None = None) -> tuple[str, str, date | None]:
    """Título, texto visível e data de publicação, quando a página informa."""
    cru = _decodificar(corpo, conjunto)
    if not html:
        return "", arrumar(cru.replace("},{", "},\n{")), None  # dados em JSON, um registro por linha
    leitor = _Leitor()
    leitor.feed(cru)
    leitor.close()
    linhas: list[str] = []
    em_linhas: list[int] = []
    inicio = 0
    for corte in (*(c for t in leitor.titulos for c in t), len(leitor.partes)):
        linhas += filter(None, arrumar("".join(leitor.partes[inicio:corte])).split("\n"))
        em_linhas.append(len(linhas))
        inicio = corte
    titulos = list(zip(em_linhas[:-1:2], em_linhas[1:-1:2], strict=True))  # a primeira linha de cada um, e a que vem depois dele
    titulo = arrumar("".join(leitor.titulo)).replace("\n", " ")
    # Há site que marca como título só o logotipo, ou nada: serve também a linha que repete o que a página diz ser o título dela.
    ditos = [arrumar(t).lower() for t in (titulo, *leitor.titulo_do_cartao)]
    repetidos = [(n, n) for n, li in enumerate(linhas, 1) if len(li) >= 15 and any(d.startswith(li.lower()) for d in ditos)][:1]
    escritas = leitor.datas + _data_em_json(leitor.json_ld)
    datas = [d for d in map(_data, escritas) if d]
    # Vale a data que a pessoa vê, se o código da página não a desmente (um dia de diferença é o fuso). Sem ela, a do código, e
    # havendo mais de uma, a mais nova: barra mais, e o erro fica do lado seguro.
    vista = next(filter(None, (_data_abaixo(linhas, *t) for t in titulos[:_MAX_TITULOS] + repetidos)), None)
    if not vista and len(leitor.titulos) == 1:
        vista = _data_acima(linhas, titulos[0][0])
    if not vista and not leitor.titulos:  # a linha que repete o título pode ser só o nome do site, no menu
        vista = _unica_com_rotulo(linhas)
    contradiz = vista and datas and min(abs((d - vista).days) for d in datas) > 1
    confirma = do_endereco and (do_endereco in datas or any(e.strip().startswith(do_endereco.isoformat()) for e in escritas))
    if confirma and (contradiz or not vista):
        return titulo, "\n".join(linhas), do_endereco  # o código diz mais de um dia, ou o fuso o mudou: o endereço desempata
    if contradiz:
        return titulo, "\n".join(linhas), None  # não há como saber qual das duas vale
    return titulo, "\n".join(linhas), vista or max(datas, default=None)


def cortar(texto: str, tamanho: int = TAMANHO_DO_TRECHO) -> list[tuple[int, int]]:
    """Início e fim de cada trecho. Corta entre linhas ou frases sempre que dá, e sempre entre páginas."""
    cortes: list[tuple[int, int]] = []
    inicio = 0
    while inicio < len(texto):
        fim = min(inicio + tamanho, len(texto))
        virada = texto.find(QUEBRA_DE_PAGINA, inicio, fim)
        if virada >= 0:
            fim = virada + 1
        elif fim < len(texto):
            pedaco = texto[inicio:fim]
            quebra = max(pedaco.rfind("\n"), max((m.end() - 1 for m in re.finditer(r"[.!?;] ", pedaco)), default=-1))
            if quebra < tamanho // 3:
                quebra = pedaco.rfind(" ")
            if quebra > 0:
                fim = inicio + quebra + 1
        if texto[inicio:fim].strip():
            cortes.append((inicio, fim))
        inicio = fim
    return cortes


def tokens_estimados(texto: str) -> int:
    """Quanto um modelo gasta para ler, sem depender do contador de nenhum fornecedor.

    Conferido em 97 leituras de mais de 9 mil tokens, com erro de até 10% (#24). Número custa quatro vezes mais
    que letra: contar só letras deixaria uma tabela passar do limite.
    """
    comuns = sum(c == " " or (c.isalpha() and c < "\u0250") for c in texto)
    algarismos = sum(c.isdigit() for c in texto)
    quebras = texto.count("\n")
    corridas = [len(m[0]) for m in _SINAIS.finditer(texto)]
    outros = len(texto) - comuns - algarismos - quebras - sum(corridas)
    return round(comuns / 4 + algarismos + quebras / 2 + sum(1 + n // 8 for n in corridas) + 2 * outros)


def normalizar(texto: str) -> str:
    """Forma de comparação: sem acento, maiúscula nem pontuação. Números e % ficam."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", sem_invisiveis(texto)) if not unicodedata.combining(c)
    )
    return " ".join(re.sub(r"[^\w%$]+", " ", sem_acento.casefold()).split())


def termos(texto: str) -> set[str]:
    return {p for p in normalizar(texto).split() if len(p) > 3 or p.isdigit()}


def tem_frase(texto: str) -> bool:
    """Sobra algo para checar depois de tirar as marcas de link? Quatro palavras já servem."""
    return len(re.findall(r"[^\W\d_]{2,}", re.sub(r"\[[^\]]*\]", " ", texto))) >= 4


def da_noticia(titulo: str, texto: str) -> str:
    """O título e o texto a partir da notícia. Num site de governo, o menu ocupa milhares de letras antes dela.

    Ela começa onde o título aparece ou, sem isso, na primeira linha comprida, com as duas de antes.
    """
    manchete = re.split(r" [|—–-] ", titulo)[0].strip()
    inicio = texto.find(manchete) if len(manchete) > 15 else -1
    if inicio < 0:
        linhas = texto.split("\n")
        comprida = next((n for n, li in enumerate(linhas) if len(li) >= 80), 0)
        inicio = sum(len(li) + 1 for li in linhas[: max(comprida - 2, 0)])
    return f"{titulo}\n{texto[inicio:]}".strip()
