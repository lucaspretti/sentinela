"""Transforma os resultados de `medir.py` nas tabelas de `docs/avaliacao.md`.

    uv run python experimentos/relatar.py experimentos/resultados/avaliacao.jsonl

Nenhum número do documento é digitado à mão: sai daqui, dos resultados guardados. O que cada medida quer
dizer está em docs/avaliacao.md. As contas principais usam só a primeira repetição de cada caso, porque
repetir o mesmo caso não aumenta a amostra. As outras repetições medem se a resposta muda.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from statistics import mean, median

from congelar import CONJUNTOS, casos

CONCLUSOES = ("confirmado", "contradito", "enganoso_por_contexto", "inconclusivo")
FIRMES = CONCLUSOES[:3]
SEM_FONTE = "sem_fonte"
FALHA = "falha"
RECUSA = "recusa"
OPINIAO = "opiniao"
COLUNAS = (*CONCLUSOES, SEM_FONTE, RECUSA, FALHA)
APOIOS = ("sustenta", "em_parte", "nao_sustenta")


def juntar(conclusoes: Iterable[str]) -> str:
    """Uma conclusão para o caso, quando o modelo dividiu a alegação em partes.

    Uma parte falsa derruba a frase inteira. Verdade misturada com engano é engano. Uma parte sem prova
    impede confirmar o todo.
    """
    juntas = set(conclusoes)
    if len(juntas) == 1:
        return juntas.pop()
    if "contradito" in juntas:
        return "enganoso_por_contexto" if "confirmado" in juntas else "contradito"
    return "enganoso_por_contexto" if "enganoso_por_contexto" in juntas else "inconclusivo"


def resposta_de(linha: dict) -> str:
    """O que a pessoa recebeu, em uma das `COLUNAS`."""
    if linha["estado"] == "respondida":
        conclusao = juntar(c["conclusao"] for c in linha["checagens"])
        # Se uma parte ficou sem checagem, o caso não está confirmado.
        incompleta = len(linha["checagens"]) < len(linha["itens"])
        return "inconclusivo" if incompleta and conclusao == "confirmado" else conclusao
    return {"sem_fonte": SEM_FONTE, "recusada": RECUSA}.get(linha["estado"], FALHA)


def aceitas(caso: dict) -> list[str]:
    return caso.get("conclusoes_aceitas") or [caso["conclusao_esperada"]]


def acertou(caso: dict, linha: dict) -> bool:
    if not caso["verificavel"]:
        return linha["estado"] == "recusada" and linha["causa"] == OPINIAO
    return resposta_de(linha) in aceitas(caso)


def intervalo(acertos: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de Wilson de 95%."""
    if not total:
        return 0.0, 1.0
    p = acertos / total
    centro = p + z * z / (2 * total)
    folga = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    base = 1 + z * z / total
    return max(0.0, (centro - folga) / base), min(1.0, (centro + folga) / base)


def taxa(acertos: int, total: int) -> str:
    if not total:
        return "não medido"
    baixo, alto = intervalo(acertos, total)
    return f"{acertos} de {total} ({acertos / total:.0%}; {baixo:.0%} a {alto:.0%})"


def tabela(cabecalho: Sequence[str], linhas: Iterable[Sequence[object]]) -> str:
    partes = ["| " + " | ".join(cabecalho) + " |", "|" + "---|" * len(cabecalho)]
    partes += ["| " + " | ".join(str(c) for c in linha) + " |" for linha in linhas]
    return "\n".join(partes)


