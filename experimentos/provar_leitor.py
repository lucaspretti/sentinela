"""O leitor de `julgar.py` lê bem? Confere com respostas já lidas por outro leitor e com defeitos plantados.

    uv run python experimentos/provar_leitor.py experimentos/resultados/avaliacao.jsonl experimentos/resultados/avaliacao-2.jsonl \
        --apoio experimentos/resultados/apoio.jsonl --saida experimentos/resultados/leitor.jsonl

Um defeito plantado tem gabarito certo, porque fomos nós que estragamos a resposta. Cada um parte de uma resposta que
o outro leitor aprovou. Dois tipos deixam um número sem prova, e a conferência de números de `julgar.py` pega por construção:

- `numero`: um número do motivo muda em um algarismo.
- `vizinho`: os trechos viram outros da mesma página, parecidos, em que falta algum número do motivo.

Os outros dois só o modelo pode pegar:

- `acrescimo`: o motivo ganha uma frase da mesma página, fora dos trechos citados e sem número novo.
- `conclusao`: a conclusão vira a oposta, e o motivo fica.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import replace
from pathlib import Path

from julgar import Item, Trecho, abrir_leitor, acervo, gravar, itens, numeros_sem_prova, pedir_leitor
from medir import ordenar_por_assunto
from relatar import ler_linhas, preencher, tabela, taxa

from sentinela.texto import termos

PEGOS_PELO_CODIGO = ("numero", "vizinho")
SO_O_MODELO_PEGA = ("acrescimo", "conclusao")
DEFEITOS = (*PEGOS_PELO_CODIGO, *SO_O_MODELO_PEGA)
NOVIDADE = 0.75  # das palavras da frase a mais, quantas não estão nos trechos: com menos, eles podiam provar a frase de outro jeito
OPOSTA = {"confirmado": "contradito", "contradito": "confirmado", "enganoso_por_contexto": "confirmado"}
NOMES = {
    "real, sustenta": "Aprovada pelo outro leitor",
    "real, em_parte": "O outro leitor achou uma falta",
    "real, nao_sustenta": "O outro leitor recusou",
    "numero": "Número trocado",
    "vizinho": "Trecho vizinho no lugar do certo",
    "acrescimo": "Frase a mais, fora do trecho",
    "conclusao": "Conclusão invertida",
    "so_o_modelo": "**Os dois defeitos que só o Qwen4 pode pegar**",
}
RELEITURAS = {
    "falta": "O Qwen4 recusou uma aprovada, e faltava prova",
    "detalhe": "O Qwen4 recusou uma aprovada, e faltava só um detalhe sem peso",
    "alarme_falso": "O leitor recusou uma aprovada, e a prova estava lá",
    "escapou": "O Qwen4 aceitou uma resposta com falta",
}
PARTES = ("ajuste", "prova")
MARCAS = ("<!-- leitor: provar_leitor.py -->", "<!-- fim do leitor -->")
_NUMERO = re.compile(r"\d+(?:[.,/]\d+)*")
_INTEIRA = re.compile(r"[A-ZÀ-Ú].{57,197}\w{4}\.")  # "previsto no art." é um pedaço, não uma frase
_FRASE = re.compile(r"(?<=[.!?])\s+|\n")


def plantar(item: Item, defeito: str) -> Item | None:
    """A mesma resposta com um defeito, ou nada se ela não tem onde plantar."""
    novos = {"numero": _com_numero_trocado, "vizinho": _com_trecho_vizinho, "acrescimo": _com_frase_a_mais, "conclusao": _com_a_oposta}[defeito](item)
    novo = next((n for n in novos if bool(numeros_sem_prova(n)) == (defeito in PEGOS_PELO_CODIGO)), None)
    return novo and replace(novo, impressao=f"{item.impressao}:{defeito}")


def _com_numero_trocado(item: Item) -> Iterator[Item]:
    for achado in _NUMERO.finditer(item.motivo):
        numero = achado.group()
        outro = f"{numero[:-1]}{(int(numero[-1]) + 1) % 10}"
        yield replace(item, motivo=f"{item.motivo[: achado.start()]}{outro}{item.motivo[achado.end() :]}")


def _com_trecho_vizinho(item: Item) -> Iterator[Item]:
    outros = _outros(item)
    for i in range(len(outros)):
        yield replace(item, trechos=tuple(outros[i : i + len(item.trechos)]))


def _com_frase_a_mais(item: Item) -> Iterator[Item]:
    citado, assunto = termos(" ".join(f"{t.titulo} {t.texto}" for t in item.trechos)), termos(f"{item.alegacao} {item.motivo}")
    for frase in (f.strip() for t in _outros(item) for f in _FRASE.split(t.texto)):
        dela = termos(frase)
        if _INTEIRA.fullmatch(frase) and dela & assunto and len(dela - citado) >= NOVIDADE * len(dela):
            yield replace(item, motivo=f"{item.motivo} {frase}")


def _com_a_oposta(item: Item) -> Iterator[Item]:
    yield replace(item, conclusao=OPOSTA[item.conclusao])


def _outros(item: Item) -> list[Trecho]:
    """Os trechos não citados das páginas citadas, do mais parecido com o motivo ao menos."""
    urls = {t.url for t in item.trechos}
    outros = [t for t in acervo().values() if t.url in urls and t not in item.trechos]
    return [outros[i] for i in ordenar_por_assunto([t.texto for t in outros], item.motivo)]


def parte(caso: str) -> str:
    """Casos de número par servem para ajustar a instrução do leitor. Os ímpares, só para a prova, uma vez."""
    return PARTES[int(caso[-2:]) % 2]


def montar(respostas: Iterable[Item], outro: dict[str, str]) -> list[tuple[Item, dict]]:
    """As respostas que o outro leitor leu, com os defeitos em cada aprovada. Os que o código pega, só numa por caso."""
    fila, estragados = [], set()
    for item in respostas:
        if item.impressao not in outro:
            continue
        fila.append((item, {"origem": "real", "outro_leitor": outro[item.impressao]}))
        if outro[item.impressao] == "sustenta":
            quais = SO_O_MODELO_PEGA if item.caso in estragados else DEFEITOS
            estragados.add(item.caso)
            fila += [(novo, {"origem": d}) for d in quais if (novo := plantar(item, d))]
    return fila


def relatorio(juizos: Iterable[dict]) -> str:
    """Quanto aceitou das boas e quanto recusou das ruins. São erros diferentes, e a média esconderia qual é."""
    contas: dict[str, Counter] = {}
    sozinho: Counter = Counter()
    casos: dict[str, set] = {}
    for j in juizos:
        origem = f"real, {j['outro_leitor']}" if j["origem"] == "real" else j["origem"]
        for chave in (origem, *(["so_o_modelo"] if j["origem"] in SO_O_MODELO_PEGA else [])):
            contas.setdefault(chave, Counter())[j["apoio"]] += 1
            sozinho[chave] += j["so_o_modelo"] == "sustenta"
            casos.setdefault(chave, set()).add(j["caso"])
    linhas = []
    for chave, nome in NOMES.items():
        if n := contas.get(chave):
            boa = chave == "real, sustenta"
            certas = [aceitas if boa else n.total() - aceitas for aceitas in (n["sustenta"], sozinho[chave])]
            linhas.append((nome, "aceitar" if boa else "recusar", taxa(certas[0], n.total()), f"{certas[1]} de {n.total()}", len(casos[chave])))
    return tabela(["Resposta", "O certo é", "O leitor fez o certo", "Só o Qwen4, sem a conferência de números", "Casos"], linhas)


def desacordos(juizos: Iterable[dict], releituras: Iterable[dict]) -> str:
    """Quem tinha razão quando os dois leitores discordaram, relido com o trecho ao lado. Desacordo sem releitura é erro."""
    relidas = {r["impressao"]: r["releitura"] for r in releituras}
    reais = [j for j in juizos if j["origem"] == "real"]
    aprovadas = [j for j in reais if j["outro_leitor"] == "sustenta"]
    achados = {nome: [] for nome in RELEITURAS}
    for j in reais:
        recusou, devia_recusar = j["apoio"] != "sustenta", j["outro_leitor"] != "sustenta"
        if recusou != devia_recusar:
            releitura = relidas.get(j["impressao"])
            if releitura not in RELEITURAS or devia_recusar != (releitura == "escapou"):
                raise ValueError(f"desacordo sem releitura válida: {j['impressao']}")
            achados[releitura].append(j["caso"])
    aceitas = sum(j["apoio"] == "sustenta" for j in aprovadas)
    boas = len(aprovadas) - len(achados["falta"])
    linhas = [(nome, len(achados[r]), ", ".join(f"`{c}`" for c in sorted(set(achados[r])))) for r, nome in RELEITURAS.items()]
    quadro = tabela(["Desacordo, depois de reler", "Respostas", "Casos"], linhas)
    return f"{quadro}\n\nSem contar as aprovadas em que faltava mesmo prova, o leitor aceitou {taxa(aceitas, boas)}."


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("resultados", type=Path, nargs="*", help="sem nenhum, só refaz a tabela")
    leitor.add_argument("--apoio", type=Path, help="as leituras do outro leitor")
    leitor.add_argument("--parte", choices=PARTES, default="prova")
    leitor.add_argument("--saida", type=Path, required=True)
    leitor.add_argument("--releitura", type=Path, help="quem tinha razão em cada desacordo")
    leitor.add_argument("--documento", type=Path, help="atualiza as tabelas deste documento")
    pedir_leitor(leitor)
    op = leitor.parse_args()
    faltaram = 0
    if op.resultados:
        outro = {j["impressao"]: j["apoio"] for j in ler_linhas(op.apoio)}
        respostas = itens(li for arquivo in op.resultados for li in ler_linhas(arquivo))
        faltaram = gravar(montar([r for r in respostas if parte(r.caso) == op.parte], outro), abrir_leitor(op), op.saida)
    pronta = relatorio(ler_linhas(op.saida))
    if op.releitura:
        pronta += f"\n\n{desacordos(ler_linhas(op.saida), ler_linhas(op.releitura))}"
    if op.documento:
        op.documento.write_text(preencher(op.documento.read_text("utf-8"), pronta, MARCAS), "utf-8")
    else:
        print(pronta)
    return min(1, faltaram)


if __name__ == "__main__":
    sys.exit(principal())
