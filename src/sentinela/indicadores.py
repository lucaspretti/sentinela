"""Os números do painel. Cada um traz a conta: quanto, de quanto e o que ele mede.

Só lê, e só a parte do banco que não tem pessoa nem texto. Quem garante é o próprio banco,
que recusa qualquer tabela ou coluna fora da lista `PERMITIDO`.

Três coisas diferentes nunca viram zero: não houve caso para contar (`sem_dados`), ninguém mediu
ainda (`nao_medido`) e o canal não informa (`nao_observado`).
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from .registro import conferir_versao
from .tipos import Conclusao

VERSAO = 1  # muda quando a conta de algum indicador muda
CANAL_DE_TESTE = "teste"
AMOSTRA_MINIMA = 20  # com menos casos, o p95 seria só o maior valor com outro nome

FALHAS = ("falha_tecnica", "envio_falhou", "interrompida")
ETAPAS = ("entender", "buscar", "abrir", "concluir")

PERMITIDO: Mapping[str, set[str]] = {
    "execucoes": {"run_id", "canal", "hora", "estado", "causa", "duracao_ms", "coleta_us"},
    "eventos": {"run_id", "etapa", "codigo", "valor"},
    "chamadas": {"run_id", "etapa", "servico", "tokens", "custo", "ms", "ok"},
    "entradas": {"dia", "canal", "estado", "quantas"},
    "itens": {"run_id", "resultado", "check_id"},
    "entregas": {"run_id", "tipo", "estado", "confirmavel"},
    "checagens": {"check_id", "claim_id", "em_revisao"},
    "versoes": {"check_id", "versao", "run_id", "conclusao", "tipo"},
    "contestacoes": {"check_id", "vezes", "estado", "aberta_em", "encerrada_em"},
}


class Situacao(StrEnum):
    MEDIDO = "medido"
    SEM_DADOS = "sem dados"
    NAO_MEDIDO = "não medido"
    NAO_OBSERVADO = "não observado"


@dataclass(frozen=True)
class Definicao:
    id: str
    camada: str
    nome: str
    parte: str
    todo: str  # vazio quando é uma contagem simples
    formato: str  # numero, taxa, dinheiro, tempo ou dias


DEFINICOES = {
    d.id: d
    for d in (
        Definicao("mensagens", "Atividade", "Mensagens recebidas", "mensagens que chegaram, sem contar repetidas", "", "numero"),
        Definicao("alegacoes", "Atividade", "Alegações recebidas", "alegações separadas das mensagens", "", "numero"),
        Definicao("checagens", "Atividade", "Checagens concluídas", "alegações que terminaram com conclusão nova", "", "numero"),
        Definicao("distintas", "Atividade", "Alegações distintas", "alegações diferentes entre as checadas", "", "numero"),
        Definicao(
            "reaproveitadas",
            "Atividade",
            "Respostas reaproveitadas",
            "alegações respondidas com uma checagem já corrigida",
            "alegações recebidas",
            "taxa",
        ),
        Definicao("sem_conclusao", "Qualidade", "Sem conclusão", "checagens que terminaram em `inconclusivo`", "checagens concluídas", "taxa"),
        Definicao("sem_fonte", "Qualidade", "Sem fonte", "alegações sem nenhuma fonte que abrisse", "alegações recebidas", "taxa"),
        Definicao(
            "reprovadas",
            "Qualidade",
            "Saídas do modelo reprovadas",
            "conclusões do modelo barradas na conferência",
            "conclusões que o modelo devolveu",
            "taxa",
        ),
        Definicao("acerto", "Qualidade", "Acerto", "checagens com a conclusão do corpus de referência", "casos do corpus na medida", "taxa"),
        Definicao("sustentacao", "Qualidade", "Citação que sustenta a frase", "citações que sustentam a frase", "citações avaliadas", "taxa"),
        Definicao(
            "falhas",
            "Operação",
            "Execuções que falharam",
            "execuções com falha técnica, falha no envio ou sem registro do fim",
            "execuções abertas",
            "taxa",
        ),
        Definicao("tempo_mediano", "Operação", "Tempo mediano", "metade das execuções terminou em até este tempo, com as que falharam", "", "tempo"),
        Definicao("tempo_p95", "Operação", "Tempo de 95% dos casos", "95% das execuções terminaram em até este tempo, com as que falharam", "", "tempo"),
        Definicao("custo", "Operação", "Custo confirmado", "soma do que os fornecedores informaram, com o que foi gasto em falhas", "", "dinheiro"),
        Definicao("custo_por_checagem", "Operação", "Custo por checagem", "custo confirmado", "checagens concluídas", "dinheiro"),
        Definicao(
            "custo_desconhecido",
            "Operação",
            "Chamadas sem custo informado",
            "chamadas que falharam e podem ter sido cobradas",
            "chamadas a modelo e busca",
            "taxa",
        ),
        Definicao("paginas_fechadas", "Operação", "Páginas que não abriram", "páginas recusadas ou fora do ar", "páginas tentadas", "taxa"),
        Definicao(
            "entregues",
            "Operação",
            "Respostas com entrega confirmada",
            "respostas que o canal confirmou ter entregado",
            "respostas aceitas pelo canal que podem ser confirmadas",
            "taxa",
        ),
        Definicao("coleta", "Operação", "Tempo gasto registrando", "tempo que as execuções gastaram gravando estes números", "duração das execuções", "taxa"),
        Definicao("contestacoes", "Correções", "Contestações recebidas", "pedidos de revisão, com os repetidos", "", "numero"),
        Definicao("corrigidas", "Correções", "Checagens corrigidas", "contestações encerradas com versão nova", "contestações encerradas", "taxa"),
        Definicao("dias_ate_corrigir", "Correções", "Dias até corrigir", "mediana de dias entre a contestação e a versão nova", "", "dias"),
        Definicao("impacto", "Impacto", "Efeito em quem lê", "exige um estudo com grupo de comparação", "", "taxa"),
    )
}

# Por que ainda não há número, e onde ele será produzido.
SEM_MEDICAO = {
    "acerto": "Depende de rodar o corpus com um modelo (#24).",
    "sustentacao": "O código prova que o trecho existe, não que sustenta a frase (#24).",
    "impacto": "Nada neste painel diz se alguém deixou de compartilhar um boato (#25).",
}


@dataclass(frozen=True)
class Medida:
    id: str
    situacao: Situacao
    valor: float | None = None
    parte: float | None = None
    todo: float | None = None
    detalhe: str = ""

    @property
    def definicao(self) -> Definicao:
        return DEFINICOES[self.id]


@dataclass(frozen=True)
class Dia:
    dia: date
    respondidas: int
    outras: int
    falhas: int
    custo: int


@dataclass(frozen=True)
class Etapa:
    nome: str
    chamadas: int
    falharam: int
    mediana: float | None
    p95: float | None


@dataclass(frozen=True)
class Numeros:
    de: date
    ate: date
    testes: bool
    medidas: dict[str, Medida]
    dias: list[Dia]
    conclusoes: dict[Conclusao, int]
    causas: list[tuple[str, int]]
    etapas: list[Etapa]
    paradas: list[tuple[str, int]]
    bytes_do_banco: int


def abrir(caminho: Path, permitido: Mapping[str, set[str]]) -> sqlite3.Connection:
    """Só leitura, uma fotografia única, e só o que está em `permitido`."""
    banco = sqlite3.connect(f"{Path(caminho).resolve(strict=True).as_uri()}?mode=ro", uri=True, isolation_level=None)
    try:
        banco.row_factory = sqlite3.Row
        conferir_versao(banco)
        banco.execute("BEGIN")
    except BaseException:
        banco.close()
        raise

    def porteiro(acao: int, tabela: str | None, coluna: str | None, *_: object) -> int:
        if acao in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if acao == sqlite3.SQLITE_READ and tabela in permitido and (not coluna or coluna in permitido[tabela]):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    banco.set_authorizer(porteiro)
    return banco


def percentil(valores: Iterable[float], p: float) -> float | None:
    """O menor valor que cobre a fração `p` dos casos. É sempre um valor que aconteceu."""
    ordenados = sorted(valores)
    return ordenados[max(0, math.ceil(p * len(ordenados)) - 1)] if ordenados else None


def _p95(valores: Sequence[float]) -> float | None:
    return percentil(valores, 0.95) if len(valores) >= AMOSTRA_MINIMA else None


def _contagem(id_: str, quantos: int, detalhe: str = "") -> Medida:
    return Medida(id_, Situacao.MEDIDO, quantos, quantos, None, detalhe)


def _razao(id_: str, parte: float, todo: float, detalhe: str = "") -> Medida:
    if not todo:
        return Medida(id_, Situacao.SEM_DADOS, detalhe=detalhe)
    return Medida(id_, Situacao.MEDIDO, parte / todo, parte, todo, detalhe)


def calcular(caminho: Path, *, de: date, ate: date, agora: datetime, testes: bool = False) -> Numeros:
    """`testes` escolhe entre o uso real e o canal de teste. Os dois nunca se misturam."""
    if ate < de:
        raise ValueError("o período termina antes de começar")
    banco = abrir(caminho, PERMITIDO)
    try:
        return _calcular(banco, de, ate, agora, testes, Path(caminho).stat().st_size)
    finally:
        banco.close()


def _calcular(banco: sqlite3.Connection, de: date, ate: date, agora: datetime, testes: bool, tamanho: int) -> Numeros:
    filtro = {"de": de.isoformat(), "ate": ate.isoformat(), "testes": int(testes), "canal": CANAL_DE_TESTE}
    runs = "SELECT run_id FROM execucoes WHERE substr(hora, 1, 10) BETWEEN :de AND :ate AND (canal = :canal) = :testes"

    def linhas(sql: str) -> list[sqlite3.Row]:
        return banco.execute(sql, filtro).fetchall()

    def um(sql: str) -> int:
        return linhas(sql)[0][0] or 0

    # Sem estado final e fora da hora atual, a execução caiu no meio. Na hora atual, pode estar rodando.
    esta_hora = agora.strftime("%Y-%m-%dT%H")
    execucoes = [
        {**dict(li), "estado": li["estado"] or "interrompida"}
        for li in linhas(f"SELECT * FROM (SELECT run_id, hora, estado, causa, duracao_ms, coleta_us FROM execucoes) WHERE run_id IN ({runs})")
        if li["estado"] or li["hora"] != esta_hora
    ]
    falharam = [e for e in execucoes if e["estado"] in FALHAS]
    duracoes = [e["duracao_ms"] for e in execucoes if e["duracao_ms"] is not None]
    itens = {li[0]: li[1] for li in linhas(f"SELECT resultado, count(*) FROM itens WHERE run_id IN ({runs}) GROUP BY resultado")}
    alegacoes = sum(itens.values())
    checagens = itens.get("nova", 0)

    conclusoes = dict.fromkeys(Conclusao, 0)
    for li in linhas(f"SELECT conclusao, count(*) FROM versoes WHERE versao = 1 AND run_id IN ({runs}) GROUP BY conclusao"):
        conclusoes[Conclusao(li[0])] = li[1]

    chamadas = linhas(f"SELECT run_id, etapa, custo, ms, ok FROM chamadas WHERE run_id IN ({runs})")
    pagas = [c for c in chamadas if c["etapa"] != "abrir"]
    custo = sum(c["custo"] or 0 for c in pagas)
    conferidas = [c for c in chamadas if c["etapa"] == "concluir" and c["ok"]]
    abertas = [c for c in chamadas if c["etapa"] == "abrir"]

    aceitas = f"SELECT count(*) FROM entregas WHERE tipo = 'resposta' AND estado IN ('aceita', 'confirmada', 'falhou') AND run_id IN ({runs})"
    aceitas_total = um(aceitas)
    confirmaveis = um(f"{aceitas} AND confirmavel")
    confirmadas = um(f"SELECT count(*) FROM entregas WHERE tipo = 'resposta' AND estado = 'confirmada' AND run_id IN ({runs})")

    encerradas = linhas(
        "SELECT estado, julianday(encerrada_em) - julianday(aberta_em) AS dias FROM contestacoes"
        " WHERE encerrada_em BETWEEN :de AND :ate"
    )
    corrigidas = [li["dias"] for li in encerradas if li["estado"] == "corrigida"]

    medidas = [
        _contagem("mensagens", um("SELECT sum(quantas) FROM entradas WHERE estado = 'recebida' AND dia BETWEEN :de AND :ate AND (canal = :canal) = :testes")),
        _contagem("alegacoes", alegacoes),
        _contagem("checagens", checagens),
        _contagem("distintas", um(f"SELECT count(DISTINCT claim_id) FROM itens JOIN checagens USING (check_id) WHERE itens.run_id IN ({runs})")),
        _razao("reaproveitadas", itens.get("reaproveitada", 0), alegacoes),
        _razao("sem_conclusao", conclusoes[Conclusao.INCONCLUSIVO], checagens),
        _razao("sem_fonte", itens.get("sem_fonte", 0), alegacoes),
        _razao("reprovadas", um(f"SELECT count(*) FROM eventos WHERE etapa = 'conferir' AND run_id IN ({runs})"), len(conferidas)),
        _razao("falhas", len(falharam), len(execucoes)),
        _tempo("tempo_mediano", percentil(duracoes, 0.5), len(duracoes)),
        _tempo("tempo_p95", _p95(duracoes), len(duracoes)),
        Medida("custo", Situacao.MEDIDO, custo, custo) if pagas else Medida("custo", Situacao.SEM_DADOS),
        _razao("custo_por_checagem", custo, checagens),
        _razao("custo_desconhecido", sum(c["custo"] is None for c in pagas), len(pagas)),
        _razao("paginas_fechadas", sum(not c["ok"] for c in abertas), len(abertas)),
        _razao("entregues", confirmadas, confirmaveis)
        if confirmaveis or not aceitas_total
        else Medida("entregues", Situacao.NAO_OBSERVADO, detalhe="O canal não informa se entregou."),
        _razao("coleta", sum(e["coleta_us"] or 0 for e in execucoes) / 1000, sum(duracoes)),
        _contagem("contestacoes", um("SELECT sum(vezes) FROM contestacoes WHERE aberta_em BETWEEN :de AND :ate")),
        _razao("corrigidas", len(corrigidas), len(encerradas)),
        Medida("dias_ate_corrigir", Situacao.MEDIDO, percentil(corrigidas, 0.5), todo=len(corrigidas))
        if corrigidas
        else Medida("dias_ate_corrigir", Situacao.SEM_DADOS),
        *(Medida(id_, Situacao.NAO_MEDIDO, detalhe=razao) for id_, razao in SEM_MEDICAO.items()),
    ]

    causas: dict[str, int] = {}
    for e in falharam:
        causa = e["causa"] or e["estado"]
        causas[causa] = causas.get(causa, 0) + 1

    return Numeros(
        de=de,
        ate=ate,
        testes=testes,
        medidas={m.id: m for m in sorted(medidas, key=lambda m: list(DEFINICOES).index(m.id))},
        dias=_por_dia(de, ate, execucoes, pagas),
        conclusoes=conclusoes,
        causas=sorted(causas.items(), key=lambda c: (-c[1], c[0])),
        etapas=[_etapa(nome, [c for c in chamadas if c["etapa"] == nome]) for nome in ETAPAS],
        paradas=[tuple(li) for li in linhas(f"SELECT codigo, count(*) FROM eventos WHERE etapa = 'parada' AND run_id IN ({runs}) GROUP BY codigo ORDER BY 2 DESC, 1")],
        bytes_do_banco=tamanho,
    )


def _tempo(id_: str, valor: float | None, casos: int) -> Medida:
    if valor is not None:
        return Medida(id_, Situacao.MEDIDO, valor, todo=casos)
    detalhe = f"Precisa de {AMOSTRA_MINIMA} execuções; há {casos}." if casos else ""
    return Medida(id_, Situacao.SEM_DADOS, detalhe=detalhe)


def _etapa(nome: str, chamadas: Sequence[sqlite3.Row]) -> Etapa:
    """O tempo inclui as chamadas que falharam: medir só as que deram certo esconderia as lentas."""
    tempos = [c["ms"] for c in chamadas]
    return Etapa(nome, len(chamadas), sum(not c["ok"] for c in chamadas), percentil(tempos, 0.5), _p95(tempos))


def _por_dia(de: date, ate: date, execucoes: Sequence[Mapping], pagas: Sequence[sqlite3.Row]) -> list[Dia]:
    dia_de = {e["run_id"]: e["hora"][:10] for e in execucoes}
    contas = {(de + timedelta(n)).isoformat(): [0, 0, 0, 0] for n in range((ate - de).days + 1)}
    for e in execucoes:
        coluna = 0 if e["estado"] == "respondida" else 2 if e["estado"] in FALHAS else 1
        contas[e["hora"][:10]][coluna] += 1
    for c in pagas:
        if c["run_id"] in dia_de:
            contas[dia_de[c["run_id"]]][3] += c["custo"] or 0
    return [Dia(date.fromisoformat(dia), *conta) for dia, conta in contas.items()]
