import re
import sqlite3
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from demonstracao import encher
from pecas import ALEGACAO, BOA, HOJE, OUTRA, PESSOA, pagina

from sentinela import avisos, indicadores, operacao, painel, trilha
from sentinela.correcao import Correcoes
from sentinela.indicadores import DEFINICOES, Situacao, percentil
from sentinela.parada import Estado, Nivel
from sentinela.tipos import Conclusao

RAIZ = Path(__file__).resolve().parent.parent
DIA = date(2026, 12, 23)


def calcular(mundo, de=DIA, ate=DIA, testes=True):
    agora = mundo.agora.astimezone(mundo.fuso)
    return indicadores.calcular(mundo.banco, de=de, ate=ate, agora=agora, testes=testes)


def conta(numeros, id_):
    m = numeros.medidas[id_]
    return m.parte, m.todo


def html(mundo, **resto):
    numeros = calcular(mundo, **resto)
    return painel.montar(numeros, parada=mundo.parada.estado(), agora=mundo.agora.astimezone(mundo.fuso))


# As contas, conferidas à mão


@pytest.fixture
def dia_variado(mundo):
    """Sete mensagens: duas certas, uma dupla, uma sem fonte, uma recusa, uma falha e um envio perdido."""
    mundo.modelo.demora = lambda: mundo.avancar(seconds=2)
    mundo.perguntar()
    mundo.modelo.conclusoes = [{**BOA, "conclusao": "inconclusivo"}]
    mundo.perguntar("outra")
    mundo.modelo.entendimentos = [mundo.entendeu("Primeira.", "Segunda.")]
    falsa = {**BOA, "conclusao": "contradito"}
    mundo.modelo.conclusoes = [{**BOA, "trechos": [99]}, falsa, {**falsa, "trechos": [2]}]
    mundo.perguntar("dupla")
    mundo.modelo.entendimentos = [mundo.entendeu(ALEGACAO)]
    mundo.busca.resultados = ["https://fora.exemplo.com/x"]
    mundo.perguntar("sem fonte")
    mundo.usar_paginas(pagina())
    mundo.modelo.entendimentos = [mundo.entendeu(recusa="opiniao")]
    mundo.perguntar("recusa")
    mundo.modelo.entendimentos = [mundo.entendeu(ALEGACAO)]
    mundo.modelo.conclusoes = [TimeoutError()]
    mundo.reserva.conclusoes = [TimeoutError()]
    mundo.perguntar("falha", de=OUTRA)
    mundo.modelo.conclusoes = [BOA]
    mundo.canal.erro = ConnectionError()
    mundo.perguntar("envio perdido", de=OUTRA)
    return mundo


def test_contas(dia_variado):
    n = calcular(dia_variado)
    assert conta(n, "mensagens") == (7, None)
    assert conta(n, "alegacoes") == (7, None)  # 1 + 1 + 2 + 1 + 0 + 1 + 1
    assert conta(n, "checagens") == (5, None)
    assert conta(n, "distintas") == (3, None)
    assert conta(n, "falhas") == (2, 7)
    assert conta(n, "sem_fonte") == (1, 7)
    assert conta(n, "sem_conclusao") == (1, 5)
    assert conta(n, "reprovadas") == (1, 6)  # a citação 99, entre seis conclusões que voltaram
    assert conta(n, "paginas_fechadas") == (1, 7)
    assert n.causas == [("envio_falhou", 1), ("fornecedores_fora", 1)]
    assert n.conclusoes == {
        Conclusao.CONFIRMADO: 2,
        Conclusao.CONTRADITO: 2,
        Conclusao.ENGANOSO: 0,
        Conclusao.INCONCLUSIVO: 1,
    }
    assert [(d.respondidas, d.outras, d.falhas) for d in n.dias] == [(3, 2, 2)]


def test_custo_soma_o_gasto_nas_falhas_e_aponta_o_que_nao_se_sabe(dia_variado):
    n = calcular(dia_variado)
    # 7 entender e 6 concluir a 1.000, 7 buscas a 8.000. As 2 chamadas que falharam não têm custo informado.
    assert n.medidas["custo"].valor == 13_000 + 56_000 == n.dias[0].custo
    assert conta(n, "custo_por_checagem") == (69_000, 5)
    assert conta(n, "custo_desconhecido") == (2, 22)


def test_tempo_por_etapa_inclui_o_que_falhou(dia_variado):
    n = calcular(dia_variado)
    etapas = {e.nome: e for e in n.etapas}
    assert (etapas["concluir"].chamadas, etapas["concluir"].falharam) == (8, 2)
    assert etapas["entender"].mediana == 2000 and etapas["entender"].p95 is None
    assert n.medidas["tempo_p95"].situacao == Situacao.SEM_DADOS
    assert "Precisa de 20 execuções; há 7." in n.medidas["tempo_p95"].detalhe


