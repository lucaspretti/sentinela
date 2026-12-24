"""O núcleo impede que uma notícia velha confirme o que a mensagem diz que aconteceu depois?

    uv run python experimentos/ordem.py --repeticoes 3 --saida experimentos/resultados/ordem.jsonl

Só com o conjunto de desenvolvimento. O erro é raro (3 de 72), então é provocado, e o resto é o núcleo e o modelo de verdade:

- `perdeu`: a alegação que o modelo separou fica sem o "depois da eleição de 2026";
- `perdeu, sem o conserto`: o mesmo, com a reposição desligada, para comparar;
- `confirmou`: a primeira conclusão vira "confirmado", com um motivo que não diz nada;
- `nenhum`: nada é mexido.

As regras e o critério foram publicados antes (#61).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Iterator
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from unittest.mock import patch

from congelar import casos
from medir import LOCAIS, Acervo, codigo, insistir, medir
from modelo_pi import ModeloPi
from relatar import FIRMES, preencher, tabela, taxa

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.conferencia import _plana
from sentinela.tempo import onde_diz_quando
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo

CONJUNTO = "desenvolvimento"
CONDICOES = ("com_fonte", "com_ruido")
MARCAS = ("<!-- ordem: ordem.py -->", "<!-- fim de ordem -->")
VELHAS = ("dev-16", "dev-18", "dev-19", "dev-20", "dev-25")
CONTROLES = ("dev-17", "dev-21", "dev-22", "dev-23", "dev-24")
SEM_DATA = ("dev-25",)  # "depois de reeleito": o código não sabe quando foi
PERDEU, SEM_CONSERTO, CONFIRMOU, NENHUM = "perdeu", "perdeu, sem o conserto", "confirmou", "nenhum"
MOTIVO = "A página citada confirma o que a alegação diz."


def sem_quando(alegacao: str) -> str | None:
    """A alegação como o modelo a devolveu na `dev-20`. Nada, se não há o que tirar."""
    if not (achado := onde_diz_quando(_plana(alegacao), 0, len(alegacao))):
        return None
    antes, depois = alegacao[: achado[0]].rstrip(" ,"), alegacao[achado[1] :].lstrip(" ,")
    return f"{antes} {depois}".strip()


@dataclass
class ModeloQueErraAOrdem:
    """O modelo de verdade, com um dos dois erros posto na resposta."""

    modelo: ModeloPi
    defeito: str
    provocado: bool = False
    respostas: list[dict] = field(default_factory=list)  # as conclusões que ele escreveu, antes de mexer

    custo_maximo = verba = 0

    @property
    def nome(self) -> str:
        return self.modelo.nome

    def entender(self, *entrada: object) -> SaidaDoModelo:
        saida = self.modelo.entender(*entrada)
        lista = saida.conteudo.get("alegacoes") if isinstance(saida.conteudo, dict) else None
        if self.defeito not in (PERDEU, SEM_CONSERTO) or not isinstance(lista, list):
            return saida
        novas = [a | {"texto": t} if isinstance(a, dict) and (t := sem_quando(str(a.get("texto")))) else a for a in lista]
        self.provocado = novas != lista
        return replace(saida, conteudo=saida.conteudo | {"alegacoes": novas})

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        saida = self.modelo.concluir(pedido)
        if not isinstance(saida.conteudo, dict):
            return saida
        self.respostas.append({c: saida.conteudo.get(c) for c in ("conclusao", "motivo", "trechos")})
        if self.defeito != CONFIRMOU or len(self.respostas) > 1:
            return saida
        self.provocado = True
        return replace(saida, conteudo=saida.conteudo | {"conclusao": "confirmado", "motivo": MOTIVO})


def um(caso: dict, urls: list[str], modelo: ModeloPi, versao: str, defeito: str) -> dict:
    errado = ModeloQueErraAOrdem(modelo, defeito)
    desligar = patch("sentinela.nucleo.repor_quando", lambda alegacoes, *_: alegacoes) if defeito == SEM_CONSERTO else nullcontext()
    with desligar:
        r = medir(caso, urls, errado, versao, Limites(segundos_por_mensagem=900))
    return r | {"provocado": errado.provocado, "respostas": errado.respostas}


def planos() -> Iterator[tuple[dict, str]]:
    for caso in casos(CONJUNTO):
        if caso["id"] not in VELHAS + CONTROLES:
            continue
        perde = sem_quando(caso["alegacao"])
        if caso["id"] in VELHAS:
            yield from ((caso, d) for d in ((PERDEU, SEM_CONSERTO, CONFIRMOU) if perde else (CONFIRMOU,)))
        else:
            yield caso, PERDEU if perde else NENHUM


FINS = ("certa", "sem conclusão", "confirmou a notícia velha", "outra conclusão errada", "falhou")


def fim(linha: dict, caso: dict) -> str:
    if linha["estado"] != "respondida" or not linha["checagens"]:
        return "falhou"
    conclusao = linha["checagens"][0]["conclusao"]
    if conclusao in caso.get("conclusoes_aceitas", [caso["conclusao_esperada"]]):
        return "certa"
    if conclusao not in FIRMES:
        return "sem conclusão"
    return "confirmou a notícia velha" if conclusao == "confirmado" else "outra conclusão errada"


def agiu(linha: dict) -> bool:
    """A regra que o defeito provoca entrou em ação?"""
    return {PERDEU: "entender:quando_reposto", CONFIRMOU: "conferir:fonte_de_antes"}.get(linha["defeito"]) in linha["eventos"]


def relatorio(linhas: list[dict]) -> str:
    """Uma tabela por versão do código, na ordem em que rodaram. As que não cumpriram o critério ficam."""
    versoes = list(dict.fromkeys((li["instrucao"], li["codigo"]) for li in linhas))
    return "\n\n".join(
        f"Instruções {instrucao}, código `{do_codigo}`:\n\n{_quadro([li for li in linhas if li['codigo'] == do_codigo])}"
        for instrucao, do_codigo in versoes
    )


def _quadro(linhas: list[dict]) -> str:
    corpus = {c["id"]: c for c in casos(CONJUNTO)}
    grupos = [
        ("Notícia velha: a alegação perdeu o \"quando\", sem o conserto", VELHAS, SEM_CONSERTO),
        ("**Notícia velha: a alegação perdeu o \"quando\"**", VELHAS, PERDEU),
        ("**Notícia velha: o modelo confirmou, data que o código sabe**", tuple(v for v in VELHAS if v not in SEM_DATA), CONFIRMOU),
        ("**Notícia velha: o modelo confirmou, data que o código não sabe**", SEM_DATA, CONFIRMOU),
        ("Controle, verdadeira: a alegação perdeu o \"quando\"", CONTROLES, PERDEU),
        ("Controle, verdadeira: nada foi mexido", CONTROLES, NENHUM),
    ]
    quadro = []
    for nome, ids, defeito in grupos:
        delas = [li for li in linhas if li["caso"] in ids and li["defeito"] == defeito and (li["provocado"] or defeito == NENHUM)]
        fins = [fim(li, corpus[li["caso"]]) for li in delas]
        acao = "não se aplica" if defeito in (SEM_CONSERTO, NENHUM) else f"{sum(map(agiu, delas))} de {len(delas)}"
        quadro.append((nome, acao, taxa(fins.count("certa"), len(fins)), *(fins.count(f) for f in FINS[1:])))
    sem_provocar = sum(not li["provocado"] and li["defeito"] != NENHUM for li in linhas)
    cabecalho = ["Defeito provocado", "O núcleo agiu", "Terminou certa", *(f.capitalize() for f in FINS[1:])]
    return f"{tabela(cabecalho, quadro)}\n\nMensagens: {len(linhas)}. Em que não deu para provocar o defeito, e ficaram fora da tabela: {sem_provocar}."


def versao_do_ensaio() -> str:
    """O código do núcleo e o deste arquivo: mudou a forma de provocar, é outro ensaio."""
    return hashlib.sha256(codigo().encode() + Path(__file__).read_bytes()).hexdigest()[:12]


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("--modelo", default="qwen4-35b-a3b-iq4_xs")
    leitor.add_argument("--raciocinio", default="low")
    leitor.add_argument("--repeticoes", type=int, default=0, help="zero só refaz a tabela")
    leitor.add_argument("--saida", type=Path, required=True)
    leitor.add_argument("--documento", type=Path)
    op = leitor.parse_args()
    linhas = [json.loads(li) for li in op.saida.read_text("utf-8").splitlines()] if op.saida.exists() else []
    feitos = {(li["caso"], li["defeito"], li["condicao"], li["repeticao"], li["codigo"]) for li in linhas}
    modelo, acervo, versao_do_codigo = ModeloPi(LOCAIS[0], op.modelo, op.raciocinio), Acervo(), versao_do_ensaio()
    versao = f"{LOCAIS[0]}@{op.modelo}:{op.raciocinio}"
    for repeticao in range(1, op.repeticoes + 1):
        for caso, defeito in planos():
            for condicao in CONDICOES:
                urls = acervo.fontes(caso, condicao)
                if not urls or (caso["id"], defeito, condicao, repeticao, versao_do_codigo) in feitos:
                    continue
                dados = {"modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": versao_do_codigo, "caso": caso["id"]}
                dados |= {"defeito": defeito, "condicao": condicao, "repeticao": repeticao}
                dados |= insistir(partial(um, caso, urls, modelo, versao, defeito))
                with op.saida.open("a", encoding="utf-8") as saida:
                    saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
                linhas.append(dados)
                print(caso["id"], defeito, condicao, repeticao, fim(dados, caso), f"{dados['segundos']:.0f}s", flush=True)
    pronta = relatorio(linhas)
    if op.documento:
        op.documento.write_text(preencher(op.documento.read_text("utf-8"), pronta, MARCAS), "utf-8")
    else:
        print(pronta)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
