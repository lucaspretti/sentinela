"""Contestar e corrigir pelo terminal. As regras estão em `correcao.py`; aqui ficam as perguntas.

Quem analisa vê a alegação, as fontes e o erro apontado. Quem pediu, e quantas pessoas pediram, só
aparece depois da decisão. Nada é publicado sem uma prévia e uma palavra de confirmação.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, timedelta
from typing import Any

from . import resposta
from .conferencia import (
    MAX_LIMITE,
    MAX_MOTIVO,
    MAX_NOTA,
    Reprovada,
    conferir_citacoes,
    conferir_texto,
    em_linha,
    numeros_sem_trecho,
)
from .config import Limites
from .correcao import PRAZO_DIAS, Caso, Correcoes
from .enderecos import EnderecoRecusado, analisar
from .evidencia import ordenar
from .filtro import sem_invisiveis
from .leitura import LeitorSeguro, PaginaRecusada
from .registro import Registro, Versao
from .tipos import Leitor, Trecho

TRECHOS_MOSTRADOS = 5
_CONCLUSOES = tuple(resposta.ROTULOS.items())
_TIPOS = (
    ("forma", "Forma: erro de digitação ou de redação, sem nota"),
    ("acrescimo", "Acréscimo: fonte nova, mesma conclusão"),
    ("substancial", "Substancial: a fonte não sustentava a frase"),
)
_PORQUE = {
    "tamanho_invalido": "está vazio ou comprido demais",
    "endereco_no_texto": "tem um endereço de site ou de e-mail; a fonte já vai com o link",
    "nega_automacao": "dá a entender que a checagem foi feita ou revisada por gente",
    "texto_ilegivel": "tem palavras grudadas ou letras de outro alfabeto",
    "dado_pessoal_no_texto": "tem dado pessoal, como telefone ou e-mail",
    "sem_citacao": "precisa de ao menos um trecho",
    "citacao_inexistente": "esse trecho não existe",
    "fonte_posterior": "a fonte é de depois de hoje",
}


class Desistiu(Exception):
    """A pessoa não digitou a palavra que confirma."""


def leitor_de_paginas(hoje: date) -> Leitor:
    return LeitorSeguro(Limites(), hoje=lambda: hoje)


# Perguntas


def _porque(erro: Exception) -> str:
    return _PORQUE.get(str(erro), str(erro))


def _perguntar(pergunta: str, conferir: Callable[[str], Any], *, padrao: Any = None) -> Any:
    """Repete até a resposta servir. Com `padrao`, Enter fica com o que já estava."""
    while True:
        fim = "" if padrao is None else " [Enter mantém]"
        escrito = input(f"{pergunta}{fim}{' ' if pergunta.endswith('?') and not fim else ': '}").strip()
        if not escrito and padrao is not None:
            return padrao
        try:
            return conferir(escrito)
        except (Reprovada, EnderecoRecusado, ValueError) as erro:
            print(f"  Não serve: {_porque(erro)}.")


def _preenchido(escrito: str) -> str:
    if not escrito:
        raise ValueError("falta escrever")
    return escrito


def _sim(pergunta: str) -> bool:
    def conferir(escrito: str) -> bool:
        if escrito.lower() not in ("s", "sim", "n", "não", "nao"):
            raise ValueError("responda s ou n")
        return escrito.lower().startswith("s")

    return _perguntar(f"{pergunta} (s/n)", conferir)


def _escolher(pergunta: str, opcoes: Sequence[tuple[Any, str]], *, padrao: Any = None) -> Any:
    def conferir(escrito: str) -> Any:
        if not escrito.isdecimal() or not 1 <= int(escrito) <= len(opcoes):
            raise ValueError(f"digite um número de 1 a {len(opcoes)}")
        return opcoes[int(escrito) - 1][0]

    for numero, (_, texto) in enumerate(opcoes, 1):
        print(f"  {numero}. {texto}")
    return _perguntar(pergunta, conferir, padrao=padrao)


def _enderecos(pergunta: str, *, abrir: Callable[[str], None] = lambda _: None) -> list[str]:
    """Um por vez, até a pessoa dar Enter sem escrever nada."""
    achados: list[str] = []

    def conferir(escrito: str) -> str:
        if escrito:
            url = analisar(escrito if "://" in escrito else f"https://{escrito}").url
            abrir(url)
            achados.append(url)
        return escrito

    while _perguntar(f"{pergunta} (Enter para seguir)", conferir):
        pass
    return achados


def confirmar(palavra: str, pergunta: str) -> bool:
    return input(f"Digite {palavra} para {pergunta}: ") == palavra


# O que aparece


def _dia(dia: date) -> str:
    return dia.strftime("%d/%m/%Y")


def _resumo(v: Versao) -> str:
    situacao = ", fora do ar" if v.situacao == "em_revisao" else ""
    return f'{v.check_id[:8]}, {_dia(v.verificado_em)}{situacao}. {resposta.ROTULOS[v.conclusao]}: "{v.alegacao}"'


def _mostrar_trecho(t: Trecho) -> None:
    publicada = f", publicada em {_dia(t.publicada_em)}" if t.publicada_em else ""
    print(f'  [{t.numero}] {em_linha(t.nome)}{publicada}\n      {t.endereco}\n      "{em_linha(t.texto)}"')


def _mostrar_ligados(titulo: str, trechos: Sequence[Trecho], assunto: str) -> None:
    """Uma página tem centenas de trechos. Aparecem os que mais tratam do assunto."""
    if trechos:
        print(titulo)
        for i in sorted(ordenar([t.texto for t in trechos], assunto)[:TRECHOS_MOSTRADOS]):
            _mostrar_trecho(trechos[i])


def _mostrar_caso(caso: Caso) -> None:
    v = caso.versao
    print(f'Alegação: "{v.alegacao}"')
    print(f"Resposta dada em {_dia(v.verificado_em)}, versão {v.numero}: {resposta.ROTULOS[v.conclusao]}")
    print(f"  Motivo: {v.motivo}\n  Limite: {v.limite}\nTrechos citados:")
    for trecho in caso.citados:
        _mostrar_trecho(trecho)
    print(f"Erro apontado: {em_linha(caso.apontamento)}")
    for url in caso.evidencias:
        print(f"  Prova mandada (não foi aberta): {url}")


# Contestar


def contestar(registro: Registro, termo: str, hoje: date) -> None:
    achadas = registro.procurar_checagens(termo)
    if not achadas:
        raise ValueError("nenhuma checagem com esse começo de id nem com essas palavras")
    if len(achadas) > 1:
        versao = _escolher("Qual delas?", [(v, _resumo(v)) for v in achadas])
    else:
        (versao,) = achadas
        print(_resumo(versao))
    print(f"  Motivo: {versao.motivo}")

    apontamento = _perguntar("O que a pessoa diz que está errado?", _preenchido)
    provas = _enderecos("Endereço que ela mandou como prova")
    contato = ""
    if registro.guarda_pessoas:
        contato = input("Contato dela, para a resposta (Enter se não deixou): ").strip()
    else:
        print("Sem a chave SENTINELA_CHAVE_DE_PSEUDONIMO, o contato não pode ser guardado. Anote fora daqui.")

    correcoes = Correcoes(registro, hoje=lambda: hoje)
    contestacao = correcoes.contestar(versao.check_id, apontamento, contato=contato, evidencias=provas)
    if not correcoes.esta_aberta(contestacao):
        print("Esta checagem já foi analisada e mantida, e não veio prova nova. O pedido foi contado.")
        return
    if versao.situacao == "em_revisao":
        print("A checagem já está fora do ar.")
    elif _sim("O indício é sério? Tirar do ar enquanto alguém analisa?"):
        correcoes.suspender(contestacao)
        print("Fora do ar: quem perguntar recebe que ela está em revisão.")
    print(f"Contestação {contestacao[:8]} aberta. Responder até {_dia(hoje + timedelta(days=PRAZO_DIAS))}.")


def listar(registro: Registro, hoje: date) -> None:
    abertas = Correcoes(registro, hoje=lambda: hoje).abertas()
    for aberta in abertas:
        print(_linha_da_aberta(aberta.contestacao, aberta.versao, aberta.desde, hoje))
    if not abertas:
        print("Nenhuma contestação aberta.")


def _linha_da_aberta(contestacao: str, versao: Versao, desde: date, hoje: date) -> str:
    prazo = desde + timedelta(days=PRAZO_DIAS)
    atraso = " ATRASADA." if hoje > prazo else ""
    fora = " Fora do ar." if versao.situacao == "em_revisao" else ""
    return f'{contestacao[:8]}, responder até {_dia(prazo)}.{atraso}{fora} "{versao.alegacao}"'


# Analisar


def analisar_uma(registro: Registro, comeco: str, hoje: date) -> None:
    correcoes = Correcoes(registro, hoje=lambda: hoje)
    abertas = [a for a in correcoes.abertas() if a.contestacao.startswith(comeco)]
    if not abertas:
        raise ValueError("nenhuma contestação aberta com esse começo de id" if comeco else "nenhuma contestação aberta")
    contestacao = abertas[0].contestacao
    if len(abertas) > 1:
        contestacao = _escolher(
            "Qual delas?", [(a.contestacao, _linha_da_aberta(a.contestacao, a.versao, a.desde, hoje)) for a in abertas]
        )
    caso = correcoes.abrir(contestacao)
    _mostrar_caso(caso)
    assunto = f"{caso.versao.alegacao} {caso.apontamento}"
    outros = [t for t in registro.trechos_da_execucao(caso.versao.run_id) if t.numero not in caso.versao.trechos]
    _mostrar_ligados("Outros trechos que a checagem já tinha aberto, os mais ligados ao assunto:", outros, assunto)

    avaliacao = _perguntar("A resposta está certa ou errada, e por quê? Escreva olhando os trechos", _preenchido)
    procede = _sim("Então o erro procede?")
    correcoes.avaliar(contestacao, avaliacao, procede=procede)
    if procede:
        _corrigir(registro, correcoes, contestacao, caso, assunto, hoje)
        print("Corrigida. A versão antiga continua guardada, marcada como substituída.")
    else:
        if not confirmar("MANTER", "manter a resposta como está"):
            raise Desistiu
        correcoes.manter(contestacao)
        print("Mantida. A resposta volta a circular.")
    _quem_avisar(registro, correcoes, contestacao, caso, corrigida=procede)


def _corrigir(
    registro: Registro, correcoes: Correcoes, contestacao: str, caso: Caso, assunto: str, hoje: date
) -> None:
    v = caso.versao
    leitor = leitor_de_paginas(hoje)

    def abrir(url: str) -> None:
        try:
            pagina = leitor.ler(url)
        except PaginaRecusada as recusada:
            raise ValueError(f"a página não abriu ({recusada.motivo})") from None
        numeros = registro.guardar_pagina(v.run_id, pagina)
        if not numeros:
            raise ValueError("a página não tem texto")
        _mostrar_ligados("  Trechos desta página, os mais ligados ao assunto:", registro.trechos(v.run_id, numeros), assunto)

    def citar(escrito: str) -> list[int]:
        partes = escrito.replace(",", " ").split()
        if not all(p.isdecimal() for p in partes):
            raise ValueError("escreva só os números dos trechos, como 1, 3")
        numeros = conferir_citacoes(
            [int(p) for p in partes], ler_trecho=lambda n: registro.trecho(v.run_id, n), mostrados=None, referencia=hoje
        )
        return list(numeros)

    campos: dict[str, Any] = {
        "trechos": list(v.trechos), "conclusao": v.conclusao, "motivo": v.motivo, "limite": v.limite,
        "nota": None, "responsavel": None, "caso_de_teste": None,
    }  # fmt: skip
    while True:
        _enderecos("Endereço de uma fonte nova para citar", abrir=abrir)
        campos["trechos"] = _perguntar(
            f"Números dos trechos que provam a resposta certa, agora {campos['trechos']}", citar, padrao=campos["trechos"]
        )
        campos["conclusao"] = _escolher(
            f"Conclusão certa, agora {resposta.ROTULOS[campos['conclusao']]}", _CONCLUSOES, padrao=campos["conclusao"]
        )
        campos["motivo"] = _perguntar("Motivo, em até duas frases", lambda t: conferir_texto(t, MAX_MOTIVO), padrao=campos["motivo"])
        campos["limite"] = _perguntar(
            "Limite: o que a checagem não cobre", lambda t: conferir_texto(t, MAX_LIMITE), padrao=campos["limite"]
        )
        mudou = campos["conclusao"] != v.conclusao
        campos["tipo"] = "substancial" if mudou else _escolher("Tipo de correção", _TIPOS)
        if campos["tipo"] == "forma":
            campos["nota"] = ""
        else:
            print("  A próxima linha sai na resposta, para qualquer pessoa ler. Não cite quem avisou.")
            if mudou:
                print(f"  Antes dela já vai escrito: {resposta.era(v.conclusao)}")
            pergunta = "o que a fonte nova acrescenta" if campos["tipo"] == "acrescimo" else "o que estava errado e por quê"
            campos["nota"] = _perguntar(
                f"Em até duas frases, {pergunta}",
                lambda t: conferir_texto(t, MAX_NOTA),
                padrao=campos["nota"] or None,
            )
        campos["responsavel"] = _perguntar("Quem é você?", _preenchido, padrao=campos["responsavel"])
        campos["caso_de_teste"] = _perguntar(
            "Qual issue ou teste guarda este erro, para ele não voltar?", _preenchido, padrao=campos["caso_de_teste"]
        )

        previa = correcoes.ensaiar(contestacao, **campos)
        citados = registro.trechos(previa.run_id, previa.trechos)
        print(f"\nÉ isto que vai sair, com o detalhe embaixo:\n\n{resposta.expandida(resposta.Checada(previa, citados))}\n")
        faltam = numeros_sem_trecho(previa.motivo, "\n".join(t.texto for t in citados), previa.alegacao, hoje)
        if faltam:
            print(f"Atenção: o motivo traz {', '.join(faltam)}, e nenhum trecho citado diz isso.\n")
        if confirmar("CORRIGIR", "publicar esta correção"):
            correcoes.corrigir(contestacao, **campos)
            return
        if not _sim("Mudar alguma coisa e ver de novo?"):
            raise Desistiu


def _quem_avisar(registro: Registro, correcoes: Correcoes, contestacao: str, caso: Caso, *, corrigida: bool) -> None:
    contatos = correcoes.contatos(contestacao)
    print(f"Foi contestada em {caso.vezes} {'pedido' if caso.vezes == 1 else 'pedidos'}.")
    print("Responder a quem pediu: " + (", ".join(map(sem_invisiveis, contatos)) or "ninguém deixou contato guardado") + ".")
    if corrigida:
        avisar = registro.destinatarios_de_aviso(caso.versao.check_id)
        print("Avisar, no mesmo canal, quem quis saber de mudanças: " + (", ".join(map(sem_invisiveis, avisar)) or "ninguém pediu") + ".")
    if contatos or corrigida:
        print("O Sentinela não envia nenhum desses avisos sozinho.")
