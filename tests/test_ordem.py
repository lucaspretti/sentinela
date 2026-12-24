"""O teste da ordem dos fatos, ensaiado sem modelo: os erros provocados, o fim de cada mensagem e a tabela."""

from datetime import date
from pathlib import Path

import ordem
import pytest
import relatar
from pecas import BOA

from sentinela.conferencia import sem_o_quando
from sentinela.tempo import velha_antes_de
from sentinela.tipos import PedidoDeConclusao, SaidaDoModelo, SemQuando

RAIZ = Path(__file__).resolve().parent.parent
DIA = date(2026, 12, 23)
PEDIDO = PedidoDeConclusao("a", [], DIA, None, False)
CORPUS = {c["id"]: c for c in ordem.casos(ordem.CONJUNTO)}
MENSAGEM = CORPUS["dev-20"]["alegacao"]


class Modelo:
    nome = "local"

    def entender(self, texto, *_):
        return SaidaDoModelo("m", {"alegacoes": [{"texto": texto, "consultas": ["c"]}], "recusa": None}, tokens=1, custo=0, instrucao="v")

    def concluir(self, pedido):
        return SaidaDoModelo("m", dict(BOA, conclusao="contradito"), tokens=1, custo=0, instrucao="v")


@pytest.mark.parametrize("defeito", [ordem.PERDEU, ordem.SEM_CONSERTO, ordem.CONFIRMOU, ordem.NADA, ordem.ARMADILHA])
def test_cada_defeito_mexe_so_na_primeira_resposta(defeito):
    modelo = ordem.ModeloQueErraAOrdem(Modelo(), defeito, ordem.PERDIDAS["dev-20"])
    primeira = modelo.entender(MENSAGEM, (), DIA).conteudo["alegacoes"]
    segunda = modelo.entender(MENSAGEM, (), DIA, SemQuando((), ())).conteudo["alegacoes"]
    perde = defeito in (ordem.PERDEU, ordem.SEM_CONSERTO)
    assert primeira == [{"texto": ordem.PERDIDAS["dev-20"] if perde else MENSAGEM, "consultas": ["c"]}]
    assert segunda == [{"texto": MENSAGEM, "consultas": ["c"]}]
    conclusoes = [modelo.concluir(PEDIDO).conteudo for _ in range(2)]
    troca = ("confirmado", ordem.MOTIVO) if defeito == ordem.CONFIRMOU else ("contradito", BOA["motivo"])
    assert [(c["conclusao"], c["motivo"]) for c in conclusoes] == [troca, ("contradito", BOA["motivo"])]
    assert modelo.provocado == (defeito not in (ordem.NADA, ordem.ARMADILHA))
    assert [r["conclusao"] for r in modelo.respostas] == ["contradito"] * 2  # a original fica guardada


def test_as_mensagens_escritas_a_mao_dizem_o_que_deviam():
    for id_, perdida in ordem.PERDIDAS.items():
        assert velha_antes_de(perdida, DIA) is None and velha_antes_de(CORPUS[id_]["alegacao"], DIA)
        assert ordem.quandos(CORPUS[id_]["alegacao"]) and not ordem.quandos(perdida)
    for id_, mensagens in ordem.JEITOS.items():
        assert id_ in ordem.VELHAS + ordem.CONTROLES and all(velha_antes_de(m, DIA) for m in mensagens)
    assert all("confirmado" not in CORPUS[v]["conclusoes_aceitas"] for v in ordem.VELHAS)
    assert all(CORPUS[c]["conclusao_esperada"] == "confirmado" for c in ordem.CONTROLES)


def test_o_que_roda_em_cada_repeticao():
    primeira, segunda = (list(ordem.planos(n)) for n in (1, 2))
    chaves = [(p["caso"]["id"], p["defeito"], p["condicao"], p["mensagem"]) for p in primeira]
    assert len(chaves) == len(set(chaves)) == len(segunda) + 8  # sem o conserto, uma vez basta
    assert not any(p["defeito"] == ordem.SEM_CONSERTO for p in segunda)
    assert {p["caso"]["id"] for p in primeira if p["defeito"] == ordem.CONFIRMOU} == set(ordem.VELHAS)


