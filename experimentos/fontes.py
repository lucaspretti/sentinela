"""O encaixe das fontes: cada uma é um plugin, ligado por uma linha no registro de quem usa. Só para experiência (#69).

A mesma fonte serve a dois usos: o caminho fixo, em que o código consulta todas, e um agente, que escolhe qual chamar. Para o agente ela
aparece como ferramenta no formato do MCP (`name`, `description`, `inputSchema`, e a resposta com `isError`), que não prende a nenhum
fornecedor de modelo.

- A descrição é escrita aqui dentro. Texto de fora numa descrição de ferramenta vira ordem para o modelo.
- A fonte devolve dado conferido, e nunca a página: quem tem ferramentas na mão não lê texto cru de desconhecido.
- Não ter respondido (`FonteFalhou`) é diferente de ter respondido que nada consta.
- A fonte sem acesso fica no registro com o que falta, e não vira ferramenta.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from sentinela.enderecos import EnderecoRecusado

NOME = re.compile(r"[a-z][a-z_]{2,40}")


class FonteFalhou(Exception):
    """A fonte não respondeu agora. O caminho fixo segue sem ela e diz isso a quem perguntou, a não ser que ela seja necessária."""


@dataclass(frozen=True)
class Fonte:
    nome: str  # o da ferramenta
    titulo: str  # o que a pessoa lê
    responde: str  # a descrição da ferramenta: o que ela sabe, e o que não sabe
    consultar: Callable[[str, Any], Any] | None = None  # recebe o que se procura e os meios; devolve um dataclass
    falta: str = ""  # o que falta para ligar
    necessaria: bool = False  # sem ela não há resposta honesta, e a checagem para

    def __post_init__(self) -> None:
        if not NOME.fullmatch(self.nome) or (self.consultar is None) != bool(self.falta):
            raise ValueError("fonte mal descrita: ou ela tem como ser consultada, ou diz o que falta")


def registrar(*fontes: Fonte) -> dict[str, Fonte]:
    por_nome = {f.nome: f for f in fontes}
    if len(por_nome) != len(fontes):
        raise ValueError("duas fontes com o mesmo nome")
    return por_nome


def ligadas(fontes: Mapping[str, Fonte]) -> list[Fonte]:
    return [f for f in fontes.values() if f.consultar]


def consultar_todas(fontes: Mapping[str, Fonte], alvo: str, meios: object) -> tuple[list[Any], list[Fonte]]:
    """O caminho fixo: todas as ligadas, na ordem do registro. Devolve o que veio e quais não responderam."""
    vieram, mudas = [], []
    for fonte in ligadas(fontes):
        try:
            vieram.append(fonte.consultar(alvo, meios))
        except FonteFalhou:
            if fonte.necessaria:
                raise
            mudas.append(fonte)
    return vieram, mudas


def ferramentas(fontes: Iterable[Fonte], parametro: str, explicacao: str) -> list[dict]:
    """As fontes ligadas, como ferramentas de um agente."""
    entrada = {
        "type": "object",
        "properties": {parametro: {"type": "string", "description": explicacao}},
        "required": [parametro],
        "additionalProperties": False,
    }
    return [{"name": f.nome, "description": f.responde, "inputSchema": entrada} for f in fontes if f.consultar]


def usar(fontes: Mapping[str, Fonte], nome: str, argumentos: object, parametro: str, conferir: Callable[[str], str], meios: object) -> dict:
    """Uma chamada de ferramenta. O pedido vem de um modelo: nome e argumento são conferidos antes, e o erro diz o que houve."""
    fonte = fontes.get(nome) if isinstance(nome, str) else None
    if fonte is None:
        return _resultado("Não existe ferramenta com esse nome.", erro=True)
    if fonte.consultar is None:
        return _resultado(f"Sem acesso a esta fonte ainda. Falta: {fonte.falta}", erro=True)
    if not isinstance(argumentos, dict) or set(argumentos) != {parametro} or not isinstance(argumentos[parametro], str):
        return _resultado(f"Mande só o campo `{parametro}`, em texto.", erro=True)
    try:
        alvo = conferir(argumentos[parametro])
    except (EnderecoRecusado, ValueError):
        return _resultado(f"O campo `{parametro}` não é válido.", erro=True)
    try:
        return _resultado(json.dumps(asdict(fonte.consultar(alvo, meios)), ensure_ascii=False, default=str))
    except FonteFalhou:
        return _resultado("A fonte não respondeu agora. Isso não quer dizer que nada consta.", erro=True)


def _resultado(texto: str, *, erro: bool = False) -> dict:
    return {"content": [{"type": "text", "text": texto}], "isError": erro}
