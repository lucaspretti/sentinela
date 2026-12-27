"""O Gemini, pela assinatura do Google, com o `agy`. Só para experiência e só com texto público: o Google pode guardar o que recebe.

O `agy` é um agente, com ferramentas próprias, e o pedido leva texto de desconhecido. Por isso ele roda numa pasta vazia, em modo
restrito, e a resposta é recusada se ele usar uma ferramenta que não foi pedida.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from modelo_pi import ModeloNaoRespondeu, ModeloPi

from sentinela import instrucoes
from sentinela.tipos import SaidaDoModelo

# O que o `agy` manda por conta própria em cada chamada, num pedido de 34 letras: 13.037 tokens no Neon e 13.750 no Hydrogen, em 27/12/2026.
# Não é do Sentinela. Se contasse no limite dele, a resposta recusada nunca teria a segunda chance que tem no produto.
PESO_DO_AGY = {"gemini-4-neon": 13_000, "gemini-4-hydrogen": 13_700}
PESO_DOS_OUTROS = 13_000  # não medido
USOS: list[dict] = []  # a entrada e a saída de cada chamada, para a conta de `gasto.py`


def chamar(pedido: str, modelo: str, prazo: int, ferramentas: Collection[str] = ()) -> tuple[object, int]:
    """O JSON que ele respondeu e quantos tokens usou."""
    with tempfile.TemporaryDirectory(prefix="vazia-") as vazia:
        processo = subprocess.run(
            ["agy", "--print", pedido, "--model", modelo, "--output-format", "stream-json", "--disable-slash-commands", "--sandbox"]
            + ["--settings", '{"toolPermission": "strict"}', "--print-timeout", f"{prazo}s"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=prazo + 30, cwd=vazia, check=False,
        )  # fmt: skip
    eventos = [json.loads(li) for li in processo.stdout.splitlines() if li.startswith(b"{")]
    if [e["init"].get("model") for e in eventos if e.get("event") == "init"] != [modelo]:
        raise ModeloNaoRespondeu("outro modelo")  # sem este cuidado, o padrão do `agy` responde no lugar do pedido
    passos = [e["step_update"] for e in eventos if e.get("event") == "step_update"]
    outras = {str(p.get("tool_name")) for p in passos if p.get("step_type") == "tool"} - set(ferramentas)
    if outras:
        raise ModeloNaoRespondeu(f"usou {', '.join(sorted(outras))}")
    fim = next((e["result"] for e in reversed(eventos) if e.get("event") == "result"), None)
    if not fim or fim.get("status") != "SUCCESS":
        raise ModeloNaoRespondeu("não terminou")
    texto = re.sub(r"^```(?:json)?|```$", "", fim["response"].strip(), flags=re.M)
    uso = fim.get("usage") or {}
    # O que o Google já tinha guardado do pedido vem em separado. No produto, conta como entrada comum: não se sabe se haveria desconto.
    entrada = uso.get("input_tokens", 0) + uso.get("cache_read_tokens", 0)
    USOS.append({"modelo": modelo, "entrada": entrada, "saida": uso.get("output_tokens", 0)})
    return instrucoes.ler_json(texto), uso.get("total_tokens", 0)


@dataclass(frozen=True)
class ModeloAgy(ModeloPi):
    """O mesmo trabalho do `ModeloPi`. O `agy` não tem lugar separado para a instrução: ela vai antes do pedido."""

    def pedir(self, sistema: str, pedido: str, imagem: Path | None = None) -> SaidaDoModelo:
        if imagem:
            raise ModeloNaoRespondeu("só texto")
        nome = f"{self.modelo}-{self.raciocinio}"
        conteudo, tokens = chamar(f"{sistema}\n\n{pedido}", nome, self.prazo)
        return SaidaDoModelo(versao=f"{self.modelo}:{self.raciocinio}", conteudo=conteudo, tokens=max(0, tokens - PESO_DO_AGY.get(self.modelo, PESO_DOS_OUTROS)), custo=0, instrucao=instrucoes.VERSAO)
