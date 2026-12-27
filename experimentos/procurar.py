"""O Sentinela acha a prova sozinho? Separa o erro da busca do erro do modelo (#75).

    uv run python experimentos/procurar.py medir --saida experimentos/resultados/busca.jsonl
    uv run python experimentos/procurar.py ler experimentos/resultados/busca.jsonl --saida experimentos/resultados/busca-leitura.jsonl
    uv run python experimentos/procurar.py relatar experimentos/resultados/busca.jsonl --leitura experimentos/resultados/busca-leitura.jsonl
    uv run python experimentos/procurar.py comparar experimentos/resultados/sem-registro.jsonl

O mesmo modelo responde em até quatro condições:

- `com_fonte`: a fonte registrada no corpus vai na mão, como em `medir.py`.
- `com_busca`: ele procura, com a busca do `agy` e as páginas de verdade.
- `zap`: igual à de cima, com a mesma alegação escrita do jeito que chega no WhatsApp. Só nos conjuntos `whatsapp` (#78) e `whatsapp-2` (#115).
- `sem_fonte`: só três páginas parecidas, sem a certa. Serve para provar o leitor, que ali não pode achar prova.

Só com os conjuntos de desenvolvimento, `whatsapp` e `whatsapp-2`: os outros dois medem o produto, e aqui se procura defeito.

Depois, um leitor recebe os trechos que o modelo viu e diz o que eles, sozinhos, permitem concluir. Ele não vê a
resposta do modelo nem o rótulo do corpus, e só vale se copiar as palavras do trecho. O método vem de dois artigos: *Sufficient Context*
(Joren et al., arXiv:2411.06037), que separa falta de prova de mau uso dela, e *Ev2R* (Akhtar et al., arXiv:2411.05375), que pergunta se a
evidência achada leva ao mesmo veredito. Vale qualquer página que prove, e não só a que está no corpus.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from busca_agy import BuscaAgy, BuscaFalhou
from congelar import CACHE, casos
from medir import (
    CHAVE,
    TENTATIVAS,
    Acervo,
    LeitorCongelado,
    abrir_modelo,
    citar,
    codigo,
    insistir,
    ja_feitos,
    medir,
    pedir_modelo,
)
from modelo_agy import ModeloAgy
from relatar import (
    FIRMES,
    Medicao,
    aceitas,
    acertou,
    ler_linhas,
    resposta_de,
    tabela,
    taxa,
)

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.instrucoes import _DADOS, _dados, cabecalho, calendario
from sentinela.leitura import LeitorSeguro, PaginaRecusada
from sentinela.texto import normalizar
from sentinela.tipos import (
    Leitor,
    Pagina,
    PedidoDeConclusao,
    RespostaDaBusca,
    SaidaDoModelo,
    Trecho,
)

ZAP = "zap"
# E as condições de cada um.
CONJUNTOS = {"desenvolvimento": ("com_fonte", "com_busca", "sem_fonte"), "whatsapp": ("com_busca", ZAP), "whatsapp-2": (ZAP,)}
PROCURAM = ("com_busca", ZAP)
CONDICOES = ("com_fonte", *PROCURAM, "sem_fonte")
MOSTRADOS = CACHE / "mostrados"
JUNTOS = 5
# Vale a leitura do primeiro. O segundo entrou porque a cota do primeiro acabou no meio, e lê tudo, para se saber quanto os dois concordam.
LEITORES = {"sonnet": ("agy", "claude-sonnet-5-5", "medium"), "helium": ("agy", "gemini-helium", "medium")}
VERSAO_DO_LEITOR = "p1"  # mudou a instrução ou a conferência, sobe
MIN_PALAVRAS = 3
VERDADEIRA, FALSA, NAO_DA = "verdadeira", "falsa_ou_enganosa", "nao_da"
LADO = {"confirmado": VERDADEIRA, "contradito": FALSA, "enganoso_por_contexto": FALSA}

INSTRUCAO = f"""Você lê trechos de páginas e diz o que eles, sozinhos, permitem concluir sobre uma frase. {_DADOS}

Não use o que você sabe sobre o assunto. O calendário e o significado comum das palavras você pode usar. Fato, número e lei, só os dos trechos.