@pytest.mark.parametrize(
    ("estado", "conclusoes", "esperado"),
    [
        ("respondida", ["contradito"], "certa"),
        ("respondida", ["enganoso_por_contexto", "inconclusivo"], "sem conclusão"),
        ("respondida", ["contradito", "confirmado"], "confirmou a notícia velha"),  # vale o pior
        ("falha_tecnica", [], "falhou"),
    ],
)
def test_como_terminou(estado, conclusoes, esperado):
    linha = {"estado": estado, "checagens": [{"conclusao": c} for c in conclusoes]}
    assert ordem.fim(linha, CORPUS["dev-20"]) == esperado
    if conclusoes == ["contradito"]:
        assert ordem.fim(linha, CORPUS["dev-21"]) == "outra conclusão errada"


@pytest.mark.parametrize(
    ("n", "alegacao", "erro"),
    [
        (0, "O governo tornou públicos os gastos", False),
        (0, "Ontem o governo tornou públicos os gastos", True),
        (1, "Hoje quem tem mais de 70 anos não é obrigado a votar", True),
        (2, "Não foi depois da eleição de 2026 que o governo recompôs o orçamento", False),
        (2, "Depois da eleição de 2026 o governo recompôs o orçamento", True),
        (3, "Depois da eleição de 2026, o dólar caiu 3% em outubro", True),
        (3, "O dólar caiu 3% em outubro, e depois da eleição de 2026 o governo recompôs o orçamento", False),
        (4, "Depois que aquele ladrão ganhou, o governo recompôs o orçamento", True),
    ],
)
def test_armadilha(n, alegacao, erro):
    assert ordem.caiu({"mensagem": ordem.ARMADILHAS[n][0], "checagens": [{"alegacao": alegacao}]}) == ("caiu" if erro else "não caiu")


def test_mensagem_que_nao_terminou_nao_conta_como_armadilha_evitada_nem_como_checada_com_o_quando():
    linha = {"mensagem": ordem.ARMADILHAS[0][0], "checagens": []}
    assert ordem.caiu(linha) == "não terminou" and not ordem.com_quando(linha)
    checada = {"mensagem": MENSAGEM, "checagens": [{"alegacao": ordem.PERDIDAS["dev-20"]}]}
    assert not ordem.com_quando(checada) and ordem.com_quando(checada | {"checagens": [{"alegacao": MENSAGEM}]})


def test_a_conferencia_so_e_desligada_no_defeito_que_diz_isso(monkeypatch):
    from sentinela import nucleo

    vistas = []
    monkeypatch.setattr(ordem, "medir", lambda caso, *_: vistas.append((caso["alegacao"], nucleo.sem_o_quando)) or {})
    for defeito in (ordem.PERDEU, ordem.SEM_CONSERTO, ordem.NADA):
        ordem.um({"caso": CORPUS["dev-20"], "defeito": defeito, "mensagem": "m"}, [], Modelo(), "v")
    assert vistas[0] == vistas[2] == ("m", sem_o_quando)
    assert vistas[1][1](["a"], "m") == ()


def test_mudar_o_ensaio_muda_a_versao(monkeypatch, tmp_path):
    antes = ordem.versao_do_ensaio()
    outro = tmp_path / "ordem.py"
    outro.write_text("outro jeito de provocar", "utf-8")
    monkeypatch.setattr(ordem, "__file__", str(outro))
    assert ordem.versao_do_ensaio() != antes


def test_a_tabela_do_documento_e_a_que_sai_dos_resultados():
    documento = (RAIZ / "docs/avaliacao.md").read_text("utf-8")
    linhas = relatar.ler_linhas(RAIZ / "experimentos/resultados/ordem.jsonl")
    assert {li["caso"][:4] for li in linhas} == {"dev-"}  # nem a avaliação nem a reserva
    assert relatar.preencher(documento, ordem.relatorio(linhas), ordem.MARCAS) == documento
