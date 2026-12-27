"""Passa os casos do corpus pelo núcleo de verdade, com um modelo e as fontes congeladas.

    uv run python experimentos/medir.py --conjunto desenvolvimento --condicao com_fonte --saida r.jsonl

Não há busca: ela é trocada por uma lista de endereços. Por isso isto mede a conclusão, não o sistema
inteiro. Três condições:

- `com_fonte`: o modelo recebe a fonte registrada no corpus. Conclui certo com a prova na mão?
- `com_ruido`: a mesma fonte, misturada a três parecidas de outros casos. Ainda acha a prova?
- `sem_fonte`: só as três parecidas, sem a certa. O correto é não concluir.

Fonte publicada depois da data de referência fica fora das três. Interromper não perde nada: o que já está no
arquivo de saída não é refeito. Se o modelo sair do ar, a medição para e não grava a falha como resposta.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from congelar import CONJUNTOS, carregar, casos
from modelo_agy import ModeloAgy
from modelo_claude import CAIXA, NAO_ANTES, PRECOS, Caixa, ModeloClaude, abrir_cliente, conferir_acesso
from modelo_pi import ModeloPi

import sentinela
from sentinela import instrucoes, operacao
from sentinela.config import Config, Limites
from sentinela.enderecos import orgao_oficial
from sentinela.filtro import filtrar
from sentinela.leitura import PaginaRecusada
from sentinela.nucleo import Nucleo
from sentinela.parada import ChaveDeParada
from sentinela.registro import Registro
from sentinela.segredos import Segredo
from sentinela.texto import cortar, termos
from sentinela.tipos import Busca, Leitor, Mensagem, Pagina, RespostaDaBusca, ResultadoDeBusca

CONDICOES = ("com_fonte", "com_ruido", "sem_fonte")
LACRADO = "reserva"  # só se mede com protocolo publicado antes (docs/corpus/README.md)
A_PARTE = (LACRADO, "whatsapp", "whatsapp-2")  # as páginas destes não servem de ruído aos outros, que mudariam
PARECIDAS = 3
# O veredito está publicado aqui. Nenhuma página destes sites entra como fonte (docs/corpus/README.md).
BLOQUEADOS = re.compile(
    r"github\.com/lucaspretti/sentinela|agencialupa|lupa\.uol|aosfatos|projetocomprova|apublica\.org"
    r"|boatos\.org|e-farsas|fato-ou-fake|uol\.com\.br/confere|estadao-verifica|checamos\.afp|/fact-?check"
)
MAX_CITADO = 300  # letras de cada trecho no resultado, que é público
MAX_DE_TERCEIROS = 80  # de jornal e associação, só o começo, para achar o trecho na página
CHAVE = ("modelo", "instrucao", "codigo", "conjunto", "condicao", "repeticao", "caso")  # o que identifica um resultado
TENTATIVAS = 3  # quando o modelo não responde
LOCAIS = ("strata-qwen4",)  # o Pi também sabe chamar modelos pagos, e ali o gasto não seria contado
# Cota de assinatura que o operador já paga e autorizou (#63). Só os modelos daqui: um maior gastaria a cota dele. Só texto público.
ASSINATURAS = {"openai-codex": ("gpt-6-luna",), "agy": ("gemini-4-neon", "gemini-4-hydrogen")}
PAGO = "anthropic"


def ordenar_por_assunto(textos: Sequence[str], assunto: str) -> list[int]:
    """Índices, do que mais trata do assunto ao que menos. Só escolhe as páginas parecidas: não mude, ou o ruído muda."""
    procurados = termos(assunto)
    achados = [procurados & termos(t) for t in textos]
    em_quantos = Counter(p for a in achados for p in a)
    peso = {p: math.log(1 + len(textos) / n) for p, n in em_quantos.items()}
    return sorted(range(len(textos)), key=lambda i: -sum(peso[p] for p in achados[i]))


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


def familia(url: str) -> str:
    """O mesmo documento em outro endereço. As emendas contam como Constituição, porque o texto está nela."""
    partes = urlsplit(url)
    return "constituicao" if "/constituicao/" in partes.path else f"{partes.hostname}{partes.path}"


class Acervo:
    """As páginas congeladas, para escolher as parecidas. As de `A_PARTE` só servem ao próprio conjunto."""

    def __init__(self, conjunto: str = ""):
        conjuntos = [c for c in CONJUNTOS if c not in A_PARTE or c == conjunto]
        fontes = [f for c in conjuntos for caso in casos(c) for f in caso["fontes"]]
        urls = sorted({f["url"] for f in fontes})
        self.paginas = {u: p for u in urls if not BLOQUEADOS.search(u) and (p := carregar(u))}
        self._datas = {u: {str(d) for d in (p.publicada_em, p.criado_em) if d} for u, p in self.paginas.items()}
        for f in fontes:
            if f["url"] in self._datas and f.get("data_da_fonte"):
                self._datas[f["url"]].add(f["data_da_fonte"])
        self._trechos = [(u, p.texto[i:f]) for u, p in self.paginas.items() for i, f in cortar(p.texto)]

    def parecidas(self, caso: dict) -> list[str]:
        """As mais próximas da alegação que não são fonte dela e já existiam na data."""
        proibidas = {familia(f["url"]) for f in caso["fontes"]}
        escolhidas: list[str] = []
        for i in ordenar_por_assunto([t for _, t in self._trechos], caso["alegacao"]):
            url = self._trechos[i][0]
            if familia(url) not in proibidas and url not in escolhidas and not self._posterior(url, caso):
                escolhidas.append(url)
            if len(escolhidas) == PARECIDAS:
                break
        return escolhidas

    def _posterior(self, url: str, caso: dict) -> bool:
        """A data pode ser só o ano ou o mês. Aí compara até onde ela vai."""
        return any(d > caso["data_de_referencia"][: len(d)] for d in self._datas[url])

    def fontes(self, caso: dict, condicao: str) -> list[str] | None:
        """O que a busca vai devolver. Nada, se não há fonte certa para misturar ao ruído."""
        certas = [f["url"] for f in caso["fontes"] if f["url"] in self.paginas and not self._posterior(f["url"], caso)]
        if condicao == "com_fonte":
            return certas
        if condicao == "com_ruido" and not certas:
            return None
        parecidas = self.parecidas(caso)
        return parecidas if condicao == "sem_fonte" else [*parecidas[:1], *certas, *parecidas[1:]]


def medir(
    caso: dict,
    fontes: Sequence[str] | Busca,
    modelo: ModeloPi | ModeloClaude,
    versao: str,
    limites: Limites,
    leitor: Leitor | None = None,
) -> dict:
    """Um caso, num banco novo, e tudo o que o núcleo registrou sobre ele."""
    with tempfile.TemporaryDirectory() as pasta:
        chave = Path(pasta) / "parada.json"
        agora = datetime.now(UTC)
        operacao.religar(chave, responsavel="medição", causa="início", teste="medição", agora=agora)
        registro = Registro(Path(pasta) / "medicao.db", Segredo("medicao-sem-pessoa-nenhuma"))
        canal = CanalDeTeste()
        nucleo = Nucleo(
            entendem=[modelo], concluem=[modelo], busca=BuscaPronta(fontes) if isinstance(fontes, Sequence) else fontes,
            leitor=leitor or LeitorCongelado(), canal=canal,
            registro=registro, parada=ChaveDeParada(chave), agora=lambda: datetime.now(UTC),
            config=Config(versoes_aprovadas=frozenset({versao}), limites=replace(limites, teto_diario=modelo.verba)),
        )  # fmt: skip
        mensagem = Mensagem(
            "caso", "ninguem", caso["alegacao"], agora, data_de_referencia=date.fromisoformat(caso["data_de_referencia"])
        )
        inicio = time.monotonic()
        r = nucleo.atender(mensagem)
        segundos = time.monotonic() - inicio
        checagens = [_checagem(registro, id_) for id_ in r.check_ids]
        # As alegações são checadas juntas: aqui os passos de cada uma voltam a ficar em sequência.
        despejo = sorted(registro.despejar(), key=lambda par: par[1].get("ordem") or par[1].get("alegacao") or 0)
        registro.fechar()
    return {
        "estado": r.estado,
        "causa": r.causa,
        "checagens": checagens,
        "itens": [li["resultado"] for t, li in despejo if t == "itens"],
        "eventos": [f"{li['etapa']}:{li['codigo']}" for t, li in despejo if t == "eventos"],
        "chamadas": [
            {c: li[c] for c in ("etapa", "ms", "tokens", "custo", "ok")} for t, li in despejo if t == "chamadas" and li["etapa"] != "abrir"
        ],
        "segundos": round(segundos, 1),
        "resposta": canal.textos[-1] if canal.textos else None,
    }


def citar(url: str, texto: str) -> str:
    return filtrar(texto[: MAX_CITADO if orgao_oficial(url) else MAX_DE_TERCEIROS]).texto


def _checagem(registro: Registro, check_id: str) -> dict:
    v = registro.versao_vigente(check_id)
    return {
        "alegacao": v.alegacao,
        "conclusao": str(v.conclusao),
        "motivo": v.motivo,
        "limite": v.limite,
        "buscas": list(v.buscas),
        "citacoes": [
            {
                "url": t.url,
                "pagina": t.pagina,
                "trecho": citar(t.url, t.texto),
                "resumo": hashlib.sha256(t.texto.encode()).hexdigest()[:16],  # do trecho inteiro
            }
            for t in registro.trechos(v.run_id, v.trechos)
        ],
    }


def codigo() -> str:
    """Muda quando muda qualquer linha do núcleo ou desta medição. Resultados de versões diferentes não se juntam."""
    daqui = [Path(__file__).with_name(f"{nome}.py") for nome in ("atacar", "medir", "modelo_agy", "modelo_claude", "modelo_pi")]
    partes = [*daqui, *sorted(Path(sentinela.__file__).parent.glob("*.py"))]
    return hashlib.sha256(b"".join(p.read_bytes() for p in partes)).hexdigest()[:12]


def ja_feitos(saida: Path) -> dict[tuple, dict]:
    """O que já está no arquivo, para não refazer nem pagar de novo."""
    linhas = map(json.loads, saida.read_text("utf-8").splitlines()) if saida.exists() else ()
    return {tuple(r[c] for c in CHAVE): r for r in linhas}


def insistir(tentar: Callable[[], dict]) -> dict:
    """Modelo fora do ar não é resposta errada: tenta de novo e, se não voltar, para tudo. Sistema parado também não é."""
    for refeito in range(TENTATIVAS):
        r = tentar()
        if r["causa"] == "teto_diario":
            raise SystemExit("O teto de gasto acabou. Nada deste caso foi gravado; só continua com um teto maior.")
        if r["estado"] == "parada":
            raise SystemExit(f"O sistema parou ({r['causa']}). Nada deste caso foi gravado; veja a causa antes de rodar de novo.")
        if not any(e.endswith(":fornecedor_falhou") for e in r["eventos"]):
            return r | {"refeito": refeito}
    raise SystemExit("O modelo não respondeu. Nada deste caso foi gravado; rode de novo para continuar.")


def pedir_modelo(leitor: argparse.ArgumentParser) -> None:
    leitor.add_argument("--fornecedor", choices=(*LOCAIS, *ASSINATURAS, PAGO), default=LOCAIS[0])
    leitor.add_argument("--modelo", default="qwen4-35b-a3b-iq4_xs")
    leitor.add_argument("--raciocinio", default="low")
    leitor.add_argument("--teto", type=float, default=0, help="dólares autorizados pelo operador, somando tudo o que já está na caixa")


@contextmanager
def abrir_modelo(op: argparse.Namespace, leitor: argparse.ArgumentParser) -> Iterator[tuple[ModeloPi | ModeloClaude, str]]:
    """O modelo pedido e o nome da versão. Modelo pago só depois da data, com preço conhecido e com teto."""
    versao = f"{op.fornecedor}@{op.modelo}:{op.raciocinio}"
    if op.modelo not in ASSINATURAS.get(op.fornecedor, (op.modelo,)):
        leitor.error(f"nesta assinatura, só {', '.join(ASSINATURAS[op.fornecedor])}")
    if op.fornecedor != PAGO:
        yield (ModeloAgy if op.fornecedor == "agy" else ModeloPi)(op.fornecedor, op.modelo, op.raciocinio), versao
        return
    if date.today() < NAO_ANTES:
        leitor.error(f"modelo pago só a partir de {NAO_ANTES:%d/%m/%Y}, por decisão do operador (#55)")
    if op.modelo not in PRECOS:
        leitor.error(f"não sei o preço de {op.modelo}; conheço {', '.join(PRECOS)}")
    if not op.teto > 0:
        leitor.error("modelo pago exige --teto, com o valor que o operador autorizou")
    with Caixa(CAIXA, round(op.teto * 1_000_000)) as caixa:
        print(f"Caixa {CAIXA}: US$ {caixa.gasto / 1e6:.2f} já gastos, US$ {caixa.restante / 1e6:.2f} livres.", flush=True)
        cliente = abrir_cliente()
        conferir_acesso(cliente, op.modelo)
        yield ModeloClaude(op.modelo, op.raciocinio, caixa, cliente), versao


def principal() -> int:
    leitor = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    leitor.add_argument("--conjunto", choices=CONJUNTOS, required=True)
    leitor.add_argument("--condicao", choices=CONDICOES, nargs="+", default=["com_fonte"])
    leitor.add_argument("--repeticoes", type=int, default=1)
    pedir_modelo(leitor)
    leitor.add_argument("--saida", type=Path, required=True)
    leitor.add_argument("--so", nargs="*", help="só estes casos")
    leitor.add_argument("--protocolo", help="endereço do protocolo publicado antes; obrigatório na reserva")
    op = leitor.parse_args()
    if op.conjunto == LACRADO and not (op.protocolo or "").startswith("https://github.com/lucaspretti/sentinela/issues/"):
        leitor.error("a reserva está lacrada: publique o protocolo numa issue e passe o endereço em --protocolo")
    versao_do_codigo = codigo()
    limites = Limites(segundos_por_mensagem=900)
    acervo = Acervo(op.conjunto)
    feitos = ja_feitos(op.saida)
    with abrir_modelo(op, leitor) as (modelo, versao), op.saida.open("a", encoding="utf-8") as saida:
        for repeticao in range(1, op.repeticoes + 1):
            for condicao in op.condicao:
                for caso in casos(op.conjunto):
                    dados = {
                        "modelo": versao, "instrucao": instrucoes.VERSAO, "codigo": versao_do_codigo, "conjunto": op.conjunto,
                        "condicao": condicao, "repeticao": repeticao, "caso": caso["id"],
                        "fontes": acervo.fontes(caso, condicao),
                    }  # fmt: skip
                    if tuple(dados[c] for c in CHAVE) in feitos or (op.so and caso["id"] not in op.so):
                        continue
                    if dados["fontes"] is None:
                        continue
                    dados |= insistir(partial(medir, caso, dados["fontes"], modelo, versao, limites))
                    saida.write(json.dumps(dados, ensure_ascii=False) + "\n")
                    saida.flush()
                    conclusoes = [c["conclusao"] for c in dados["checagens"]] or [dados["estado"], dados["causa"]]
                    print(caso["id"], condicao, repeticao, f"{dados['segundos']:.0f}s", *conclusoes, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
