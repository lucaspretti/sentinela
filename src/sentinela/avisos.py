"""Os avisos que o WhatsApp manda quando chega uma mensagem.

Só vale aviso com assinatura certa. O formato segue a referência da Meta para mensagens de
texto. O que não for texto de uma pessoa é ignorado, e o nome do perfil nem chega a ser lido.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .segredos import Segredo
from .tipos import Mensagem

MAX_BYTES = 3_000_000
_ASSINATURA = re.compile(r"sha256=([0-9a-f]{64})", re.ASCII)


# "read" sem "delivered" acontece: quem leu recebeu.
_ESTADOS = {"sent": "aceita", "delivered": "confirmada", "read": "confirmada", "failed": "falhou"}


class AvisoRecusado(Exception):
    pass


@dataclass(frozen=True)
class Entrega:
    """O que o canal informou sobre uma mensagem que enviamos."""

    id: str = field(repr=False)
    estado: str


class Receptor:
    def __init__(self, segredo_do_aplicativo: Segredo):
        self._chave = segredo_do_aplicativo.revelar().encode()

    def assinar(self, corpo: bytes) -> str:
        return "sha256=" + hmac.new(self._chave, corpo, hashlib.sha256).hexdigest()

    def receber(self, corpo: bytes, assinatura: str | None) -> list[Mensagem]:
        """As mensagens que as pessoas mandaram."""
        return self._ler(corpo, assinatura, _mensagens)

    def entregas(self, corpo: bytes, assinatura: str | None) -> list[Entrega]:
        """As notícias sobre o que enviamos. Podem vir no mesmo aviso que uma mensagem."""
        return self._ler(corpo, assinatura, _entregas)

    def _ler(self, corpo: bytes, assinatura: str | None, separar):
        """`corpo` são os bytes como chegaram: conferir o JSON refeito daria outra assinatura."""
        if len(corpo) > MAX_BYTES:
            raise AvisoRecusado("aviso grande demais")
        if not assinatura or not _ASSINATURA.fullmatch(assinatura):
            raise AvisoRecusado("assinatura ausente ou malformada")
        if not hmac.compare_digest(self.assinar(corpo), assinatura):
            raise AvisoRecusado("assinatura inválida")
        try:
            return separar(json.loads(corpo))
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
            raise AvisoRecusado("formato desconhecido") from None


def _valores(aviso: dict) -> list[dict]:
    return [m["value"] for conta in aviso["entry"] for m in conta["changes"] if m.get("field") == "messages"]


def _mensagens(aviso: dict) -> list[Mensagem]:
    mensagens = []
    for valor in _valores(aviso):
        for m in valor.get("messages", []):
            # O telefone pode faltar; `from_user_id` é o identificador próprio da empresa.
            remetente = m.get("from_user_id") or m.get("from")
            if m.get("type") != "text" or not remetente:
                continue
            mensagens.append(
                Mensagem(
                    id=str(m["id"]),
                    remetente=str(remetente),
                    texto=str(m["text"]["body"]),
                    recebida_em=datetime.fromtimestamp(int(m["timestamp"]), UTC),
                    canal="whatsapp",
                )
            )
    return mensagens


def _entregas(aviso: dict) -> list[Entrega]:
    return [
        Entrega(str(s["id"]), _ESTADOS[s["status"]])
        for valor in _valores(aviso)
        for s in valor.get("statuses", [])
        if s["status"] in _ESTADOS
    ]


def _aviso(valor: dict) -> bytes:
    return json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": "0", "changes": [{"value": valor, "field": "messages"}]}],
        }
    ).encode()


def exemplo_de_entrega(id_da_mensagem: str, estado: str, destinatario: str) -> bytes:
    """Um aviso de estado no formato da referência da Meta, para teste."""
    estado_da_mensagem = {"id": id_da_mensagem, "status": estado, "timestamp": "0", "recipient_user_id": destinatario}
    return _aviso({"messaging_product": "whatsapp", "statuses": [estado_da_mensagem]})


def exemplo(id_da_mensagem: str, remetente: str, texto: str, em: datetime) -> bytes:
    """Um aviso no formato da referência da Meta, para teste."""
    mensagem = {
        "from_user_id": remetente,
        "id": id_da_mensagem,
        "timestamp": str(int(em.timestamp())),
        "type": "text",
        "text": {"body": texto},
    }
    valor = {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "0", "phone_number_id": "0"},
        "contacts": [{"profile": {"name": "Nome do Perfil"}, "user_id": remetente}],
        "messages": [mensagem],
    }
    return _aviso(valor)
