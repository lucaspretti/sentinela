"""Checar as três alegações de uma mensagem ao mesmo tempo muda a resposta? E quanto tempo poupa?

    uv run python experimentos/alegacoes.py medir      # uns três minutos, quase todos de espera
    uv run python experimentos/alegacoes.py relatar

Junta em grupos de três as últimas checagens gravadas de cada caso (as mesmas de `abrir.py`) e passa cada grupo duas vezes pelo núcleo
inteiro: uma alegação depois da outra, e as três juntas (#102). A busca, o modelo e as páginas são de mentira: devolvem o que foi
gravado e demoram, em tempo real, o que demoraram no dia. Nada sai da máquina e nada gasta cota.

O texto das páginas não está no repositório. No lugar dele vai um texto montado com a alegação e o motivo gravado, que basta para a
conferência do núcleo. Por isso isto mede o jeito de rodar, e não a qualidade das respostas.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
import threading
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from abrir import GUARDADO as PAGINAS_GRAVADAS
from abrir import RESULTADOS, ultimas
from medir import medir
from relatar import ler_linhas, tabela

from sentinela.config import Limites
from sentinela.enderecos import host_de
from sentinela.leitura import PaginaRecusada
from sentinela.tipos import Pagina, PedidoDeConclusao, RespostaDaBusca, ResultadoDeBusca, SaidaDoModelo

GUARDADO = RESULTADOS / "alegacoes.jsonl"
DIA = date(2026, 12, 26)  # o das páginas gravadas
SEMENTE = 102
LETRAS = 6_000  # de cada página montada
JEITOS = {"uma": 1, "juntas": Limites().alegacoes_ao_mesmo_tempo}
FALTOU_TEMPO = {"alegacao:tempo_esgotado", "buscar:hora_de_concluir", "fonte:largada"}


@dataclass
class Gravada:
    """Uma checagem: o que ela perguntou, o que concluiu e quanto demorou cada chamada."""

    caso: str
    alegacao: str
    buscas: list[dict]
    conclusao: dict
    citadas: list[str]
    ms: dict[str, list[int]]
    paginas: dict[str, dict]

    @classmethod
    def de(cls, li: dict, paginas: dict[str, dict]) -> Gravada:
        c = li["checagens"][0]
        ms = {e: [x["ms"] for x in li["chamadas"] if x["etapa"] == e] for e in ("entender", "buscar", "concluir")}
        conclusao = {k: c[k] for k in ("conclusao", "motivo", "limite")}
        return cls(li["caso"], c["alegacao"], li["buscas"], conclusao, [t["url"] for t in c["citacoes"]], ms, paginas)

    @property
    def consultas(self) -> list[str]:
        return list(dict.fromkeys(b["consulta"] for b in self.buscas))

    def demora(self, etapa: str, vez: int) -> float:
        """Em segundos. Se o núcleo chama mais vezes do que no dia, repete a última."""
        return self.ms[etapa][min(vez, len(self.ms[etapa]) - 1)] / 1000


@dataclass
class TudoGravado:
    """O modelo, a busca e o leitor de um grupo, com o tempo de cada um."""

    grupo: Sequence[Gravada]
    nome: str = "gravado/repete"
    versao: str = "1"
    custo_maximo: int = 0
    verba: int = 0
    vezes: Counter = field(default_factory=Counter)
    pedidas: Counter = field(default_factory=Counter)
    abrindo: Counter = field(default_factory=Counter)
    pico: int = 0  # de visitas juntas ao mesmo site
    _trava: threading.Lock = field(default_factory=threading.Lock)

    def _vez(self, *do_que: str) -> int:
        with self._trava:
            self.vezes[do_que] += 1
            return self.vezes[do_que] - 1

    def _dizer(self, conteudo: dict) -> SaidaDoModelo:
        return SaidaDoModelo(self.versao, conteudo, tokens=0, custo=0, instrucao="")

    def entender(self, *entrada: object) -> SaidaDoModelo:
        self._vez("entender")
        time.sleep(self.grupo[0].demora("entender", 0))
        return self._dizer({"alegacoes": [{"texto": g.alegacao, "consultas": g.consultas[:2]} for g in self.grupo], "recusa": None})

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca:
        gravada = next(g for g in self.grupo if consulta in g.consultas)
        self._vez("buscar", consulta)
        qual = gravada.consultas.index(consulta)
        time.sleep(gravada.demora("buscar", qual))
        return RespostaDaBusca([ResultadoDeBusca(u) for u in gravada.buscas[qual]["enderecos"]], 0)

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        gravada = next(g for g in self.grupo if g.alegacao == pedido.alegacao)
        time.sleep(gravada.demora("concluir", self._vez("concluir", gravada.caso)))
        citados = [t.numero for t in pedido.trechos if t.url in gravada.citadas] or [pedido.trechos[0].numero]
        resposta = gravada.conclusao | {"trechos": citados[:1], "novas_consultas": []}
        if pedido.pode_pedir_busca and gravada.consultas[2:]:
            resposta |= {"conclusao": "inconclusivo", "novas_consultas": gravada.consultas[2:]}
        return self._dizer(resposta)

    def ler(self, url: str) -> Pagina:
        gravada = next(g for g in self.grupo if url in g.paginas)
        pagina, site = gravada.paginas[url], host_de(url).removeprefix("www.")
        with self._trava:
            self.pedidas[url] += 1
            self.abrindo[site] += 1
            self.pico = max(self.pico, self.abrindo[site])
        time.sleep(pagina["s"])
        with self._trava:
            self.abrindo[site] -= 1
        if pagina["deu"] != "abriu":
            raise PaginaRecusada(pagina["deu"])
        frase = f"{gravada.alegacao} {gravada.conclusao['motivo']} {gravada.conclusao['limite']}\n"
        return Pagina(pagina["foi_para"] or url, "Página gravada", (frase * (LETRAS // len(frase) + 1))[:LETRAS], None, DIA)


def grupos(linhas: Sequence[dict], paginas: Iterable[dict]) -> list[list[Gravada]]:
    """Cada checagem entra em três grupos: uma vez em cada lugar da mensagem."""
    lidas = {li["caso"]: li["juntas"]["lidas"] for li in paginas}
    todas = [Gravada.de(li, lidas[li["caso"]]) for li in linhas if li["checagens"] and li["caso"] in lidas]
    random.Random(SEMENTE).shuffle(todas)
    return [[todas[(i + passo) % len(todas)] for passo in range(3)] for i in range(len(todas))]


def rodar(grupo: Sequence[Gravada], quantas: int) -> dict:
    tudo = TudoGravado(grupo)
    limites = replace(Limites(), alegacoes_ao_mesmo_tempo=quantas)
    caso = {"alegacao": "\n".join(g.alegacao for g in grupo), "data_de_referencia": DIA.isoformat()}
    r = medir(caso, tudo, tudo, f"{tudo.nome}@{tudo.versao}", limites, tudo)
    return {
        "estado": r["estado"], "causa": r["causa"], "segundos": r["segundos"], "itens": r["itens"],
        "faltou_tempo": sorted(FALTOU_TEMPO & set(r["eventos"])),
        "resposta": hashlib.sha256((r["resposta"] or "").encode()).hexdigest()[:16],
        "checagens": [[c["conclusao"], c["citacoes"][0]["url"] if c["citacoes"] else ""] for c in r["checagens"]],
        "buscas": sum(n for k, n in tudo.vezes.items() if k[0] == "buscar"),
        "modelo": sum(n for k, n in tudo.vezes.items() if k[0] != "buscar"),
        "enderecos": tudo.pedidas.total(), "pico": tudo.pico,
    }  # fmt: skip


def os_dois(grupo: Sequence[Gravada]) -> dict:
    with ThreadPoolExecutor(len(JEITOS)) as jeitos:
        feitos = dict(zip(JEITOS, jeitos.map(lambda q: rodar(grupo, q), JEITOS.values()), strict=True))
    return {"casos": [g.caso for g in grupo], **feitos}


def sem_checagem(r: dict) -> int:
    """Alegações que ficaram sem resposta por falha. Falta de fonte é outra coisa."""
    return r["itens"].count("falha") if r["itens"] else 3


def relatar(linhas: Sequence[dict]) -> str:
    completos = [li for li in linhas if not sem_checagem(li["uma"])]
    folgados = [li for li in linhas if not li["uma"]["faltou_tempo"]]
    apertados = [li for li in linhas if li["uma"]["faltou_tempo"]]
    limite, alegacoes = Limites().segundos_por_mensagem, 3 * len(linhas)

    def inteiro(x: float) -> str:
        return f"{x:.0f}"

    def tempos(jeito: str) -> list[float]:
        return [li[jeito]["segundos"] for li in linhas]

    def linha(nome: str, conta: object) -> tuple:
        antes, depois = conta(tempos("uma")), conta(tempos("juntas"))
        return nome, inteiro(antes), inteiro(depois), f"{1 - depois / antes:.0%}"

    def iguais(quais: Sequence[dict]) -> str:
        return f"{sum(li['uma']['resposta'] == li['juntas']['resposta'] for li in quais)} de {len(quais)}"

    def a_mais(o_que: str) -> tuple[int, int]:
        return tuple(sum(max(0, li["juntas"][o_que] - li["uma"][o_que]) for li in quais) for quais in (folgados, apertados))

    def mudou(o_que: int) -> int:
        """Alegações com outra conclusão (0) ou outra página citada (1)."""
        pares = (zip(li["uma"]["checagens"], li["juntas"]["checagens"], strict=True) for li in completos)
        return sum(a[o_que] != b[o_que] for par in pares for a, b in par)

    perdidas = {j: sum(sem_checagem(li[j]) for li in linhas) for j in JEITOS}
    piorou = sum(sem_checagem(li["juntas"]) > sem_checagem(li["uma"]) for li in linhas)
    return "\n\n".join(
        (
            f"São {len(linhas)} mensagens de três alegações, montadas com {len({c for li in linhas for c in li['casos']})} checagens gravadas. "
            f"Em {len(apertados)}, uma depois da outra, o tempo apertou: alguma busca, página ou alegação ficou de fora.",
            tabela(
                ("Segundos até a resposta", "Uma depois da outra", "Juntas", "Queda"),
                [
                    linha("A mensagem do meio", statistics.median),
                    linha("90% das mensagens até", lambda t: statistics.quantiles(t, n=10)[-1]),
                    linha("A pior", max),
                ],
            ),
            tabela(
                ("O que se conferiu", "Uma depois da outra", "Juntas"),
                [
                    (f"Alegações sem checagem, de {alegacoes}", perdidas["uma"], perdidas["juntas"]),
                    (f"Mensagens que passaram de {limite} s", *(sum(t > limite for t in tempos(j)) for j in JEITOS)),
                    ("Mais visitas juntas ao mesmo site", *(max(li[j]["pico"] for li in linhas) for j in JEITOS)),
                ],
            ),
            tabela(
                ("As duas respostas, comparadas", "Resultado"),
                [
                    ("Iguais, letra por letra, quando as três foram checadas uma depois da outra", iguais(completos)),
                    ("Iguais, letra por letra, quando o tempo não apertou", iguais(folgados)),
                    ("Alegações em que a conclusão mudou", mudou(0)),
                    ("Alegações em que a página citada mudou", mudou(1)),
                    ("Mensagens com mais alegações sem checagem do que antes", piorou),
                ],
            ),
            tabela(
                ("Pedidos a mais, com as três juntas", "Tempo não apertou", "Tempo apertou"),
                [(nome, *a_mais(o_que)) for nome, o_que in (("Buscas", "buscas"), ("Chamadas ao modelo", "modelo"), ("Endereços", "enderecos"))],
            ),
        )
    )


def main() -> None:
    partes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    partes.add_argument("acao", choices=("medir", "relatar"))
    if partes.parse_args().acao == "medir":
        todos = grupos(ultimas(), ler_linhas(PAGINAS_GRAVADAS))
        with ThreadPoolExecutor(len(todos)) as juntos:  # quase todo o tempo é de espera
            linhas = list(juntos.map(os_dois, todos))
        GUARDADO.write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in linhas), "utf-8")
    sys.stdout.write(relatar(ler_linhas(GUARDADO)) + "\n")


if __name__ == "__main__":
    main()
