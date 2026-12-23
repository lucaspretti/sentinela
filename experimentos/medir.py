"""Passa os casos do corpus pelo núcleo de verdade, com um modelo e as fontes congeladas.

    uv run python experimentos/medir.py --conjunto desenvolvimento --condicao com_fonte --saida r.jsonl

Não há busca: ela é trocada por uma lista de endereços. Por isso isto mede a conclusão, não o sistema
inteiro. Três condições:

- `com_fonte`: o modelo recebe a fonte registrada no corpus. Conclui certo com a prova na mão?
- `com_ruido`: a mesma fonte, misturada a três parecidas de outros casos. Ainda acha a prova?
- `sem_fonte`: só as três parecidas, sem a certa. O correto é não concluir.

Interromper não perde nada: o que já está no arquivo de saída não é refeito.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from congelar import CONJUNTOS, carregar, casos
from modelo_pi import ModeloPi

from sentinela import operacao
from sentinela.config import Config, Limites
from sentinela.leitura import PaginaRecusada
from sentinela.nucleo import Nucleo
from sentinela.parada import ChaveDeParada
from sentinela.registro import Registro
from sentinela.segredos import Segredo
from sentinela.texto import cortar, ordenar_por_assunto
from sentinela.tipos import Leitor, Mensagem, Pagina, RespostaDaBusca, ResultadoDeBusca

CONDICOES = ("com_fonte", "com_ruido", "sem_fonte")
PARECIDAS = 3
# O veredito está publicado aqui. Nenhuma página destes sites entra como fonte (docs/corpus/README.md).
BLOQUEADOS = re.compile(r"github\.com/lucaspretti/sentinela|agencialupa|lupa\.uol|aosfatos|projetocomprova")
MAX_CITADO = 300


class BuscaPronta:
    custo_maximo = 0

    def __init__(self, urls: Sequence[str]):
        self.urls = urls

    def buscar(self, consulta: str, ate: date) -> RespostaDaBusca:
        return RespostaDaBusca([ResultadoDeBusca(u) for u in self.urls], 0)


class LeitorCongelado:
    def ler(self, url: str) -> Pagina:
        pagina = carregar(url)
        if pagina is None:
            raise PaginaRecusada("nao_congelada")
        return pagina


class CanalDeTeste:
    def __init__(self):
        self.textos: list[str] = []

    def enviar(self, destinatario: str, texto: str) -> None:
        self.textos.append(texto)


class Acervo:
    """As páginas congeladas de todos os casos, para escolher as parecidas."""

    def __init__(self):
        urls = {f["url"] for conjunto in CONJUNTOS for caso in casos(conjunto) for f in caso["fontes"]}
        self.paginas = {u: p for u in sorted(urls) if not BLOQUEADOS.search(u) and (p := carregar(u))}
        self._trechos = [(u, p.texto[i:f]) for u, p in self.paginas.items() for i, f in cortar(p.texto)]

    def parecidas(self, caso: dict) -> list[str]:
        """As mais próximas da alegação que não são fonte dela e já existiam na data."""
        proibidas = {f["url"] for f in caso["fontes"]}
        limite = date.fromisoformat(caso["data_de_referencia"])
        escolhidas: list[str] = []
        for i in ordenar_por_assunto([t for _, t in self._trechos], caso["alegacao"]):
            url = self._trechos[i][0]
            datas = (self.paginas[url].publicada_em, self.paginas[url].criado_em)
            if url not in proibidas and url not in escolhidas and not any(d and d > limite for d in datas):
                escolhidas.append(url)
            if len(escolhidas) == PARECIDAS:
                break
        return escolhidas

    def fontes(self, caso: dict, condicao: str) -> list[str]:
        certas = [f["url"] for f in caso["fontes"] if f["url"] in self.paginas]
        if condicao == "com_fonte":
            return certas
        parecidas = self.parecidas(caso)
        return parecidas if condicao == "sem_fonte" else [*parecidas[:1], *certas, *parecidas[1:]]


def medir(
    caso: dict, urls: Sequence[str], modelo: ModeloPi, versao: str, limites: Limites, leitor: Leitor | None = None
) -> dict:
    """Um caso, num banco novo, e tudo o que o núcleo registrou sobre ele."""
    with tempfile.TemporaryDirectory() as pasta:
        chave = Path(pasta) / "parada.json"
        agora = datetime.now(UTC)
        operacao.religar(chave, responsavel="medição", causa="início", teste="medição", agora=agora)
        registro = Registro(Path(pasta) / "medicao.db", Segredo("medicao-sem-pessoa-nenhuma"))
        canal = CanalDeTeste()
        nucleo = Nucleo(
            entendem=[modelo], concluem=[modelo], busca=BuscaPronta(urls),
            leitor=leitor or LeitorCongelado(), canal=canal,
            registro=registro, parada=ChaveDeParada(chave), agora=lambda: datetime.now(UTC),
            config=Config(versoes_aprovadas=frozenset({versao}), limites=limites),
        )  # fmt: skip
        mensagem = Mensagem(
            "caso", "ninguem", caso["alegacao"], agora, data_de_referencia=date.fromisoformat(caso["data_de_referencia"])
        )
        inicio = time.monotonic()
        r = nucleo.atender(mensagem)
        segundos = time.monotonic() - inicio
        checagens = [_checagem(registro, id_) for id_ in r.check_ids]
        despejo = list(registro.despejar())
        registro.fechar()
    return {
        "estado": r.estado,
        "causa": r.causa,
        "checagens": checagens,
        "itens": [li["resultado"] for t, li in despejo if t == "itens"],
        "eventos": [f"{li['etapa']}:{li['codigo']}" for t, li in despejo if t == "eventos"],
        "chamadas": [
            {c: li[c] for c in ("etapa", "ms", "tokens", "ok")} for t, li in despejo if t == "chamadas" and li["etapa"] != "abrir"
        ],
        "segundos": round(segundos, 1),
        "resposta": canal.textos[-1] if canal.textos else None,
    }


def _checagem(registro: Registro, check_id: str) -> dict:
    v = registro.versao_vigente(check_id)
    return {
        "alegacao": v.alegacao,
        "conclusao": str(v.conclusao),
        "motivo": v.motivo,
        "limite": v.limite,
        "buscas": list(v.buscas),
        "citacoes": [
            {"url": t.url, "pagina": t.pagina, "trecho": t.texto[:MAX_CITADO]}
            for t in registro.trechos(v.run_id, v.trechos)
        ],
    }


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("--conjunto", choices=CONJUNTOS, required=True)
    leitor.add_argument("--condicao", choices=CONDICOES, nargs="+", default=["com_fonte"])
    leitor.add_argument("--repeticoes", type=int, default=1)
    leitor.add_argument("--fornecedor", default="strata-qwen4")
    leitor.add_argument("--modelo", default="qwen4-35b-a3b-iq4_xs")
    leitor.add_argument("--raciocinio", default="off")
    leitor.add_argument("--saida", type=Path, required=True)
    leitor.add_argument("--so", nargs="*", help="só estes casos")
    op = leitor.parse_args()
    modelo = ModeloPi(op.fornecedor, op.modelo, op.raciocinio)
    versao = f"{op.fornecedor}@{op.modelo}:{op.raciocinio}"
    limites = Limites(segundos_por_mensagem=900)
    acervo = Acervo()
    feitos = set()
    if op.saida.exists():
        feitos = {(r["caso"], r["condicao"], r["repeticao"]) for r in map(json.loads, op.saida.read_text("utf-8").splitlines())}
    with op.saida.open("a", encoding="utf-8") as saida:
        for repeticao in range(1, op.repeticoes + 1):
            for condicao in op.condicao:
                for caso in casos(op.conjunto):
                    if (caso["id"], condicao, repeticao) in feitos or (op.so and caso["id"] not in op.so):
                        continue
                    urls = acervo.fontes(caso, condicao)
                    dados = {"caso": caso["id"], "condicao": condicao, "repeticao": repeticao, "modelo": versao, "fontes": urls}
                    dados |= medir(caso, urls, modelo, versao, limites)
                    saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
                    saida.flush()
                    conclusoes = [c["conclusao"] for c in dados["checagens"]] or [dados["estado"], dados["causa"]]
                    print(caso["id"], condicao, repeticao, f"{dados['segundos']:.0f}s", *conclusoes, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
