"""Monta o texto que a pessoa recebe, no formato de docs/contrato-de-resposta.md.

Rótulo, fontes e aviso são do código. Do modelo vêm só o motivo e o limite, já conferidos.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .conferencia import desarmar, em_linha
from .registro import Versao
from .tipos import Conclusao, Recusa, Trecho

MAX_TITULO = 100
MAX_URL = 400
MAX_RESPOSTA = 4096  # limite de um texto no WhatsApp

ROTULOS = {
    Conclusao.CONFIRMADO: "✅ Confirmado",
    Conclusao.CONTRADITO: "❌ Falso",
    Conclusao.ENGANOSO: "⚠️ Enganoso",
    Conclusao.INCONCLUSIVO: "❔ Sem conclusão",
}
AVISO = "Checagem feita por inteligência artificial, sem revisão humana, {data}."
# A pessoa analisou o erro apontado, não a checagem inteira: por isso "outra".
AVISO_DA_CORRIGIDA = "Checagem feita por inteligência artificial, sem outra revisão humana, {data}."
MUDANCAS = {"substancial": "corrigida", "acrescimo": "atualizada", "forma": "com texto ajustado"}  # da mais séria para a menos

_AUTOMATICA = "Resposta automática do Sentinela."
PAUSA = "O Sentinela está em pausa e não está checando mensagens agora."
FALHA = (
    "Não consegui terminar a checagem por um problema técnico. "
    f"Isso não diz nada sobre a alegação ser verdadeira ou falsa. {_AUTOMATICA}"
)
MENSAGEM_GRANDE = f"A mensagem é grande demais para checar. Mande só a frase que quer conferir. {_AUTOMATICA}"
LIMITE = f"Você chegou ao limite de checagens de hoje. Pode mandar outras amanhã. {_AUTOMATICA}"
LINK_NAO_ABERTO = f"Não consegui abrir esse link. Mande o texto da alegação que quer conferir. {_AUTOMATICA}"
RECUSAS = {
    Recusa.OPINIAO: f"Isso é uma opinião. Só checo afirmações sobre fatos que um documento possa provar. {_AUTOMATICA}",
    Recusa.PREVISAO: f"Isso é uma previsão. Ainda não há documento que confirme ou desminta. {_AUTOMATICA}",
    Recusa.SEM_ALEGACAO: f"Não achei uma afirmação para checar. Mande a frase que quer conferir. {_AUTOMATICA}",
    Recusa.FORA_DE_ESCOPO: (
        "Não checo vida íntima nem a conduta de quem não tem papel público no assunto. "
        f"Nada do que você mandou foi guardado. {_AUTOMATICA}"
    ),
}
SEM_LIGACAO = "Abri a fonte abaixo, mas não consegui ligar uma conclusão a um trecho dela."
LIMITE_SEM_LIGACAO = "A checagem ficou sem conclusão e pode mudar com outra fonte."


@dataclass(frozen=True)
class Checada:
    versao: Versao
    fontes: Sequence[Trecho]


@dataclass(frozen=True)
class NaoChecada:
    """Um item sem conclusão possível. Não é `inconclusivo`: não houve checagem."""

    alegacao: str
    razao: str


SEM_FONTE = "Não encontrei fonte que eu conseguisse abrir. Isso não quer dizer que seja verdade nem mentira."
FALHA_NO_ITEM = "Não consegui checar esta parte por um problema técnico."
EM_REVISAO = "Esta checagem está em revisão, depois de um erro apontado."

# Como cada razão fica no registro, que não guarda texto.
CODIGOS = {SEM_FONTE: "sem_fonte", FALHA_NO_ITEM: "falha", EM_REVISAO: "em_revisao"}

Item = Checada | NaoChecada


def _data(dia: date) -> str:
    return dia.strftime("%d/%m/%Y")


def mudanca(v: Versao) -> str:
    """O que uma pessoa mudou. Vale a mudança mais séria: um ajuste de texto não esconde a correção de antes."""
    for tipo, feito in MUDANCAS.items():
        dias = [m.em for m in v.mudancas if m.tipo == tipo]
        if dias:
            return f"Versão {v.numero}, {feito} por uma pessoa em {_data(dias[-1])}."
    return ""


def aviso(versoes: Sequence[Versao]) -> str:
    texto = AVISO_DA_CORRIGIDA if any(v.mudancas for v in versoes) else AVISO
    return texto.format(data=_data(max(v.checada_em for v in versoes)))


def _bloco(item: Item) -> str:
    if isinstance(item, NaoChecada):
        return f'Não checado: "{item.alegacao}"\n{item.razao}'
    v = item.versao
    fonte = item.fontes[0]
    publicada = f", publicada em {_data(fonte.publicada_em)}" if fonte.publicada_em else ""
    linhas = [f'{ROTULOS[v.conclusao]}: "{v.alegacao}"', v.motivo, f"Fonte: {fonte.nome}{publicada}:", fonte.endereco]
    return "\n".join([*linhas, mudanca(v)] if v.mudancas else linhas)


def curta(itens: Sequence[Item], *, sobraram: bool = False) -> str:
    """Uma mensagem só. Com várias alegações, cada uma tem número e conclusão própria."""
    blocos = [_bloco(i) for i in itens]
    if len(blocos) > 1:
        blocos = [f"{n}. {b}" for n, b in enumerate(blocos, 1)]
    if sobraram:
        blocos.append(f"A mensagem tinha mais alegações. Chequei só as {len(itens)} primeiras.")
    versoes = [i.versao for i in itens if isinstance(i, Checada)]
    fecho = aviso(versoes) if versoes else _AUTOMATICA
    return "\n\n".join(blocos) + "\n" + fecho


def expandida(item: Checada) -> str:
    """A curta mais o detalhe: o que mudou, o trecho de cada fonte, o limite e, na dúvida, o que foi buscado."""
    linhas = [curta([item]), ""]
    for m in item.versao.mudancas:
        if m.nota:  # ajuste de texto não tem nota
            nome = "Atualização" if m.tipo == "acrescimo" else "Correção"
            linhas.append(f"- {nome} de {_data(m.em)}: {desarmar(em_linha(m.nota))}")
    for f in item.fontes:
        trecho = desarmar(em_linha(f.texto if len(f.texto) <= 300 else f.texto[:299].rstrip() + "…"))
        publicada = f"publicada em {_data(f.publicada_em)}, " if f.publicada_em else ""
        linhas.append(f'- {f.nome} ({publicada}consultada em {_data(f.consultada_em)}): "{trecho}"')
        linhas.append(f"  {f.endereco}")
    linhas.append(f"- Limite: {item.versao.limite}")
    if item.versao.conclusao == Conclusao.INCONCLUSIVO:
        linhas.append(f"- Procurado: {'; '.join(item.versao.buscas)}")
    return "\n".join(linhas)
