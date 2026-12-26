"""Um modelo pago, chamado pela biblioteca oficial do fornecedor, com um teto que o programa obedece.

A credencial nunca passa por aqui: a biblioteca a acha sozinha, no login que o operador fez na máquina.
O plano da medição está na #55. A biblioteca fica num grupo à parte:

    uv run --group medicao python experimentos/medir.py --fornecedor anthropic --modelo claude-haiku-5-5 --teto 2 ...
"""

from __future__ import annotations

import fcntl
import json
import os
import threading
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sentinela import instrucoes
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo

NAO_ANTES = date(2027, 1, 16)  # decisão do operador em 24/12/2026 (#55); mudar é com ele
# Centavos de dólar por milhão de tokens, entrada e saída, lidos em 24/12/2026. Reconferir no dia:
# https://platform.claude.com/docs/en/about-claude/pricing
PRECOS = {"claude-haiku-5-5": (10, 50), "claude-sonnet-5-6": (200, 1_000)}
# Um token tem pelo menos um byte, então o limite em bytes é um limite em tokens. Acima de 100 mil o Haiku muda de preço.
BYTES_POR_PEDIDO = 90_000
TOKENS_DE_ENTRADA = BYTES_POR_PEDIDO + 1_000  # com folga para o que o fornecedor põe em volta
TOKENS_DE_SAIDA = 8_000  # com o raciocínio
RECUSADO_NA_PORTA = (429, 529)  # pedidos demais ou serviço cheio: nada foi processado, e pode tentar de novo
NAO_ADIANTA_INSISTIR = (400, 401, 403, 404, 413)  # pedido errado, login ou modelo: a resposta seria a mesma
ESPERAS = (5, 20, 60)  # segundos
# Um lugar só por computador, fora de qualquer clone: dentro de um, o teto recomeçaria do zero no clone seguinte.
CAIXA = Path.home() / ".sentinela" / "caixa.jsonl"


class SemVerba(Exception):
    pass


class PedidoGrande(Exception):
    pass


