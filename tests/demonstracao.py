"""Duas semanas de uso inventado, passando pelo núcleo de verdade, para ver o painel cheio.

    uv run python tests/demonstracao.py painel-de-exemplo.html

Com `--ensaio`, cria uma pasta com um sistema inventado, ligado e com uma resposta errada, para uma pessoa
ensaiar a parada e a correção (docs/nucleo.md):

    uv run python tests/demonstracao.py --ensaio pasta-nova

Nenhum número daqui descreve uso, custo ou acerto reais: modelo, busca, canal e tempos são simulados.
"""

from __future__ import annotations

import random
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

from pecas import ALEGACAO, BOA, HOJE, Mundo, pagina, sempre

from sentinela import indicadores, painel
from sentinela.config import Limites
from sentinela.correcao import Correcoes
from sentinela.tipos import Conclusao

DIAS = 14
CONCLUSOES = ("confirmado", "contradito", "contradito", "contradito", "enganoso_por_contexto", "inconclusivo")


def encher(mundo: Mundo, semente: int = 22) -> None:
    sorte = random.Random(semente)
    mundo.limites = Limites(teto_diario=100_000_000, pedidos_por_pessoa_por_dia=1000)
    inicio = HOJE - timedelta(days=DIAS - 1)
    pedido = 0
    for dia in range(DIAS):
        for _ in range(sorte.randint(6, 22)):
            pedido += 1
            mundo.agora = inicio + timedelta(days=dia, minutes=sorte.randint(-300, 300))
            _uma_mensagem(mundo, sorte, pedido)
    mundo.agora = HOJE + timedelta(hours=6)


def _uma_mensagem(mundo: Mundo, sorte: random.Random, pedido: int) -> None:
    modelo, reserva = mundo.modelo, mundo.reserva
    ruim_hoje = (mundo.agora - HOJE).days == -5  # um dia de fornecedor instável
    for peca, media in ((modelo, 2.5), (reserva, 4), (mundo.busca, 0.8), (mundo.leitor, 1.2)):
        peca.demora = lambda media=media: mundo.avancar(seconds=sorte.lognormvariate(0, 0.6) * media)
    boa = {**BOA, "conclusao": sorte.choice(CONCLUSOES)}
    partes = [f"{ALEGACAO[:-1]}, caso {pedido}.", f"Outra parte do caso {pedido}."][: sorte.choice((1, 1, 1, 2))]
    modelo.entendimentos = sempre(mundo.entendeu(*partes))
    # A segunda parte lê a página de novo, e o trecho dela tem outro número.
    modelo.conclusoes = [boa, {**boa, "conclusao": sorte.choice(CONCLUSOES), "trechos": [2]}][: len(partes)]
    reserva.conclusoes = sempre(boa)
    mundo.usar_paginas(pagina())
    mundo.canal.erro = None

    acaso = sorte.random()
    if acaso < (0.45 if ruim_hoje else 0.03):
        modelo.conclusoes = reserva.conclusoes = sempre(TimeoutError())
    elif acaso < 0.55 and ruim_hoje:
        modelo.conclusoes = sempre(TimeoutError())
    elif acaso < 0.05:
        mundo.canal.erro = ConnectionError()
    elif acaso < 0.08:
        modelo.conclusoes = sempre({**BOA, "conclusao": "talvez"})
    elif acaso < 0.12:
        modelo.conclusoes = [{**BOA, "trechos": [99]}, boa]
    elif acaso < 0.20:
        mundo.busca.resultados = ["https://fora.exemplo.com/x"]
    elif acaso < 0.32:
        modelo.entendimentos = sempre(mundo.entendeu(recusa=sorte.choice(("opiniao", "previsao", "sem_alegacao"))))

    r = mundo.perguntar(de=f"pessoa-{sorte.randint(1, 60)}")
    if mundo.canal.ids and sorte.random() < 0.93:
        mundo.registro.confirmar_entrega(mundo.canal.ids[-1], "confirmada")
    if r.check_ids and sorte.random() < 0.05:
        _contestar(mundo, r.check_ids[0], procede=sorte.random() < 0.6, dias=sorte.randint(1, 3))


def _contestar(mundo: Mundo, check: str, *, procede: bool, dias: int) -> None:
    antes = mundo.agora
    correcoes = Correcoes(mundo.registro, hoje=lambda: mundo.agora.date())
    analise = correcoes.contestar(check, "Está errado.", contato="contato@exemplo.org")
    mundo.avancar(days=dias)
    correcoes.avaliar(analise, "Avaliação inventada.", procede=procede)
    if procede:
        correcoes.corrigir(
            analise,
            tipo="substancial",
            conclusao=Conclusao.INCONCLUSIVO,
            motivo="A fonte não basta.",
            limite="Exemplo.",
            trechos=mundo.registro.versao_vigente(check).trechos,
            nota="Exemplo de correção.",
            responsavel="Exemplo",
            caso_de_teste="exemplo",
        )
    else:
        correcoes.manter(analise)
    mundo.agora = antes


def ensaio(pasta: Path) -> None:
    if pasta.exists():
        sys.exit(f"{pasta} já existe, e nada foi mudado. Escolha outro nome.")
    pasta.mkdir()
    mundo = Mundo(pasta)
    mundo.modelo.conclusoes = [
        {
            "conclusao": "contradito",
            "motivo": "A Constituição torna o voto obrigatório para todos os maiores de 18 anos.",
            "trechos": [1],
            "limite": "Não trata de outras obrigações eleitorais.",
        }
    ]
    (check,) = mundo.perguntar().check_ids
    mundo.registro.pedir_aviso(check, "pessoa-inventada-1")
    mundo.modelo.entendimentos = [mundo.entendeu("O voto é obrigatório para quem tem 18 anos.")]
    mundo.modelo.conclusoes = [{**BOA, "motivo": "A Constituição obriga os maiores de 18 anos a votar."}]
    mundo.perguntar("O voto é obrigatório para quem tem 18 anos.")
    mundo.fechar()
    print(f"Pronto: {mundo.banco} e {mundo.arquivo_de_parada}. Tudo ali é inventado.")


if __name__ == "__main__":
    if sys.argv[1] == "--ensaio":
        ensaio(Path(sys.argv[2]))
        sys.exit()
    with tempfile.TemporaryDirectory() as pasta:
        mundo = Mundo(Path(pasta))
        encher(mundo)
        fim = mundo.agora.astimezone(mundo.fuso)
        numeros = indicadores.calcular(
            mundo.banco, de=fim.date() - timedelta(days=DIAS - 1), ate=fim.date(), agora=fim, testes=True
        )
        Path(sys.argv[1]).write_text(painel.montar(numeros, parada=mundo.parada.estado(), agora=fim), "utf-8")
        mundo.fechar()
