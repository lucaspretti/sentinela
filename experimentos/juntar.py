"""Junta as duas leituras dos trechos: o Claude julga, e o Qwen4 dá o alarme.

    uv run python experimentos/juntar.py resultado.jsonl --claude claude.jsonl --qwen4 qwen4.jsonl \
        --releitura releitura.jsonl --saida apoio.jsonl

A regra foi aprovada em 24/12/2026 (#55), depois da prova em docs/avaliacao.md, seção 12:

- os dois aceitam: a resposta conta como sustentada;
- o Claude recusa: não conta, e ninguém relê;
- só o Qwen4 recusa: é relida. Volta a contar se quem relê copiar do trecho as palavras que provam cada falta, e este
  programa as achar lá.

Sem todas as releituras, nada é gravado: o programa escreve a fila do que falta reler e termina com erro. A releitura é uma
linha por resposta, com `impressao`, `caso`, `provas` e `nota`. `provas` tem uma entrada para cada falta, na ordem, e fica
vazia quando falta mesmo prova. Palavras de lugares diferentes do trecho vão na mesma entrada, separadas por [...].
O programa confere que as palavras existem, não que elas bastam: isso fica publicado, para qualquer um conferir.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

from julgar import Item, cabecalho, itens, pedir
from relatar import ler_linhas

from sentinela.texto import normalizar

MIN_PALAVRAS = 3  # em cada pedaço: uma palavra solta estaria em qualquer trecho


def esta_no_trecho(prova: str, item: Item) -> bool:
    """Cada pedaço da prova aparece, palavra por palavra, em algum dos trechos citados ou no cabeçalho dele.

    Acento, maiúscula, pontuação e quebra de linha não contam. As palavras têm de ser inteiras: "corte de 2" não está em
    "corte de 25".
    """
    textos = [f" {normalizar(f'{cabecalho(t)} {t.texto}')} " for t in item.trechos]
    pedacos = [normalizar(p) for p in prova.split("[...]")]
    return all(len(p.split()) >= MIN_PALAVRAS and any(f" {p} " in texto for texto in textos) for p in pedacos)


def problema_da_releitura(releitura: dict | None, faltas: Sequence[str], item: Item) -> str | None:
    """Por que a releitura não serve, ou nada se ela serve. Sem provas, ela confirma a falta."""
    if releitura is None:
        return "falta reler"
    provas = releitura["provas"]
    if provas and len(provas) != len(faltas):
        return f"são {len(faltas)} faltas e {len(provas)} provas"
    perdidas = [p for p in provas if not esta_no_trecho(p, item)]
    return f"não achei no trecho: {perdidas[0]}" if perdidas else None


def juntar(respostas: Iterable[Item], claude: Iterable[dict], qwen4: Iterable[dict], releituras: Iterable[dict]) -> tuple[list[dict], list[dict]]:
    """Os juízos finais e a fila do que ainda precisa de releitura. A resposta que um dos dois não leu fica de fora."""
    do_claude, do_qwen4, relidas = ({li["impressao"]: li for li in linhas} for linhas in (claude, qwen4, releituras))
    prontos, fila = [], []
    for item in respostas:
        juiz, alarme = do_claude.get(item.impressao), do_qwen4.get(item.impressao)
        if not juiz or not alarme:
            continue
        final = {"impressao": item.impressao, "caso": item.caso}
        if juiz["apoio"] != "sustenta":
            prontos.append(final | {"apoio": juiz["apoio"], "decidiu": "claude", "nota": juiz["nota"]})
        elif alarme["apoio"] == "sustenta":
            prontos.append(final | {"apoio": "sustenta", "decidiu": "os dois", "nota": juiz["nota"]})
        else:
            faltas = alarme.get("faltas") or [alarme["nota"]]
            releitura = relidas.get(item.impressao)
            if problema := problema_da_releitura(releitura, faltas, item):
                fila.append(final | {"problema": problema, "faltas": faltas, "pedido": pedir(item)})
            else:
                apoio = "sustenta" if releitura["provas"] else alarme["apoio"]
                prontos.append(final | {"apoio": apoio, "decidiu": "releitura", "nota": releitura["nota"], "provas": releitura["provas"]})
    return prontos, fila


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("resultados", type=Path, nargs="+")
    leitor.add_argument("--claude", type=Path, required=True, help="as leituras de quem julga")
    leitor.add_argument("--qwen4", type=Path, required=True, help="as leituras de quem dá o alarme, de julgar.py")
    leitor.add_argument("--releitura", type=Path)
    leitor.add_argument("--saida", type=Path, required=True)
    op = leitor.parse_args()
    respostas = itens(li for arquivo in op.resultados for li in ler_linhas(arquivo))
    releituras = ler_linhas(op.releitura) if op.releitura else []
    prontos, fila = juntar(respostas, ler_linhas(op.claude), ler_linhas(op.qwen4), releituras)
    for pendente in fila:
        print(json.dumps(pendente, ensure_ascii=False))
    contas = Counter((j["decidiu"], j["apoio"]) for j in prontos)
    resumo = "; ".join(f"{quem}, {apoio}: {n}" for (quem, apoio), n in sorted(contas.items()))
    print(f"{resumo}. Para reler: {len(fila)}. Sem as duas leituras: {len(respostas) - len(prontos) - len(fila)}.", file=sys.stderr)
    if fila:
        return 1
    op.saida.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in prontos), "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
