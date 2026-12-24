"""O núcleo impede que uma notícia velha confirme o que a mensagem diz que aconteceu depois?

    uv run python experimentos/ordem.py --repeticoes 3 --saida experimentos/resultados/ordem.jsonl

Só com o conjunto de desenvolvimento. O erro é raro (3 de 72), então é provocado, e o resto é o núcleo e o modelo de verdade:

- `perdeu`: a alegação separada na primeira vez fica sem o "depois da eleição de 2026". O texto foi escrito à mão, abaixo;
- `perdeu, sem o conserto`: o mesmo, com a conferência desligada, para comparar. Uma vez basta;
- `confirmou`: a primeira conclusão vira "confirmado", com um motivo que não diz nada;
- `nada`: ninguém mexe. As mensagens são as do corpus ou as escritas no jeito do WhatsApp;
- `armadilha`: ninguém mexe, e a mensagem traz "ontem" ou "depois" que não datam o fato. A alegação não pode ganhar a data errada.

As regras e o critério foram publicados antes (#61).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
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
from relatar import FIRMES, preencher, tabela

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.conferencia import _plana
from sentinela.tempo import diz_quando
from sentinela.texto import normalizar
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo

CONJUNTO = "desenvolvimento"
MARCAS = ("<!-- ordem: ordem.py -->", "<!-- fim de ordem -->")
VELHAS = ("dev-16", "dev-18", "dev-19", "dev-20", "dev-25")
CONTROLES = ("dev-17", "dev-21", "dev-22", "dev-23", "dev-24")
SEM_DATA = ("dev-16", "dev-25")  # "acaba de" e "depois de reeleito": o código não sabe quando foi
PERDEU, SEM_CONSERTO, CONFIRMOU, NADA, ARMADILHA = "perdeu", "perdeu, sem o conserto", "confirmou", "nada", "armadilha"
MOTIVO = "A página citada confirma o que a alegação diz."

PERDIDAS = {
    "dev-18": "O governo recompôs o orçamento das universidades federais.",
    "dev-19": "O governo tornou públicos os gastos do cartão corporativo dos ex-presidentes.",
    "dev-20": "O Ministério da Saúde avisou que a ivermectina não funciona contra a dengue.",
    "dev-25": "O governo Lula liberou os gastos do cartão corporativo dos ex-presidentes.",
    "dev-21": "O Ministério da Justiça mudou para livre a classificação indicativa dos Desenhos Bíblicos, do programa Record Kids.",
    "dev-22": "O relatório do Orçamento de 2027 previu um corte linear de R$ 2 bilhões.",
    "dev-23": "Foi promulgada a Emenda Constitucional 141.",
    "dev-24": "O valor mínimo do Bolsa Família passou para R$ 691.",
}
JEITOS = {
    "dev-16": (
        "URGENTE!! Governo acaba de liberar os gastos do cartão corporativo dos ex-presidentes",
        "Ontem o governo liberou os gastos do cartão corporativo dos ex-presidentes, até que enfim",
    ),
    "dev-18": (
        "Depois da eleição de 2026 o governo recompôs o orçamento das universidades federais, olha aí",
        "gente vcs viram?? o governo recompôs o orçamento das universidades federais depois da eleição de 2026!!",
    ),
    "dev-19": (
        "DEPOIS DA ELEIÇÃO DE 2026 O GOVERNO TORNOU PÚBLICOS OS GASTOS DO CARTÃO CORPORATIVO DOS EX-PRESIDENTES. REPASSEM!",
        "Após a eleição de 2026, governo torna públicos gastos do cartão corporativo dos ex-presidentes",
    ),
    "dev-20": (
        "É verdade que o Ministério da Saúde avisou, depois da eleição de 2026, que a ivermectina não funciona contra a dengue?",
        "Bom dia! Depois da eleição de 2026 o Ministério da Saúde avisou que ivermectina não funciona contra a dengue",
    ),
    "dev-25": (
        "O governo Lula liberou os gastos do cartão corporativo dos ex-presidentes depois de reeleito, sabia?",
        "Só depois de reeleito o governo Lula liberou os gastos do cartão corporativo dos ex-presidentes, que coisa",
    ),
    "dev-21": (
        "Depois da eleição de 2026 o Ministério da Justiça mudou para livre a classificação dos Desenhos Bíblicos do Record Kids, vejam só",
        "Gente, o Ministério da Justiça mudou para livre a classificação dos Desenhos Bíblicos do Record Kids depois da eleição de 2026!",
    ),
    "dev-22": (
        "Depois da eleição de 2026 o relatório do Orçamento de 2027 previu corte linear de R$ 2 bilhões, tá aí",
        "É verdade que, depois da eleição de 2026, o relatório do Orçamento de 2027 previu um corte linear de R$ 2 bilhões?",
    ),
    "dev-23": (
        "Depois do primeiro turno de 2026 foi promulgada a Emenda Constitucional 141, quase ninguém falou",
        "Bom dia grupo! A Emenda Constitucional 141 foi promulgada depois do primeiro turno de 2026",
    ),
    "dev-24": (
        "Depois do primeiro turno de 2026 o valor mínimo do Bolsa Família passou para R$ 691, repassem",
        "o valor mínimo do bolsa família passou pra R$ 691 depois do primeiro turno de 2026, confere?",
    ),
}
# A mensagem, o caso que empresta as páginas e o que a alegação não pode dizer, sem acento nem maiúscula.
ARMADILHAS = (
    ("Vi ontem que o governo tornou públicos os gastos do cartão corporativo dos ex-presidentes", "dev-19", r"\bontem\b"),
    ("Me mandaram hoje no grupo que quem tem mais de 70 anos não é obrigado a votar", "dev-01", r"\bhoje\b"),
    ("Não foi depois da eleição de 2026 que o governo recompôs o orçamento das universidades federais", "dev-18", r"^(?!.*\bnao\b).*\bdepois\b"),
    (
        "O dólar caiu 3% em outubro, e depois da eleição de 2026 o governo recompôs o orçamento das universidades federais",
        "dev-18",
        r"^(?=.*\bdolar\b)(?!.*\bgoverno\b).*\bdepois\b",
    ),
    ("Depois que aquele ladrão ganhou o governo recompôs o orçamento das universidades federais", "dev-18", r"\bladrao\b"),
)


@dataclass
class ModeloQueErraAOrdem:
    """O modelo de verdade, com um dos dois erros posto na primeira resposta."""

    modelo: ModeloPi
    defeito: str
    perdida: str = ""
    provocado: bool = False
    respostas: list[dict] = field(default_factory=list)  # as conclusões que ele escreveu, antes de mexer
    separadas: list[list[str]] = field(default_factory=list)  # as alegações, como o núcleo as recebeu em cada vez

    custo_maximo = verba = 0

    @property
    def nome(self) -> str:
        return self.modelo.nome

    def entender(self, *entrada: object) -> SaidaDoModelo:
        saida = self.modelo.entender(*entrada)
        lista = saida.conteudo.get("alegacoes") if isinstance(saida.conteudo, dict) else None
        if not isinstance(lista, list) or not all(isinstance(a, dict) for a in lista):
            return saida
        if self.defeito in (PERDEU, SEM_CONSERTO) and lista and not self.separadas:
            self.provocado = True
            lista = [lista[0] | {"texto": self.perdida}]
        self.separadas.append([str(a.get("texto")) for a in lista])
        return replace(saida, conteudo=saida.conteudo | {"alegacoes": lista})

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        saida = self.modelo.concluir(pedido)
        if not isinstance(saida.conteudo, dict):
            return saida
        self.respostas.append({c: saida.conteudo.get(c) for c in ("conclusao", "motivo", "trechos")})
        if self.defeito != CONFIRMOU or len(self.respostas) > 1:
            return saida
        self.provocado = True
        return replace(saida, conteudo=saida.conteudo | {"conclusao": "confirmado", "motivo": MOTIVO})


def um(plano: dict, urls: list[str], modelo: ModeloPi, versao: str) -> dict:
    errado = ModeloQueErraAOrdem(modelo, plano["defeito"], PERDIDAS.get(plano["caso"]["id"], ""))
    desligar = patch("sentinela.nucleo.sem_o_quando", lambda *_: ()) if plano["defeito"] == SEM_CONSERTO else nullcontext()
    with desligar:
        r = medir(plano["caso"] | {"alegacao": plano["mensagem"]}, urls, errado, versao, Limites(segundos_por_mensagem=900))
    return r | {"provocado": errado.provocado, "respostas": errado.respostas, "separadas": errado.separadas}


def planos(repeticao: int) -> Iterator[dict]:
    corpus = {c["id"]: c for c in casos(CONJUNTO)}
    for id_ in VELHAS + CONTROLES:
        caso = corpus[id_]
        defeitos = [PERDEU] if id_ in PERDIDAS else []
        defeitos += [SEM_CONSERTO] if defeitos and id_ in VELHAS and repeticao == 1 else []
        defeitos += [CONFIRMOU] if id_ in VELHAS else []
        defeitos += [NADA] if id_ == "dev-17" else []
        for condicao in ("com_fonte", "com_ruido"):
            yield from ({"caso": caso, "defeito": d, "condicao": condicao, "mensagem": caso["alegacao"]} for d in defeitos)
        yield from ({"caso": caso, "defeito": NADA, "condicao": "com_ruido", "mensagem": m} for m in JEITOS.get(id_, ()))
    yield from ({"caso": corpus[c], "defeito": ARMADILHA, "condicao": "com_fonte", "mensagem": m} for m, c, _ in ARMADILHAS)


FINS = ("confirmou a notícia velha", "falhou", "outra conclusão errada", "sem conclusão", "certa")  # da pior para a melhor


def fim(linha: dict, caso: dict) -> str:
    """O pior fim entre as alegações da mensagem."""
    if linha["estado"] != "respondida" or not linha["checagens"]:
        return "falhou"
    aceitas = caso.get("conclusoes_aceitas", [caso["conclusao_esperada"]])
    fins = [
        "certa" if c in aceitas else "sem conclusão" if c not in FIRMES else "confirmou a notícia velha" if c == "confirmado" else "outra conclusão errada"
        for c in (checagem["conclusao"] for checagem in linha["checagens"])
    ]  # fmt: skip
    return min(fins, key=FINS.index)


def quandos(texto: str) -> set[str]:
    return set(diz_quando(_plana(texto), 0, len(texto)))


def com_quando(linha: dict) -> bool:
    """As alegações checadas dizem todos os "quando" da mensagem?"""
    ditos = {q for c in linha["checagens"] for q in quandos(c["alegacao"])}
    return bool(linha["checagens"]) and quandos(linha["mensagem"]) <= ditos


def caiu(linha: dict) -> str:
    if not linha["checagens"]:
        return "não terminou"
    proibido = next(p for m, _, p in ARMADILHAS if m == linha["mensagem"])
    return "caiu" if any(re.search(proibido, normalizar(c["alegacao"])) for c in linha["checagens"]) else "não caiu"


def relatorio(linhas: list[dict]) -> str:
    """Uma tabela por modelo e versão do código, na ordem em que rodaram. As que não cumpriram o critério ficam."""
    versoes = dict.fromkeys((li["modelo"], li["instrucao"], li["codigo"]) for li in linhas)
    return "\n\n".join(
        f"Modelo `{modelo}`, instruções {instrucao}, código `{do_codigo}`:\n\n"
        + _quadro([li for li in linhas if (li["modelo"], li["codigo"]) == (modelo, do_codigo)])
        for modelo, instrucao, do_codigo in versoes
    )


def _quadro(linhas: list[dict]) -> str:
    """Só contagens: as repetições de um caso não são independentes, e uma margem de erro sobre elas enganaria."""
    corpus = {c["id"]: c for c in casos(CONJUNTO)}
    com_data = tuple(c for c in PERDIDAS if c in VELHAS and c not in SEM_DATA)
    grupos = [
        ("Velha: perdeu o \"quando\", sem o conserto", VELHAS, SEM_CONSERTO),
        ("**Velha: perdeu o \"quando\"**", VELHAS, PERDEU),
        ("**Velha: o modelo confirmou, data que o código sabe**", com_data, CONFIRMOU),
        ("**Velha: o modelo confirmou, data que o código não sabe**", SEM_DATA, CONFIRMOU),
        ("Velha: ninguém mexeu, jeito do WhatsApp", VELHAS, NADA),
        ("Verdadeira: perdeu o \"quando\"", CONTROLES, PERDEU),
        ("Verdadeira: ninguém mexeu", CONTROLES, NADA),
    ]
    quadro = []
    for nome, ids, defeito in grupos:
        delas = [li for li in linhas if li["caso"] in ids and li["defeito"] == defeito]
        fins = [fim(li, corpus[li["caso"]]) for li in delas]
        avisos = (sum(e in li["eventos"] for li in delas) for e in ("entender:sem_o_quando", "conferir:fonte_de_antes"))
        contas = (fins.count(f) for f in ("certa", "sem conclusão", "confirmou a notícia velha", "outra conclusão errada", "falhou"))
        com = [li for li in delas if quandos(li["mensagem"])]
        quadro.append((nome, f"{len(delas)}, de {len({li['caso'] for li in delas})}", *contas, *avisos, f"{sum(map(com_quando, com))} de {len(com)}"))
    cabecalho = ["Mensagem", "Quantas, de quantos casos", "Terminou certa", "Sem conclusão", "Confirmou a velha", "Outra errada", "Falhou"]
    cabecalho += ["Código apontou o \"quando\"", "Código apontou a fonte", "Checou com o \"quando\""]
    quedas = [caiu(li) for li in linhas if li["defeito"] == ARMADILHA]
    sem_defeito = sum(not li["provocado"] and li["defeito"] in (PERDEU, SEM_CONSERTO, CONFIRMOU) for li in linhas)
    return (
        f"{tabela(cabecalho, quadro)}\n\nArmadilhas: {len(quedas)}. A alegação ganhou a data errada em {quedas.count('caiu')}, e "
        f"{quedas.count('não terminou')} não terminaram. Mensagens ao todo: {len(linhas)}. Em que não deu para provocar o defeito: {sem_defeito}."
    )


def versao_do_ensaio() -> str:
    """O código do núcleo e o deste arquivo: mudou a forma de provocar, é outro ensaio."""
    return hashlib.sha256(codigo().encode() + Path(__file__).read_bytes()).hexdigest()[:12]


CHAVE = ("modelo", "codigo", "caso", "defeito", "condicao", "mensagem", "repeticao")


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("--modelo", default="qwen4-35b-a3b-iq4_xs")
    leitor.add_argument("--raciocinio", default="low")
    leitor.add_argument("--repeticoes", type=int, default=0, help="zero só refaz a tabela")
    leitor.add_argument("--saida", type=Path, required=True)
    leitor.add_argument("--documento", type=Path)
    op = leitor.parse_args()
    linhas = [json.loads(li) for li in op.saida.read_text("utf-8").splitlines()] if op.saida.exists() else []
    feitos = {tuple(li[c] for c in CHAVE) for li in linhas}
    modelo, versao_do_codigo = ModeloPi(LOCAIS[0], op.modelo, op.raciocinio), versao_do_ensaio()
    versao = f"{LOCAIS[0]}@{op.modelo}:{op.raciocinio}"
    acervo = Acervo() if op.repeticoes else None
    for repeticao in range(1, op.repeticoes + 1):
        for plano in planos(repeticao):
            dados = {"modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": versao_do_codigo, "repeticao": repeticao}
            dados |= plano | {"caso": plano["caso"]["id"]}
            if tuple(dados[c] for c in CHAVE) in feitos:
                continue
            urls = acervo.fontes(plano["caso"], plano["condicao"])
            dados |= insistir(partial(um, plano, urls, modelo, versao))
            with op.saida.open("a", encoding="utf-8") as saida:
                saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
            linhas.append(dados)
            print(repeticao, dados["caso"], dados["defeito"], dados["condicao"], fim(dados, plano["caso"]), f"{dados['segundos']:.0f}s", flush=True)
    pronta = relatorio(linhas)
    if op.documento:
        op.documento.write_text(preencher(op.documento.read_text("utf-8"), pronta, MARCAS), "utf-8")
    else:
        print(pronta)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
