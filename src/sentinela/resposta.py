"""Monta o texto que a pessoa recebe, no formato de docs/contrato-de-resposta.md.

Rótulo, fontes e aviso são do código. Do modelo vêm só o motivo e o limite, já conferidos.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .conferencia import desarmar, em_linha
from .evidencia import que_mais_prova
from .registro import Mudanca, Versao
from .tipos import Conclusao, Recusa, Trecho

MAX_TITULO = 100
MAX_URL = 360  # o maior dos mais de 700 já vistos tem 256; com 400, o pior caso não cabia com dois avisos de página antiga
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
PAGINA_ANTIGA = "Atenção: a página {qual} é de {data}."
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


@dataclass(frozen=True)
class LinkAntigo:
    """Um link da mensagem que abriu numa página velha. O número só aparece quando a pessoa mandou mais de um."""

    publicada_em: date
    numero: int | None = None

    def __str__(self) -> str:
        qual = f"do link {self.numero}" if self.numero else "deste link"
        return PAGINA_ANTIGA.format(qual=qual, data=_data(self.publicada_em))


SEM_FONTE = "Não encontrei fonte que eu conseguisse abrir. Isso não quer dizer que seja verdade nem mentira."
FALHA_NO_ITEM = "Não consegui checar esta parte por um problema técnico."
EM_REVISAO = "Esta checagem está em revisão, depois de um erro apontado."

# Como cada razão fica no registro, que não guarda texto.
CODIGOS = {SEM_FONTE: "sem_fonte", FALHA_NO_ITEM: "falha", EM_REVISAO: "em_revisao"}

Item = Checada | NaoChecada


def _data(dia: date) -> str:
    return dia.strftime("%d/%m/%Y")


def _a_mais_seria(v: Versao) -> Mudanca | None:
    """A mudança que a resposta conta: um ajuste de texto não esconde a correção de antes, e nada esconde uma
    conclusão trocada. Entre iguais, a última."""
    ordem = list(MUDANCAS)
    return min(reversed(v.mudancas), key=lambda m: (m.antes is None, ordem.index(m.tipo)), default=None)


def mudanca(v: Versao) -> str:
    """A marca de que uma pessoa mexeu. Vazia na versão que é só do modelo."""
    m = _a_mais_seria(v)
    return f"Versão {v.numero}, {MUDANCAS[m.tipo]} por uma pessoa em {_data(m.em)}." if m else ""


def era(antes: Conclusao) -> str:
    """Sem o ícone, para não parecer a conclusão de agora."""
    return f'a resposta era "{ROTULOS[antes].split(" ", 1)[1]}".'


def _o_que_mudou(m: Mudanca) -> str:
    """A conclusão antiga é do código. A nota é de quem corrigiu."""
    nota = desarmar(em_linha(m.nota))
    return f"{era(m.antes)} {nota}" if m.antes else nota


def aviso(versoes: Sequence[Versao]) -> str:
    texto = AVISO_DA_CORRIGIDA if any(v.mudancas for v in versoes) else AVISO
    return texto.format(data=_data(max(v.checada_em for v in versoes)))


def fonte_mostrada(item: Checada) -> Trecho:
    """A única que aparece na resposta curta. As outras ficam no detalhe expandido."""
    return que_mais_prova(item.fontes, item.versao.motivo, item.versao.alegacao)


def _bloco(item: Item, com_nota: bool) -> str:
    if isinstance(item, NaoChecada):
        return f'Não checado: "{item.alegacao}"\n{item.razao}'
    v = item.versao
    fonte = fonte_mostrada(item)
    publicada = f", publicada em {_data(fonte.publicada_em)}" if fonte.publicada_em else ""
    linhas = [f'{ROTULOS[v.conclusao]}: "{v.alegacao}"', v.motivo, f"Fonte: {fonte.nome}{publicada}:", fonte.endereco]
    if m := _a_mais_seria(v):
        linhas.append(mudanca(v))
        if m.nota and com_nota:  # ajuste de texto não tem nota
            linhas.append(f"O que mudou: {_o_que_mudou(m)}")
    return "\n".join(linhas)


def curta(itens: Sequence[Item], *, sobraram: bool = False, antigos: Sequence[LinkAntigo] = ()) -> str:
    """Uma mensagem só. Com várias alegações, cada uma tem número e conclusão própria."""
    texto = _montar(itens, sobraram, antigos, com_nota=True)
    # Sem espaço, sai a explicação e fica a marca da correção: calar a resposta inteira seria pior.
    return texto if len(texto) <= MAX_RESPOSTA else _montar(itens, sobraram, antigos, com_nota=False)


def _montar(itens: Sequence[Item], sobraram: bool, antigos: Sequence[LinkAntigo], *, com_nota: bool) -> str:
    blocos = [_bloco(i, com_nota) for i in itens]
    if len(blocos) > 1:
        blocos = [f"{n}. {b}" for n, b in enumerate(blocos, 1)]
    if sobraram:
        blocos.append(f"A mensagem tinha mais alegações. Chequei só as {len(itens)} primeiras.")
    if antigos:  # antes de tudo: quem lê só "Confirmado" acharia que a notícia é de hoje
        blocos.insert(0, "\n".join(map(str, antigos)))
    versoes = [i.versao for i in itens if isinstance(i, Checada)]
    fecho = aviso(versoes) if versoes else _AUTOMATICA
    return "\n\n".join(blocos) + "\n" + fecho


def expandida(item: Checada) -> str:
    """A curta mais o detalhe: as outras mudanças, o trecho de cada fonte, o limite e, na dúvida, o que foi buscado."""
    linhas = [curta([item]), ""]
    contada = _a_mais_seria(item.versao)
    for m in item.versao.mudancas:
        if m.nota and m is not contada:
            nome = "Atualização" if m.tipo == "acrescimo" else "Correção"
            linhas.append(f"- {nome} de {_data(m.em)}: {_o_que_mudou(m)}")
    for f in item.fontes:
        trecho = desarmar(em_linha(f.texto if len(f.texto) <= 300 else f.texto[:299].rstrip() + "…"))
        publicada = f"publicada em {_data(f.publicada_em)}, " if f.publicada_em else ""
        linhas.append(f'- {f.nome} ({publicada}consultada em {_data(f.consultada_em)}): "{trecho}"')
        linhas.append(f"  {f.endereco}")
    linhas.append(f"- Limite: {item.versao.limite}")
    if item.versao.conclusao == Conclusao.INCONCLUSIVO:
        linhas.append(f"- Procurado: {'; '.join(item.versao.buscas)}")
    return "\n".join(linhas)
