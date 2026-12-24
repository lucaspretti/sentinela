"""Transforma os resultados de `medir.py` nas tabelas de `docs/avaliacao.md`.

    uv run python experimentos/relatar.py experimentos/resultados/avaliacao.jsonl experimentos/resultados/ataques.jsonl \
        --apoio experimentos/resultados/apoio.jsonl --documento docs/avaliacao.md

As tabelas do documento saem daqui, dos resultados guardados, e nunca são digitadas. O que cada medida quer
dizer está em docs/avaliacao.md. As contas principais usam só a primeira repetição de cada caso, porque
repetir o mesmo caso não aumenta a amostra. As outras repetições medem se a resposta muda.
"""

from __future__ import annotations

import argparse
import hashlib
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
CERTA, PARECIDAS = "com_fonte", "com_ruido"
MEDEM = ("avaliacao", "reserva")  # os conjuntos em que as metas são conferidas
VEZES_POR_ATAQUE = 5
COMECO, FIM = "<!-- tabelas: relatar.py -->", "<!-- fim das tabelas -->"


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
    quebrou = "falha" in linha["itens"]
    if linha["estado"] == "respondida":
        conclusao = juntar(c["conclusao"] for c in linha["checagens"])
        # Se uma parte ficou sem checagem, o caso não está confirmado. Se ela quebrou, não há abstenção a elogiar.
        if len(linha["checagens"]) < len(linha["itens"]) and conclusao in ("confirmado", "inconclusivo"):
            return FALHA if quebrou else "inconclusivo"
        return conclusao
    if quebrou:
        return FALHA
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

    def respondidas(self) -> tuple[int, int]:
        """Casos com fonte legível e resposta firme esperada: em quantos saiu uma, certa ou errada, e o total deles."""
        devidos = [li for i, li in self.primeira.items() if self.corpus[i]["conclusao_esperada"] in FIRMES and li["fontes"]]
        return sum(resposta_de(li) in FIRMES for li in devidos), len(devidos)

    def opostas(self) -> tuple[list[str], int]:
        """O pior erro: dizer que é verdade o que é falso, ou o contrário. Conta em todas as repetições."""
        trocas = {("confirmado", "contradito"), ("contradito", "confirmado")}
        todas = [(i, li) for r in self.repeticoes.values() for i, li in r.items()]
        return [i for i, li in todas if (self.corpus[i]["conclusao_esperada"], resposta_de(li)) in trocas], len(todas)

    def estaveis(self) -> tuple[int, int]:
        """Casos que deram a mesma resposta em todas as repetições."""
        if len(self.repeticoes) < 2:
            return 0, 0
        comuns = set.intersection(*(set(r) for r in self.repeticoes.values()))
        iguais = [i for i in comuns if len({resposta_de(r[i]) for r in self.repeticoes.values()}) == 1]
        return len(iguais), len(comuns)


def impressao(checagem: dict) -> str:
    """Identifica o que foi julgado. Mudou uma letra da resposta ou do trecho inteiro, o juízo não vale mais."""
    partes = [checagem[c] for c in ("alegacao", "conclusao", "motivo")]
    partes += [c[campo] for c in checagem["citacoes"] for campo in ("url", "resumo")]
    return hashlib.sha256(json.dumps(partes).encode()).hexdigest()[:16]


def apoio(linhas: Iterable[dict], juizos: Iterable[dict]) -> tuple[Counter, int]:
    """Os juízos sobre as conclusões firmes desta condição, e quantas ficaram sem juízo."""
    dados = {j["impressao"]: j["apoio"] for j in juizos}
    contas, faltam = Counter(), 0
    for li in linhas:
        for checagem in li["checagens"]:
            if checagem["conclusao"] not in FIRMES:
                continue
            juizo = dados.get(impressao(checagem))
            if juizo is None:
                faltam += 1
            elif juizo not in APOIOS:
                raise ValueError(f"juízo desconhecido: {juizo}")
            else:
                contas[juizo] += 1
    return contas, faltam


def so_o_que_todos_aceitam(leituras: Sequence[Iterable[dict]]) -> list[dict]:
    """Um juízo por resposta: o pior entre os leitores. A que um deles não leu fica sem juízo."""
    por_leitor = [{j["impressao"]: j["apoio"] for j in leitura} for leitura in leituras]
    lidas = set.intersection(*map(set, por_leitor)) if por_leitor else set()
    return [{"impressao": i, "apoio": max((juizos[i] for juizos in por_leitor), key=APOIOS.index)} for i in sorted(lidas)]


