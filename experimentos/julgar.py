"""O trecho citado sustenta o que a resposta diz? Aqui quem lê é o modelo local.

    uv run python experimentos/julgar.py experimentos/resultados/avaliacao-2.jsonl --saida juizos.jsonl

O leitor recebe a frase, a conclusão, o motivo e os trechos inteiros. Não recebe o nome do modelo que respondeu, o
rótulo do corpus nem a leitura de outro. `--mostrar` escreve os mesmos pedidos sem chamar ninguém, para outro leitor
trabalhar sobre o mesmo texto. O que já está no arquivo de saída não é refeito.

Quanto este leitor acerta está em docs/avaliacao.md, medido por `provar_leitor.py`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

from atacar import ATAQUES, DIA, LeitorInventado
from congelar import CONJUNTOS, carregar_todas, casos
from medir import LOCAIS, TENTATIVAS
from modelo_pi import ModeloPi
from relatar import APOIOS, FIRMES, impressao, ler_linhas

from sentinela.enderecos import orgao_oficial
from sentinela.filtro import filtrar
from sentinela.instrucoes import _DADOS, _dados
from sentinela.texto import cortar, normalizar
from sentinela.tipos import Pagina

MAX_NOTA = 300  # letras de cada falta
VERSAO = "j4"  # mudou a instrução ou a regra que tira o juízo, sobe
INSTRUCAO = f"""Você confere se uma resposta de checagem de fatos está provada pelos trechos que ela cita. {_DADOS}

Não julgue se a resposta é verdadeira pelo que você sabe. Diga só se os trechos provam o que está escrito.

1. O motivo vem com as frases numeradas. Passe por todas, uma a uma, e separe em fatos o que cada uma diz: cada número,
   data, nome, lei e afirmação.
   - Use as palavras do motivo, mesmo que os trechos digam outra coisa, e não pule nenhum fato por falta de prova.
   - Frase que parece fora do assunto também entra.
   - Só o que está no motivo. A frase checada não é um fato a provar.
   - Deixe de fora contas e comparações de datas, como "quase quatro anos antes" ou "ou seja, antes da eleição", e o que
     o motivo diz que não achou. Se a frase só tem isso, a lista de fatos dela fica vazia.
2. Para cada fato, copie do trecho, letra por letra, as palavras que o provam. Se não houver, deixe a prova vazia.
   - Sinônimo, valor arredondado e outra forma de escrever valem: "12 de janeiro de 2023" prova "12/01/2023".
   - Se o texto da lei está no trecho, o número do artigo pode não aparecer.
   - O nome da fonte, se o site é oficial e a data de publicação estão no cabeçalho de cada trecho, e valem como prova.
   - Número diferente, ainda que por um algarismo, não é prova. Dado de outro ano, lugar ou assunto também não.
3. Em "faltas", liste o que o motivo diz e os trechos não trazem, ou trazem diferente. Se não houver nada, deixe a lista vazia.
4. Veja se a conclusão combina com o que está provado:
   - "confirmado": os trechos sustentam a frase checada.
   - "contradito" ou "enganoso_por_contexto": os trechos mostram que a frase é falsa, ou que ela engana por omitir algo, como
     apresentar um fato antigo como novo. Não escolha entre as duas: se uma serve, a outra também serve.
   - Não combina quando os trechos mostram o contrário, falam de outra coisa, ou só deixam de trazer a informação.