def test_percentil_e_sempre_um_valor_que_aconteceu():
    assert percentil([], 0.5) is None
    assert percentil([7], 0.95) == 7
    assert percentil([3, 1, 2], 0.5) == 2
    assert percentil(range(1, 101), 0.95) == 95
    assert percentil([1] * 19 + [900], 0.95) == 1 and percentil([1] * 18 + [900] * 2, 0.95) == 900


# O que não é zero


def test_sem_uso_nao_vira_zero_por_cento(mundo):
    n = calcular(mundo)
    assert n.medidas["falhas"].situacao == Situacao.SEM_DADOS
    assert n.medidas["custo"].situacao == Situacao.SEM_DADOS
    assert n.medidas["checagens"].valor == 0  # contagem, sim, pode ser zero
    pagina_vazia = html(mundo)
    assert "Sem dados" in pagina_vazia and "0,0%" not in pagina_vazia and "US$" not in pagina_vazia.split("Ver em tabela")[0]


def test_acerto_e_impacto_aparecem_como_nao_medidos(dia_variado):
    n = calcular(dia_variado)
    for id_ in ("acerto", "sustentacao", "impacto"):
        assert n.medidas[id_].situacao == Situacao.NAO_MEDIDO
        assert re.search(r"#\d+", n.medidas[id_].detalhe)
    assert html(dia_variado).count("Não medido") == 3


def test_teste_e_uso_real_nao_se_misturam(dia_variado):
    real = calcular(dia_variado, testes=False)
    assert real.medidas["mensagens"].valor == 0 and real.medidas["custo"].situacao == Situacao.SEM_DADOS
    assert "Dados de teste" in html(dia_variado) and "Dados de teste" not in html(dia_variado, testes=False)


def test_execucao_que_caiu_no_meio_aparece_como_falha(mundo):
    mundo.registro.abrir_execucao("teste", mundo.agora.astimezone(mundo.fuso))
    assert calcular(mundo).medidas["falhas"].situacao == Situacao.SEM_DADOS  # nesta hora, pode estar rodando
    mundo.avancar(hours=1)
    n = calcular(mundo)
    assert conta(n, "falhas") == (1, 1) and n.causas == [("interrompida", 1)]


def test_periodo(mundo):
    mundo.perguntar()
    mundo.agora = HOJE + timedelta(hours=11)  # 23h em Brasília, já dia 24 em Londres
    mundo.perguntar()
    mundo.avancar(hours=2)
    mundo.perguntar()
    assert [d.respondidas for d in calcular(mundo, ate=DIA + timedelta(days=1)).dias] == [2, 1]
    assert calcular(mundo).medidas["checagens"].valor == 2
    with pytest.raises(ValueError):
        calcular(mundo, de=DIA, ate=DIA - timedelta(days=1))


# Entrega


def test_entrega_confirmada(mundo):
    receptor = avisos.Receptor(mundo.chave_do_canal)
    for estado in ("delivered", "read", "failed", "sent"):
        mundo.perguntar(de=estado)
        corpo = avisos.exemplo_de_entrega(mundo.canal.ids[-1], estado, PESSOA)
        for c in receptor.entregas(corpo, receptor.assinar(corpo)):
            assert mundo.registro.confirmar_entrega(c.id, c.estado)
    n = calcular(mundo)
    assert conta(n, "entregues") == (2, 4)  # lida conta como entregue; aceita sem confirmação, não
    assert not mundo.registro.confirmar_entrega("wamid.desconhecido", "confirmada")
    assert not mundo.registro.confirmar_entrega(mundo.canal.ids[0], "falhou")  # já tinha terminado
    with pytest.raises(avisos.AvisoRecusado):
        receptor.entregas(corpo, "sha256=" + "0" * 64)


def test_canal_que_nao_informa_entrega(mundo):
    mundo.canal.da_ids = False
    mundo.perguntar()
    m = calcular(mundo).medidas["entregues"]
    assert m.situacao == Situacao.NAO_OBSERVADO and m.valor is None


def test_id_de_saida_nao_fica_no_banco(mundo):
    """Como o de entrada, ele traz o telefone de quem recebeu. O resumo some quando deixa de servir."""
    mundo.perguntar()
    assert mundo.canal.ids[0].encode() not in mundo.bytes_guardados()
    resumos = lambda: [li["resumo"] for t, li in mundo.registro.despejar() if t == "entregas"]  # noqa: E731
    assert resumos()[0]
    mundo.registro.confirmar_entrega(mundo.canal.ids[0], "confirmada")
    assert resumos() == [None]
    mundo.perguntar()
    mundo.avancar(days=9)
    mundo.perguntar()
    assert [bool(r) for r in resumos()] == [False, False, True]


