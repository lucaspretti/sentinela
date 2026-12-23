"""Tipos do núcleo e as portas: o que ele espera das peças que vêm de fora.

O núcleo só conhece estas interfaces. Modelo, busca, leitor de páginas e canal são
trocáveis e, nos testes, simulados.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Protocol


class Conclusao(StrEnum):
    CONFIRMADO = "confirmado"
    CONTRADITO = "contradito"
    ENGANOSO = "enganoso_por_contexto"
    INCONCLUSIVO = "inconclusivo"


class Recusa(StrEnum):
    """Por que uma mensagem não vira checagem. O texto de cada uma é fixo."""

    OPINIAO = "opiniao"
    PREVISAO = "previsao"
    SEM_ALEGACAO = "sem_alegacao"
    FORA_DE_ESCOPO = "fora_de_escopo"


class FalhaTecnica(Exception):
    """Algo quebrou. Nunca vira `inconclusivo`. `causa` é um código, sem texto recebido."""

    def __init__(self, causa: str):
        super().__init__(causa)
        self.causa = causa


@dataclass(frozen=True)
class Mensagem:
    """O que chegou do canal. Só existe na memória, e não aparece em `repr`."""

    id: str = field(repr=False)
    remetente: str = field(repr=False)
    texto: str = field(repr=False)
    recebida_em: datetime
    canal: str = "teste"
    data_de_referencia: date | None = None


@dataclass(frozen=True)
class Pagina:
    url: str
    titulo: str
    texto: str = field(repr=False)
    publicada_em: date | None
    consultada_em: date


@dataclass(frozen=True)
class Trecho:
    """Um pedaço numerado de uma página guardada."""

    numero: int
    texto: str
    url: str
    titulo: str
    publicada_em: date | None
    consultada_em: date
    oficial: bool


@dataclass(frozen=True)
class SaidaDoModelo:
    """`conteudo` é o JSON que o modelo devolveu. Ninguém confia nele antes da conferência."""

    versao: str
    conteudo: object = field(repr=False)
    tokens: int
    custo: int  # em microdólares, para não somar dinheiro com ponto flutuante
    instrucao: str


@dataclass(frozen=True)
class PedidoDeConclusao:
    alegacao: str
    trechos: Sequence[Trecho]
    referencia: date
    problema_anterior: str | None
    pode_pedir_busca: bool


@dataclass(frozen=True)
class ResultadoDeBusca:
    url: str
    data_estimada: date | None = None


@dataclass(frozen=True)
class RespostaDaBusca:
    resultados: Sequence[ResultadoDeBusca]
    custo: int


class ModeloQueEntende(Protocol):
    nome: str
    custo_maximo: int

    def entender(self, texto: str, paginas: Sequence[str]) -> SaidaDoModelo: ...


class ModeloQueConclui(Protocol):
    nome: str
    custo_maximo: int

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo: ...


class Busca(Protocol):
    custo_maximo: int

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca: ...


class Leitor(Protocol):
    def ler(self, url: str) -> Pagina: ...


class Canal(Protocol):
    def enviar(self, destinatario: str, texto: str) -> str | None:
        """Devolve o id da mensagem no canal, se ele depois informar a entrega. Erro é exceção."""
        ...
