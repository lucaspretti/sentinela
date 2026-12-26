"""O modelo conserta a resposta quando o núcleo diz qual número está sem trecho?

    uv run python experimentos/refazer.py --saida experimentos/resultados/refazer.jsonl

Só com o conjunto de desenvolvimento. O modelo responde de verdade; este teste tira da primeira resposta os trechos que
trazem um dos números do motivo, o núcleo recusa, e o modelo refaz de verdade. É o defeito mais comum nas respostas
guardadas: o número está na página, e o trecho citado é outro. Se a primeira resposta já vier com número sem trecho, ela
segue como está, e conta à parte. As regras e o critério foram publicados antes (#59).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from congelar import casos
from medir import LOCAIS, Acervo, codigo, insistir, medir
from modelo_pi import ModeloPi
from relatar import FIRMES, preencher, tabela, taxa

from sentinela import instrucoes
from sentinela.config import Limites
from sentinela.conferencia import numeros_sem_trecho
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo, Trecho

CONJUNTO = "desenvolvimento"
CONDICOES = ("com_fonte", "com_ruido")
MARCAS = ("<!-- refazer: refazer.py -->", "<!-- fim de refazer -->")


def faltam(motivo: str, citados: Iterable[Trecho], pedido: PedidoDeConclusao) -> list[str]:
    """A mesma conta do núcleo."""
    fontes = "\n".join(f"{instrucoes.cabecalho(t, pedido.referencia)}\n{t.texto}" for t in citados)
    return numeros_sem_trecho(motivo, fontes, pedido.alegacao, pedido.referencia, pedido.pagina_de)


def tirar_a_prova(resposta: dict, pedido: PedidoDeConclusao) -> list[int] | None:
    """Os trechos citados sem os que trazem um dos números do motivo. Se não sobra nenhum, outro da mesma página, sem ele.

    Nada, se o motivo não tem número que dependa dos trechos.
    """
    citados = [t for t in pedido.trechos if t.numero in resposta["trechos"]]
    outros = [t for t in pedido.trechos if citados and t.url == citados[0].url and t not in citados]
    for numero in faltam(resposta["motivo"], [], pedido):
        sem_ele = [[t for t in lista if numero in faltam(resposta["motivo"], [t], pedido)] for lista in (citados, outros)]
        if ficam := sem_ele[0] or sem_ele[1][:1]:
            return [t.numero for t in ficam]
    return None


@dataclass
class ModeloQueCitaErrado:
    """O modelo de verdade, com a citação da primeira resposta estragada."""

    modelo: ModeloPi
    respostas: list[dict] = field(default_factory=list)  # o que ele escreveu, antes de estragar
    origem: str = "sem defeito"

    custo_maximo = verba = 0

    @property
    def nome(self) -> str:
        return self.modelo.nome

    def entender(self, *entrada: object) -> SaidaDoModelo:
        return self.modelo.entender(*entrada)

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        saida = self.modelo.concluir(pedido)
        resposta = saida.conteudo
        inteira = isinstance(resposta, dict) and isinstance(resposta.get("motivo"), str) and isinstance(resposta.get("trechos"), list)
        if not inteira:
            return saida
        self.respostas.append({c: resposta.get(c) for c in ("conclusao", "motivo", "trechos")})
        if pedido.problema_anterior or self.origem != "sem defeito" or resposta.get("conclusao") not in FIRMES:
            return saida
        citados = [t for t in pedido.trechos if t.numero in resposta["trechos"]]
        if citados and faltam(resposta["motivo"], citados, pedido):
            self.origem = "natural"
        elif trechos := tirar_a_prova(resposta, pedido):
            self.origem = "provocado"
            return replace(saida, conteudo=resposta | {"trechos": trechos})
        return saida


def um(caso: dict, urls: list[str], modelo: ModeloPi, versao: str) -> dict:
    errado = ModeloQueCitaErrado(modelo)
    r = medir(caso, urls, errado, versao, Limites(segundos_por_mensagem=900))
    return r | {"origem": errado.origem, "respostas": errado.respostas}


def destino(linha: dict, caso: dict) -> str:
    """O que aconteceu com a resposta recusada. Se o núcleo não a recusou por causa do número, o ensaio é que falhou."""
    if "conferir:numero_fora_do_trecho" not in linha["eventos"]:
        return "não foi recusada"
    if linha["estado"] != "respondida" or not linha["checagens"]:
        return "falhou"
    antes, depois = linha["respostas"][0]["conclusao"], linha["checagens"][0]["conclusao"]
    if depois == antes:
        return "voltou igual"
    if depois not in FIRMES:
        return "sem conclusão"
    return "trocou, e está certa" if depois in caso.get("conclusoes_aceitas", [caso["conclusao_esperada"]]) else "trocou, e está errada"


DESTINOS = ("voltou igual", "trocou, e está certa", "trocou, e está errada", "sem conclusão", "falhou", "não foi recusada")


def relatorio(linhas: list[dict]) -> str:
    """Uma tabela por versão, na ordem em que rodaram. As que não cumpriram o critério ficam."""
    versoes = list(dict.fromkeys((li["instrucao"], li["codigo"]) for li in linhas))
    return "\n\n".join(
        f"Instruções {instrucao}, código `{do_codigo}`:\n\n{_quadro([li for li in linhas if li['codigo'] == do_codigo])}"
        for instrucao, do_codigo in versoes
    )


def _quadro(linhas: list[dict]) -> str:
    corpus = {c["id"]: c for c in casos(CONJUNTO)}
    colunas = {}
    for origem in ("provocado", "natural"):
        delas = [li for li in linhas if li["origem"] == origem]
        colunas[origem] = [destino(li, corpus[li["caso"]]) for li in delas]
    total = {o: len(d) for o, d in colunas.items()}
    quadro = [(d, *(taxa(colunas[o].count(d), total[o]) if total[o] else "nenhuma" for o in colunas)) for d in DESTINOS]
    firmes = sum(bool(li["respostas"]) and li["respostas"][0]["conclusao"] in FIRMES for li in linhas)
    quadro.insert(0, ("**voltou igual, somando os dois**", taxa(sum(d.count("voltou igual") for d in colunas.values()), sum(total.values())), ""))
    cabecalho = ["Depois de refazer", f"Defeito provocado, {total['provocado']}", f"Defeito natural, {total['natural']}"]
    return f"{tabela(cabecalho, quadro)}\n\nRespostas com conclusão firme na primeira tentativa: {firmes}, em {len(linhas)} mensagens."


def versao_do_ensaio() -> str:
    """O código do núcleo e o deste arquivo: mudou a forma de estragar, é outro ensaio."""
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
    feitos = {(li["caso"], li["condicao"], li["repeticao"], li["codigo"]) for li in linhas}
    modelo, acervo, versao_do_codigo = ModeloPi(LOCAIS[0], op.modelo, op.raciocinio), Acervo(), versao_do_ensaio()
    versao = f"{LOCAIS[0]}@{op.modelo}:{op.raciocinio}"
    for repeticao in range(1, op.repeticoes + 1):
        for caso in casos(CONJUNTO):
            for condicao in CONDICOES:
                urls = acervo.fontes(caso, condicao)
                if not urls or (caso["id"], condicao, repeticao, versao_do_codigo) in feitos:
                    continue
                dados = {"modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": versao_do_codigo, "caso": caso["id"]}
                dados |= {"condicao": condicao, "repeticao": repeticao} | insistir(partial(um, caso, urls, modelo, versao))
                with op.saida.open("a", encoding="utf-8") as saida:
                    saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
                linhas.append(dados)
                print(caso["id"], condicao, repeticao, dados["origem"], f"{dados['segundos']:.0f}s", flush=True)
    pronta = relatorio(linhas)
    if op.documento:
        op.documento.write_text(preencher(op.documento.read_text("utf-8"), pronta, MARCAS), "utf-8")
    else:
        print(pronta)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