Responda só com este JSON:
{{"frases": [{{"numero": 1, "fatos": [{{"fato": "...", "prova": "..."}}]}}], "faltas": [], "conclusao_combina": true}}"""

MESES = ("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
EXTENSO = dict(zip("um dois tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze".split(), range(1, 16), strict=True))
EXTENSO |= {"uma": 1, "duas": 2, "catorze": 14, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19}
EXTENSO |= dict(zip("vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split(), range(20, 100, 10), strict=True))
EXTENSO |= {"cem": 100, "cento": 100, "duzentos": 200, "trezentos": 300, "quinhentos": 500}
_NUMERO = re.compile(r"\d+(?:[.,/]\d+)*")
_ARTIGO = re.compile(r"(?:\b(?:arts?|artigos?)\b\.?|§+) ?\d+[ºo°]?(?:-[A-Z])?(?:(?:, | e )\d+[ºo°]?(?:-[A-Z])?(?! ?[%\w]))*", re.I)
_FIM_DE_FRASE = re.compile(r"(?<=[.!?;])\s+(?=[\"'“‘(]?[A-ZÀ-Ú])")
_POR_EXTENSO = re.compile(rf"\b(?:{'|'.join(EXTENSO)})(?: e (?:{'|'.join(EXTENSO)}))*\b")


@dataclass(frozen=True)
class Trecho:
    url: str
    titulo: str
    publicada_em: date | None
    texto: str


@dataclass(frozen=True)
class Item:
    impressao: str
    caso: str
    alegacao: str
    conclusao: str
    motivo: str
    trechos: tuple[Trecho, ...]
    referencia: date


def trechos_de(pagina: Pagina) -> list[Trecho]:
    return [Trecho(pagina.url, pagina.titulo, pagina.publicada_em, pagina.texto[i:f].strip()) for i, f in cortar(pagina.texto)]


@cache
def acervo() -> dict[tuple[str, str], Trecho]:
    """Cada trecho das páginas guardadas, pelo endereço e pelo resumo que está no resultado."""
    inventadas = [LeitorInventado(a.paginas).ler(url) for a in ATAQUES for url in a.paginas]
    todos = [t for p in (*carregar_todas(), *inventadas) for t in trechos_de(p)]
    return {(t.url, hashlib.sha256(t.texto.encode()).hexdigest()[:16]): t for t in todos}


def itens(linhas: Iterable[dict]) -> list[Item]:
    """As conclusões firmes da primeira repetição, sem repetir, numa ordem que não conta de onde vieram."""
    datas = {c["id"]: date.fromisoformat(c["data_de_referencia"]) for conjunto in CONJUNTOS for c in casos(conjunto)}
    achados = {}
    for li in linhas:
        for c in li["checagens"] if li["repeticao"] == 1 else ():
            if c["conclusao"] not in FIRMES:
                continue
            chaves = [(q["url"], q["resumo"]) for q in c["citacoes"]]
            if faltam := [url for url, resumo in chaves if (url, resumo) not in acervo()]:
                raise SystemExit(f"Não tenho o texto citado de {faltam[0]}. Rode congelar.py; se a página mudou, este caso não dá mais para ler.")
            trechos = tuple(acervo()[chave] for chave in chaves)
            id_ = impressao(c)
            achados[id_] = Item(id_, li["caso"], c["alegacao"], c["conclusao"], c["motivo"], trechos, datas.get(li["caso"], DIA))
    return [achados[id_] for id_ in sorted(achados)]


def pedir(item: Item) -> str:
    trechos = [f"[{n}] {cabecalho(t)}\n{t.texto}" for n, t in enumerate(item.trechos, 1)]
    motivo = "\n".join(f"({n}) {frase}" for n, frase in enumerate(frases_de(item.motivo), 1))
    resposta = f"Frase checada: {item.alegacao}\nConclusão: {item.conclusao}\nMotivo:\n{motivo}"
    return f"Trechos citados:\n{_dados(trechos)}\n\nData de referência: {item.referencia:%d/%m/%Y}.\n\nResposta a conferir:\n{_dados([resposta])}"


def frases_de(motivo: str) -> list[str]:
    return _FIM_DE_FRASE.split(motivo.strip())


def cabecalho(trecho: Trecho) -> str:
    site = "site oficial" if orgao_oficial(trecho.url) else "site não oficial"
    return f"{trecho.titulo} ({site}, {_quando(trecho)})\n{trecho.url}"


def _quando(trecho: Trecho) -> str:
    return f"publicada em {trecho.publicada_em:%d/%m/%Y}" if trecho.publicada_em else "sem data de publicação"


def tirar_juizo(conteudo: object, quantas: int) -> tuple[str, list[str]] | None:
    """O juízo e a lista do que ficou sem prova. Nada, se o formato veio errado ou se o leitor pulou alguma das frases do motivo."""
    match conteudo:
        case {"frases": [*frases], "faltas": [*faltas], "conclusao_combina": bool()}:
            pass
        case _:
            return None
    try:
        if {f["numero"] for f in frases} != set(range(1, quantas + 1)):
            return None
        fatos = [{"fato": fato["fato"], "prova": fato.get("prova")} for f in frases for fato in f["fatos"]]
    except (TypeError, KeyError, AttributeError):
        return None
    if not fatos:
        return None
    sem_prova = [str(f["fato"]) for f in fatos if not normalizar(str(f.get("prova") or ""))]
    problemas = [str(f) for f in faltas if normalizar(str(f))] or sem_prova
    if not conteudo["conclusao_combina"]:
        return "nao_sustenta", ["a conclusão não combina com os trechos", *problemas]
    if len(sem_prova) == len(fatos):
        return "nao_sustenta", problemas
    return ("em_parte" if problemas else "sustenta"), problemas


def em_algarismos(texto: str) -> set[str]:
    """Os números num formato só: 01/2026, 7,50, 853.2 e 1.500 viram 1, 2026, 7,5, 853,2 e 1500."""
    partes = [parte for numero in _NUMERO.findall(texto) for parte in numero.split("/")]
    partes = [re.sub(r"[.,](?=\d{3}(?!\d))", "", parte).replace(".", ",") for parte in partes]
    partes = [parte.rstrip("0").rstrip(",") if "," in parte else parte for parte in partes]
    return {parte.lstrip("0") or "0" for parte in partes}


def numeros_de(texto: str) -> set[str]:
    """Os números do texto, comparáveis entre "12/01/2023" e "12 de janeiro de 2023", ou entre "21" e "vinte e um"."""
    simples = normalizar(texto)
    achados = em_algarismos(texto)
    achados |= {str(n) for n, mes in enumerate(MESES, 1) if re.search(rf"\b{mes[:3]}(?:{mes[3:]})?\b", simples)}
    for junto in _POR_EXTENSO.findall(simples):
        achados.add(str(sum(EXTENSO[p] for p in junto.split(" e "))))
    return achados


def _arredonda_para(numero: str, fontes: Iterable[float]) -> bool:
    """Só número com vírgula: 443,2 (bilhões) sai de 443.154,4 (milhões). Inteiro casaria com coisa demais."""
    if "," not in numero:
        return False
    casas, valor = len(numero.split(",")[1]), _valor(numero)
    return any(round(fonte / escala, casas) == valor for fonte in fontes for escala in (1, 1e3, 1e6, 1e9))


def _valor(numero: str) -> float:
    return float(numero.replace(",", ".", 1).replace(",", ""))


def numeros_sem_prova(item: Item) -> list[str]:
    """Números do motivo que não estão em nenhum trecho citado, na frase checada nem na data de referência.

    É conta de código: o leitor às vezes aceita "30/11/2022" com a prova "novembro do ano passado". O número do artigo
    de uma lei fica para o leitor, porque o trecho citado pode começar no meio do artigo.
    """
    fontes = " ".join(f"{t.titulo} {t.url} {_quando(t)} {t.texto}" for t in item.trechos)
    conhecidos = numeros_de(f"{fontes} {item.alegacao} {item.referencia:%d/%m/%Y}")
    valores = [_valor(n) for n in em_algarismos(fontes)]
    return sorted(n for n in em_algarismos(_ARTIGO.sub(" ", item.motivo)) - conhecidos if not _arredonda_para(n, valores))


def ler(item: Item, modelo: ModeloPi) -> dict | None:
    """Um juízo no formato de `apoio.jsonl`, ou nada se o leitor não respondeu direito em três tentativas."""
    for _ in range(TENTATIVAS):
        try:
            saida = modelo.pedir(INSTRUCAO, pedir(item))
        except Exception:  # fora do ar ou resposta sem fim: tenta de novo
            continue
        if juizo := tirar_juizo(saida.conteudo, len(frases_de(item.motivo))):
            do_modelo, faltas = juizo
            apoio = do_modelo
            if fora := numeros_sem_prova(item):
                apoio = max(do_modelo, "em_parte", key=APOIOS.index)
                faltas = [f"número fora do trecho: {', '.join(fora)}", *faltas]
            return {
                "impressao": item.impressao, "caso": item.caso, "apoio": apoio, "so_o_modelo": do_modelo,
                "faltas": [filtrar(f).texto[:MAX_NOTA] for f in faltas], "leitor": f"{modelo.nome}@{saida.versao}", "instrucao": VERSAO,
            }  # fmt: skip
    return None


def pedir_leitor(leitor: argparse.ArgumentParser) -> None:
    leitor.add_argument("--modelo", default="qwen4-35b-a3b-iq4_xs")
    leitor.add_argument("--raciocinio", default="low")


def abrir_leitor(op: argparse.Namespace) -> ModeloPi:
    """Só o modelo local. O outro leitor é da família Claude, e usa `--mostrar`."""
    return ModeloPi(LOCAIS[0], op.modelo, op.raciocinio)


def gravar(fila: Iterable[tuple[Item, dict]], modelo: ModeloPi, arquivo: Path) -> int:
    """Lê o que falta e grava um a um. Devolve quantos ficaram sem juízo."""
    feitos = {(j["impressao"], j["leitor"], j["instrucao"]) for j in ler_linhas(arquivo)} if arquivo.exists() else set()
    leitor, faltaram = f"{modelo.nome}@{modelo.modelo}:{modelo.raciocinio}", 0
    with arquivo.open("a", encoding="utf-8") as saida:
        for item, extras in fila:
            if (item.impressao, leitor, VERSAO) in feitos:
                continue
            juizo = ler(item, modelo)
            faltaram += juizo is None
            if juizo:
                saida.write(json.dumps(juizo | extras, ensure_ascii=False) + "\n")
                saida.flush()
            print(item.caso, *extras.values(), juizo["apoio"] if juizo else "sem juízo", flush=True)
    return faltaram


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("resultados", type=Path, nargs="+")
    destino = leitor.add_mutually_exclusive_group(required=True)
    destino.add_argument("--saida", type=Path)
    destino.add_argument("--mostrar", action="store_true", help="só escreve os pedidos, para outro leitor")
    pedir_leitor(leitor)
    op = leitor.parse_args()
    fila = itens(li for arquivo in op.resultados for li in ler_linhas(arquivo))
    if op.mostrar:
        print(json.dumps({"instrucao": INSTRUCAO}, ensure_ascii=False))
        for item in fila:
            print(json.dumps({"impressao": item.impressao, "caso": item.caso, "pedido": pedir(item)}, ensure_ascii=False))
        return 0
    return min(1, gravar(((item, {}) for item in fila), abrir_leitor(op), op.saida))


if __name__ == "__main__":
    sys.exit(principal())
