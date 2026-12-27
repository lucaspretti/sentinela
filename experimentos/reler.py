"""Escolher de novo os trechos da página aberta conserta a resposta, ou só dá outra chance de errar? (#111)

    uv run python experimentos/reler.py medir --modelo gemini-4-neon
    uv run python experimentos/reler.py relatar

Parte das respostas "Sem conclusão" da #107. A alegação, as consultas e a primeira leitura são as gravadas: só a segunda leitura
chama o modelo. Antes do conserto ela não existia, e a resposta era a primeira. Por isso o antes e o depois são da mesma
resposta, sem a variação do modelo. As páginas são as congeladas, e a busca devolve sempre as mesmas: aqui nunca chega página nova.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from congelar import AQUI, casos
from medir import ASSINATURAS, codigo, medir
from modelo_agy import ModeloAgy
from relatar import FIRMES, aceitas, ler_linhas, percentil, resposta_de, tabela

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo

CONJUNTO, ANTES = "desenvolvimento", "inconclusivo"
RESULTADOS = AQUI / "resultados"
REPETICOES = 2
TROCAS = {("confirmado", "contradito"), ("contradito", "confirmado")}


class PrimeiraGravada:
    """Repete o que o modelo disse na primeira leitura e chama o modelo de verdade só na segunda."""

    def __init__(self, linha: dict, modelo: ModeloAgy):
        self._modelo, self._checagem = modelo, linha["checagens"][0]
        self.nome, self.custo_maximo, self.verba = modelo.nome, modelo.custo_maximo, modelo.verba
        self._versao = linha["modelo"].partition("@")[2]
        etapas = [c["etapa"] for c in linha["chamadas"]]
        self._primeiras = etapas[: etapas.index("concluir")].count("buscar")
        self.releituras = 0

    def _dizer(self, conteudo: dict) -> SaidaDoModelo:
        return SaidaDoModelo(self._versao, conteudo, tokens=0, custo=0, instrucao=instrucoes.VERSAO)

    def entender(self, *_: object) -> SaidaDoModelo:
        alegacao = {"texto": self._checagem["alegacao"], "consultas": self._checagem["buscas"][: self._primeiras]}
        return self._dizer({"alegacoes": [alegacao], "recusa": None})

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        if not pedido.pode_pedir_busca:
            self.releituras += 1
            return self._modelo.concluir(pedido)
        citados = {c["resumo"] for c in self._checagem["citacoes"]}
        numeros = [t.numero for t in pedido.trechos if hashlib.sha256(t.texto.encode()).hexdigest()[:16] in citados]
        gravada = {c: self._checagem[c] for c in ("conclusao", "motivo", "limite")}
        return self._dizer(gravada | {"trechos": numeros, "novas_consultas": self._checagem["buscas"][self._primeiras :]})


def sem_conclusao(linhas: Iterable[dict]) -> list[dict]:
    return [li for li in linhas if li["conjunto"] == CONJUNTO and resposta_de(li) == ANTES]


def reler(linha: dict, caso: dict, modelo: ModeloAgy, repeticao: int) -> dict:
    gravada = PrimeiraGravada(linha, modelo)
    r = medir(caso, linha["fontes"], gravada, linha["modelo"], Limites())
    dados = {c: linha[c] for c in ("modelo", "conjunto", "condicao", "caso")}
    dados |= {"instrucao": instrucoes.VERSAO, "codigo": codigo(), "repeticao": repeticao, "releituras": gravada.releituras}
    if any(e.endswith(":fornecedor_falhou") for e in r["eventos"]):
        raise SystemExit(f"O modelo não respondeu em {linha['caso']}. Nada foi gravado.")
    return dados | (r if gravada.releituras else {c: r[c] for c in ("estado", "itens", "checagens")})


def medir_tudo(modelo: str) -> list[dict]:
    quem, corpus = ModeloAgy("agy", modelo, "low"), {c["id"]: c for c in casos(CONJUNTO)}
    antes = sem_conclusao(ler_linhas(RESULTADOS / f"modelos-{modelo.rpartition('-')[2]}.jsonl"))
    feitas: list[dict] = []
    with ThreadPoolExecutor(4) as varias:
        for repeticao in range(1, REPETICOES + 1):
            feitas += varias.map(lambda li, n=repeticao: reler(li, corpus[li["caso"]], quem, n), antes)
            relidos = {(li["condicao"], li["caso"]) for li in feitas if li["releituras"]}
            antes = [li for li in antes if (li["condicao"], li["caso"]) in relidos]  # as outras dão sempre a mesma resposta
    return feitas


def relatar(linhas: Sequence[dict], corpus: Mapping[str, dict]) -> str:
    modelos = list(dict.fromkeys(li["modelo"] for li in linhas))

    def conta(modelo: str) -> list[object]:
        minhas = [li for li in linhas if li["modelo"] == modelo]
        relidas = [li for li in minhas if li["releituras"]]
        saidas = [(corpus[li["caso"]], resposta_de(li)) for li in relidas]
        firmes = [(caso, saiu) for caso, saiu in saidas if saiu in FIRMES]
        segundas = [[c for c in li["chamadas"] if c["etapa"] == "concluir"][1:] for li in relidas]
        return [
            sum(li["repeticao"] == 1 for li in minhas),
            sum(li["repeticao"] == 1 for li in relidas),
            len(relidas),
            sum(saiu == ANTES for _, saiu in saidas),
            sum(saiu in aceitas(caso) for caso, saiu in firmes),
            sum(saiu not in aceitas(caso) for caso, saiu in firmes),
            sum((caso["conclusao_esperada"], saiu) in TROCAS for caso, saiu in firmes),
            sum(li["estado"] != "respondida" or "falha" in li["itens"] for li in minhas),
            f"{percentil([sum(c['ms'] for c in s) / 1000 for s in segundas], 0.5):.0f} s" if segundas else "não medido",
            f"{percentil([sum(c['ms'] for c in s) / 1000 for s in segundas], 0.9):.0f} s" if segundas else "não medido",
            f"{percentil([sum(c['tokens'] for c in s) for s in segundas], 0.5):_.0f}".replace("_", ".") if segundas else "não medido",
        ]

    nomes = (
        'Respostas "Sem conclusão" na #107', "Com algum trecho novo para ler", f"Releituras, em {REPETICOES} vezes", "Continuou sem conclusão",
        "Virou conclusão firme que o corpus aceita", "Virou conclusão firme que o corpus não aceita", "Trocou verdadeiro por falso, ou o contrário",
        "Ficou sem resposta por falha", "Tempo a mais: metade até", "Tempo a mais: 90% até", "Tokens a mais: metade até",
    )  # fmt: skip
    quadro = tabela(("Medida", *(f"`{m}`" for m in modelos)), list(zip(nomes, *map(conta, modelos), strict=True)))
    mudou = [li for li in linhas if resposta_de(li) != ANTES]
    lista = [(li["caso"], li["condicao"], li["modelo"], li["repeticao"], ", ".join(aceitas(corpus[li["caso"]])), resposta_de(li)) for li in mudou]
    return quadro + "\n\n" + (tabela(("Caso", "Condição", "Modelo", "Vez", "Aceitas", "Virou"), lista) if lista else "Nenhuma resposta mudou.")


def principal(args: Sequence[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("acao", choices=("medir", "relatar"))
    leitor.add_argument("--modelo", choices=ASSINATURAS["agy"])
    leitor.add_argument("--pasta", type=Path, default=RESULTADOS)
    op = leitor.parse_args(args)
    if op.acao == "medir":
        if not op.modelo:
            leitor.error("medir precisa de --modelo")
        linhas = medir_tudo(op.modelo)
        arquivo = op.pasta / f"reler-{op.modelo.rpartition('-')[2]}.jsonl"
        arquivo.write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in linhas), "utf-8")
        return 0
    linhas = [li for m in ASSINATURAS["agy"] for li in ler_linhas(op.pasta / f"reler-{m.rpartition('-')[2]}.jsonl")]
    print(relatar(linhas, {c["id"]: c for c in casos(CONJUNTO)}))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