# Correções


def test_correcoes(mundo):
    check = mundo.perguntar().check_ids[0]
    correcoes = Correcoes(mundo.registro, hoje=lambda: mundo.agora.date())
    analise = correcoes.contestar(check, "x", contato="a@exemplo.org")
    correcoes.contestar(check, "x", contato="b@exemplo.org")
    mundo.avancar(days=2)
    correcoes.avaliar(analise, "Procede.", procede=True)
    correcoes.corrigir(
        analise, tipo="substancial", conclusao=Conclusao.CONTRADITO, motivo="M.", limite="L.", trechos=[1], nota="N.",
        responsavel="R", caso_de_teste="t",
    )  # fmt: skip
    mundo.perguntar(de=OUTRA)
    n = calcular(mundo, ate=DIA + timedelta(days=2))
    assert conta(n, "contestacoes") == (2, None) and conta(n, "corrigidas") == (1, 1)
    assert n.medidas["dias_ate_corrigir"].valor == 2
    assert conta(n, "reaproveitadas") == (1, 2) and conta(n, "checagens") == (1, None)
    assert n.conclusoes[Conclusao.CONFIRMADO] == 1  # a primeira conclusão, antes da correção


# Privacidade


def test_painel_nao_mostra_pessoa_alegacao_nem_endereco(mundo):
    mundo.registro.autorizar(PESSOA, "melhoria")
    r = mundo.perguntar("Recado da Zulmira sobre o voto")
    mundo.registro.pedir_aviso(r.check_ids[0], PESSOA)
    texto = html(mundo)
    for proibido in (PESSOA, "Zulmira", "70 anos", "planalto", r.run_id, r.check_ids[0]):
        assert proibido not in texto


@pytest.mark.parametrize(
    "consulta",
    [
        "SELECT * FROM contadores",
        "SELECT destinatario FROM avisos_pedidos",
        "SELECT texto FROM textos_autorizados",
        "SELECT contato FROM contatos",
        "SELECT count(*) FROM autorizacoes",
        "SELECT resumo FROM entregas",
        "SELECT texto FROM alegacoes",
        "SELECT apontamento FROM contestacoes",
        "SELECT url FROM paginas",
        "DELETE FROM eventos",
        "ATTACH ':memory:' AS outro",
        "PRAGMA writable_schema = ON",
    ],
)
def test_o_banco_recusa_o_que_o_painel_nao_pode_ler(mundo, consulta):
    mundo.perguntar()
    banco = indicadores.abrir(mundo.banco, indicadores.PERMITIDO)
    with pytest.raises(sqlite3.Error):
        banco.execute(consulta).fetchall()
    banco.close()


def test_trilha_tambem_nao_le_pessoas(mundo):
    mundo.perguntar()
    banco = indicadores.abrir(mundo.banco, trilha._VISIVEL)
    for tabela in ("contadores", "avisos_pedidos", "contatos", "autorizacoes", "textos_autorizados", "mensagens_vistas"):
        with pytest.raises(sqlite3.Error):
            banco.execute(f"SELECT * FROM {tabela}").fetchall()
    banco.close()


# A página


class Conferente(HTMLParser):
    """Confere que toda marca aberta foi fechada e que nada vem de fora."""

    VAZIAS = {"meta", "br"}

    def __init__(self):
        super().__init__()
        self.abertas, self.marcas = [], set()

    def handle_starttag(self, tag, attrs):
        self.marcas.add(tag)
        assert not {n for n, _ in attrs} & {"src", "href", "onclick", "onload"}, tag
        if tag not in self.VAZIAS:
            self.abertas.append(tag)

    def handle_endtag(self, tag):
        assert self.abertas.pop() == tag


def test_pagina_bem_formada_e_sem_nada_de_fora(mundo):
    encher(mundo)
    texto = html(mundo, de=DIA - timedelta(days=13))
    conferente = Conferente()
    conferente.feed(texto)
    assert conferente.abertas == [] and not conferente.marcas & {"script", "link", "img", "iframe", "form"}
    assert "default-src 'none'" in texto and "url(" not in texto
    for resumo in ("Checagens", "Falhas", "Custo", "Tempo"):
        assert f"<h2>{resumo}</h2><strong>" in texto


def test_causa_estranha_nao_vira_html(mundo):
    numeros = calcular(mundo)
    texto = painel.montar(numeros, parada=Estado(Nivel.TUDO, "<script>x</script>"), agora=mundo.agora)
    assert "<script>" not in texto and "Sistema parado, nível 4" in texto


