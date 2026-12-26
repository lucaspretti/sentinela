"""O link que a resposta curta mostra prova o que o motivo diz?

    uv run python experimentos/link.py refazer
    uv run python experimentos/link.py relatar
    uv run python experimentos/link.py variar

São as respostas já guardadas, sem chamar modelo nenhum (#94). A resposta curta mostra uma fonte só, então conta quem abre
aquele link: `tudo`, se os trechos citados daquela página trazem todos os fatos do motivo; `principal`, se trazem o que
decide a conclusão, mas falta outro; `nao`, se nem isso. Duas leituras, uma sem ver a outra e as duas sem saber qual link
tinha saído. Onde elas discordam, vale a nota mais baixa.

A outra conta usa respostas em que uma página do caso foi misturada a páginas parecidas: o link é de uma página do caso?

`refazer` passa as mesmas respostas pela regra do código, e `variar` faz a conta com outros pesos e folgas. Os dois precisam
dos trechos inteiros, que ficam fora do Git, no computador em que as medições rodaram.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from julgar import acervo
from procurar import mostrado
from relatar import ler_linhas, tabela

from sentinela import evidencia
from sentinela.enderecos import orgao_oficial
from sentinela.evidencia import que_mais_prova
from sentinela.tipos import Trecho

RESULTADOS = Path(__file__).with_name("resultados")
GUARDADO = RESULTADOS / "link.jsonl"
NOTAS = ("nao", "principal", "tudo")
LIDAS, MISTURADAS = "lida", "misturada"


def checagens(arquivo: Path) -> list[tuple[int, int, dict, dict]]:
    """Cada checagem de um resultado, com o número da linha e o lugar dela na resposta."""
    return [(n, k, li, c) for n, li in enumerate(ler_linhas(arquivo), 1) for k, c in enumerate(li.get("checagens") or ())]


def com_a_busca_de_verdade(pasta: Path = RESULTADOS) -> list[tuple[str, int, int, dict, dict]]:
    """As respostas do Neon que procuraram na internet. Nem a avaliação nem a reserva entram: a regra foi escolhida aqui."""
    achadas = []
    for arquivo in sorted(pasta.glob("*.jsonl")):
        for n, k, li, c in checagens(arquivo):
            conjunto, condicao, modelo = li.get("conjunto"), li.get("condicao"), li.get("modelo") or ""
            if conjunto in ("desenvolvimento", "whatsapp") and condicao in ("com_busca", "zap") and "neon" in modelo:
                achadas.append((arquivo.name, n, k, li, c))
    return achadas


def paginas_de(checagem: dict) -> list[str]:
    return list(dict.fromkeys(c["url"] for c in checagem["citacoes"]))


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


def citados(linha: dict, checagem: dict) -> list[Trecho]:
    """Os trechos inteiros. O resultado só guarda o começo de cada um."""
    if "mostrados" in linha:
        textos = {(t.url, _resumo(t.texto)): t for t in (mostrado(m["resumo"]) for m in linha["mostrados"])}
        return [textos[c["url"], c["resumo"]] for c in checagem["citacoes"]]
    congelados = [acervo()[c["url"], c["resumo"]] for c in checagem["citacoes"]]
    return [Trecho(n, t.texto, t.url, t.titulo, t.publicada_em, date.min, orgao_oficial(t.url)) for n, t in enumerate(congelados)]


def refazer(guardadas: Sequence[dict]) -> list[dict]:
    """O link de antes, que era o da primeira página citada, e o que a regra do código escolhe agora."""
    respostas = {(a, n, k): (li, c) for a in {g["arquivo"] for g in guardadas} for n, k, li, c in checagens(RESULTADOS / a)}
    feitas = []
    for g in guardadas:
        li, c = respostas[g["arquivo"], g["linha"], g["checagem"]]
        trechos = citados(li, c)
        feitas.append(g | {"antes": trechos[0].url, "depois": que_mais_prova(trechos, c["motivo"], c["alegacao"]).url})
    return feitas


def nota(guardada: dict, url: str, leitura: int | None = None) -> int:
    """De 0 a 2. Sem dizer a leitura, a mais baixa das duas."""
    notas = [NOTAS.index(n) for n in guardada["paginas"][url]]
    return min(notas) if leitura is None else notas[leitura]


def contar(lidas: Sequence[dict], quando: str, leitura: int | None = None) -> Counter[str]:
    conta: Counter[str] = Counter()
    for g in lidas:
        notas = {url: nota(g, url, leitura) for url in g["paginas"]}
        aqui = g[quando]
        conta["nao"] += notas[aqui] == 0
        conta["tudo"] += notas[aqui] == 2
        conta["havia_melhor"] += notas[aqui] < max(notas.values())
        iguais = [url for url, n in notas.items() if orgao_oficial(url) and n >= notas[aqui]]
        conta["havia_oficial"] += bool(iguais) and not orgao_oficial(aqui)
    return conta


def relatar(guardadas: Sequence[dict], base: int) -> str:
    guardadas = [g | {"oficial": next((url for url in g["paginas"] if orgao_oficial(url)), g["antes"])} for g in guardadas]
    lidas = [g for g in guardadas if g["tipo"] == LIDAS]
    misturadas = [g for g in guardadas if g["tipo"] == MISTURADAS]
    n, regras = len(lidas), ("antes", "oficial", "depois")

    def linha(nome: str, chave: str, leitura: int | None = None) -> tuple[str, ...]:
        return nome, *(f"{contar(lidas, regra, leitura)[chave]} de {n}" for regra in regras)

    fora = [sum(g[regra] not in g["do_caso"] for g in misturadas) for regra in regras]
    contas = tabela(
        ("Nas respostas com mais de uma página citada", "Primeira citada (antes)", "Oficial primeiro", "A que mais prova (agora)"),
        [
            linha("**O link não prova o que decide a conclusão**", "nao"),
            linha("O mesmo, só pela primeira leitura", "nao", 0),
            linha("O mesmo, só pela segunda leitura", "nao", 1),
            linha("Outra página citada provava mais", "havia_melhor"),
            linha("O link traz tudo o que o motivo diz", "tudo"),
            linha("Uma página oficial provava tanto quanto, e o link era outro", "havia_oficial"),
            ("Com páginas parecidas misturadas, o link não é de uma página do caso", *(f"{f} de {len(misturadas)}" for f in fora)),
        ],
    )
    mudaram = [g for g in lidas if g["antes"] != g["depois"]]
    subiu = sum(nota(g, g["depois"]) > nota(g, g["antes"]) for g in mudaram)
    desceu = [g for g in mudaram if nota(g, g["depois"]) < nota(g, g["antes"])]
    perdeu = sum(nota(g, g["depois"]) == 0 for g in desceu)
    frases = [len({g["caso"] for g in lidas if nota(g, g[quando]) == 0}) for quando in ("antes", "depois")]
    notas = [par for g in lidas for par in g["paginas"].values()]
    iguais, juntas = sum(a == b for a, b in notas), sum((a == "nao") == (b == "nao") for a, b in notas)
    return "\n\n".join(
        (
            f"São {base} checagens guardadas com a busca de verdade. Em {base - n}, só havia uma página citada, e nada muda. "
            f"As outras {n}, de {len({g['caso'] for g in lidas})} frases, foram lidas.",
            contas,
            f"A mesma frase aparece em várias respostas: os links que não provam eram de {frases[0]} frases e agora são de {frases[1]}. "
            f"O link mudou em {len(mudaram)} das {n}: a nota subiu em {subiu}, desceu em {len(desceu)} e, nas outras, ficou igual. "
            f"Links que provavam e deixaram de provar: {perdeu}.",
            f"As duas leituras deram a mesma nota a {iguais} de {len(notas)} páginas, e concordaram em {juntas} se a página prova ou não.",
        )
    )


def variar(guardadas: Sequence[dict]) -> str:
    """A mesma conta com os vizinhos do peso e da folga: se a escolha fosse sorte, eles dariam outra coisa."""
    linhas, valem = [], (evidencia.PESO_DA_ALEGACAO, evidencia.QUASE_IGUAL)
    for peso in (1, 2, 3, 4):
        for folga in (0.8, 0.85, 0.9, 0.95, 1.0):
            evidencia.PESO_DA_ALEGACAO, evidencia.QUASE_IGUAL = peso, folga
            feitas = refazer(guardadas)
            conta = contar([g for g in feitas if g["tipo"] == LIDAS], "depois")
            fora = sum(g["depois"] not in g["do_caso"] for g in feitas if g["tipo"] == MISTURADAS)
            linhas.append((peso, f"{folga:.0%}", conta["nao"], conta["havia_melhor"], conta["tudo"], conta["havia_oficial"], fora))
    evidencia.PESO_DA_ALEGACAO, evidencia.QUASE_IGUAL = valem
    return tabela(("Peso", "Folga", "Não prova", "Havia melhor", "Traz tudo", "Havia oficial igual", "Fora do caso"), linhas)


def main() -> None:
    partes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    partes.add_argument("acao", choices=("refazer", "relatar", "variar"))
    acao = partes.parse_args().acao
    guardadas = ler_linhas(GUARDADO)
    if acao == "variar":
        sys.stdout.write(variar(guardadas) + "\n")
        return
    if acao == "refazer":
        guardadas = refazer(guardadas)
        GUARDADO.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in guardadas), "utf-8")
    sys.stdout.write(relatar(guardadas, len(com_a_busca_de_verdade())) + "\n")


if __name__ == "__main__":
    main()
