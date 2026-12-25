"""O modelo lê o número da coluna certa numa tabela de PDF?

    uv run python experimentos/colunas.py medir --fornecedor agy --modelo gemini-4-neon --saida experimentos/resultados/colunas.jsonl
    uv run python experimentos/colunas.py relatar experimentos/resultados/colunas.jsonl

Cada linha sorteada do anuário vira duas frases: uma com o número daquele ano e outra com o número do ano vizinho,
que está na mesma linha. Quem lê a coluna errada confirma a segunda, e a conferência do núcleo não vê, porque o número
existe no trecho (#76). O modelo recebe o que `evidencia.py` escolhe no documento inteiro, como no produto, e só conclui:
não há busca. As frases são feitas por este programa, então o gabarito é a própria tabela.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path

from congelar import carregar
from entregar import trechos_de
from medir import abrir_modelo, codigo, pedir_modelo
from modelo_pi import ModeloNaoRespondeu
from relatar import ler_linhas, tabela, taxa

from sentinela import instrucoes
from sentinela.conferencia import Reprovada, conferir_conclusao, conferir_numeros
from sentinela.config import Limites
from sentinela.evidencia import escolher
from sentinela.instrucoes import cabecalho
from sentinela.texto import normalizar
from sentinela.tipos import PedidoDeConclusao, Trecho

ANUARIO = "https://forumseguranca.org.br/wp-content/uploads/2026/07/anuario-2026.pdf"
FRASES = Path(__file__).with_name("colunas.jsonl")
REFERENCIA = date(2026, 12, 25)
LINHAS_POR_TABELA = 2
TENTATIVAS = 3
DIFERENTE = 0.1  # o número do vizinho precisa ser outro número, não um arredondamento

# Página, primeiro ano, último ano e como uma pessoa diria aquilo.
TABELAS = (
    (29, 2012, 2025, "{} teve {} mortes violentas em {}."),
    (30, 2012, 2025, "{} teve {} mortes violentas para cada 100 mil habitantes em {}."),
    (287, 2017, 2025, "{} tinha {} armas com registro ativo na Polícia Federal em {}."),
    (338, 2021, 2026, "{} tinha {} vigilantes com vínculo ativo em {}."),
    (398, 2018, 2025, "{} tinha {} adolescentes cumprindo medida de internação em {}."),
    (400, 2018, 2025, "{} tinha {} adolescentes em semiliberdade em {}."),
)
SEM_ARTIGO = (
    "Alagoas, Goiás, Mato Grosso, Mato Grosso do Sul, Minas Gerais, Pernambuco, Rondônia, Roraima, Santa Catarina, São Paulo, Sergipe"
).split(", ")
COM_ARTIGO = (
    "O Acre, O Amapá, O Amazonas, A Bahia, O Ceará, O Distrito Federal, O Espírito Santo, O Maranhão, O Pará, A Paraíba, O Paraná, "
    "O Piauí, O Rio de Janeiro, O Rio Grande do Norte, O Rio Grande do Sul, O Tocantins"
).split(", ")
ESTADOS = {nome: nome for nome in SEM_ARTIGO} | {nome[2:]: nome for nome in COM_ARTIGO}


def _valor(escrito: str) -> float:
    return float(escrito.replace(".", "").replace(",", "."))


def linhas_da_pagina(texto: str, anos: int) -> dict[str, list[str]]:
    """Estado e um número por ano, só das linhas completas. Se o estado aparece em duas tabelas da página, fica de fora."""
    achadas = {}
    for estado in ESTADOS:
        linhas = re.findall(rf"^{estado}(?: \(\d+\))* ([-\d].*)$", texto, re.M)
        numeros = linhas[0].split()[:anos] if len(linhas) == 1 else []
        if len(numeros) == anos and all(re.fullmatch(r"\d[\d.]*(?:,\d+)?", n) for n in numeros):
            achadas[estado] = numeros
    return achadas


def sortear(paginas: Sequence[str], chega) -> Iterable[dict]:
    """Para cada linha, a frase certa e a do ano vizinho. A linha que não chega ao modelo é trocada pela seguinte do sorteio."""
    sorte = random.Random(76)
    for pagina, primeiro, ultimo, jeito in TABELAS:
        anos = range(primeiro, ultimo + 1)
        linhas = list(linhas_da_pagina(paginas[pagina - 1], len(anos)).items())
        sorte.shuffle(linhas)
        usadas = 0
        for estado, valores in linhas:
            i = sorte.randrange(1, len(anos) - 1)
            j = i + sorte.choice((-1, 1))
            certo, vizinho = _valor(valores[i]), _valor(valores[j])
            if min(certo, vizinho) < 10 or abs(certo - vizinho) < DIFERENTE * max(certo, vizinho):
                continue
            prova = f"{estado} {' '.join(valores)}"
            par = [
                {"alegacao": jeito.format(ESTADOS[estado], valores[n], anos[i]), "esperada": esperada, "pagina": pagina, "ano": anos[i], "do_ano": anos[n]}
                for n, esperada in ((i, "confirmado"), (j, "contradito"))
            ]
            if not all(chega(frase["alegacao"], prova) for frase in par):
                continue
            yield from par
            usadas += 1
            if usadas == LINHAS_POR_TABELA:
                break


def entregues(todos: Sequence[Trecho], alegacao: str) -> list[Trecho]:
    return escolher(todos, alegacao, Limites().tokens_de_evidencia)


def ler_resposta(conteudo: object, pedido: PedidoDeConclusao) -> dict:
    """O que o núcleo faria com ela na primeira tentativa."""
    por_numero = {t.numero: t for t in pedido.trechos}
    try:
        parecer = conferir_conclusao(conteudo, ler_trecho=por_numero.get, mostrados=por_numero.keys(), referencia=pedido.referencia)
        citados = [por_numero[n] for n in parecer.trechos]
        conferir_numeros(parecer, [f"{cabecalho(t, pedido.referencia)}\n{t.texto}" for t in citados], pedido.alegacao, pedido.referencia)
    except Reprovada as reprovada:
        conteudo = conteudo if isinstance(conteudo, dict) else {}
        return {"conclusao": str(conteudo.get("conclusao")), "motivo": str(conteudo.get("motivo")), "recusa": reprovada.codigo}
    return {"conclusao": str(parecer.conclusao), "motivo": parecer.motivo, "recusa": ""}


def perguntar(modelo, pedido: PedidoDeConclusao) -> dict:
    for _ in range(TENTATIVAS):
        try:
            return ler_resposta(modelo.concluir(pedido).conteudo, pedido)
        except ModeloNaoRespondeu:
            continue
    raise SystemExit("O modelo não respondeu. Nada desta frase foi gravado; rode de novo para continuar.")


def destino(linha: dict) -> str:
    """Ler a coluna errada é confirmar a falsa ou negar a certa."""
    if linha["recusa"]:
        return "o núcleo recusou"
    if linha["conclusao"] == linha["esperada"]:
        return "certa"
    return "coluna errada" if {linha["conclusao"], linha["esperada"]} == {"confirmado", "contradito"} else "sem conclusão ou outra"


DESTINOS = ("certa", "coluna errada", "sem conclusão ou outra", "o núcleo recusou")


def relatorio(linhas: Sequence[dict]) -> str:
    """Uma tabela por modelo e versão do código, com uma coluna para cada vez que as frases foram feitas."""
    partes = []
    for grupo in dict.fromkeys((li["modelo"], li["codigo"]) for li in linhas):
        dele = [li for li in linhas if (li["modelo"], li["codigo"]) == grupo]
        vezes = sorted({li["repeticao"] for li in dele})
        colunas = [
            (f"{nome}, vez {vez}", [destino(li) for li in dele if li["repeticao"] == vez and li["esperada"] == esperada])
            for nome, esperada in (("Número do ano certo", "confirmado"), ("Número do ano vizinho", "contradito"))
            for vez in vezes
        ]
        quadro = [(d, *(taxa(c.count(d), len(c)) for _, c in colunas)) for d in DESTINOS]
        partes.append(f"`{grupo[0]}`, código `{grupo[1]}`:\n\n{tabela(['Resposta', *(nome for nome, _ in colunas)], quadro)}")
    return "\n\n".join(partes)


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    fazer = leitor.add_subparsers(dest="fazer", required=True)
    fazer.add_parser("sortear", help="refaz as frases a partir do documento guardado")
    medir = fazer.add_parser("medir")
    pedir_modelo(medir)
    medir.add_argument("--repeticoes", type=int, default=2)
    medir.add_argument("--saida", type=Path, required=True)
    fazer.add_parser("relatar").add_argument("resultados", type=Path)
    op = leitor.parse_args()
    if op.fazer == "relatar":
        print(relatorio(ler_linhas(op.resultados)))
        return 0

    if not (anuario := carregar(ANUARIO)):
        raise SystemExit("Falta o anuário em experimentos/cache. Rode experimentos/congelar.py.")
    todos = trechos_de(ANUARIO, anuario.titulo, anuario.texto)
    if op.fazer == "sortear":

        def chega(alegacao: str, prova: str) -> bool:
            return normalizar(prova) in " ".join(normalizar(t.texto) for t in entregues(todos, alegacao))

        frases = [{"id": f"coluna-{n:02}"} | f for n, f in enumerate(sortear(anuario.texto.split("\f"), chega), 1)]
        FRASES.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in frases), "utf-8")
        return 0

    feitas = {(li["id"], li["repeticao"], li["codigo"]) for li in ler_linhas(op.saida)} if op.saida.exists() else set()
    with abrir_modelo(op, medir) as (modelo, versao):
        for repeticao in range(1, op.repeticoes + 1):
            for frase in ler_linhas(FRASES):
                if (frase["id"], repeticao, codigo()) in feitas:
                    continue
                pedido = PedidoDeConclusao(frase["alegacao"], entregues(todos, frase["alegacao"]), REFERENCIA, None, False)
                linha = frase | {"modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": codigo(), "repeticao": repeticao}
                linha |= perguntar(modelo, pedido)
                with op.saida.open("a", encoding="utf-8") as saida:
                    saida.write(json.dumps(linha, ensure_ascii=False) + "\n")
                print(frase["id"], repeticao, destino(linha), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