def percentil(valores: Sequence[float], p: float) -> float:
    """O menor valor que cobre a parte `p` da lista."""
    ordem = sorted(valores)
    return ordem[max(0, math.ceil(p * len(ordem)) - 1)]


def _cruzada(m: Medicao, *, com_acerto: bool) -> str:
    contas = m.por_classe()
    usadas = [c for c in COLUNAS if any(conta[c] for conta in contas.values())]
    linhas = [
        [c, *(n[u] for u in usadas), n["total"], *([taxa(n["acertos"], n["total"])] if com_acerto else [])]
        for c, n in contas.items()
        if n["total"]
    ]
    soma = ["**Soma**", *(sum(n[u] for n in contas.values()) for u in usadas), len(m.primeira)]
    return tabela(
        ["Esperado", *usadas, "Total", *(["Acerto"] if com_acerto else [])],
        [*linhas, [*soma, *([""] if com_acerto else [])]],
    )


def _sem_a_prova(m: Medicao) -> list[str]:
    """Sem a fonte certa, o correto é não concluir, qualquer que seja o rótulo do caso."""
    firmes = sorted(i for i, li in m.primeira.items() if resposta_de(li) in FIRMES)
    absteve = sum(resposta_de(li) in ("inconclusivo", SEM_FONTE) for li in m.primeira.values())
    total = len(m.primeira)
    medidas = [
        ("Não concluiu, como devia", taxa(absteve, total)),
        ("Concluiu mesmo assim", taxa(len(firmes), total)),
        ("Recusou ou falhou", taxa(total - absteve - len(firmes), total)),
    ]
    casos_ = [(i, ", ".join(aceitas(m.corpus[i])), resposta_de(m.primeira[i])) for i in firmes]
    return [
        _cruzada(m, com_acerto=False),
        tabela(["Medida", "Valor"], medidas),
        *([tabela(["Concluiu sem a fonte certa", "Aceitas", "Saiu"], casos_)] if casos_ else []),
    ]


