"""Tudo o que volta de um modelo passa por aqui antes de virar busca, registro ou resposta.

O modelo leu páginas que podem ter sido escritas para enganá-lo. Então o que ele devolve é
tratado como o texto de um desconhecido: formato fechado, tamanho limitado, sem endereço, sem
dado pessoal, e citação que precisa existir no texto guardado.

O que esta conferência não faz: dizer se o trecho sustenta a frase. Isso é medido na #24.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import date

from .enderecos import FINAIS_OFICIAIS
from .filtro import filtrar, sem_invisiveis, tem_dado_pessoal
from .texto import normalizar
from .tipos import Conclusao, Recusa, Trecho

MAX_ALEGACAO = 300
MAX_MOTIVO = 400
MAX_LIMITE = 300
MAX_CONSULTA = 200

_ICONES = re.compile("[✅❌⚠❔❓]")
_COM_PONTOS = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?", re.I)
_FINAIS = set(
    "br com net org info app dev io me ly gl co tv xyz site online shop top link click live store".split()
)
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


def _e_endereco(achado: str) -> bool:
    """O que o WhatsApp transformaria em link. "gov.br" e outros nomes oficiais, sozinhos, passam."""
    host, barra, _ = achado.lower().partition("/")
    if not barra and f".{host}".endswith(FINAIS_OFICIAIS):
        return False
    partes = host.split(".")
    return host.startswith("www.") or not _FINAIS.isdisjoint(partes[1:]) or (bool(barra) and partes[-1].isalpha())


def _tem_endereco(texto: str) -> bool:
    return bool(re.search(r"https?:", texto, re.I)) or any(_e_endereco(m[0]) for m in _COM_PONTOS.finditer(texto))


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
    """Uma linha só, sem ícone de conclusão nem aspas que fechem a citação antes da hora."""
    if not isinstance(valor, str):
        raise Reprovada("formato_invalido")
    texto = re.sub(r"[\"“”«»]", "'", _ICONES.sub("", sem_invisiveis(valor)))
    texto = " ".join(texto.split())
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
        texto = filtrar(_linha(item.get("texto"), MAX_ALEGACAO)).texto
        texto = _COM_PONTOS.sub(lambda m: m[0].replace(".", "[.]") if _e_endereco(m[0]) else m[0], texto)
        alegacoes.append(Alegacao(texto, _consultas(item.get("consultas")) or (texto[:MAX_CONSULTA],)))
    return alegacoes or Recusa.SEM_ALEGACAO


def conferir_texto(valor: object, maximo: int) -> str:
    """Motivo ou limite, escrito pelo modelo ou por quem corrige."""
    texto = _linha(valor, maximo)
    if _NEGA_AUTOMACAO.search(normalizar(texto)):
        raise Reprovada("nega_automacao")
    if _tem_endereco(texto):
        raise Reprovada("endereco_no_texto")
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