def test_painel_diz_se_esta_parado(mundo):
    assert "Sistema parado" not in html(mundo)
    mundo.parada.parar(Nivel.RESPOSTAS, "teto_diario")
    assert "Sistema parado, nível 3: Teto de gasto do dia." in html(mundo)


def test_formatos():
    assert painel.numero(1234567.5, 1) == "1.234.567,5"
    assert [painel.taxa(v) for v in (0, 0.0004, 0.5, 1)] == ["0,0%", "menos de 0,1%", "50,0%", "100,0%"]
    assert [painel.tempo(v) for v in (850, 12_340, 125_000)] == ["850 ms", "12,3 s", "2 min 5 s"]
    assert [painel.dinheiro(v) for v in (0, 12_300, 200_000, 2_500_000)] == ["US$ 0,00", "US$ 0,0123", "US$ 0,20", "US$ 2,50"]
    assert [painel._teto_redondo(v) for v in (0, 2, 3, 7, 10, 11, 21, 45, 73_000)] == [2, 2, 4, 8, 10, 20, 30, 50, 80_000]


def test_toda_causa_do_codigo_tem_nome_para_gente():
    """Um código novo sem tradução apareceria cru no painel."""
    fontes = "".join((RAIZ / f"src/sentinela/{a}.py").read_text("utf-8") for a in ("nucleo", "conferencia"))
    falhas = set(re.findall(r'FalhaTecnica\("(\w+)"\)', fontes)) | set(re.findall(r'_parar\(ex, [\w.]+, "(\w+)"\)', fontes))
    formato = set(re.findall(r'Reprovada\("(\w+)"\)', fontes)) - {"recusa_fora_da_lista"}
    assert falhas | formato | {"chave_ilegivel"} <= set(painel.CAUSAS)


# Comandos


def test_comando_painel(mundo, capsys):
    mundo.perguntar()
    saida = mundo.pasta / "painel.html"
    comum = ["painel", "--banco", str(mundo.banco), "--saida", str(saida), "--ate", "2026-12-23"]
    assert operacao.principal([*comum, "--testes", "--parada", str(mundo.arquivo_de_parada)]) == 0
    assert "Dados de teste" in saida.read_text("utf-8")
    assert operacao.principal([*comum, "--dias", "0"]) == 1
    assert operacao.principal([*comum[:2], "nao-existe.db", *comum[3:]]) == 1
    assert "NÃO DEU" in capsys.readouterr().err


def test_seguir_um_caso_de_ponta_a_ponta(mundo, capsys):
    mundo.modelo.conclusoes = [{**BOA, "trechos": [99]}, BOA]
    r = mundo.perguntar("Meu CPF é 111.444.777-35. Maior de 70 vota?")
    mundo.registro.confirmar_entrega(mundo.canal.ids[0], "confirmada")
    for id_ in (r.check_ids[0], r.run_id, r.run_id[:12]):
        assert operacao.principal(["seguir", id_, "--banco", str(mundo.banco)]) == 0
        texto = capsys.readouterr().out
        for esperado in (
            f"Execução {r.run_id}",
            "entender, simulado/a@2026-12-01, instrução v1, 500 tokens, US$ 0,0010",
            "conferir: citacao_inexistente",
            "filtro: removido:documento",
            ALEGACAO,
            "versão 1 (original, usada nesta resposta), 2026-12-23: confirmado",
            "[1] Constituição Federal, site oficial, consultada em 2026-12-23",
            "resposta: confirmada",
        ):
            assert esperado in texto
        assert "111.444" not in texto and PESSOA not in texto
    for ruim in ("abc", "zzzzzzzz", "%%%%%%%%", "00000000"):
        assert operacao.principal(["seguir", ruim, "--banco", str(mundo.banco)]) == 1


def test_banco_de_outra_versao_e_recusado(mundo, tmp_path):
    velho = tmp_path / "velho.db"
    banco = sqlite3.connect(velho)
    banco.execute("CREATE TABLE execucoes (run_id TEXT)")
    banco.close()
    with pytest.raises(ValueError, match="versão"):
        indicadores.calcular(velho, de=DIA, ate=DIA, agora=mundo.agora)


# O custo de medir e o documento


def test_a_propria_coleta_e_medida(mundo):
    mundo.modelo.demora = lambda: mundo.avancar(seconds=1)
    mundo.perguntar()
    m = calcular(mundo).medidas["coleta"]
    assert m.situacao == Situacao.MEDIDO and 0 < m.parte < 1000 and m.todo == 2000


def test_o_documento_lista_todos_os_indicadores():
    documento = " ".join((RAIZ / "docs/painel.md").read_text("utf-8").split())
    faltam = [
        d.id
        for d in DEFINICOES.values()
        if f"| {d.camada} | {d.nome} | {d.parte} | {d.todo or 'contagem'} |" not in documento
    ]
    assert faltam == []