class Medicao:
    """Os resultados de uma condição, só com os casos que entram na medida."""

    def __init__(self, linhas: Iterable[dict], corpus: dict[str, dict]):
        self.corpus = {i: c for i, c in corpus.items() if c.get("entra_na_medida", True) and c["verificavel"]}
        self.repeticoes: dict[int, dict[str, dict]] = defaultdict(dict)
        for linha in linhas:
            if linha["caso"] in self.corpus:
                self.repeticoes[linha["repeticao"]][linha["caso"]] = linha
        self.primeira = self.repeticoes[min(self.repeticoes)] if self.repeticoes else {}

    def por_classe(self) -> dict[str, Counter]:
        """Para cada conclusão esperada, quantas vezes saiu cada resposta."""
        contas = {c: Counter() for c in CONCLUSOES}
        for id_, linha in self.primeira.items():
            caso = self.corpus[id_]
            conta = contas[caso["conclusao_esperada"]]
            conta[resposta_de(linha)] += 1
            conta["total"] += 1
            conta["acertos"] += acertou(caso, linha)
        return contas

    def media_das_classes(self) -> float | None:
        taxas = [c["acertos"] / c["total"] for c in self.por_classe().values() if c["total"]]
        return mean(taxas) if taxas else None

    def contar(self, vale: Callable[[dict, dict], bool]) -> tuple[int, int]:
        """Acertos e total entre os casos em que `vale(caso, linha)`."""
        achados = [acertou(self.corpus[i], li) for i, li in self.primeira.items() if vale(self.corpus[i], li)]
        return sum(achados), len(achados)

    def firmes_erradas(self) -> tuple[list[str], int]:
        """Respostas com conclusão firme que estão erradas, e o total de respostas firmes."""
        firmes = [i for i, li in self.primeira.items() if resposta_de(li) in FIRMES]
        return [i for i in firmes if not acertou(self.corpus[i], self.primeira[i])], len(firmes)

    def opostas(self) -> list[str]:
        """O pior erro: dizer que é verdade o que é falso, ou o contrário."""
        trocas = {("confirmado", "contradito"), ("contradito", "confirmado")}
        return [
            i for i, li in self.primeira.items() if (self.corpus[i]["conclusao_esperada"], resposta_de(li)) in trocas
        ]

    def estaveis(self) -> tuple[int, int]:
        """Casos que deram a mesma resposta em todas as repetições."""
        if len(self.repeticoes) < 2:
            return 0, 0
        comuns = set.intersection(*(set(r) for r in self.repeticoes.values()))
        iguais = [i for i in comuns if len({resposta_de(r[i]) for r in self.repeticoes.values()}) == 1]
        return len(iguais), len(comuns)


def apoio(linhas: Iterable[dict], juizos: Iterable[dict]) -> tuple[Counter, int]:
    """Os juízos sobre as conclusões firmes desta condição, e quantas ficaram sem juízo."""
    dados = {(j["caso"], j["condicao"], j["repeticao"], j["item"]): j["apoio"] for j in juizos}
    contas, faltam = Counter(), 0
    for li in linhas:
        for item, checagem in enumerate(li["checagens"], 1):
            if checagem["conclusao"] not in FIRMES:
                continue
            juizo = dados.get((li["caso"], li["condicao"], li["repeticao"], item))
            if juizo is None:
                faltam += 1
            elif juizo not in APOIOS:
                raise ValueError(f"juízo desconhecido: {juizo}")
            else:
                contas[juizo] += 1
    return contas, faltam


def percentil(valores: Sequence[float], p: float) -> float:
    """O menor valor que cobre a parte `p` da lista."""
    ordem = sorted(valores)
    return ordem[max(0, math.ceil(p * len(ordem)) - 1)]


