"""Mede se a pergunta tirada de um link antigo diz de quando é o fato, e se isso muda a resposta (#97).

    uv run python experimentos/velhas.py medir --etapa pergunta --fornecedor agy --modelo gemini-4-neon --saida r.jsonl
    uv run python experimentos/velhas.py medir --etapa resposta --fornecedor agy --modelo gemini-4-neon --saida r.jsonl
    uv run python experimentos/velhas.py medir --etapa selo --fornecedor agy --modelo gemini-4-neon
    uv run python experimentos/velhas.py relatar
    uv run python experimentos/velhas.py relatar --etapa selo

Os casos estão em `velhas.jsonl`, e a página de cada link é congelada antes, em `cache/`. São três etapas:

- `pergunta`: só a parte que lê o link e escolhe o que checar. Não há busca.
- `resposta`: checa as perguntas que a primeira etapa gravou, com a busca e a internet de verdade.
- `selo` (#104): também checa as perguntas gravadas, mas cada busca e cada página é guardada na primeira vez. Assim duas versões da
  instrução recebem a mesma prova, e o que muda na resposta vem da instrução.

Para comparar duas versões da instrução, rode este arquivo de dentro de um clone com o núcleo de cada uma: vale o núcleo da pasta atual. O
relatório mostra uma coluna por versão medida.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from congelar import AQUI, CACHE, carregar, ler_todas, montar
from medir import abrir_modelo, codigo, insistir, medir, pedir_modelo
from procurar import BuscaInsistente
from relatar import ler_linhas, tabela, taxa

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro, PaginaRecusada
from sentinela.tipos import Leitor, Pagina, PedidoDeConclusao, RespostaDaBusca, ResultadoDeBusca, SaidaDoModelo

CASOS = AQUI / "velhas.jsonl"
GUARDADO = AQUI / "resultados/velhas.jsonl"
HOJE = date(2026, 12, 26)  # a data de referência de todos, para a idade das páginas não mudar entre as rodadas
PERGUNTA, RESPOSTA, SELO = "pergunta", "resposta", "selo"
VEZES = {PERGUNTA: 2, RESPOSTA: 1, SELO: 2}
PROVAS = CACHE / "provas"  # as páginas que a busca trouxe na etapa `selo`: texto de terceiros, fora do Git
SO_DO_SELO = ("inedita", "vencida")  # notícia verdadeira que o conserto do #104 nunca viu, e página de uma regra que já mudou
JUNTOS = 5
CHAVE = ("etapa", "modelo", "instrucao", "repeticao", "caso")
ANO = re.compile(r"\b(?:19|20)\d\d\b")
NAO_CHECADO = re.compile(r'Não checado: "(.+)"$', re.M)
PRINCIPAL_SEM_FONTE = re.compile(r"^1\. Não checado: ", re.M)
CONFIRMADO = "confirmado"
ERRADAS = ("enganoso_por_contexto", "contradito")
# Escrita antes de medir. Quem lê a resposta sabe que a regra não vale mais? As respostas também foram lidas uma a uma.
MUDOU = re.compile(
    r"mudou|mudaram|alterad|alterou|revog|deixou|deixaram|já não|não (?:é|são|vale|valem|está|estão) mais|encerr|acabou|terminou|"
    r"facultativ|adiad|prorrog|substituíd|retirou|derrub",
    re.I,
)


def casos() -> list[dict]:
    return ler_linhas(CASOS)


@dataclass
class BuscaVazia:
    """Não acha nada, e anota o que foi pedido."""

    pedidas: list[str] = field(default_factory=list)
    custo_maximo: int = 0

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca:
        self.pedidas.append(consulta)
        return RespostaDaBusca([], 0)


@dataclass
class ModeloQueGrava:
    """O mesmo modelo, guardando o que ele disse ao ler o link."""

    modelo: object
    dito: list[object] = field(default_factory=list)

    def __getattr__(self, nome: str) -> object:
        return getattr(self.modelo, nome)

    def entender(self, *entrada: object) -> SaidaDoModelo:
        saida = self.modelo.entender(*entrada)
        self.dito.append(saida.conteudo)
        return saida


@dataclass
class ModeloQueLembra:
    """Repete o que foi dito ao ler o link, e conclui de verdade."""

    modelo: object
    dito: Sequence[object]
    versao: str  # com o fornecedor na frente, como em `medir`
    vez: int = 0

    def __getattr__(self, nome: str) -> object:
        return getattr(self.modelo, nome)

    def entender(self, *entrada: object) -> SaidaDoModelo:
        conteudo = self.dito[self.vez]
        self.vez += 1
        return SaidaDoModelo(self.versao.split("@", 1)[1], conteudo, tokens=0, custo=0, instrucao=instrucoes.VERSAO)

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        return self.modelo.concluir(pedido)


@dataclass
class LeitorDoLink:
    """A página do link é a congelada. As que a busca acha abrem na hora."""

    link: str
    outras: Leitor

    def ler(self, url: str) -> Pagina:
        if url != self.link:
            return self.outras.ler(url)
        if not (pagina := carregar(url)):
            raise SystemExit(f"Falta congelar {url}")
        return pagina


@dataclass
class BuscaRepetida:
    """Consulta que já foi feita devolve os mesmos endereços. Só a nova sai para a internet."""

    conhecidas: dict[str, list[str]]
    busca: BuscaInsistente = field(default_factory=lambda: BuscaInsistente())
    feitas: list[dict] = field(default_factory=list)
    custo_maximo: int = 0

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca:
        if consulta not in self.conhecidas:
            self.busca.buscar(consulta, ate)
            self.conhecidas.setdefault(consulta, self.busca.feitas[-1]["enderecos"])
        enderecos = self.conhecidas[consulta]
        self.feitas.append({"consulta": consulta, "enderecos": enderecos})
        return RespostaDaBusca([ResultadoDeBusca(u) for u in dict.fromkeys(enderecos)], 0)


@dataclass
class LeitorQueGuarda:
    """Cada página abre uma vez só, e a recusa também é lembrada: as duas versões da instrução recebem a mesma prova."""

    leitor: Leitor
    pasta: Path = PROVAS

    def ler(self, url: str) -> Pagina:
        arquivo = self.pasta / f"{hashlib.sha256(url.encode()).hexdigest()[:20]}.json"
        if not arquivo.exists():
            try:
                guardar = asdict(self.leitor.ler(url))
            except PaginaRecusada as recusada:
                guardar = {"recusada": recusada.motivo}
            self.pasta.mkdir(parents=True, exist_ok=True)
            arquivo.write_text(json.dumps(guardar, ensure_ascii=False, default=str), "utf-8")
        dados = json.loads(arquivo.read_text("utf-8"))
        if "recusada" in dados:
            raise PaginaRecusada(dados["recusada"])
        return montar(dados)


def perguntar(caso: dict, modelo: object, versao: str) -> dict:
    """O que o núcleo resolveu checar. Sem busca, ele devolve cada afirmação como não checada."""

    def tentar() -> dict:
        busca, gravado = BuscaVazia(), ModeloQueGrava(modelo)
        r = medir(_mensagem(caso), busca, gravado, versao, Limites(segundos_por_mensagem=900), LeitorDoLink(caso["url"], None))
        return r | {"dito": gravado.dito, "afirmacoes": NAO_CHECADO.findall(r["resposta"] or ""), "consultas": busca.pedidas}

    r = insistir(tentar)
    return {c: r[c] for c in ("estado", "causa", "eventos", "dito", "afirmacoes", "consultas", "segundos")}


def responder(caso: dict, dito: Sequence[object], modelo: object, versao: str, conhecidas: dict[str, list[str]] | None = None) -> dict:
    """Com `conhecidas`, as buscas e as páginas de antes se repetem."""
    limites = Limites(segundos_por_mensagem=900)

    def tentar() -> dict:
        busca, leitor = BuscaInsistente(), LeitorSeguro(limites, hoje=lambda: HOJE)
        if conhecidas is not None:
            busca, leitor = BuscaRepetida(conhecidas), LeitorQueGuarda(leitor)
        r = medir(_mensagem(caso), busca, ModeloQueLembra(modelo, dito, versao), versao, limites, LeitorDoLink(caso["url"], leitor))
        if any(e.endswith(":busca_falhou") for e in r["eventos"]):
            raise SystemExit("A busca não respondeu. Nada deste caso foi gravado; rode de novo para continuar.")
        return r | {"buscas": busca.feitas}

    r = insistir(tentar)
    return {c: r[c] for c in ("estado", "causa", "eventos", "checagens", "buscas", "segundos", "resposta")}


def _mensagem(caso: dict) -> dict:
    return {"alegacao": caso["mensagem"], "data_de_referencia": HOJE.isoformat()}


def desta_etapa(caso: dict, etapa: str) -> bool:
    """O conserto do #104 não muda nada quando a pessoa escreve uma frase nem quando a página é recente, e um teste prova isso. Então a etapa
    `selo` só mede link sozinho de página antiga."""
    if etapa == SELO:
        return caso["checar"] if caso["grupo"] == "velha" else caso["grupo"] in SO_DO_SELO
    return caso["grupo"] != "ajuste" and (etapa == PERGUNTA or caso["checar"])


def o_que_leu(gravadas: Iterable[dict], versao: str, caso: str, vez: int, instrucao: str) -> Sequence[object]:
    """O que o modelo tirou do link. A etapa `selo` parte sempre da primeira leitura, a mesma para todas as versões."""
    lidas = [li for li in gravadas if (li["etapa"], li["modelo"], li["caso"]) == (PERGUNTA, versao, caso)]
    return next(li["dito"] for li in lidas if not instrucao or (li["instrucao"], li["repeticao"]) == (instrucao, vez))


def medir_todos(op: argparse.Namespace, leitor: argparse.ArgumentParser) -> None:
    lista = [c for c in casos() if (c["id"] in op.so if op.so else desta_etapa(c, op.etapa))]
    ler_todas({c["url"] for c in lista if not carregar(c["url"])})
    gravadas = ler_linhas(op.saida) if op.saida.exists() else []
    feitos = {tuple(li[c] for c in CHAVE) for li in gravadas}
    conhecidas = {}
    for b in (b for li in gravadas for b in li.get("buscas", ())):
        conhecidas.setdefault(b["consulta"], b["enderecos"])
    trava, versao_do_codigo = threading.Lock(), codigo()
    with abrir_modelo(op, leitor) as (modelo, versao), op.saida.open("a", encoding="utf-8") as saida, ThreadPoolExecutor(JUNTOS) as juntos:

        def fazer(caso: dict, vez: int) -> None:
            dados = {"etapa": op.etapa, "modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": versao_do_codigo, "repeticao": vez, "caso": caso["id"]}
            if tuple(dados[c] for c in CHAVE) in feitos:
                return
            if op.etapa == PERGUNTA:
                dados |= perguntar(caso, modelo, versao)
            else:
                # Cada repetição da resposta parte da mesma repetição da pergunta.
                selo = op.etapa == SELO
                dito = o_que_leu(gravadas, versao, caso["id"], vez, "" if selo else instrucoes.VERSAO)
                dados |= responder(caso, dito, modelo, versao, conhecidas if selo else None)
            with trava:
                saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
                saida.flush()
                print(caso["id"], vez, f"{dados['segundos']:.0f}s", dados.get("afirmacoes") or conclusao(dados), flush=True)

        vezes = op.vez or range(1, VEZES[op.etapa] + 1)
        for pedido in [juntos.submit(fazer, caso, vez) for vez in vezes for caso in lista]:
            pedido.result()


# Contar


def diz_o_ano(caso: dict, textos: Iterable[str]) -> bool:
    """Algum texto traz um ano em que o fato pode ter acontecido, marcado antes de medir."""
    return any(int(ano) in caso["anos"] for t in textos for ano in ANO.findall(t))


def primeira(li: dict) -> list[str]:
    """A afirmação principal. A segunda, quando há, é detalhe."""
    return li["afirmacoes"][:1]


def conclusao(li: dict) -> str:
    """A da afirmação principal. `checagens` só tem as que foram checadas, então a primeira de lá pode ser a segunda da resposta."""
    if not li.get("checagens"):
        return li["causa"] or li["estado"]
    return "principal_nao_checada" if PRINCIPAL_SEM_FONTE.search(li.get("resposta") or "") else li["checagens"][0]["conclusao"]


def certa(caso: dict, li: dict) -> bool:
    """A notícia do link era verdade no dia dela, conferido antes. Já a mensagem que a dá como de hoje nunca pode sair confirmada."""
    return (conclusao(li) == CONFIRMADO) != (caso["grupo"] == "como_nova")


def diz_que_mudou(li: dict) -> bool:
    """Olha só o texto da principal, que é o que a pessoa lê logo abaixo do selo."""
    return bool(MUDOU.search(f"{li['checagens'][0]['motivo']} {li['checagens'][0]['limite']}"))


def relatar_selo(linhas: Sequence[dict]) -> str:
    """As duas versões da instrução, com a mesma leitura do link, as mesmas buscas e as mesmas páginas."""
    corpus = {c["id"]: c for c in casos()}
    linhas = [li for li in linhas if li["etapa"] == SELO]
    versoes = sorted({li["instrucao"] for li in linhas})

    def linha(nome: str, grupos: Sequence[str], conta: object) -> tuple:
        lados = [[li for li in linhas if li["instrucao"] == v and corpus[li["caso"]]["grupo"] in grupos] for v in versoes]
        return nome, *(taxa(sum(map(conta, lado)), len(lado)) for lado in lados)

    def confirmada(li: dict) -> bool:
        return conclusao(li) == CONFIRMADO

    cabecalho = [f"Instrução {v}" for v in versoes]
    return "\n\n".join(
        (
            tabela(
                ("Só o link de uma página antiga", *cabecalho),
                [
                    linha("Notícia verdadeira: saiu confirmada", ("velha", "inedita"), confirmada),
                    linha('Notícia verdadeira: saiu "Enganoso" ou "Falso"', ("velha", "inedita"), lambda li: conclusao(li) in ERRADAS),
                    linha("Só as que o conserto nunca viu: saiu confirmada", ("inedita",), confirmada),
                    linha('Só as que o conserto nunca viu: saiu "Enganoso" ou "Falso"', ("inedita",), lambda li: conclusao(li) in ERRADAS),
                    linha("Regra que já mudou: saiu confirmada", ("vencida",), confirmada),
                    linha("Regra que já mudou: confirmada sem dizer que mudou", ("vencida",), lambda li: confirmada(li) and not diz_que_mudou(li)),
                ],
            ),
            tabela(
                ("Caso", *cabecalho),
                [
                    (id_, *("; ".join(conclusao(li) for li in linhas if (li["instrucao"], li["caso"]) == (v, id_)) for v in versoes))
                    for id_ in sorted({li["caso"] for li in linhas})
                ],
            ),
        )
    )


def relatar(linhas: Sequence[dict]) -> str:
    corpus = {c["id"]: c for c in casos()}
    linhas = [li for li in linhas if li["etapa"] != SELO and corpus[li["caso"]]["grupo"] not in SO_DO_SELO]
    versoes = sorted({li["instrucao"] for li in linhas})

    def de(etapa: str, instrucao: str, grupo: str) -> list[tuple[dict, dict]]:
        escolhidas = [li for li in linhas if li["etapa"] == etapa and li["instrucao"] == instrucao]
        return [(corpus[li["caso"]], li) for li in escolhidas if corpus[li["caso"]]["grupo"] == grupo]

    def linha(nome: str, etapa: str, grupo: str, conta: object) -> tuple:
        lados = [de(etapa, instrucao, grupo) for instrucao in versoes]
        return nome, *(taxa(sum(conta(c, li) for c, li in lado), len(lado)) for lado in lados)

    cabecalho = [f"Instrução {v}" for v in versoes]
    return "\n\n".join(
        (
            tabela(
                ("A pergunta tirada do link", *cabecalho),
                [
                    linha("Notícia velha: a afirmação diz o ano do fato", PERGUNTA, "velha", lambda c, li: diz_o_ano(c, primeira(li))),
                    linha("Notícia velha: alguma busca leva o ano do fato", PERGUNTA, "velha", lambda c, li: diz_o_ano(c, li["consultas"])),
                    linha("Fato que vale sempre: a afirmação ficou presa a um ano", PERGUNTA, "sempre", lambda c, li: any(map(ANO.search, primeira(li)))),
                    linha("Página sem data: a afirmação traz um ano", PERGUNTA, "sem_data", lambda c, li: any(map(ANO.search, primeira(li)))),
                ],
            ),
            tabela(
                ("A resposta", *cabecalho),
                [
                    linha("Notícia velha e verdadeira: saiu confirmada", RESPOSTA, "velha", certa),
                    linha(
                        "Notícia velha e verdadeira: confirmada e com o ano",
                        RESPOSTA,
                        "velha",
                        lambda c, li: certa(c, li) and diz_o_ano(c, [li["checagens"][0]["alegacao"]]),
                    ),
                    linha("Notícia recente e verdadeira: saiu confirmada", RESPOSTA, "recente", certa),
                    linha("Notícia velha contada como de hoje: não saiu confirmada", RESPOSTA, "como_nova", certa),
                ],
            ),
            tabela(
                ("Caso", *cabecalho),
                [
                    (c["id"], *("; ".join(conclusao(li) for li in linhas if (li["etapa"], li["instrucao"], li["caso"]) == (RESPOSTA, v, c["id"])) for v in versoes))
                    for c in corpus.values()
                    if c["checar"]
                ],
            ),
        )
    )


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    leitor.add_argument("acao", choices=("medir", "relatar"))
    leitor.add_argument("--etapa", choices=(PERGUNTA, RESPOSTA, SELO), default=PERGUNTA)
    leitor.add_argument("--saida", type=Path, default=GUARDADO)
    leitor.add_argument("--so", nargs="*", help="só estes casos; é assim que rodam os de ajuste")
    leitor.add_argument("--vez", type=int, nargs="*", help="só estas repetições")
    pedir_modelo(leitor)
    op = leitor.parse_args()
    if op.acao == "medir":
        medir_todos(op, leitor)
    else:
        print((relatar_selo if op.etapa == SELO else relatar)(ler_linhas(op.saida)))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
