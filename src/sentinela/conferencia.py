"""Tudo o que volta de um modelo passa por aqui antes de virar busca, registro ou resposta.

O modelo leu páginas que podem ter sido escritas para enganá-lo. Então o que ele devolve é
tratado como o texto de um desconhecido: formato fechado, tamanho limitado, sem endereço, sem
dado pessoal, e citação que precisa existir no texto guardado.

O que esta conferência não faz: dizer se o trecho sustenta a frase. Isso é medido na #24.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import date
from unicodedata import name

from .enderecos import FINAIS_OFICIAIS
from .filtro import filtrar, sem_invisiveis, tem_dado_pessoal
from .texto import normalizar, termos
from .tipos import Conclusao, Recusa, Trecho

MAX_ALEGACAO = 300
MAX_MOTIVO = 400
MAX_LIMITE = 300
MAX_CONSULTA = 200

_COM_PONTOS = re.compile(r"\b[\w-]+(?:\.[\w-]+)+(?:/\S*)?")
_FINAL = re.compile(r"[a-z]{2,24}|xn--[a-z0-9-]+")
# Procurado no texto normalizado: sem acento, maiúscula nem pontuação.
_ESTA_RESPOSTA = r"\b(?:resposta|checagem|verificacao|analise|conclusao|mensagem|texto|isto|isso|sentinela)\b"
_NEGA_AUTOMACAO = re.compile(
    r"\brevis(?:ao|or|ora|ores|ado|ada) (?:\w+ ){0,3}?human[ao]s?\b"
    r"|\bequipe (?:\w+ ){0,3}?human[ao]\b"
    rf"|{_ESTA_RESPOSTA}"
    r"(?: \w+){0,6}? (?:revisad|conferid|verificad|aprovad|validad|checad|escrit|feit|assinad)[ao]s?"
    r"(?: \w+){0,4}? (?:human|jornalist|editor|especialist|pesso|equipe|redacao|profissiona|perit)"
    rf"|{_ESTA_RESPOSTA}(?: \w+){{0,4}}? nao (?:e|foi|usa|usou|tem|teve) (?:\w+ ){{0,4}}?"
    r"(?:automatic[ao]|robo|bot|maquina|modelo|ia|inteligencia artificial)\b"
)

# "[49]", "(trechos 26-28)" e "O trecho 2 afirma": a numeração é entre o código e o modelo. Quem lê não vê a
# lista. "O trecho 2 da BR-101" fica.
_LISTA = r"\[?\d+\]?(?:(?:, ?| e | a |[-–])\[?\d+\]?)*"
_NUMERO_DE_TRECHO = re.compile(rf" ?(?:\(trechos? {_LISTA}\)|\[\d+(?:(?:, ?| e | a |[-–])\d+)*\])", re.I)
_TRECHO_COM_NUMERO = re.compile(rf"\b(trechos?) {_LISTA}\b(?! d[aeo]s? )", re.I)


_GRUDADO = re.compile(r"[^\W\d_]{31}")  # "anticonstitucionalissimamente" tem 29
# O que liga duas metades de uma frase. Checar só a primeira daria "Confirmado" a uma mensagem enganosa.
_LIGACAO = re.compile(
    r" (?:entao|logo|portanto|por isso|ou seja|mas|porem|so que|porque|pois|exceto|a menos que|desde que|a nao ser) "
)
_FIM_DE_FRASE = re.compile(r"(?<=[.!?…])\s+|\n+")


def _ilegivel(texto: str) -> bool:
    """Palavras grudadas ou letras de outro alfabeto no meio da frase. Modelo pequeno às vezes faz isso."""
    outras = (c for c in texto if c.isalpha() and c not in "ªºµ")
    return bool(_GRUDADO.search(texto)) or any(not name(c, "").startswith(("LATIN", "GREEK")) for c in outras)


def _e_endereco(achado: str) -> bool:
    """O que o aplicativo pode transformar em link: qualquer final em letras conta, porque a lista
    de finais que existem muda. "gov.br" e outros nomes oficiais, sozinhos, passam."""
    host, barra, _ = achado.lower().partition("/")
    if not barra and f".{host}".endswith(FINAIS_OFICIAIS):
        return False
    return host.startswith("www.") or any(map(_FINAL.fullmatch, host.split(".")[1:]))


def _tem_endereco(texto: str) -> bool:
    return "://" in texto or any(_e_endereco(m[0]) for m in _COM_PONTOS.finditer(texto))


def desarmar(texto: str) -> str:
    """Deixa o endereço legível, mas sem virar link no aplicativo de quem recebe."""
    texto = texto.replace("://", "[:]//")
    return _COM_PONTOS.sub(lambda m: m[0].replace(".", "[.]") if _e_endereco(m[0]) else m[0], texto)


def em_linha(texto: str) -> str:
    """Uma linha só, sem ícone que imite conclusão nem aspas que fechem a citação antes da hora."""
    sem_icones = "".join(c for c in sem_invisiveis(texto) if unicodedata.category(c) != "So" or c in "°©®™")
    return " ".join(re.sub(r"[\"“”«»]", "'", sem_icones).split())


class Reprovada(Exception):
    """`sem_sustento`: faltou ligar a conclusão a um trecho. O resto é desobediência ao formato."""

    def __init__(self, codigo: str, *, sem_sustento: bool = False):
        super().__init__(codigo)
        self.codigo = codigo
        self.sem_sustento = sem_sustento


@dataclass(frozen=True)
class Alegacao:
    texto: str
    consultas: tuple[str, ...]


@dataclass(frozen=True)
class Parecer:
    conclusao: Conclusao
    motivo: str
    limite: str
    trechos: tuple[int, ...]
    novas_consultas: tuple[str, ...] = ()


def _campos(conteudo: object, permitidos: set[str]) -> dict:
    if not isinstance(conteudo, dict):
        raise Reprovada("formato_invalido")
    if set(conteudo) - permitidos:  # inclui qualquer pedido de ferramenta
        raise Reprovada("campo_fora_do_contrato")
    return conteudo


def _linha(valor: object, maximo: int) -> str:
    if not isinstance(valor, str):
        raise Reprovada("formato_invalido")
    texto = em_linha(valor)
    if not texto or len(texto) > maximo:
        raise Reprovada("tamanho_invalido")
    return texto


def _consultas(valor: object) -> tuple[str, ...]:
    if not isinstance(valor, list):
        raise Reprovada("formato_invalido")
    return tuple(filtrar(_linha(c, MAX_CONSULTA)).texto for c in valor[:2])


def conferir_entendimento(conteudo: object) -> Recusa | list[Alegacao]:
    campos = _campos(conteudo, {"alegacoes", "recusa"})
    if campos.get("recusa") is not None:
        try:
            return Recusa(campos["recusa"])
        except ValueError:
            raise Reprovada("recusa_fora_da_lista") from None
    lista = campos.get("alegacoes")
    if not isinstance(lista, list):
        raise Reprovada("formato_invalido")
    alegacoes = []
    for item in lista:
        item = _campos(item, {"texto", "consultas"})
        # O endereço citado numa alegação continua legível, mas não vira link na resposta.
        texto = desarmar(filtrar(_linha(item.get("texto"), MAX_ALEGACAO)).texto)
        if _NEGA_AUTOMACAO.search(normalizar(texto)):
            continue  # repetida na resposta, a frase pareceria dita pelo Sentinela
        alegacoes.append(Alegacao(texto, _consultas(item.get("consultas")) or (texto[:MAX_CONSULTA],)))
    return alegacoes or Recusa.SEM_ALEGACAO


def _e_parte(alegacao: str, frase: set[str]) -> bool:
    """Quase todas as palavras da alegação estão na frase. O modelo às vezes troca uma ao copiar."""
    palavras = termos(alegacao)
    return bool(palavras) and len(palavras & frase) >= 0.6 * len(palavras)


def inteirar(alegacoes: list[Alegacao], mensagem: str) -> list[Alegacao]:
    """Se o modelo cortou ou dividiu uma frase na ligação ("A, então B"), a frase inteira é que é checada.

    Só reconhece as ligações da lista, e só na mensagem, não na página de um link.
    """
    for frase in _FIM_DE_FRASE.split(mensagem):
        plana = f"{normalizar(frase)} "
        ligacao = _LIGACAO.search(plana)
        if not ligacao or not termos(plana[: ligacao.start()]) or not termos(plana[ligacao.end() :]):
            continue
        palavras = termos(frase)
        partes = [a for a in alegacoes if _e_parte(a.texto, palavras)]
        if not partes or any(_LIGACAO.search(f" {normalizar(a.texto)} ") for a in partes):
            continue
        comeco = max(0, min((frase.find(a.texto) for a in partes if a.texto in frase), default=0))
        inteira = desarmar(em_linha(frase[comeco:]))
        if len(inteira) > MAX_ALEGACAO or _NEGA_AUTOMACAO.search(normalizar(inteira)):
            continue
        consultas = [a.consultas[0] for a in partes] if len(partes) > 1 else partes[0].consultas
        lugar = alegacoes.index(partes[0])
        resto = [a for a in alegacoes if a not in partes]
        alegacoes = [*resto[:lugar], Alegacao(inteira, tuple(consultas[:2])), *resto[lugar:]]
    return alegacoes


def conferir_texto(valor: object, maximo: int) -> str:
    """Motivo ou limite, escrito pelo modelo ou por quem corrige."""
    sem_lista = _NUMERO_DE_TRECHO.sub("", _linha(valor, maximo))
    texto = _linha(_TRECHO_COM_NUMERO.sub(r"\1", sem_lista), maximo)
    if _NEGA_AUTOMACAO.search(normalizar(texto)):
        raise Reprovada("nega_automacao")
    if _tem_endereco(texto):
        raise Reprovada("endereco_no_texto")
    if _ilegivel(texto):
        raise Reprovada("texto_ilegivel")
    if tem_dado_pessoal(texto):
        raise Reprovada("dado_pessoal_no_texto")
    return texto


def conferir_citacoes(
    valor: object, *, ler_trecho: Callable[[int], Trecho | None], mostrados: Collection[int] | None, referencia: date
) -> tuple[int, ...]:
    """Cada número existe no texto guardado, foi mostrado ao modelo e já existia na data."""
    if not isinstance(valor, list) or any(type(n) is not int for n in valor):
        raise Reprovada("formato_invalido")
    if not valor:
        raise Reprovada("sem_citacao", sem_sustento=True)
    for numero in valor:
        trecho = ler_trecho(numero) if mostrados is None or numero in mostrados else None
        if trecho is None or not trecho.texto:
            raise Reprovada("citacao_inexistente", sem_sustento=True)
        if trecho.publicada_em and trecho.publicada_em > referencia:
            raise Reprovada("fonte_posterior", sem_sustento=True)
    return tuple(dict.fromkeys(valor))


def conferir_conclusao(
    conteudo: object,
    *,
    ler_trecho: Callable[[int], Trecho | None],
    mostrados: Collection[int],
    referencia: date,
) -> Parecer:
    campos = _campos(conteudo, {"conclusao", "motivo", "trechos", "limite", "novas_consultas"})
    try:
        conclusao = Conclusao(campos.get("conclusao"))
    except ValueError:
        raise Reprovada("conclusao_fora_da_lista") from None
    return Parecer(
        conclusao=conclusao,
        motivo=conferir_texto(campos.get("motivo"), MAX_MOTIVO),
        limite=conferir_texto(campos.get("limite"), MAX_LIMITE),
        trechos=conferir_citacoes(
            campos.get("trechos"), ler_trecho=ler_trecho, mostrados=mostrados, referencia=referencia
        ),
        novas_consultas=_consultas(campos.get("novas_consultas", [])),
    )
