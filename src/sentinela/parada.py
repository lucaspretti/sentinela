"""A chave de parada. Ler antes de cada envio; se não der para ler, está parado.

O núcleo recebe esta classe, que só sabe ler e parar. Ligar de novo fica em `operacao.py`,
que exige uma pessoa no terminal.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import IntEnum
from pathlib import Path

from .enderecos import host_de


class Nivel(IntEnum):
    """Os níveis de docs/seguranca-e-privacidade.md, seção 7, que valem para o sistema todo.

    O nível 1 (uma checagem) fica no banco, como "em revisão". O 2 (uma fonte) é a lista
    `fontes_suspensas`.
    """

    LIGADO = 0
    RESPOSTAS = 3  # nenhuma checagem nova; quem escreve recebe o texto de pausa
    TUDO = 4  # nada é enviado, nem a pausa


@dataclass(frozen=True)
class Estado:
    nivel: Nivel
    causa: str = ""
    fontes_suspensas: frozenset[str] = frozenset()

    def suspensa(self, host: str) -> bool:
        """Vale para os subdomínios e para o mesmo endereço sem o "www."."""
        return any(
            host in (suspenso, suspenso.removeprefix("www.")) or host.endswith(f".{suspenso}")
            for suspenso in self.fontes_suspensas
        )


ILEGIVEL = Estado(Nivel.TUDO, "chave_ilegivel")


def ler_arquivo(caminho: Path) -> dict:
    dados = json.loads(caminho.read_text("utf-8"))
    if not isinstance(dados, dict) or type(dados.get("nivel")) is not int:
        raise ValueError("não é um arquivo de parada")
    Nivel(dados["nivel"])
    return dados


def gravar_arquivo(caminho: Path, dados: dict) -> None:
    """Troca o arquivo de uma vez: quem lê vê o antigo ou o novo, nunca um pela metade."""
    novo = caminho.with_suffix(".novo")
    with open(novo, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(novo, caminho)


def anotar(dados: dict, **evento: object) -> None:
    """Toda mudança fica no histórico, com a hora."""
    dados.setdefault("historico", []).append(evento | {"em": datetime.now(UTC).isoformat(timespec="seconds")})


def tirado(caminho: Path) -> Path:
    """Para onde vai o arquivo quando não dá para escrever nele que parou."""
    return caminho.with_suffix(".tirado")


def host_da_fonte(fonte: str) -> str:
    return host_de(fonte if "://" in fonte else f"https://{fonte}")


@contextlib.contextmanager
def so_eu(caminho: Path) -> Iterator[None]:
    """Uma mudança por vez, para duas paradas simultâneas não se apagarem."""
    with open(caminho.with_suffix(".lock"), "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        yield


class ChaveDeParada:
    def __init__(self, caminho: Path):
        self._caminho = Path(caminho)
        self._preso: Estado | None = None

    def estado(self) -> Estado:
        if self._preso:
            return self._preso
        try:
            dados = ler_arquivo(self._caminho)
            return Estado(
                Nivel(dados["nivel"]), str(dados.get("causa", "")), frozenset(map(str, dados.get("fontes_suspensas", [])))
            )
        except Exception:  # qualquer dúvida é parada
            return ILEGIVEL

    def parar(self, nivel: Nivel, causa: str) -> None:
        """Só sobe de nível. Se nem gravar for possível, este processo fica parado."""
        causa = re.sub(r"[^\w-]+", "_", causa)[:60]
        try:
            with so_eu(self._caminho):
                dados = ler_arquivo(self._caminho)
                if nivel > dados["nivel"]:
                    dados |= {"nivel": int(nivel), "causa": causa}
                    anotar(dados, parou=causa, nivel=int(nivel))
                    gravar_arquivo(self._caminho, dados)
        except Exception:
            self._preso = Estado(Nivel.TUDO, causa)
            # Sem arquivo, o próximo processo também começa parado. Renomear funciona com disco cheio.
            with contextlib.suppress(OSError):
                os.replace(self._caminho, tirado(self._caminho))

    def suspender_fonte(self, fonte: str) -> None:
        """Aceita "exemplo.com" ou um link inteiro. O alcance está em `Estado.suspensa`."""
        host = host_da_fonte(fonte)
        with so_eu(self._caminho):
            dados = ler_arquivo(self._caminho)
            suspensas = dados.get("fontes_suspensas", [])
            if host in suspensas:
                return
            dados["fontes_suspensas"] = sorted([*suspensas, host])
            anotar(dados, suspendeu=host)
            gravar_arquivo(self._caminho, dados)
