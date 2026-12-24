"""Um modelo local chamado pelo Pi, o cliente de linha de comando que já tem acesso a ele.

O Pi roda sem ferramentas, extensões, habilidades nem arquivos de contexto: o modelo recebe só a
instrução e o pedido. Nenhuma chave passa por aqui.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sentinela import instrucoes
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo

SEM_NADA_MAIS = "--no-session --no-tools --no-extensions --no-skills --no-prompt-templates --no-context-files".split()


class ModeloNaoRespondeu(Exception):
    pass


@dataclass(frozen=True)
class ModeloPi:
    fornecedor: str
    modelo: str
    raciocinio: str = "off"
    prazo: int = 300

    custo_maximo = verba = 0  # roda num computador nosso

    @property
    def nome(self) -> str:
        return self.fornecedor

    def entender(self, texto: str, paginas: Sequence[str], referencia: date) -> SaidaDoModelo:
        return self._pedir(instrucoes.ENTENDER, instrucoes.pedir_entendimento(texto, paginas, referencia))

    def concluir(self, pedido: PedidoDeConclusao) -> SaidaDoModelo:
        return self._pedir(instrucoes.CONCLUIR, instrucoes.pedir_conclusao(pedido))

    def _pedir(self, sistema: str, pedido: str) -> SaidaDoModelo:
        with tempfile.TemporaryDirectory(prefix="vazia-") as vazia:
            processo = subprocess.run(
                ["pi", "--print", "--mode", "json", *SEM_NADA_MAIS]
                + ["--model", f"{self.fornecedor}/{self.modelo}", "--thinking", self.raciocinio]
                + ["--system-prompt", sistema],
                input=pedido.encode(),
                capture_output=True,
                timeout=self.prazo,
                cwd=vazia,
                check=False,
            )
        return self._interpretar(processo.stdout)

    def _interpretar(self, saida: bytes) -> SaidaDoModelo:
        eventos = [json.loads(li) for li in saida.splitlines() if li.startswith(b"{")]
        respostas = [
            e["message"]
            for e in eventos
            if e.get("type") == "message_end" and e["message"].get("role") == "assistant"
        ]
        if not respostas or respostas[-1].get("stopReason") != "stop":
            raise ModeloNaoRespondeu
        resposta = respostas[-1]
        texto = "".join(p["text"] for p in resposta["content"] if p["type"] == "text")
        return SaidaDoModelo(
            versao=f"{resposta['model']}:{self.raciocinio}",
            conteudo=instrucoes.ler_json(texto),
            tokens=resposta["usage"]["totalTokens"],
            custo=0,
            instrucao=instrucoes.VERSAO,
        )
