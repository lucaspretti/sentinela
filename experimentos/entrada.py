"""Escolhe a checagem pelo que chegou: frase, notícia ou loja. Só para experiência (#73).

A regra é fixa e só olha o endereço e as palavras da mensagem: nenhum modelo opina, e nenhuma página é aberta. Na dúvida, pergunta.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import parse_qs, unquote, urlsplit

from listas import sem_www

from sentinela.enderecos import FINAIS_OFICIAIS, EnderecoRecusado, host_de, proibe_programas, separar_links
from sentinela.texto import normalizar, tem_frase


class Caminho(StrEnum):
    NOTICIA = "noticia"  # frase, com link ou sem
    LOJA = "loja"
    SEM_PROGRAMAS = "sem_programas"
    SEM_ENDERECO = "sem_endereco"
    DUVIDA = "duvida"


_AUTOMATICA = "Resposta automática do Sentinela."
PERGUNTAS = {
    Caminho.SEM_PROGRAMAS: (
        "Não abro link do Instagram, do Facebook nem do Threads, porque a regra deles não deixa programas. "
        f"Mande um print do post, ou copie o texto. Se for anúncio de loja, mande o endereço do site dela. {_AUTOMATICA}"
    ),
    Caminho.SEM_ENDERECO: f"Para olhar uma loja, preciso do endereço do site dela, como loja.com.br. Link encurtado não serve. {_AUTOMATICA}",
    Caminho.DUVIDA: (
        "Não sei se isto é uma loja ou uma notícia. Mande só o link, um por vez, "
        f"com a palavra loja ou a palavra notícia na frente. {_AUTOMATICA}"
    ),
}

# Endereço escrito sem `https://`. Só conta quando a mensagem é só ele ou fala de compra: "acabou.com isso" não é um site
_SOLTO = re.compile(r"(?<![\w@./-])(?:[a-z0-9-]{1,63}\.){1,5}(?:com|net|org|shop|store|online|site|br|watch)(?![\w-])(?:/[^\s?]*(?:\?\S+)?)?", re.I)

# O link copiado de um anúncio passa pela Meta, e o endereço de verdade vai escrito dentro dele. Ler esse endereço não abre nada
_EMBRULHO = re.compile(r"https?://lm?\.(?:instagram|facebook)\.com/\S*?[?&]u=(https?%3A%2F%2F[^&\s]+)\S*", re.I)
_ENCURTADORES = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "ow.ly", "rb.gy", "encurtador.com.br", "amzn.to", "linktr.ee"}

# As palavras, já sem acento nem pontuação
_ESSA = r"(?: (?:n?ess[ea]|n?est[ea]|n?[ao]|em))? (?:loja|site)\b"
_LOJA_BOA = re.compile(
    rf"\b(?:loja|site)\b.{{0,60}}\b(?:confiavel|confianca|segur[oa])\b|\bcomprar\b.{{0,30}}\b(?:loja|site)\b|\b(?:confiavel|confiar|segur[oa]){_ESSA}"
)
_LOJA_RUIM = re.compile(rf"\b(?:loja|site) eh? (?:um |uma )?(?:golpe|fraude|fals[oa])\b|\b(?:golpe|fraude|fals[oa]){_ESSA}")  # só com "?": sem ele, é manchete
_COMPRAR = re.compile(r"\b(?:posso|da pra|da para|vale a pena|seguro|alguem ja) compr(?:ar|ou)\b")
_ANUNCIO = re.compile(r"\b(?:frete gratis|compre (?:ja|agora|aqui)|ultimas unidades|cupom de desconto)\b|\d% off\b")
_FALA_DE_COMPRA = re.compile(r"\b(?:produto|compr(?:ei|ar|ou|a)|promocao|desconto)\b")

# O endereço. Vem antes o que é de loja, porque loja também tem pasta de esporte ou de tecnologia
_PASTAS_DE_LOJA = {
    "product", "products", "produto", "produtos", "collections", "categoria-produto", "cart", "carrinho", "checkout", "sacola",
    "shop", "store", "loja", "dp", "depto", "departamento", "busca",
}  # fmt: skip
_CAMPOS_DE_LOJA = {"variant", "sku", "skuid", "idsku", "product_id", "cor", "tamanho", "color", "size"}
_NOME_DE_LOJA = re.compile(r"loja|(?<!work)shop|(?<!re)store")
_MEDIDA = re.compile(r"-\d+(?:ml|l|w|v|gb|tb|mah)(?=[-./]|$)")  # garrafa-1l, air-fryer-1500w. Sem g, kg e mm: 5g, droga e chuva são notícia
_PASTAS_DE_NOTICIA = {
    "noticia", "noticias", "news", "materia", "materias", "reportagem", "reportagens", "article", "articles", "artigo", "artigos",
    "coluna", "colunas", "opiniao", "blog", "blogs", "politica", "economia", "brasil", "mundo", "internacional", "eleicoes", "poder",
    "cotidiano", "justica", "ultimas-noticias",
}  # fmt: skip
_MESES = (
    "jan fev mar abr mai jun jul ago set out nov dez janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro "
    "feb apr may aug sep oct dec january february march april june july august september october november december"
)
_DATA = re.compile(rf"/(?:19|20)\d{{2}}[/-](?:0?[1-9]|1[0-2]|{_MESES.replace(' ', '|')})(?:[/-]|$)")
# "decreto-confirma-salario-minimo". Sem "como", "que" e "para", que também aparecem em nome de livro e de produto
_MANCHETE = re.compile(
    r"[/-](?:nao|vai|vao|sera|serao|devem?|diz|dizem|veja|entenda|saiba|confira|apos|nega|confirma|anuncia|explica|porque|governo)(?=[-./]|$)"
)


@dataclass(frozen=True)
class Escolha:
    caminho: Caminho
    loja: str = ""
    fechado: bool = False  # veio um link que não se abre junto do que será checado


def desembrulhar(mensagem: str) -> str:
    return _EMBRULHO.sub(lambda achado: unquote(achado[1]), mensagem)


def escolher(mensagem: str, na_lista: Callable[[str], bool]) -> Escolha:
    """`na_lista` diz se o site está numa lista oficial de sites a evitar."""
    texto, links = separar_links(mensagem)
    soltos, resto = [f"https://{s}" for s in _SOLTO.findall(texto)], _SOLTO.sub(" ", texto)
    dito = normalizar(re.sub(r"\[link \d+\]", " ", resto))
    pergunta = "?" in resto
    de_compra = any(p.search(dito) for p in (_LOJA_BOA, _COMPRAR, _ANUNCIO)) or (pergunta and bool(_LOJA_RUIM.search(dito)))
    com_frase = tem_frase(resto)
    links += [s for s in soltos if de_compra or not com_frase or proibe_programas(_host(s))]
    abertos = [link for link in links if not proibe_programas(_host(link))]
    if links and not abertos:
        return Escolha(Caminho.NOTICIA, fechado=True) if com_frase and not de_compra else Escolha(Caminho.SEM_PROGRAMAS)
    if not abertos:
        return Escolha(Caminho.SEM_ENDERECO if pergunta and _LOJA_BOA.search(dito) else Caminho.NOTICIA)

    fechado = len(abertos) < len(links)
    respondido = None if com_frase else next((c for c in (Caminho.LOJA, Caminho.NOTICIA) if c in dito.split()), None)
    e_noticia = com_frase and not _FALA_DE_COMPRA.search(dito)
    palpite = Caminho.LOJA if de_compra else Caminho.NOTICIA if e_noticia else Caminho.DUVIDA
    caminhos = {respondido or _pelo_endereco(link, na_lista) or palpite for link in abertos}
    lojas = {sem_www(_host(link)) for link in abertos}
    if lojas == {""}:
        return Escolha(Caminho.NOTICIA, fechado=fechado)  # endereço torto: o núcleo recusa e explica
    if caminhos == {Caminho.LOJA} and len(lojas) == 1:
        loja = lojas.pop()
        return Escolha(Caminho.SEM_ENDERECO) if loja in _ENCURTADORES else Escolha(Caminho.LOJA, loja, fechado)
    return Escolha(Caminho.NOTICIA, fechado=fechado) if caminhos == {Caminho.NOTICIA} else Escolha(Caminho.DUVIDA)


def _host(link: str) -> str:
    try:
        return host_de(link)
    except EnderecoRecusado:
        return ""


def _pelo_endereco(link: str, na_lista: Callable[[str], bool]) -> Caminho | None:
    host = _host(link)
    if na_lista(sem_www(host)):
        return Caminho.LOJA
    if host.endswith(FINAIS_OFICIAIS):
        return Caminho.NOTICIA
    partes = urlsplit(link.lower())
    pastas = [p for p in partes.path.split("/") if p]
    depois = pastas[pastas.index("p") + 1 :] if "p" in pastas else None
    codigo = depois == [] or any("-" not in p and re.search(r"\d", p) for p in depois or [])  # /pato/p, /p/MLB123. Boletim usa /p/titulo-do-texto
    nomes = {*pastas, *host.split(".")}
    if codigo or nomes & _PASTAS_DE_LOJA or _CAMPOS_DE_LOJA.intersection(parse_qs(partes.query, keep_blank_values=True)) or _NOME_DE_LOJA.search(host):
        return Caminho.LOJA
    if _DATA.search(partes.path) or nomes & _PASTAS_DE_NOTICIA:
        return Caminho.NOTICIA
    return Caminho.NOTICIA if _MANCHETE.search(partes.path) else Caminho.LOJA if _MEDIDA.search(partes.path) else None
