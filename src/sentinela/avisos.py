"""Os avisos que o WhatsApp manda quando chega uma mensagem.

Só vale aviso com assinatura certa. O formato segue a referência da Meta para mensagens de
texto. O que não for texto de uma pessoa é ignorado, e o nome do perfil nem chega a ser lido.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import UTC, datetime

from .segredos import Segredo
from .tipos import Mensagem

MAX_BYTES = 3_000_000
_ASSINATURA = re.compile(r"sha256=([0-9a-f]{64})", re.ASCII)


class AvisoRecusado(Exception):
    pass


class Receptor:
    def __init__(self, segredo_do_aplicativo: Segredo):
        self._chave = segredo_do_aplicativo.revelar().encode()

    def assinar(self, corpo: bytes) -> str:
        return "sha256=" + hmac.new(self._chave, corpo, hashlib.sha256).hexdigest()

    def receber(self, corpo: bytes, assinatura: str | None) -> list[Mensagem]:
        """`corpo` são os bytes como chegaram: conferir o JSON refeito daria outra assinatura."""
        if len(corpo) > MAX_BYTES:
            raise AvisoRecusado("aviso grande demais")
        if not assinatura or not _ASSINATURA.fullmatch(assinatura):
            raise AvisoRecusado("assinatura ausente ou malformada")
        if not hmac.compare_digest(self.assinar(corpo), assinatura):
            raise AvisoRecusado("assinatura inválida")
        try:
            return _mensagens(json.loads(corpo))
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
            raise AvisoRecusado("formato desconhecido") from None


def _mensagens(aviso: dict) -> list[Mensagem]:
    mensagens = []
    for conta in aviso["entry"]:
        for mudanca in conta["changes"]:
            if mudanca.get("field") != "messages":
                continue
            for m in mudanca["value"].get("messages", []):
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
    return json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [{"id": "0", "changes": [{"value": valor, "field": "messages"}]}],
        }
    ).encode()