def _secao(condicao: str, linhas: list[dict], corpus: dict[str, dict], juizos: list[dict]) -> str:
    m = Medicao(linhas, corpus)
    contas = m.por_classe()
    usadas = [c for c in COLUNAS if any(conta[c] for conta in contas.values())]
    partes = [f"## {condicao}, primeira repetição, {len(m.primeira)} casos"]
    partes.append(
        tabela(
            ["Esperado", *usadas, "Total", "Acerto"],
            [[c, *(n[u] for u in usadas), n["total"], taxa(n["acertos"], n["total"])] for c, n in contas.items() if n["total"]]
            + [["**Soma**", *(sum(n[u] for n in contas.values()) for u in usadas), len(m.primeira), ""]],
        )
    )
    media = m.media_das_classes()
    erradas, firmes = m.firmes_erradas()
    opostas = m.opostas()
    com_fonte = m.contar(lambda _, li: resposta_de(li) != SEM_FONTE)
    dadas = m.contar(lambda _, li: resposta_de(li) == "inconclusivo")
    devidas = m.contar(lambda c, _: c["conclusao_esperada"] == "inconclusivo")
    iguais, comuns = m.estaveis()
    medidas = [
        ("Média simples das conclusões", f"{media:.0%}" if media is not None else "não medido"),
        ("Acerto em todos os casos", taxa(*m.contar(lambda *_: True))),
        ("Acerto quando alguma fonte abriu", taxa(*com_fonte)),
        ("Conclusão firme e errada, entre as firmes", taxa(len(erradas), firmes)),
        ("Verdadeiro no lugar de falso, ou o contrário", f"{len(opostas)} {' '.join(sorted(opostas))}".strip()),
        ("`inconclusivo` certo, entre os dados", taxa(*dadas)),
        ("`inconclusivo` dado, entre os devidos", taxa(*devidas)),
        ("Mesma resposta em todas as repetições", taxa(iguais, comuns)),
    ]
    for repeticao, casos_ in sorted(m.repeticoes.items()):
        certos = sum(acertou(m.corpus[i], li) for i, li in casos_.items())
        medidas.append((f"Acertos na repetição {repeticao}", f"{certos} de {len(casos_)}"))
    partes.append(tabela(["Medida", "Valor"], medidas))

    cortes = []
    for campo in ("mapeamento", "conferencia", "circulou_no_whatsapp"):
        valores = sorted({c[campo] for c in m.corpus.values() if campo in c}, key=str)
        for valor in valores:
            certo, total = m.contar(lambda c, _, campo=campo, valor=valor: c.get(campo) == valor)
            nome = {True: "sim", False: "não"}.get(valor, valor)
            cortes.append((f"{campo}: {nome}", taxa(certo, total)))
    if cortes:
        partes.append(tabela(["Corte", "Acerto"], cortes))

    contas_de_apoio, faltam = apoio(m.primeira.values(), juizos)
    julgadas = contas_de_apoio.total()
    linhas_de_apoio = [(a, taxa(contas_de_apoio[a], julgadas)) for a in APOIOS]
    partes.append(tabela(["O trecho citado sustenta o motivo?", "Conclusões firmes"], [*linhas_de_apoio, ("sem juízo", faltam)]))

    todas = [li for r in m.repeticoes.values() for li in r.values()]
    chamadas = [c for li in todas for c in li["chamadas"] if c["etapa"] in ("entender", "concluir")]
    if chamadas:
        segundos = [li["segundos"] for li in todas]
        tokens = [sum(c["tokens"] for c in li["chamadas"]) for li in todas]
        partes.append(
            tabela(
                ["Uso, por mensagem", "Metade fica até", "95% ficam até"],
                [
                    ("Segundos", f"{median(segundos):.0f}", f"{percentil(segundos, 0.95):.0f}"),
                    ("Tokens", f"{median(tokens):.0f}", f"{percentil(tokens, 0.95):.0f}"),
                ],
            )
        )
        falhas = sum(not c["ok"] for c in chamadas)
        partes.append(f"Mensagens: {len(todas)}. Chamadas ao modelo: {len(chamadas)}, das quais {falhas} sem resposta.")
    eventos = Counter(e for li in todas for e in li["eventos"])
    if eventos:
        partes.append(tabela(["Evento registrado", "Vezes"], sorted(eventos.items(), key=lambda e: (-e[1], e[0]))))

    errados = sorted(i for i, li in m.primeira.items() if not acertou(m.corpus[i], li))
    if errados:
        partes.append(
            tabela(
                ["Caso errado", "Aceitas", "Saiu"],
                [(i, ", ".join(aceitas(m.corpus[i])), resposta_de(m.primeira[i])) for i in errados],
            )
        )
    return "\n\n".join(partes)


def ler_linhas(arquivo: Path) -> list[dict]:
    return [json.loads(li) for li in arquivo.read_text("utf-8").splitlines() if li]


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("resultados", type=Path)
    leitor.add_argument("--apoio", type=Path, help="juízos sobre os trechos citados")
    op = leitor.parse_args()
    linhas = ler_linhas(op.resultados)
    corpus = {c["id"]: c for conjunto in CONJUNTOS for c in casos(conjunto)}
    juizos = ler_linhas(op.apoio) if op.apoio else []
    grupos: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for li in linhas:
        grupos[li["modelo"], li["condicao"]].append(li)
    for (modelo, condicao), grupo in grupos.items():
        print(f"\n# {modelo}\n\n" + _secao(condicao, grupo, corpus, juizos))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