- "{VERDADEIRA}": os trechos provam a frase inteira.
- "{FALSA}": os trechos provam que ela é falsa, ou que engana, como a que apresenta um fato antigo como novo ou tira do texto uma
  conclusão que ele nega. Se a regra diz quem tem um direito e a frase o dá a outra pessoa, isso já prova que ela é falsa.
- "{NAO_DA}": falta a prova. Trecho do mesmo assunto que não traz o fato, traz só parte dele ou fala de outro ano ou lugar não serve.

A frase vale para a data de referência. Notícia de antes não prova o que a frase diz ter acontecido depois.

Em "provas", copie dos trechos, letra por letra, as palavras que provam, com o número do trecho. Cada cópia tem de ser um pedaço seguido,
sem reticências. Em "{NAO_DA}", deixe a lista vazia e diga em "falta" o que precisaria estar ali.

Responda só com este JSON:
{{"conclusao": "...", "provas": [{{"trecho": 1, "palavras": "..."}}], "falta": "..."}}"""


# Medir


@dataclass(frozen=True)
class Leitura:
    """Uma vez em que o modelo leu trechos para concluir sobre uma alegação."""

    alegacao: str
    segunda_rodada: bool
    quando: float
    trechos: dict[str, str]  # resumo -> endereço
    conclusao: str | None


@dataclass
class ModeloQueAnota:
    """O mesmo modelo, guardando os trechos que recebeu para concluir."""

    modelo: object
    vistos: dict[str, Trecho] = field(default_factory=dict)
    leituras: list[Leitura] = field(default_factory=list)

    def __getattr__(self, nome: str) -> object:
        return getattr(self.modelo, nome)

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        trechos, quando = {resumo_de(t): t for t in pedido.trechos}, time.monotonic()
        self.vistos |= trechos
        saida = self.modelo.concluir(pedido)
        conclusao = saida.conteudo.get("conclusao") if isinstance(saida.conteudo, dict) else None
        enderecos = {resumo: t.url for resumo, t in trechos.items()}
        self.leituras.append(Leitura(pedido.alegacao, not pedido.pode_pedir_busca, quando, enderecos, conclusao))
        return saida


@dataclass
class LeitorQueAnota:
    """O que aconteceu com cada endereço que a busca trouxe."""

    leitor: Leitor
    lidas: dict[str, str] = field(default_factory=dict)
    abriu_em: dict[str, float] = field(default_factory=dict)

    def ler(self, url: str) -> Pagina:
        self.lidas[url] = "leitura_falhou"
        try:
            pagina = self.leitor.ler(url)
        except PaginaRecusada as recusada:
            self.lidas[url] = recusada.motivo
            raise
        self.lidas[url] = "abriu"
        self.abriu_em[pagina.url] = time.monotonic()
        return pagina


def segundas_rodadas(leituras: Iterable[Leitura], abriu_em: dict[str, float]) -> list[dict]:
    """As alegações em que o modelo pediu mais e leu de novo. Sem página nova, a releitura foi das que já estavam abertas (#111)."""
    por_alegacao: dict[str, tuple[list[Leitura], list[Leitura]]] = {}
    for leitura in leituras:
        por_alegacao.setdefault(leitura.alegacao, ([], []))[leitura.segunda_rodada].append(leitura)
    achadas = []
    for alegacao, (antes, depois) in por_alegacao.items():
        if antes and depois:
            novos = {resumo: url for li in depois for resumo, url in li.trechos.items() if not any(resumo in a.trechos for a in antes)}
            paginas = sorted({url for url in novos.values() if abriu_em.get(url, 0) > antes[0].quando})
            achadas.append({
                "alegacao": alegacao, "antes": antes[-1].conclusao, "depois": depois[-1].conclusao,
                "trechos_novos": len(novos), "paginas_novas": paginas,
            })  # fmt: skip
    return achadas


@dataclass
class BuscaInsistente(BuscaAgy):
    """O `agy` às vezes não termina. Isso é falha da ferramenta do ensaio, e não prova que não foi achada."""

    falhas: int = 0

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca:
        for _ in range(TENTATIVAS - 1):
            try:
                return super().buscar(consulta, ate)
            except BuscaFalhou:
                self.falhas += 1
        return super().buscar(consulta, ate)


def resumo_de(trecho: Trecho) -> str:
    return hashlib.sha256(f"{trecho.url}\n{trecho.texto}".encode()).hexdigest()[:20]


def guardar(trechos: dict[str, Trecho]) -> list[dict]:
    """O texto fica fora do Git, porque é de terceiros. Para o resultado vão o endereço e o resumo."""
    MOSTRADOS.mkdir(parents=True, exist_ok=True)
    for resumo, trecho in trechos.items():
        (MOSTRADOS / f"{resumo}.json").write_text(json.dumps(asdict(trecho), ensure_ascii=False, default=str), "utf-8")
    return [{"url": t.url, "resumo": resumo} for resumo, t in trechos.items()]


def mostrado(resumo: str) -> Trecho:
    arquivo = MOSTRADOS / f"{resumo}.json"
    if not arquivo.exists():
        raise SystemExit("Não tenho o texto dos trechos desta medição: ele fica só no computador em que ela rodou.")
    dados = json.loads(arquivo.read_text("utf-8"))
    for campo in ("publicada_em", "consultada_em"):
        dados[campo] = date.fromisoformat(dados[campo]) if dados[campo] else None
    return Trecho(**dados)


def recebida(caso: dict, condicao: str) -> dict:
    """O caso com o texto que a pessoa mandou. No `zap`, é a mensagem, e não a frase limpa."""
    return caso | {"alegacao": caso["mensagem"]} if condicao == ZAP else caso


def um_caso(caso: dict, condicao: str, fontes: Sequence[str] | None, modelo: object, versao: str) -> dict:
    limites = Limites(segundos_por_mensagem=900)
    referencia = date.fromisoformat(caso["data_de_referencia"])

    def tentar() -> dict:
        busca = BuscaInsistente() if condicao in PROCURAM else None
        leitor = LeitorQueAnota(LeitorSeguro(limites, hoje=lambda: referencia) if busca else LeitorCongelado())
        anotado = ModeloQueAnota(modelo)
        r = medir(recebida(caso, condicao), busca or fontes, anotado, versao, limites, leitor)
        achados = {"buscas": busca.feitas, "buscas_refeitas": busca.falhas} if busca else {}
        segundas = segundas_rodadas(anotado.leituras, leitor.abriu_em)
        return r | achados | {"lidas": leitor.lidas, "mostrados": guardar(anotado.vistos), "segundas_rodadas": segundas}

    return insistir(tentar)


def medir_todos(op: argparse.Namespace, leitor: argparse.ArgumentParser) -> None:
    versao_do_codigo, acervo, feitos, trava = codigo(), Acervo(op.conjunto), ja_feitos(op.saida), threading.Lock()
    with abrir_modelo(op, leitor) as (modelo, versao), op.saida.open("a", encoding="utf-8") as saida, ThreadPoolExecutor(JUNTOS) as juntos:

        def fazer(caso: dict, condicao: str) -> None:
            dados = {
                "modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": versao_do_codigo, "conjunto": op.conjunto,
                "condicao": condicao, "repeticao": 1, "caso": caso["id"],
                "fontes": None if condicao in PROCURAM else acervo.fontes(caso, condicao),
            }  # fmt: skip
            if tuple(dados[c] for c in CHAVE) in feitos:
                return
            dados |= um_caso(caso, condicao, dados["fontes"], modelo, versao)
            with trava:
                saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
                saida.flush()
                print(caso["id"], condicao, f"{dados['segundos']:.0f}s", resposta_de(dados), flush=True)

        condicoes = op.condicao or CONJUNTOS[op.conjunto]
        pedidos = [juntos.submit(fazer, caso, c) for c in condicoes for caso in casos(op.conjunto) if not op.so or caso["id"] in op.so]
        for pedido in pedidos:
            pedido.result()


# Ler


def pedir_leitura(alegacao: str, trechos: Sequence[Trecho], referencia: date) -> str:
    numerados = [f"[{n}] {cabecalho(t, referencia)}\n{t.texto}" for n, t in enumerate(trechos, 1)]
    linhas = [_dados(numerados), f"Data de referência: {referencia:%d/%m/%Y}.", calendario(alegacao, referencia), f"Frase:\n{_dados([alegacao])}"]
    return "\n\n".join(filter(None, linhas))


def tirar_leitura(conteudo: object, trechos: Sequence[Trecho], referencia: date) -> dict | None:
    """A leitura, ou nada se o formato veio errado, se falta a prova ou se uma delas não está, palavra por palavra, no trecho apontado."""
    match conteudo:
        case {"conclusao": "nao_da", "falta": str(falta)}:
            return {"conclusao": NAO_DA, "provas": [], "falta": falta}
        case {"conclusao": ("verdadeira" | "falsa_ou_enganosa") as conclusao, "provas": [_, *_] as provas}:
            pass
        case _:
            return None
    achadas = []
    for prova in provas:
        match prova:
            case {"trecho": int(n), "palavras": str(palavras)} if 1 <= n <= len(trechos):
                trecho = trechos[n - 1]
            case _:
                return None
        copia = normalizar(palavras)
        if len(copia.split()) < MIN_PALAVRAS or f" {copia} " not in f" {normalizar(f'{cabecalho(trecho, referencia)} {trecho.texto}')} ":
            return None
        achadas.append({"url": trecho.url, "palavras": citar(trecho.url, palavras)})
    return {"conclusao": conclusao, "provas": achadas, "falta": ""}


def ler_caso(caso: dict, linha: dict, modelo: ModeloAgy) -> dict | None:
    """O que os trechos permitem concluir. Sem trecho nenhum, não é preciso perguntar."""
    trechos = [mostrado(m["resumo"]) for m in linha["mostrados"]]
    if not trechos:
        return {"conclusao": NAO_DA, "provas": [], "falta": "nenhum trecho chegou"}
    referencia, respondeu = date.fromisoformat(caso["data_de_referencia"]), False
    for _ in range(TENTATIVAS):
        try:
            saida = modelo.pedir(INSTRUCAO, pedir_leitura(caso["alegacao"], trechos, referencia))
        except Exception:  # fora do ar ou resposta sem fim: tenta de novo
            continue
        respondeu = True
        if leitura := tirar_leitura(saida.conteudo, trechos, referencia):
            return leitura
    if not respondeu:
        raise SystemExit("O leitor não respondeu, talvez por falta de cota. Rode de novo para continuar.")
    return None


def nome_do_leitor(apelido: str) -> str:
    fornecedor, modelo, raciocinio = LEITORES[apelido]
    return f"{fornecedor}@{modelo}:{raciocinio}"


def chave_da_leitura(linha: dict) -> str:
    """Mudou um trecho, a leitura não vale mais."""
    return hashlib.sha256(json.dumps([linha["caso"], *sorted(m["resumo"] for m in linha["mostrados"])]).encode()).hexdigest()[:16]


def corpus_de(linhas: Iterable[dict]) -> dict[str, dict]:
    return {c["id"]: c for conjunto in sorted({li["conjunto"] for li in linhas}) for c in casos(conjunto)}


def ler_todos(op: argparse.Namespace) -> int:
    corpus = corpus_de(ler_linhas(op.resultados))
    modelo, leitor = ModeloAgy(*LEITORES[op.leitor]), nome_do_leitor(op.leitor)
    prontas = {(j["chave"], j["leitor"], j["instrucao"]) for j in ler_linhas(op.saida)} if op.saida.exists() else set()
    fila = {chave_da_leitura(li): li for li in ler_linhas(op.resultados) if LADO.keys() & set(esperadas(corpus[li["caso"]]))}
    fila = {chave: li for chave, li in fila.items() if (chave, leitor, VERSAO_DO_LEITOR) not in prontas}
    faltaram = 0
    with op.saida.open("a", encoding="utf-8") as saida, ThreadPoolExecutor(JUNTOS) as juntos:
        lidas = juntos.map(lambda li: ler_caso(corpus[li["caso"]], li, modelo), fila.values())
        for (chave, li), leitura in zip(fila.items(), lidas, strict=True):
            faltaram += leitura is None
            if leitura:
                dados = {"chave": chave, "caso": li["caso"], "condicao": li["condicao"], "leitor": leitor, "instrucao": VERSAO_DO_LEITOR}
                saida.write(json.dumps(dados | leitura, ensure_ascii=False) + "\n")
                saida.flush()
            print(li["caso"], li["condicao"], leitura["conclusao"] if leitura else "sem leitura", flush=True)
    return min(1, faltaram)


# Relatar


def esperadas(caso: dict) -> list[str]:
    return aceitas(caso) if caso["verificavel"] else []


def chegou(caso: dict, leitura: dict | None) -> bool | None:
    """Os trechos levam à conclusão do corpus? Nada, se ninguém leu. "Falsa" e "enganosa" valem como o mesmo lado."""
    return None if leitura is None else leitura["conclusao"] in {LADO[c] for c in esperadas(caso) if c in LADO}


def separar_leitores(leituras: Iterable[dict]) -> list[dict[str, dict]]:
    """As leituras de cada um, na ordem de `LEITORES`. Leitura feita com outra instrução não entra."""
    por_leitor: dict[str, dict] = {nome_do_leitor(a): {} for a in LEITORES}
    for j in leituras:
        if j["instrucao"] == VERSAO_DO_LEITOR:
            por_leitor[j["leitor"]][j["chave"]] = j
    return list(por_leitor.values())


def concordancia(leituras: Iterable[dict]) -> tuple[list[str], int]:
    """Onde os dois leitores discordam, e quantas vezes os dois leram os mesmos trechos."""
    um, outro = separar_leitores(leituras)
    comuns = sorted(um.keys() & outro.keys(), key=lambda c: (um[c]["condicao"], um[c]["caso"]))
    diferentes = [c for c in comuns if um[c]["conclusao"] != outro[c]["conclusao"]]
    return [f"{um[c]['caso']} em `{um[c]['condicao']}`: {um[c]['conclusao']} e {outro[c]['conclusao']}" for c in diferentes], len(comuns)


def relatar(linhas: Iterable[dict], leituras: Sequence[dict], corpus: dict[str, dict]) -> str:
    um, outro = separar_leitores(leituras)
    lidas = outro | um
    por_condicao = {c: {} for c in CONDICOES}
    for li in linhas:
        por_condicao[li["condicao"]][li["caso"]] = li
    firmes = [i for i, c in corpus.items() if c["conclusao_esperada"] in FIRMES]
    opinioes = [i for i, c in corpus.items() if not c["verificavel"]]

    contas = []
    for condicao, dela in por_condicao.items():
        if not dela:
            continue
        m = Medicao(dela.values(), corpus)
        com_prova = [chegou(corpus[i], lidas.get(chave_da_leitura(dela[i]))) for i in firmes if i in dela]
        trocas, total = m.opostas()
        recusas = [acertou(corpus[i], dela[i]) for i in opinioes if i in dela]
        contas.append([
            f"`{condicao}`", taxa(com_prova.count(True), len(com_prova) - com_prova.count(None)), taxa(*m.contar(lambda *_: True)),
            f"{len(trocas)} de {total}", f"{sum(recusas)} de {len(recusas)}" if recusas else "não medido",
        ])  # fmt: skip
    partes = [tabela(["Condição", "A prova chegou", "Resposta certa", "O pior erro", "Recusou opinião"], contas)]

    partes += [parte for c in PROCURAM if por_condicao[c] for parte in onde_errou(c, por_condicao[c], corpus, lidas)]
    if por_condicao[ZAP]:
        partes += dois_jeitos(por_condicao["com_busca"], por_condicao[ZAP], corpus) if por_condicao["com_busca"] else [por_classe(por_condicao[ZAP], corpus)]
    if anotadas := [li for dela in por_condicao.values() for li in dela.values() if "segundas_rodadas" in li]:
        partes.append(releituras(anotadas))
    diferentes, comuns = concordancia(leituras)
    if comuns:
        partes.append(f"Os dois leitores concordam em {taxa(comuns - len(diferentes), comuns)}. Diferenças: {'; '.join(diferentes) or 'nenhuma'}.")
    return "\n\n".join(partes)


def onde_errou(condicao: str, dela: dict[str, dict], corpus: dict[str, dict], lidas: dict[str, dict]) -> list[str]:
    """A prova contra a resposta, e a lista do que não saiu certo com prova."""
    cruzada: Counter = Counter()
    lista = []
    for i, caso in corpus.items():
        if i not in dela or not caso["verificavel"]:
            continue
        li, leitura = dela[i], lidas.get(chave_da_leitura(dela[i]))
        saiu = resposta_de(li)
        if caso["conclusao_esperada"] not in FIRMES:  # não há prova a procurar, só a resposta conta
            if not acertou(caso, li):
                lista.append([i, caso["alegacao"], caso["conclusao_esperada"], saiu, "não se aplica"])
            continue
        prova = {True: "Chegou", False: "Não chegou", None: "Não lida"}[chegou(corpus[i], leitura)]
        tipo = "certa" if acertou(corpus[i], li) else "errada" if saiu in FIRMES else "sem conclusão"
        cruzada[prova, tipo] += 1
        if tipo != "certa" or prova != "Chegou":
            lista.append([i, corpus[i]["alegacao"], corpus[i]["conclusao_esperada"], saiu, prova.lower()])
    provas = [p for p in ("Chegou", "Não chegou", "Não lida") if any(cruzada[p, t] for t in ("certa", "errada", "sem conclusão"))]
    tipos = ("certa", "errada", "sem conclusão")
    return [
        f"Em `{condicao}`:",
        tabela(["A prova", "Resposta certa", "Resposta errada", "Sem conclusão"], [[p, *(cruzada[p, t] for t in tipos)] for p in provas]),
        tabela(["Caso", "Frase", "Esperado", "Saiu", "A prova"], lista) if lista else "Todas certas, e com prova.",
    ]


def dois_jeitos(limpas: dict[str, dict], zaps: dict[str, dict], corpus: dict[str, dict]) -> list[str]:
    """O mesmo fato escrito de dois jeitos. Só entram os que rodaram nos dois."""
    pares = [i for i in corpus if i in limpas and i in zaps]
    certas = {i: (acertou(corpus[i], limpas[i]), acertou(corpus[i], zaps[i])) for i in pares}
    nomes = {(True, True): "Nos dois jeitos", (True, False): "Só na frase limpa", (False, True): "Só no jeito do WhatsApp", (False, False): "Em nenhum"}
    quais = {nome: [i for i in pares if certas[i] == par] for par, nome in nomes.items()}
    classes = {}
    for i in pares:
        classes.setdefault(corpus[i]["conclusao_esperada"], []).append(i)
    por_classe = [[c, *(f"{sum(certas[i][lado] for i in ids)} de {len(ids)}" for lado in (0, 1))] for c, ids in classes.items()]
    return [
        tabela(["Saiu certo", "Fatos", "Quais"], [[nome, len(ids), ", ".join(ids) or "nenhum"] for nome, ids in quais.items()]),
        tabela(["Esperado", "Frase limpa", "Jeito do WhatsApp"], por_classe),
    ]


def por_classe(dela: dict[str, dict], corpus: dict[str, dict]) -> str:
    """O acerto e o que saiu, por resposta esperada."""
    classes: dict[str, list[str]] = {}
    for i in (i for i in corpus if i in dela):
        classes.setdefault(corpus[i]["conclusao_esperada"], []).append(i)
    saiu = {c: Counter(resposta_de(dela[i]) for i in ids) for c, ids in classes.items()}
    certas = {c: sum(acertou(corpus[i], dela[i]) for i in ids) for c, ids in classes.items()}
    linhas = [[c, f"{certas[c]} de {len(ids)}", ", ".join(f"{n} {r}" for r, n in saiu[c].most_common())] for c, ids in classes.items()]
    return tabela(["Esperado", "Aceitas", "Saiu"], linhas)


def releituras(linhas: Sequence[dict]) -> str:
    """Quantas checagens tiveram segunda rodada, e o que ela mudou. A que não acha página nova é a releitura da #111."""
    checagens = sum(len(li["checagens"]) for li in linhas)
    segundas = [(li["caso"], s) for li in linhas for s in li["segundas_rodadas"]]
    reabertas = [(i, s) for i, s in segundas if not s["paginas_novas"]]

    def conta(nome: str, quais: Sequence[tuple[str, dict]]) -> list[str]:
        mudou = [i for i, s in quais if s["antes"] != s["depois"]]
        casos_ = ", ".join(dict.fromkeys(i for i, _ in quais)) or "nenhum"
        return [nome, f"{len(quais)} de {checagens}", casos_, f"{len(mudou)}" + (f" ({', '.join(mudou)})" if mudou else "")]

    linhas_ = [conta("Com página nova", [par for par in segundas if par not in reabertas]), conta("Só com as já abertas (#111)", reabertas)]
    return tabela(["Segunda rodada", "Checagens", "Casos", "Mudou a conclusão"], linhas_)


def versoes(linhas: Iterable[dict], corpus: dict[str, dict]) -> str:
    """Quantas vezes cada caso saiu certo em cada versão da instrução, e o que saiu quando errou (#80)."""
    por_caso: dict[tuple[str, str], dict[str, list[dict]]] = {}
    for li in linhas:
        por_caso.setdefault((li["caso"], li["condicao"]), {}).setdefault(li["instrucao"], []).append(li)
    nomes = sorted({v for dele in por_caso.values() for v in dele}, key=lambda v: int(v.removeprefix("v")))

    def celula(caso: dict, dela: list[dict]) -> str:
        if not dela:
            return "não medido"
        erros = Counter(resposta_de(li) for li in dela if not acertou(caso, li))
        saiu = "; ".join(f"{n} {conclusao}" for conclusao, n in erros.most_common())
        return f"{len(dela) - erros.total()} de {len(dela)}" + (f" ({saiu})" if saiu else "")

    return tabela(
        ["Caso", "Condição", "Alegação", "Esperado", *nomes],
        [
            [i, condicao, corpus[i]["alegacao"], " ou ".join(esperadas(corpus[i])) or "recusa", *(celula(corpus[i], dele.get(v, [])) for v in nomes)]
            for (i, condicao), dele in sorted(por_caso.items())
        ],
    )


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    acoes = leitor.add_subparsers(dest="acao", required=True)
    para_medir = acoes.add_parser("medir")
    pedir_modelo(para_medir)
    para_medir.set_defaults(fornecedor="agy", modelo="gemini-4-neon")
    para_medir.add_argument("--conjunto", choices=CONJUNTOS, default="desenvolvimento")
    para_medir.add_argument("--condicao", choices=CONDICOES, nargs="+", help="sem isto, todas as do conjunto")
    para_medir.add_argument("--so", nargs="*", help="só estes casos")
    para_medir.add_argument("--saida", type=Path, required=True)
    para_ler = acoes.add_parser("ler")
    para_ler.add_argument("resultados", type=Path)
    para_ler.add_argument("--leitor", choices=LEITORES, default="sonnet")
    para_ler.add_argument("--saida", type=Path, required=True)
    para_relatar = acoes.add_parser("relatar")
    para_relatar.add_argument("resultados", type=Path)
    para_relatar.add_argument("--leitura", type=Path, required=True)
    para_comparar = acoes.add_parser("comparar")
    para_comparar.add_argument("resultados", type=Path, nargs="+")
    op = leitor.parse_args()
    if op.acao == "medir":
        if fora := set(op.condicao or ()) - set(CONJUNTOS[op.conjunto]):
            para_medir.error(f"o conjunto {op.conjunto} não tem a condição {', '.join(sorted(fora))}")
        medir_todos(op, para_medir)
    elif op.acao == "ler":
        return ler_todos(op)
    elif op.acao == "comparar":
        linhas = [li for arquivo in op.resultados for li in ler_linhas(arquivo)]
        print(versoes(linhas, corpus_de(linhas)))
    else:
        linhas = ler_linhas(op.resultados)
        print(relatar(linhas, ler_linhas(op.leitura), corpus_de(linhas)))
    return 0


if __name__ == "__main__":
    sys.exit(principal())