def custo(modelo: str, entrada: int, saida: int) -> int:
    """Em microdólares, arredondado para cima."""
    por_entrada, por_saida = PRECOS[modelo]
    return -(-(entrada * por_entrada + saida * por_saida) // 100)


class Caixa:
    """Tudo o que já se gastou, num arquivo que só cresce.

    Cada chamada anota o pior caso antes de sair e o valor real depois. Se o programa cair no meio, ou se ninguém
    souber se a chamada foi cobrada, vale o pior caso. Dois programas não usam a mesma caixa ao mesmo tempo, e as
    chamadas de um mesmo programa reservam uma de cada vez (#102).
    """

    def __init__(self, arquivo: Path, teto: int):
        self.teto = teto  # microdólares, somando tudo o que está no arquivo
        self._fila = threading.Lock()
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        self._arquivo = arquivo.open("a+", encoding="utf-8")
        fcntl.flock(self._arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._arquivo.seek(0)
        self._contas = {linha["chamada"]: linha["microdolares"] for linha in map(json.loads, self._arquivo)}

    def __enter__(self) -> Caixa:
        return self

    def __exit__(self, *_: object) -> None:
        self._arquivo.close()

    @property
    def gasto(self) -> int:
        return sum(self._contas.values())

    @property
    def restante(self) -> int:
        return max(0, self.teto - self.gasto)

    def reservar(self, valor: int) -> int:
        with self._fila:
            if valor > self.restante:
                raise SemVerba
            chamada = len(self._contas) + 1
            self._anotar(chamada, valor, situacao="reservado")
            return chamada

    def acertar(self, chamada: int, valor: int, **detalhes: object) -> None:
        with self._fila:
            self._anotar(chamada, valor, situacao="pago", **detalhes)

    def _anotar(self, chamada: int, valor: int, **detalhes: object) -> None:
        self._arquivo.write(json.dumps({"chamada": chamada, "microdolares": valor} | detalhes) + "\n")
        self._arquivo.flush()
        os.fsync(self._arquivo.fileno())
        self._contas[chamada] = valor


def abrir_cliente() -> object:
    import anthropic  # só existe no grupo `medicao`

    # Sem nova tentativa automática: cada pedido que sai precisa de uma reserva na caixa.
    return anthropic.Anthropic(max_retries=0, timeout=300)


def conferir_acesso(cliente: object, modelo: str) -> None:
    """Login e nome do modelo, conferidos antes de reservar qualquer valor. Contar tokens é de graça:
    https://platform.claude.com/docs/en/build-with-claude/token-counting#pricing-and-rate-limits"""
    try:
        cliente.messages.count_tokens(model=modelo, messages=[{"role": "user", "content": "oi"}])
    except Exception as erro:
        raise SystemExit(f"Sem acesso ao modelo pago ({_resumo(erro)}). Nada foi gasto.") from None


def _resumo(erro: Exception) -> str:
    """Só o tipo e o código: o texto do erro pode repetir o pedido."""
    return f"{type(erro).__name__}, código {getattr(erro, 'status_code', None)}"


@dataclass(frozen=True)
class ModeloClaude:
    modelo: str
    raciocinio: str
    caixa: Caixa
    cliente: object

    nome = "anthropic"

    @property
    def custo_maximo(self) -> int:
        return custo(self.modelo, TOKENS_DE_ENTRADA, TOKENS_DE_SAIDA)

    @property
    def verba(self) -> int:
        return self.caixa.restante

    def entender(self, *entrada: object) -> SaidaDoModelo:
        return self.pedir(instrucoes.ENTENDER, instrucoes.pedir_entendimento(*entrada))

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        return self.pedir(instrucoes.CONCLUIR, instrucoes.pedir_conclusao(pedido))

    def pedir(self, sistema: str, pedido: str) -> SaidaDoModelo:
        if len((sistema + pedido).encode()) > BYTES_POR_PEDIDO:
            raise PedidoGrande
        chamada = self.caixa.reservar(self.custo_maximo)
        resposta = self._enviar(sistema, pedido)
        uso = resposta.usage
        entrada = uso.input_tokens + (uso.cache_creation_input_tokens or 0) + (uso.cache_read_input_tokens or 0)
        pago = custo(self.modelo, entrada, uso.output_tokens)
        self.caixa.acertar(chamada, pago, entrada=entrada, saida=uso.output_tokens, parou=resposta.stop_reason)
        # Recusa ou resposta cortada não vale nem em parte. Vazia, ela sai como formato inválido e conta como silêncio.
        inteira = resposta.stop_reason == "end_turn"
        texto = "".join(b.text for b in resposta.content if b.type == "text") if inteira else ""
        return SaidaDoModelo(
            versao=f"{resposta.model}:{self.raciocinio}",
            conteudo=instrucoes.ler_json(texto),
            tokens=entrada + uso.output_tokens,
            custo=pago,
            instrucao=instrucoes.VERSAO,
        )

    def _enviar(self, sistema: str, pedido: str) -> object:
        for espera in (*ESPERAS, None):
            try:
                return self.cliente.messages.create(
                    model=self.modelo,
                    max_tokens=TOKENS_DE_SAIDA,
                    system=sistema,
                    messages=[{"role": "user", "content": pedido}],
                    output_config={"effort": self.raciocinio},
                )
            except Exception as erro:
                codigo = getattr(erro, "status_code", None)
                if codigo in NAO_ADIANTA_INSISTIR:
                    raise SystemExit(f"O fornecedor recusou o pedido ({_resumo(erro)}). Nada deste caso foi gravado.") from None
                if espera is None or codigo not in RECUSADO_NA_PORTA:
                    raise  # a reserva fica: pode ter sido cobrado
                time.sleep(espera)
        raise AssertionError