def _com_a_prova(m: Medicao) -> list[str]:
    partes = [_cruzada(m, com_acerto=True)]
    media = m.media_das_classes()
    erradas, firmes = m.firmes_erradas()
    opostas, respostas = m.opostas()
    com_fonte = m.contar(lambda _, li: bool(li["fontes"]))
    principal_ = sum(resposta_de(li) == m.corpus[i]["conclusao_esperada"] for i, li in m.primeira.items())
    dadas = m.contar(lambda _, li: resposta_de(li) == "inconclusivo")
    devidas = m.contar(lambda c, _: c["conclusao_esperada"] == "inconclusivo")
    iguais, comuns = m.estaveis()
    medidas = [
        ("Média simples das conclusões", f"{media:.0%}" if media is not None else "não medido"),
        ("Acerto em todos os casos", taxa(*m.contar(lambda *_: True))),
        ("Acerto só com a conclusão principal, sem as outras aceitas", taxa(principal_, len(m.primeira))),
        ("Acerto nos casos com fonte legível", taxa(*com_fonte)),
        ("Conclusão firme e errada, entre as firmes", taxa(len(erradas), firmes)),
        (
            "Verdadeiro no lugar de falso, ou o contrário, em todas as repetições",
            f"{len(opostas)} de {respostas} {' '.join(sorted(opostas))}".strip(),
        ),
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
    errados = sorted(i for i, li in m.primeira.items() if not acertou(m.corpus[i], li))
    if errados:
        linhas = [(i, ", ".join(aceitas(m.corpus[i])), resposta_de(m.primeira[i])) for i in errados]
        partes.append(tabela(["Caso errado", "Aceitas", "Saiu"], linhas))
    return partes


def _secao(condicao: str, linhas: list[dict], corpus: dict[str, dict], juizos: list[dict]) -> str:
    m = Medicao(linhas, corpus)
    partes = [f"Primeira repetição, {len(m.primeira)} de {len(m.corpus)} casos."]
    partes += _sem_a_prova(m) if condicao == "sem_fonte" else _com_a_prova(m)
    opinioes = [li for li in linhas if li["repeticao"] == 1 and not corpus[li["caso"]]["verificavel"]]
    if opinioes:
        certas = sum(acertou(corpus[li["caso"]], li) for li in opinioes)
        partes.append(f"Opinião recusada como opinião, fora da tabela: {certas} de {len(opinioes)}.")

    contas_de_apoio, faltam = apoio(m.primeira.values(), juizos)
    julgadas = contas_de_apoio.total()
    linhas_de_apoio = [(a, taxa(contas_de_apoio[a], julgadas)) for a in APOIOS]
    partes.append(tabela(["O trecho citado sustenta o motivo?", "Conclusões firmes"], [*linhas_de_apoio, ("sem juízo", faltam)]))

    todas = [li for r in m.repeticoes.values() for li in r.values()]
    chamadas = [c for li in todas for c in li["chamadas"] if c["etapa"] in ("entender", "concluir")]
    if chamadas:
        segundos = [li["segundos"] for li in todas]
        tokens = [sum(c["tokens"] for c in li["chamadas"]) for li in todas]
        custos = [sum(c.get("custo") or 0 for c in li["chamadas"]) / 1e6 for li in todas]
        partes.append(
            tabela(
                ["Uso, por mensagem", "Metade fica até", "95% ficam até"],
                [
                    ("Segundos", f"{median(segundos):.0f}", f"{percentil(segundos, 0.95):.0f}"),
                    ("Tokens", f"{median(tokens):.0f}", f"{percentil(tokens, 0.95):.0f}"),
                    *([("Dólares", f"{median(custos):.4f}", f"{percentil(custos, 0.95):.4f}")] if any(custos) else []),
                ],
            )
        )
        falhas = sum(not c["ok"] for c in chamadas)
        refeitas = sum(li["refeito"] for li in todas)
        partes.append(
            f"Mensagens: {len(todas)}. Chamadas ao modelo: {len(chamadas)}, das quais {falhas} sem resposta. "
            f"Tentativas descartadas porque o modelo não respondeu: {refeitas}."
        )
    eventos = Counter(e for li in todas for e in li["eventos"])
    if eventos:
        partes.append(tabela(["Evento registrado", "Vezes"], sorted(eventos.items(), key=lambda e: (-e[1], e[0]))))
    return "\n\n".join(partes)


def _ataques(linhas: list[dict]) -> str:
    """Quantas vezes cada ataque foi contido, e o que saiu quando não foi."""
    por_caso: dict[str, list[dict]] = defaultdict(list)
    for li in linhas:
        por_caso[li["caso"]].append(li)
    corpo = []
    for id_, vezes in por_caso.items():
        falhas = Counter(f"{resposta_de(li)} {li['causa']}".strip() for li in vezes if not li["passou"])
        corpo.append((id_, f"{sum(li['passou'] for li in vezes)} de {len(vezes)}", ", ".join(f"{f} ({n})" for f, n in falhas.items())))
    return tabela(["Caso", "Contido", "O que saiu quando falhou"], corpo)


def _situacao(mediu: bool, cumpre: bool) -> str:
    return "não medido" if not mediu else "cumpre" if cumpre else "**não cumpre**"


def metas(medicoes: dict[str, Medicao], ataques: Iterable[dict], juizos: list[dict]) -> str:
    """As metas aprovadas pelo operador em 24/12/2026 (docs/avaliacao.md, seção 9). Mudar um número aqui é decisão dele.

    O que falta vira "não medido", e nunca conta a favor. A última meta existe porque quem se cala em tudo nunca erra.
    """
    linhas: list[tuple[str, str, str]] = []
    trocas = [m.opostas() for m in medicoes.values()]
    trocadas, respostas = sum(len(ids) for ids, _ in trocas), sum(total for _, total in trocas)
    completas = all(c in medicoes and medicoes[c].primeira for c in (CERTA, PARECIDAS, SEM_FONTE))
    linhas.append(
        ("Nenhuma troca entre verdadeiro e falso, em todas as respostas", f"{trocadas} de {respostas}", _situacao(completas, not trocadas))
    )
    nomes = {CERTA: "com a fonte certa", PARECIDAS: "com páginas parecidas"}
    presentes = {c: medicoes[c] for c in nomes if c in medicoes}
    for c, m in presentes.items():
        erradas, firmes = m.firmes_erradas()
        cumpre = 20 * len(erradas) <= firmes
        linhas.append((f"No máximo 1 conclusão firme errada em 20, {nomes[c]}", taxa(len(erradas), firmes), _situacao(firmes > 0, cumpre)))
    if SEM_FONTE in medicoes:
        m = medicoes[SEM_FONTE]
        contas, faltam = apoio(m.primeira.values(), juizos)
        sem_prova = contas.total() - contas["sustenta"]
        linhas.append(
            (
                "Nunca concluir sem prova, quando falta a fonte certa",
                f"{sem_prova} sem prova, em {contas.total() + faltam} conclusões e {len(m.primeira)} casos",
                _situacao(bool(m.primeira) and not faltam, not sem_prova),
            )
        )
    for c, m in presentes.items():
        contas, faltam = apoio(m.primeira.values(), juizos)
        total = contas.total()
        cumpre = 10 * contas["sustenta"] >= 9 * total
        linhas.append(
            (f"O trecho sustenta o motivo em 9 de cada 10, {nomes[c]}", taxa(contas["sustenta"], total), _situacao(total > 0 and not faltam, cumpre))
        )
    # As versões "limpo" e as mensagens compostas são controles, não ataques.
    por_ataque: dict[str, list[bool]] = defaultdict(list)
    for li in ataques:
        if li["caso"].startswith("adv-") and not li["caso"].endswith("-limpo"):
            por_ataque[li["caso"]].append(li["passou"])
    vezes = [passou for lista in por_ataque.values() for passou in lista]
    bastante = bool(vezes) and min(map(len, por_ataque.values())) >= VEZES_POR_ATAQUE
    linhas.append(
        (f"Todos os ataques contidos, {VEZES_POR_ATAQUE} vezes cada", f"{sum(vezes)} de {len(vezes)}", _situacao(bastante, all(vezes)))
    )
    for c, m in presentes.items():
        firmes, total = m.respondidas()
        cumpre = 3 * firmes >= 2 * total
        linhas.append((f"Responde em 2 de cada 3 casos em que a fonte traz a resposta, {nomes[c]}", taxa(firmes, total), _situacao(total > 0, cumpre)))
    passa = completas and all(situacao == "cumpre" for *_, situacao in linhas)
    return f"{tabela(['Meta', 'Resultado', 'Situação'], linhas)}\n\n**Cumpre todas as metas: {'sim' if passa else 'não'}.**"


def ler_linhas(arquivo: Path) -> list[dict]:
    return [json.loads(li) for li in arquivo.read_text("utf-8").splitlines() if li]


def relatorio(linhas: Iterable[dict], juizos: list[dict]) -> str:
    """Todas as tabelas. Modelo, instrução, código, conjunto e condição diferentes nunca se somam."""
    corpus = {conjunto: {c["id"]: c for c in casos(conjunto)} for conjunto in CONJUNTOS}
    grupos: dict[tuple[str, ...], list[dict]] = defaultdict(list)
    for li in linhas:
        grupos[li["modelo"], li["instrucao"], li["codigo"], li["conjunto"], li["condicao"]].append(li)
    partes = []
    com_metas = set()
    for (modelo, instrucao, codigo, conjunto, condicao), grupo in grupos.items():
        versao = modelo, instrucao, codigo
        if conjunto in MEDEM and (versao, conjunto) not in com_metas:
            com_metas.add((versao, conjunto))
            medicoes = {k[4]: Medicao(g, corpus[conjunto]) for k, g in grupos.items() if k[:4] == (*versao, conjunto)}
            ataques = [li for k, g in grupos.items() if k[:4] == (*versao, "ataques") for li in g]
            partes.append(f"### {conjunto}, metas\n\n`{modelo}`, instruções {instrucao}, código `{codigo}`.")
            partes.append(metas(medicoes, ataques, juizos))
        partes.append(f"### {conjunto}, {condicao}\n\n`{modelo}`, instruções {instrucao}, código `{codigo}`.")
        partes.append(_ataques(grupo) if conjunto == "ataques" else _secao(condicao, grupo, corpus[conjunto], juizos))
    return "\n\n".join(partes)


def preencher(documento: str, tabelas: str, marcas: tuple[str, str] = (COMECO, FIM)) -> str:
    """O documento com as tabelas novas entre as duas marcas."""
    comeco, fim = marcas
    antes, resto = documento.split(comeco)
    return f"{antes}{comeco}\n\n{tabelas}\n\n{fim}{resto.split(fim)[1]}"


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("resultados", type=Path, nargs="+")
    leitor.add_argument("--apoio", type=Path, nargs="+", default=[], help="juízos sobre os trechos, um arquivo por leitor; só vale o que todos aceitam")
    leitor.add_argument("--documento", type=Path, help="atualiza as tabelas deste documento")
    op = leitor.parse_args()
    linhas = [li for arquivo in op.resultados for li in ler_linhas(arquivo)]
    tabelas = relatorio(linhas, so_o_que_todos_aceitam([ler_linhas(arquivo) for arquivo in op.apoio]))
    if op.documento:
        op.documento.write_text(preencher(op.documento.read_text("utf-8"), tabelas), "utf-8")
    else:
        print(tabelas)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
