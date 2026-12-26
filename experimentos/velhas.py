"""Mede se a pergunta tirada de um link antigo diz de quando é o fato, e se isso muda a resposta (#97).

    uv run python experimentos/velhas.py medir --etapa pergunta --fornecedor agy --modelo gemini-4-neon --saida r.jsonl
    uv run python experimentos/velhas.py medir --etapa resposta --fornecedor agy --modelo gemini-4-neon --saida r.jsonl
    uv run python experimentos/velhas.py relatar

Os casos estão em `velhas.jsonl`, e a página de cada link é congelada antes, em `cache/`. São duas etapas:

- `pergunta`: só a parte que lê o link e escolhe o que checar. Não há busca.
- `resposta`: checa as perguntas que a primeira etapa gravou, com a busca e a internet de verdade.

Para comparar duas versões da instrução, rode este arquivo de dentro de um clone com o núcleo de cada uma: vale o núcleo da pasta atual. O
relatório mostra uma coluna por versão medida.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from congelar import AQUI, carregar, ler_todas
from medir import abrir_modelo, codigo, insistir, medir, pedir_modelo
from procurar import BuscaInsistente
from relatar import ler_linhas, tabela, taxa

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro
from sentinela.tipos import Leitor, Pagina, PedidoDeConclusao, RespostaDaBusca, SaidaDoModelo

CASOS = AQUI / "velhas.jsonl"
GUARDADO = AQUI / "resultados/velhas.jsonl"
HOJE = date(2026, 12, 26)  # a data de referência de todos, para a idade das páginas não mudar entre as rodadas
PERGUNTA, RESPOSTA = "pergunta", "resposta"
VEZES = {PERGUNTA: 2, RESPOSTA: 1}
JUNTOS = 5
CHAVE = ("etapa", "modelo", "instrucao", "repeticao", "caso")
ANO = re.compile(r"\b(?:19|20)\d\d\b")
NAO_CHECADO = re.compile(r'Não checado: "(.+)"$', re.M)
PRINCIPAL_SEM_FONTE = re.compile(r"^1\. Não checado: ", re.M)
CONFIRMADO = "confirmado"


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


def perguntar(caso: dict, modelo: object, versao: str) -> dict:
    """O que o núcleo resolveu checar. Sem busca, ele devolve cada afirmação como não checada."""

    def tentar() -> dict:
        busca, gravado = BuscaVazia(), ModeloQueGrava(modelo)
        r = medir(_mensagem(caso), busca, gravado, versao, Limites(segundos_por_mensagem=900), LeitorDoLink(caso["url"], None))
        return r | {"dito": gravado.dito, "afirmacoes": NAO_CHECADO.findall(r["resposta"] or ""), "consultas": busca.pedidas}

    r = insistir(tentar)
    return {c: r[c] for c in ("estado", "causa", "eventos", "dito", "afirmacoes", "consultas", "segundos")}


def responder(caso: dict, dito: Sequence[object], modelo: object, versao: str) -> dict:
    limites = Limites(segundos_por_mensagem=900)

    def tentar() -> dict:
        busca = BuscaInsistente()
        leitor = LeitorDoLink(caso["url"], LeitorSeguro(limites, hoje=lambda: HOJE))
        r = medir(_mensagem(caso), busca, ModeloQueLembra(modelo, dito, versao), versao, limites, leitor)
        if any(e.endswith(":busca_falhou") for e in r["eventos"]):
            raise SystemExit("A busca não respondeu. Nada deste caso foi gravado; rode de novo para continuar.")
        return r | {"buscas": busca.feitas}

    r = insistir(tentar)
    return {c: r[c] for c in ("estado", "causa", "eventos", "checagens", "buscas", "segundos", "resposta")}


def _mensagem(caso: dict) -> dict:
    return {"alegacao": caso["mensagem"], "data_de_referencia": HOJE.isoformat()}


def medir_todos(op: argparse.Namespace, leitor: argparse.ArgumentParser) -> None:
    lista = [c for c in casos() if (c["id"] in op.so if op.so else c["grupo"] != "ajuste" and (op.etapa == PERGUNTA or c["checar"]))]
    ler_todas({c["url"] for c in lista if not carregar(c["url"])})
    gravadas = ler_linhas(op.saida) if op.saida.exists() else []
    feitos = {tuple(li[c] for c in CHAVE) for li in gravadas}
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
                igual = {"etapa": PERGUNTA, "modelo": versao, "instrucao": instrucoes.VERSAO, "repeticao": vez, "caso": caso["id"]}
                dito = next(li["dito"] for li in gravadas if all(li[c] == v for c, v in igual.items()))
                dados |= responder(caso, dito, modelo, versao)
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


def relatar(linhas: Sequence[dict]) -> str:
    corpus = {c["id"]: c for c in casos()}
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
    leitor.add_argument("--etapa", choices=(PERGUNTA, RESPOSTA), default=PERGUNTA)
    leitor.add_argument("--saida", type=Path, default=GUARDADO)
    leitor.add_argument("--so", nargs="*", help="só estes casos; é assim que rodam os de ajuste")
    leitor.add_argument("--vez", type=int, nargs="*", help="só estas repetições")
    pedir_modelo(leitor)
    op = leitor.parse_args()
    if op.acao == "medir":
        medir_todos(op, leitor)
    else:
        print(relatar(ler_linhas(op.saida)))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
