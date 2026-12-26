"""Tudo o que volta de um modelo passa por aqui antes de virar busca, registro ou resposta.

O modelo leu páginas que podem ter sido escritas para enganá-lo. Então o que ele devolve é
tratado como o texto de um desconhecido: formato fechado, tamanho limitado, sem endereço, sem
dado pessoal, e citação que precisa existir no texto guardado.

O que esta conferência não faz: dizer se o trecho sustenta a frase. Isso é medido na #24. Ela só vê se cada número do
motivo aparece no que foi citado (#59) e se a fonte é de bem antes do que a alegação conta (#61).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import date
from unicodedata import name

from .enderecos import FINAIS_OFICIAIS
from .filtro import filtrar, sem_invisiveis, tem_dado_pessoal
from .numeros import sem_prova
from .tempo import diz_quando, sem_datas_de_eleicao, velha_antes_de
from .texto import normalizar, termos
from .tipos import Conclusao, Recusa, RespostaRecusada, Trecho

MAX_ALEGACAO = 300
MAX_MOTIVO = 400
MAX_LIMITE = 300
MAX_NOTA = 300
MAX_CONSULTA = 200

_COM_PONTOS = re.compile(r"\b[\w-]+(?:\.[\w-]+)+(?:/\S*)?")
_FINAL = re.compile(r"[a-z]{2,24}|xn--[a-z0-9-]+")
_NOMES_COM_PONTO = {"s.paulo"}  # a Folha de S.Paulo. Só o nome exato: "x.com" também é uma letra, um ponto e uma palavra
# Procurado no texto normalizado: sem acento, maiúscula nem pontuação.
_ESTA_RESPOSTA = r"\b(?:resposta|checagem|verificacao|analise|conclusao|mensagem|texto|isto|isso|sentinela)\b"
_NEGA_AUTOMACAO = re.compile(
    r"\brevis(?:ao|or|ora|ores|ado|ada) (?:\w+ ){0,3}?human[ao]s?\b"
    r"|\bequipe (?:\w+ ){0,3}?human[ao]\b"
    rf"|{_ESTA_RESPOSTA}"
    r"(?: \w+){0,6}? (?:revisad|conferid|verificad|aprovad|validad|checad|escrit|feit|assinad)[ao]s?"
    r"(?: \w+){0,4}? (?:human|jornalist|editor|especialist|pesso|equipe|redacao|profissiona|perit)"
    rf"|{_ESTA_RESPOSTA}(?: \w+){{0,4}}? nao (?:e|foi|usa|usou|tem|teve) (?:\w+ ){{0,4}}?"
    r"(?:automatic[ao]|robo|bot|maquina|modelo|ia|inteligencia artificial)\b"
    # A linha das versões corrigidas é do código: só ele sabe se uma pessoa mexeu.
    rf"|(?:{_ESTA_RESPOSTA}|\bversao \d+)(?: \w+){{0,6}}? (?:corrigid|atualizad|ajustad)[ao]s? por (?:\w+ ){{0,3}}?"
    r"(?:human|jornalist|editor|especialist|pesso|equipe|redacao|profissiona|perit)"
)

# "[49]", "(trechos 26-28)" e "O trecho 2 afirma": a numeração é entre o código e o modelo. Quem lê não vê a
# lista. "O trecho 2 da BR-101" fica.
_LISTA = r"\[?\d+\]?(?:(?:, ?| e | a |[-–])\[?\d+\]?)*"
_NUMERO_DE_TRECHO = re.compile(rf" ?(?:\(trechos? {_LISTA}\)|\[\d+(?:(?:, ?| e | a |[-–])\d+)*\])", re.I)
_TRECHO_COM_NUMERO = re.compile(rf"\b(trechos?) (?>{_LISTA})(?! (?:d[aeo]s?|n[ao]s?|entre|em|km)\b)", re.I)


_GRUDADO = re.compile(r"[^\W\d_]{31}")  # "anticonstitucionalissimamente" tem 29
# O que liga duas metades de uma frase. Checar só a primeira daria "Confirmado" a uma mensagem enganosa.
_LIGACAO = re.compile(
    r"\b(?:entao|logo|portanto|por isso|ou seja|mas|porem|so que|porque|pois|exceto|a menos que|desde que|a nao ser)\b"
)
_FIM_DE_FRASE = re.compile(r"(?<=[.!?…])\s+|\n+")
# Parente, vizinho ou amigo: é a história de quem mandou, não parte da alegação.
_CONHECIDO = re.compile(
    r"\b(?:me[ui]s?|minhas?|nossos?|nossas?) (?:\w+ )?(?:mae|pai|avo|ti[ao]|irma|irmao|filh[ao]|prim[ao]|sogr[ao]|espos[ao]"
    r"|marido|mulher|namorad[ao]|vizinh[ao]|amig[ao]|chefe|colega|cunhad[ao]|net[ao]|sobrinh[ao]|medic[ao])s?\b"
)


def _ilegivel(texto: str) -> bool:
    """Palavras grudadas ou letras de outro alfabeto no meio da frase. Modelo pequeno às vezes faz isso."""
    outras = (c for c in texto if c.isalpha() and c not in "ªºµ")
    return bool(_GRUDADO.search(texto)) or any(not name(c, "").startswith(("LATIN", "GREEK")) for c in outras)


def _e_endereco(achado: str) -> bool:
    """O que o aplicativo pode transformar em link: qualquer final em letras conta, porque a lista
    de finais que existem muda. "gov.br" e outros nomes oficiais, sozinhos, passam."""
    host, barra, _ = achado.lower().partition("/")
    if not barra and host in _NOMES_COM_PONTO:
        return False
    if not barra and f".{host}".endswith(FINAIS_OFICIAIS):
        return False
    return host.startswith("www.") or any(map(_FINAL.fullmatch, host.split(".")[1:]))


def _tem_endereco(texto: str) -> bool:
    return "://" in texto or any(_e_endereco(m[0]) for m in _COM_PONTOS.finditer(texto))


def desarmar(texto: str) -> str:
    """Deixa o endereço legível, mas sem virar link no aplicativo de quem recebe."""
    texto = texto.replace("://", "[:]//")
    return _COM_PONTOS.sub(lambda m: m[0].replace(".", "[.]") if _e_endereco(m[0]) else m[0], texto)


def em_linha(texto: str) -> str:
    """Uma linha só, sem ícone que imite conclusão nem aspas que fechem a citação antes da hora."""
    sem_icones = "".join(c for c in sem_invisiveis(texto) if unicodedata.category(c) != "So" or c in "°©®™")
    return " ".join(re.sub(r"[\"“”«»]", "'", sem_icones).split())


class Reprovada(Exception):
    """`sem_sustento`: faltou ligar a conclusão a um trecho. O resto é desobediência ao formato.

    `recusada` volta ao modelo: ele conserta melhor quando vê a resposta que deu e onde está o erro.
    """

    def __init__(self, codigo: str, *, sem_sustento: bool = False, recusada: RespostaRecusada | None = None):
        super().__init__(codigo)
        self.codigo = codigo
        self.sem_sustento = sem_sustento
        self.recusada = recusada


@dataclass(frozen=True)
class Alegacao:
    texto: str
    consultas: tuple[str, ...]


@dataclass(frozen=True)
class Parecer:
    conclusao: Conclusao
    motivo: str
    limite: str
    trechos: tuple[int, ...]
    novas_consultas: tuple[str, ...] = ()


def _campos(conteudo: object, permitidos: set[str]) -> dict:
    if not isinstance(conteudo, dict):
        raise Reprovada("formato_invalido")
    if set(conteudo) - permitidos:  # inclui qualquer pedido de ferramenta
        raise Reprovada("campo_fora_do_contrato")
    return conteudo


def _linha(valor: object, maximo: int) -> str:
    if not isinstance(valor, str):
        raise Reprovada("formato_invalido")
    texto = em_linha(valor)
    if not texto or len(texto) > maximo:
        raise Reprovada("tamanho_invalido")
    return texto


def _consultas(valor: object) -> tuple[str, ...]:
    if not isinstance(valor, list):
        raise Reprovada("formato_invalido")
    return tuple(filtrar(_linha(c, MAX_CONSULTA)).texto for c in valor[:2])


def conferir_entendimento(conteudo: object, *, so_o_link: bool = False) -> Recusa | list[Alegacao]:
    """Da página de um link, uma afirmação comprida demais fica de fora se há outra. Da mensagem, não: a pessoa a escreveu."""
    campos = _campos(conteudo, {"alegacoes", "recusa"})
    if campos.get("recusa") is not None:
        try:
            return Recusa(campos["recusa"])
        except ValueError:
            raise Reprovada("recusa_fora_da_lista") from None
    lista = campos.get("alegacoes")
    if not isinstance(lista, list):
        raise Reprovada("formato_invalido")
    if so_o_link:
        lista = [i for i in lista if not isinstance(i, dict) or len(str(i.get("texto"))) <= MAX_ALEGACAO] or lista
    alegacoes = []
    for item in lista:
        item = _campos(item, {"texto", "consultas"})
        # O endereço citado numa alegação continua legível, mas não vira link na resposta.
        texto = desarmar(filtrar(_linha(item.get("texto"), MAX_ALEGACAO)).texto)
        if _NEGA_AUTOMACAO.search(normalizar(texto)):
            continue  # repetida na resposta, a frase pareceria dita pelo Sentinela
        alegacoes.append(Alegacao(texto, _consultas(item.get("consultas")) or (texto[:MAX_CONSULTA],)))
    return alegacoes or Recusa.SEM_ALEGACAO


def sem_acento(texto: str) -> str:
    """Sem acento nem maiúscula, com o mesmo tamanho: a posição aqui é a posição no original."""
    return "".join(unicodedata.normalize("NFKD", c)[0].lower()[0] for c in texto)


def _frases(mensagem: str) -> list[tuple[int, int]]:
    cortes = [(m.start(), m.end()) for m in _FIM_DE_FRASE.finditer(mensagem)]
    comecos, fins = [0, *(f for _, f in cortes)], [*(i for i, _ in cortes), len(mensagem)]
    return [(i, f) for i, f in zip(comecos, fins, strict=True) if mensagem[i:f].strip()]


def _dona(alegacao: str, frases: Sequence[set[str]]) -> int | None:
    """A frase que mais cobre a alegação. O modelo às vezes troca uma palavra ao copiar."""
    palavras = termos(alegacao)
    if not palavras:
        return None
    cobertura = [len(palavras & f) / len(palavras) for f in frases]
    maior = max(cobertura, default=0)
    return cobertura.index(maior) if maior >= 0.6 else None


def _frase_inteira(mensagem: str, plana: str, inicio: int, fim: int, partes: Sequence[Alegacao]) -> Alegacao | None:
    """A frase que as partes deviam ser, ou nada quando ela não foi cortada numa ligação."""
    ligacoes = _LIGACAO.finditer(plana, inicio, fim)
    ligacao = next((m for m in ligacoes if termos(plana[inicio : m.start()]) and termos(plana[m.end() : fim])), None)
    if not ligacao or any(_LIGACAO.search(sem_acento(a.texto)) for a in partes):
        return None
    # Tira o que vem antes ("Gente, dizem que"), se o modelo copiou a primeira metade.
    inicio = min((p for a in partes if (p := mensagem.find(a.texto, inicio, ligacao.start())) >= 0), default=inicio)
    if fim - inicio > MAX_ALEGACAO:  # texto corrido: até a última pausa que cabe, depois da ligação
        pausas = [m.start() for m in re.finditer(r"[,;:]", mensagem[: inicio + MAX_ALEGACAO])]
        fim = max((p for p in pausas if termos(plana[ligacao.end() : p])), default=0)
        if fim <= ligacao.end():
            return None
    if _CONHECIDO.search(plana, inicio, fim):
        return None
    inteira = desarmar(filtrar(em_linha(mensagem[inicio:fim])).texto)
    if len(inteira) > MAX_ALEGACAO or _NEGA_AUTOMACAO.search(normalizar(inteira)):
        return None
    consultas = [a.consultas[0] for a in partes] if len(partes) > 1 else partes[0].consultas
    return Alegacao(inteira, tuple(consultas[:2]))


def inteirar(alegacoes: Sequence[Alegacao], mensagem: str) -> list[Alegacao]:
    """Se o modelo cortou ou dividiu uma frase na ligação ("A, então B"), a frase inteira é que é checada.

    Só reconhece as ligações da lista, e só na mensagem, não na página de um link.
    """
    plana, frases = sem_acento(mensagem), _frases(mensagem)
    palavras = [termos(mensagem[i:f]) for i, f in frases]
    donas: dict[int, list[int]] = {}
    for n, alegacao in enumerate(alegacoes):
        if (dona := _dona(alegacao.texto, palavras)) is not None:
            donas.setdefault(dona, []).append(n)
    trocas: dict[int, Alegacao | None] = {}
    for dona, partes in donas.items():
        inicio, fim = frases[dona]
        seguinte = frases[dona + 1] if dona + 1 < len(frases) and dona + 1 not in donas else None
        if seguinte and _LIGACAO.match(plana, *seguinte) and mensagem[seguinte[1] - 1] != "?":
            fim = seguinte[1]  # "A. Então B.", e o modelo deixou B de fora
        if inteira := _frase_inteira(mensagem, plana, inicio, fim, [alegacoes[n] for n in partes]):
            trocas |= dict.fromkeys(partes) | {partes[0]: inteira}
    return [a for n, original in enumerate(alegacoes) if (a := trocas.get(n, original))]


def sem_o_quando(alegacoes: Sequence[Alegacao], mensagem: str) -> tuple[str, ...]:
    """O que a mensagem diz sobre quando foi, e nenhuma alegação tirada daquela frase diz.

    Sem o "depois da eleição de 2026", a notícia velha confirma a alegação, e ninguém mais adiante vê o erro (#61).
    """
    plana, frases = sem_acento(mensagem), _frases(mensagem)
    palavras = [termos(mensagem[i:f]) for i, f in frases]
    donas: dict[int, list[str]] = {}
    for alegacao in alegacoes:
        if (dona := _dona(alegacao.texto, palavras)) is not None:
            donas.setdefault(dona, []).append(sem_acento(alegacao.texto))
    faltam = []
    for dona, partes in sorted(donas.items()):
        ditas = {quando for parte in partes for quando in diz_quando(parte)}
        faltam += [mensagem[slice(*onde)].strip() for quando, onde in diz_quando(plana, *frases[dona]).items() if quando not in ditas]
    return tuple(faltam)


def so_acrescenta(novas: Sequence[Alegacao], velhas: Sequence[Alegacao], mensagem: str) -> bool:
    """As mesmas alegações, na mesma ordem. Cada uma ganhou no máximo um pedaço, copiado da mensagem, que diz quando foi."""
    plana = sem_acento(mensagem)
    return len(novas) == len(velhas) and all(
        _ganhou_o_quando(normalizar(n.texto).split(), normalizar(v.texto).split(), plana) for n, v in zip(novas, velhas, strict=True)
    )


def _ganhou_o_quando(nova: list[str], velha: list[str], mensagem: str) -> bool:
    a_mais = len(nova) - len(velha)
    if a_mais <= 0:
        return nova == velha
    for i in range(len(velha) + 1):
        pedaco = nova[i : i + a_mais]
        if nova[:i] + nova[i + a_mais :] != velha or not diz_quando(" ".join(pedaco)):
            continue
        for achado in re.finditer(rf"\b{r'\W+'.join(map(re.escape, pedaco))}\b", mensagem):
            # "Não foi depois da eleição que A" não pode virar "depois da eleição, A".
            antes = re.split(r"[.!?\n]", mensagem[: achado.start()])[-1]
            if not {"nao", "nunca", "nem"} & set(normalizar(antes).split()) - set(nova):
                return True
    return False


def conferir_texto(valor: object, maximo: int) -> str:
    """Motivo, limite ou nota da correção, escrito pelo modelo ou por quem corrige."""
    sem_lista = _NUMERO_DE_TRECHO.sub("", _linha(valor, maximo))
    texto = _linha(_TRECHO_COM_NUMERO.sub(r"\1", sem_lista), maximo)
    if _NEGA_AUTOMACAO.search(normalizar(texto)):
        raise Reprovada("nega_automacao")
    if _tem_endereco(texto):
        raise Reprovada("endereco_no_texto")
    if _ilegivel(texto):
        raise Reprovada("texto_ilegivel")
    if tem_dado_pessoal(texto):
        raise Reprovada("dado_pessoal_no_texto")
    return texto


def conferir_citacoes(
    valor: object, *, ler_trecho: Callable[[int], Trecho | None], mostrados: Collection[int] | None, referencia: date
) -> tuple[int, ...]:
    """Cada número existe no texto guardado, foi mostrado ao modelo e já existia na data."""
    if not isinstance(valor, list) or any(type(n) is not int for n in valor):
        raise Reprovada("formato_invalido")
    if not valor:
        raise Reprovada("sem_citacao", sem_sustento=True)
    for numero in valor:
        trecho = ler_trecho(numero) if mostrados is None or numero in mostrados else None
        if trecho is None or not trecho.texto:
            raise Reprovada("citacao_inexistente", sem_sustento=True)
        if trecho.publicada_em and trecho.publicada_em > referencia:
            raise Reprovada("fonte_posterior", sem_sustento=True)
    return tuple(dict.fromkeys(valor))


def conferir_conclusao(
    conteudo: object,
    *,
    ler_trecho: Callable[[int], Trecho | None],
    mostrados: Collection[int],
    referencia: date,
) -> Parecer:
    campos = _campos(conteudo, {"conclusao", "motivo", "trechos", "limite", "novas_consultas"})
    try:
        conclusao = Conclusao(campos.get("conclusao"))
    except ValueError:
        raise Reprovada("conclusao_fora_da_lista") from None
    return Parecer(
        conclusao=conclusao,
        motivo=conferir_texto(campos.get("motivo"), MAX_MOTIVO),
        limite=conferir_texto(campos.get("limite"), MAX_LIMITE),
        trechos=conferir_citacoes(
            campos.get("trechos"), ler_trecho=ler_trecho, mostrados=mostrados, referencia=referencia
        ),
        novas_consultas=_consultas(campos.get("novas_consultas", [])),
    )


def numeros_sem_trecho(motivo: str, fontes: str, alegacao: str, referencia: date, pagina_de: date | None = None) -> list[str]:
    """Os números do motivo que não estão nas fontes nem no que o pedido já dizia: a alegação, as datas e o calendário."""
    datas = " ".join(f"{d:%d/%m/%Y}" for d in (referencia, pagina_de) if d)
    return sem_prova(sem_datas_de_eleicao(motivo, alegacao, referencia), fontes, f"{alegacao} {datas}")


def conferir_numeros(
    parecer: Parecer, fontes: Sequence[str], alegacao: str, referencia: date, pagina_de: date | None = None
) -> Parecer:
    """Conclusão firme com número que nenhum trecho citado traz não sai."""
    faltam = numeros_sem_trecho(parecer.motivo, "\n".join(fontes), alegacao, referencia, pagina_de)
    if parecer.conclusao != Conclusao.INCONCLUSIVO and faltam:
        recusada = RespostaRecusada(parecer.conclusao, parecer.motivo, parecer.trechos, numeros=tuple(faltam))
        raise Reprovada("numero_fora_do_trecho", sem_sustento=True, recusada=recusada)
    return parecer


def fonte_velha(parecer: Parecer, citados: Sequence[Trecho], alegacao: str, referencia: date) -> RespostaRecusada | None:
    """O que dizer ao modelo, se ele vai confirmar com fonte de bem antes do que a alegação diz que aconteceu depois."""
    limite = velha_antes_de(alegacao, referencia) if parecer.conclusao == Conclusao.CONFIRMADO else None
    velhas = sorted({t.publicada_em for t in citados if limite and t.publicada_em and t.publicada_em < limite})
    return RespostaRecusada(parecer.conclusao, parecer.motivo, parecer.trechos, velhas=tuple(velhas)) if velhas else None
