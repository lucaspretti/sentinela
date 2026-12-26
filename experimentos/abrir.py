"""Abrir várias páginas ao mesmo tempo muda o que o Sentinela lê? E quanto tempo poupa?

    uv run python experimentos/abrir.py medir
    uv run python experimentos/abrir.py relatar

Repete, com as páginas de verdade, a última checagem gravada de cada caso: as mesmas perguntas à busca e os mesmos endereços, na
mesma ordem. Cada caso roda duas vezes no núcleo inteiro, uma abrindo página por página e outra em levas (#99). O modelo e a busca
só repetem o que já tinha sido gravado, então nada gasta cota.

Uma página pode abrir numa vez e falhar na outra, por conta do site. Por isso o resultado guarda o que houve com cada endereço, e
o relatório separa a diferença que vem daí da que viria do jeito de abrir.
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
import sys
import threading
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from medir import medir
from relatar import ler_linhas, tabela

from sentinela.config import Limites
from sentinela.leitura import LeitorSeguro, PaginaRecusada
from sentinela.tipos import Pagina, PaginaDoLink, PedidoDeConclusao, RespostaDaBusca, ResultadoDeBusca, SaidaDoModelo

RESULTADOS = Path(__file__).with_name("resultados")
GUARDADO = RESULTADOS / "abrir.jsonl"
GRAVADAS = ("whatsapp", "whatsapp-depois", "busca-depois", "busca-tempo", "sem-registro-depois", "tabela-sergipe")
FORA = ("avaliacao", "reserva")
UMA, JUNTAS = 1, Limites().paginas_ao_mesmo_tempo
CASOS_JUNTOS = 6  # para caber em poucos minutos


@dataclass
class ModeloQueRepete:
    """Pede as mesmas buscas de antes e nunca conclui nada: aqui só importa o que foi aberto."""

    consultas: Sequence[str]
    alegacao: str
    nome: str = "gravado/repete"
    versao: str = "1"
    custo_maximo: int = 0
    verba: int = 0
    lidos: list[str] = field(default_factory=list)

    def _dizer(self, conteudo: dict) -> SaidaDoModelo:
        return SaidaDoModelo(self.versao, conteudo, tokens=0, custo=0, instrucao="")

    def entender(self, texto: str, paginas: Sequence[PaginaDoLink], referencia: date, falta: object = None) -> SaidaDoModelo:
        return self._dizer({"alegacoes": [{"texto": self.alegacao, "consultas": list(self.consultas[:2])}], "recusa": None})

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        self.lidos = list(dict.fromkeys([*self.lidos, *(t.url for t in pedido.trechos)]))
        return self._dizer(
            {
                "conclusao": "inconclusivo",
                "motivo": "As fontes não tratam do assunto.",
                "trechos": [pedido.trechos[0].numero],
                "limite": "Isto é um ensaio.",
                "novas_consultas": list(self.consultas[2:]),
            }
        )


@dataclass
class BuscaQueRepete:
    feitas: Sequence[dict]
    custo_maximo: int = 0

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca:
        achada = next(b for b in self.feitas if b["consulta"] == consulta)
        return RespostaDaBusca([ResultadoDeBusca(u) for u in achada["enderecos"]], 0)


@dataclass
class LeitorQueCronometra:
    leitor: LeitorSeguro
    lidas: dict[str, dict] = field(default_factory=dict)
    vezes: list[tuple[float, float]] = field(default_factory=list)
    _trava: threading.Lock = field(default_factory=threading.Lock)

    def ler(self, url: str) -> Pagina:
        inicio, deu, pagina = time.monotonic(), "leitura_falhou", None
        try:
            pagina = self.leitor.ler(url)
            deu = "abriu"
            return pagina
        except PaginaRecusada as recusada:
            deu = recusada.motivo
            raise
        finally:
            fim = time.monotonic()
            with self._trava:
                self.lidas[url] = {"deu": deu, "s": round(fim - inicio, 2), "foi_para": pagina.url if pagina and pagina.url != url else None}
                self.vezes.append((inicio, fim))

    @property
    def espera(self) -> float:
        """Segundos em que havia alguma página abrindo. O que abriu junto conta uma vez."""
        total, ate = 0.0, 0.0
        for inicio, fim in sorted(self.vezes):
            total += max(0.0, fim - max(inicio, ate))
            ate = max(ate, fim)
        return round(total, 2)


def ultimas(pasta: Path = RESULTADOS) -> list[dict]:
    """A última checagem gravada de cada caso, com as buscas que ela fez."""
    casos: dict[str, dict] = {}
    for nome in GRAVADAS:
        for li in ler_linhas(pasta / f"{nome}.jsonl"):
            if li.get("buscas") and li["conjunto"] not in FORA:
                casos[li["caso"]] = li
    return [casos[c] for c in sorted(casos)]


def por_alegacao(linhas: Sequence[dict], pasta: Path = RESULTADOS) -> tuple[float, list[tuple[float, float]]]:
    """Quanto dura separar as alegações, e quanto dura checar uma: a busca e o modelo gravados, mais a espera medida em cada jeito."""
    esperas = {li["caso"]: (li["uma"]["espera"], li["juntas"]["espera"]) for li in linhas}
    entender, checar = [], []
    for nome in GRAVADAS:
        for li in ler_linhas(pasta / f"{nome}.jsonl"):
            if not li.get("buscas") or li["caso"] not in esperas or li["conjunto"] in FORA:
                continue
            ms = {e: sum(c["ms"] for c in li["chamadas"] if c["etapa"] == e) / 1000 for e in ("entender", "buscar", "concluir")}
            entender.append(ms["entender"])
            checar.append(tuple(ms["buscar"] + ms["concluir"] + espera for espera in esperas[li["caso"]]))
    return statistics.median(entender), checar


def estimar(entender: float, checar: Sequence[tuple[float, float]]) -> str:
    """Mensagens com mais de uma alegação quase não foram medidas: aqui se somam todas as combinações das que foram."""
    limite, linhas = Limites().segundos_por_mensagem, []
    for quantas in (1, 2, 3):
        somas = [[entender + sum(c) for c in itertools.product([par[jeito] for par in checar], repeat=quantas)] for jeito in (0, 1)]
        meio = [f"{statistics.median(s):.0f}" for s in somas]
        passam = [f"{sum(x > limite for x in s) / len(s):.1%}".replace(".", ",") for s in somas]
        linhas.append((quantas, *meio, *passam))
    return tabela(("Alegações", "Uma de cada vez", "Em levas", f"Passa de {limite} s, uma de cada vez", f"Passa de {limite} s, em levas"), linhas)


def rodar(li: dict, quantas: int, hoje: date) -> dict:
    limites = replace(Limites(), paginas_ao_mesmo_tempo=quantas)
    alegacao = li["checagens"][0]["alegacao"] if li["checagens"] else "O voto é facultativo para maiores de 70 anos."
    modelo = ModeloQueRepete([b["consulta"] for b in li["buscas"]], alegacao)
    leitor = LeitorQueCronometra(LeitorSeguro(limites, hoje=lambda: hoje))
    caso = {"alegacao": alegacao, "data_de_referencia": hoje.isoformat()}
    r = medir(caso, BuscaQueRepete(li["buscas"]), modelo, f"{modelo.nome}@{modelo.versao}", limites, leitor)
    return {"estado": r["estado"], "causa": r["causa"], "espera": leitor.espera, "lidas": leitor.lidas, "usadas": modelo.lidos}


def os_dois(vez: int, li: dict, hoje: date) -> dict:
    """Quem vai primeiro alterna: a segunda visita a um site pode ser mais rápida."""
    ordem = (UMA, JUNTAS) if vez % 2 else (JUNTAS, UMA)
    feitos = {q: rodar(li, q, hoje) for q in ordem}
    return {"caso": li["caso"], "dia": hoje.isoformat(), "primeiro": ordem[0], "uma": feitos[UMA], "juntas": feitos[JUNTAS]}


def mudou_sozinha(li: dict) -> bool:
    """Um endereço que as duas rodadas pediram deu um resultado em cada uma."""
    uma, juntas = li["uma"]["lidas"], li["juntas"]["lidas"]
    return any(uma[u]["deu"] != juntas[u]["deu"] or uma[u]["foi_para"] != juntas[u]["foi_para"] for u in uma.keys() & juntas.keys())


def relatar(linhas: Sequence[dict]) -> str:
    firmes = [li for li in linhas if not mudou_sozinha(li)]
    a_mais = [u for li in firmes for u in li["juntas"]["lidas"].keys() - li["uma"]["lidas"].keys()]
    a_menos = [u for li in firmes for u in li["uma"]["lidas"].keys() - li["juntas"]["lidas"].keys()]

    def tempo(jeito: str, conta: object) -> float:
        return conta([li[jeito]["espera"] for li in linhas])

    def de_90(tempos: Iterable[float]) -> float:
        return statistics.quantiles(tempos, n=10)[-1]

    def linha(nome: str, conta: object) -> tuple:
        antes, depois = tempo("uma", conta), tempo("juntas", conta)
        return nome, f"{antes:.1f}".replace(".", ","), f"{depois:.1f}".replace(".", ","), f"{1 - depois / antes:.0%}"

    entender, checar = por_alegacao(linhas)
    pedidas = sum(len(li["uma"]["lidas"]) for li in linhas)
    iguais = sum(li["uma"]["usadas"] == li["juntas"]["usadas"] for li in firmes)
    return "\n\n".join(
        (
            f"São {len(linhas)} casos e {pedidas} páginas, pedidas uma de cada vez e em levas de até {JUNTAS}. Em {len(linhas) - len(firmes)} casos, "
            f"alguma página deu um resultado em cada rodada, por conta do site ou da rede. A comparação das páginas usa os outros {len(firmes)}.",
            tabela(
                ("Segundos esperando página", "Uma de cada vez", "Em levas", "Queda"),
                [
                    linha("Soma de todos os casos", sum),
                    linha("O caso do meio", statistics.median),
                    linha("90% dos casos até", de_90),
                    linha("O pior", max),
                ],
            ),
            tabela(
                ("O que se conferiu", "Resultado"),
                [
                    ("As mesmas páginas chegaram ao modelo, na mesma ordem", f"{iguais} de {len(firmes)}"),
                    ("Endereços pedidos a mais, em levas", str(len(a_mais))),
                    ("Endereços pedidos a menos, em levas", str(len(a_menos))),
                ],
            ),
            f"Estimativa da mensagem inteira, em segundos, com a busca e o modelo de {len(checar)} checagens gravadas:",
            estimar(entender, checar),
        )
    )


def main() -> None:
    partes = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    partes.add_argument("acao", choices=("medir", "relatar"))
    if partes.parse_args().acao == "medir":
        hoje, casos = date.today(), ultimas()
        with ThreadPoolExecutor(CASOS_JUNTOS) as juntos:
            linhas = list(juntos.map(lambda par: os_dois(*par, hoje), enumerate(casos)))
        GUARDADO.write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in linhas), "utf-8")
    sys.stdout.write(relatar(ler_linhas(GUARDADO)) + "\n")


if __name__ == "__main__":
    main()
