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
    # Data do arquivo, quando ele traz. Não é a de publicação e não é mostrada, mas um arquivo
    # criado depois da data de referência não existia nela.
    criado_em: date | None = None
    paginas_perdidas: int = 0  # páginas de um PDF que não deram para ler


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
    pagina: int | None = None  # só em PDF com mais de uma página

    @property
    def endereco(self) -> str:
        """O link que abre o documento já na página, nos leitores que entendem isso."""
        return f"{self.url}#page={self.pagina}" if self.pagina else self.url

    @property
    def nome(self) -> str:
        return f"{self.titulo}, página {self.pagina}" if self.pagina else self.titulo


@dataclass(frozen=True)
class PaginaDoLink:
    """O que o modelo recebe da página que a pessoa mandou."""

    texto: str = field(repr=False)
    publicada_em: date | None = None


@dataclass(frozen=True)
class SaidaDoModelo:
    """`conteudo` é o JSON que o modelo devolveu. Ninguém confia nele antes da conferência."""

    versao: str
    conteudo: object = field(repr=False)
    tokens: int
    custo: int  # em microdólares, para não somar dinheiro com ponto flutuante
    instrucao: str


@dataclass(frozen=True)
class SemQuando:
    """A mensagem diz quando foi, e as alegações que o modelo separou não dizem. Volta a ele, uma vez."""

    palavras: tuple[str, ...] = field(repr=False)
    alegacoes: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class RespostaRecusada:
    """O que o modelo respondeu e por que ele precisa olhar de novo: número sem trecho, ou fonte velha."""

    conclusao: Conclusao
    motivo: str = field(repr=False)
    trechos: tuple[int, ...]
    numeros: tuple[str, ...] = ()  # do motivo, que nenhum trecho citado traz: só algarismos e pontuação
    velhas: tuple[date, ...] = ()  # as datas das fontes citadas que são de antes do que a alegação conta


@dataclass(frozen=True)
class PedidoDeConclusao:
    alegacao: str
    trechos: Sequence[Trecho]
    referencia: date
    problema_anterior: str | None
    pode_pedir_busca: bool
    recusada: RespostaRecusada | None = None  # se o `problema_anterior` foi um número ou a data das fontes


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

    def entender(
        self, texto: str, paginas: Sequence[PaginaDoLink], referencia: date, sem_quando: SemQuando | None = None
    ) -> SaidaDoModelo: ...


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
