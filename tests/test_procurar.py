"""A medição com a busca de verdade (#75), ensaiada sem internet e sem modelo."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import procurar
import pytest
from busca_agy import BuscaAgy, BuscaFalhou
from modelo_pi import ModeloNaoRespondeu

from sentinela.leitura import PaginaRecusada
from sentinela.tipos import PedidoDeConclusao, RespostaDaBusca, SaidaDoModelo, Trecho

RAIZ = Path(__file__).parent.parent
DIA = date(2026, 12, 23)
URL = "https://www.exemplo.gov.br/piso"
TEXTO = "O valor mínimo do benefício passou de R$ 600 para R$ 691 em outubro de 2026."
CASO = {
    "id": "dev-x", "alegacao": "O piso passou para R$ 691.", "conclusao_esperada": "confirmado", "verificavel": True,
    "data_de_referencia": DIA.isoformat(),
}  # fmt: skip


def trecho(texto=TEXTO, url=URL, numero=1):
    return Trecho(numero, texto, url, "Piso", date(2026, 10, 1), DIA, True)


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(procurar, "MOSTRADOS", tmp_path / "mostrados")


def linha(conclusao="confirmado", condicao="com_busca", trechos=(), caso="dev-x", **extras):
    mostrados = procurar.guardar({procurar.resumo_de(t): t for t in trechos})
    checagens = [{"conclusao": conclusao}] if conclusao else []
    estado = "respondida" if conclusao else "sem_fonte"
    base = {"caso": caso, "condicao": condicao, "repeticao": 1, "estado": estado, "causa": None, "itens": ["nova"], "checagens": checagens}
    return base | {"mostrados": mostrados, "fontes": None} | extras


def leitura(li, conclusao, leitor="sonnet", instrucao=procurar.VERSAO_DO_LEITOR):
    quem = {"leitor": procurar.nome_do_leitor(leitor), "instrucao": instrucao}
    return {"chave": procurar.chave_da_leitura(li), "caso": li["caso"], "condicao": li["condicao"], "conclusao": conclusao} | quem


def prova(palavras="passou de R$ 600 para R$ 691", numero=1, conclusao="verdadeira"):
    return {"conclusao": conclusao, "provas": [{"trecho": numero, "palavras": palavras}], "falta": ""}


# Medir


def test_anota_os_trechos_que_o_modelo_recebeu_sem_mudar_a_resposta():
    saida = SaidaDoModelo("m", {}, 1, 0, "v")
    modelo = procurar.ModeloQueAnota(SimpleNamespace(nome="agy", verba=0, concluir=lambda pedido: saida))
    for trechos in ([trecho()], [trecho(numero=2), trecho("Outro trecho.")]):
        assert modelo.concluir(PedidoDeConclusao("x", trechos, DIA, None, True)) is saida
    assert modelo.nome == "agy" and [t.texto for t in modelo.vistos.values()] == [TEXTO, "Outro trecho."]


def test_anota_o_que_aconteceu_com_cada_endereco():
    def ler(url):
        if url == "a":
            return "página"
        raise PaginaRecusada("site_recusou") if url == "b" else OSError

    leitor = procurar.LeitorQueAnota(SimpleNamespace(ler=ler))
    assert leitor.ler("a") == "página"
    for url, erro in (("b", PaginaRecusada), ("c", OSError)):
        with pytest.raises(erro):
            leitor.ler(url)
    assert leitor.lidas == {"a": "abriu", "b": "site_recusou", "c": "leitura_falhou"}


def test_a_busca_que_nao_termina_e_refeita_e_a_falha_fica_anotada(monkeypatch):
    voltas = iter([BuscaFalhou, None, BuscaFalhou, BuscaFalhou, BuscaFalhou])

    def buscar(self, consulta, ate):
        if erro := next(voltas):
            raise erro
        return RespostaDaBusca([], 0)

    monkeypatch.setattr(BuscaAgy, "buscar", buscar)
    busca = procurar.BuscaInsistente()
    assert busca.buscar("piso", DIA).resultados == [] and busca.falhas == 1
    with pytest.raises(BuscaFalhou):
        busca.buscar("piso", DIA)


def test_o_texto_de_terceiros_fica_na_pasta_fora_do_git():
    li = linha(trechos=[trecho()])
    assert TEXTO not in json.dumps(li, ensure_ascii=False)
    assert procurar.mostrado(li["mostrados"][0]["resumo"]) == trecho()
    assert "cache" in procurar.CACHE.parts and "experimentos/cache/" in (procurar.CACHE.parents[1] / ".gitignore").read_text("utf-8")
    with pytest.raises(SystemExit):
        procurar.mostrado("nao-existe")


def test_os_conjuntos_que_medem_o_produto_ficam_de_fora(monkeypatch):
    assert set(procurar.CONJUNTOS) == {"desenvolvimento", "whatsapp"}
    monkeypatch.setattr("sys.argv", ["procurar.py", "medir", "--conjunto", "reserva", "--saida", "x"])
    with pytest.raises(SystemExit):
        procurar.principal()


def test_condicao_que_o_conjunto_nao_tem_e_recusada(monkeypatch, capsys):
    monkeypatch.setattr(procurar, "medir_todos", lambda *_: pytest.fail("não devia medir"))
    monkeypatch.setattr("sys.argv", ["procurar.py", "medir", "--conjunto", "desenvolvimento", "--condicao", "zap", "--saida", "x"])
    with pytest.raises(SystemExit):
        procurar.principal()
    assert "não tem a condição zap" in capsys.readouterr().err


@pytest.mark.parametrize(("condicao", "enviado"), [("com_busca", CASO["alegacao"]), ("zap", "gente o piso foi p 691??")])
def test_no_zap_o_nucleo_recebe_a_mensagem_e_o_leitor_continua_com_a_frase(monkeypatch, condicao, enviado):
    caso, recebidos = CASO | {"mensagem": "gente o piso foi p 691??"}, []

    def medir(caso, busca, *_):
        recebidos.append((caso["alegacao"], type(busca)))
        return {"causa": None, "estado": "respondida", "eventos": []}

    monkeypatch.setattr(procurar, "medir", medir)
    assert procurar.um_caso(caso, condicao, None, SimpleNamespace(), "v")["buscas"] == []
    assert recebidos == [(enviado, procurar.BuscaInsistente)] and caso["alegacao"] == CASO["alegacao"]


# Ler


def test_quem_le_ve_a_frase_e_os_trechos_e_mais_nada():
    pedido = procurar.pedir_leitura(CASO["alegacao"], [trecho()], DIA)
    assert TEXTO in pedido and CASO["alegacao"] in pedido and "23/12/2026" in pedido and "<dados-" in pedido
    for segredo in ("confirmado", "dev-x", "gemini", "com_busca"):
        assert segredo not in pedido


@pytest.mark.parametrize("palavras", ["passou de R$ 600 para R$ 691", "PASSOU de R$ 600, para R$ 691", "publicada em 01/10/2026"])
def test_vale_a_copia_que_esta_no_trecho_ou_no_cabecalho(palavras):
    leitura = procurar.tirar_leitura(prova(palavras), [trecho()], DIA)
    assert leitura["conclusao"] == "verdadeira" and leitura["provas"] == [{"url": URL, "palavras": palavras}]


@pytest.mark.parametrize(
    "conteudo",
    [
        prova("passou de R$ 600 para R$ 700"),  # não está no trecho
        prova("R$ 691"),  # curta demais para provar algo
        prova(numero=2),  # trecho que não existe
        prova(numero=0),
        prova(conclusao="certamente"),
        {"conclusao": "verdadeira", "provas": [], "falta": ""},  # firme sem prova
        {"conclusao": "verdadeira", "provas": [*prova()["provas"], {"trecho": 1, "palavras": "inventei estas palavras aqui"}], "falta": ""},
        {"conclusao": "nao_da"},
        "texto solto",
        None,
    ],
)
def test_leitura_sem_prova_conferida_nao_vale(conteudo):
    assert procurar.tirar_leitura(conteudo, [trecho()], DIA) is None


def test_tenta_de_novo_quando_a_copia_nao_confere():
    respostas = iter([prova("inventei estas palavras aqui"), prova()])
    modelo = SimpleNamespace(pedir=lambda *_: SaidaDoModelo("m", next(respostas), 1, 0, "v"))
    assert procurar.ler_caso(CASO, linha(trechos=[trecho()]), modelo)["conclusao"] == "verdadeira"


def test_leitor_fora_do_ar_para_tudo_em_vez_de_virar_prova_que_faltou():
    def pedir(*_):
        raise ModeloNaoRespondeu("sem cota")

    with pytest.raises(SystemExit, match="não respondeu"):
        procurar.ler_caso(CASO, linha(trechos=[trecho()]), SimpleNamespace(pedir=pedir))


def test_resposta_que_nunca_confere_fica_sem_leitura():
    modelo = SimpleNamespace(pedir=lambda *_: SaidaDoModelo("m", prova("inventei estas palavras aqui"), 1, 0, "v"))
    assert procurar.ler_caso(CASO, linha(trechos=[trecho()]), modelo) is None


def test_sem_trecho_ninguem_pergunta_ao_modelo():
    def pedir(*_):
        raise AssertionError("não devia perguntar")

    assert procurar.ler_caso(CASO, linha(None), SimpleNamespace(pedir=pedir))["conclusao"] == "nao_da"


def test_mudou_um_trecho_a_leitura_nao_vale_mais():
    antes, depois = linha(trechos=[trecho()]), linha(trechos=[trecho("Outro texto.")])
    assert procurar.chave_da_leitura(antes) != procurar.chave_da_leitura(depois)
    assert procurar.chave_da_leitura(antes) == procurar.chave_da_leitura(linha("inconclusivo", trechos=[trecho()]))


# Relatar


@pytest.mark.parametrize(
    ("esperado", "lida", "resultado"),
    [
        ("confirmado", "verdadeira", True),
        ("confirmado", "falsa_ou_enganosa", False),
        ("confirmado", "nao_da", False),
        ("contradito", "falsa_ou_enganosa", True),
        ("enganoso_por_contexto", "falsa_ou_enganosa", True),
        ("enganoso_por_contexto", "verdadeira", False),
        ("inconclusivo", "verdadeira", False),
    ],
)
def test_a_prova_chegou_quando_leva_ao_mesmo_lado(esperado, lida, resultado):
    assert procurar.chegou(CASO | {"conclusao_esperada": esperado}, {"conclusao": lida}) is resultado


def test_o_que_ninguem_leu_nao_conta_como_prova_que_faltou():
    assert procurar.chegou(CASO, None) is None


def test_a_tabela_separa_o_erro_da_busca_do_erro_do_modelo():
    corpus = {i: CASO | {"id": i} for i in ("a", "b", "c", "d")} | {"o": CASO | {"id": "o", "verificavel": False, "conclusao_esperada": None}}
    linhas = [
        linha("confirmado", caso="a", trechos=[trecho("Prova de a.")]),
        linha("inconclusivo", caso="b", trechos=[trecho("Prova de b.")]),
        linha(None, caso="c"),
        linha("contradito", caso="d", trechos=[trecho("Sem leitura.")]),
        linha(None, caso="o", estado="recusada", causa="opiniao", itens=[]),
    ]
    leituras = [leitura(li, c) for li, c in zip(linhas, ("verdadeira", "verdadeira", "nao_da"), strict=False)]
    texto = procurar.relatar(linhas, leituras, corpus)
    assert "| `com_busca` | 2 de 3 (67%" in texto and "| 1 de 4 (25%" in texto and "| 1 de 4 | 1 de 1 |" in texto
    assert "| Chegou | 1 | 0 | 1 |" in texto and "| Não chegou | 0 | 0 | 1 |" in texto and "| Não lida | 0 | 1 | 0 |" in texto
    assert "| b | " in texto and "| c | " in texto and "| a | " not in texto


def test_o_mesmo_fato_escrito_de_dois_jeitos_e_comparado():
    corpus = {i: CASO | {"id": i} for i in "abcd"} | {"e": CASO | {"id": "e", "conclusao_esperada": "inconclusivo"}}
    linhas = [linha("confirmado", "com_busca", caso=i) for i in "ab"] + [linha("inconclusivo", "com_busca", caso=i) for i in "ce"]
    linhas += [linha("confirmado", "zap", caso=i) for i in "ac"] + [linha("contradito", "zap", caso="b"), linha(None, "zap", caso="e")]
    texto = procurar.relatar(linhas, [], corpus)
    assert "| Nos dois jeitos | 1 | a |" in texto and "| Só na frase limpa | 2 | b, e |" in texto
    assert "| Só no jeito do WhatsApp | 1 | c |" in texto and "| Em nenhum | 0 | nenhum |" in texto
    assert "| confirmado | 2 de 3 | 2 de 3 |" in texto and "| inconclusivo | 1 de 1 | 0 de 1 |" in texto
    assert "Em `com_busca`:" in texto and "Em `zap`:" in texto and "concordam" not in texto


def test_erro_em_frase_sem_resposta_tambem_aparece():
    corpus = {i: CASO | {"id": i, "conclusao_esperada": "inconclusivo", "conclusoes_aceitas": ["inconclusivo"]} for i in "ab"} | {"c": CASO | {"id": "c"}}
    linhas = [linha("contradito", caso="a"), linha("inconclusivo", caso="b"), linha("confirmado", caso="c", trechos=[trecho("Prova de c.")])]
    texto = procurar.relatar(linhas, [leitura(linhas[2], "verdadeira")], corpus)
    assert "| inconclusivo | contradito | não se aplica |" in texto and "| b | " not in texto and "Todas certas" not in texto
    assert "| Chegou | 1 | 0 | 0 |" in texto and "Não lida" not in texto


def test_vale_o_primeiro_leitor_e_as_diferencas_aparecem():
    igual, diferente, so_o_segundo = (linha(caso=c, trechos=[trecho(f"Prova de {c}.")]) for c in "abc")
    leituras = [leitura(igual, "verdadeira"), leitura(diferente, "verdadeira"), leitura(igual, "nao_da", instrucao="p0")]
    leituras += [leitura(li, c, "helium") for li, c in ((igual, "verdadeira"), (diferente, "nao_da"), (so_o_segundo, "verdadeira"))]
    diferentes, comuns = procurar.concordancia(leituras)
    assert comuns == 2 and diferentes == ["b em `com_busca`: verdadeira e nao_da"]
    texto = procurar.relatar([igual, diferente, so_o_segundo], leituras, {i: CASO | {"id": i} for i in "abc"})
    assert "| `com_busca` | 3 de 3 (100%" in texto and "| não medido |" in texto and "concordam em 1 de 2 (50%" in texto


def test_duas_versoes_da_instrucao_lado_a_lado():
    """O que não rodou numa versão aparece como não medido, nunca como zero."""
    corpus = {i: {"id": i, "alegacao": "Tinha arsênio.", "verificavel": True, "conclusao_esperada": "inconclusivo"} for i in ("dev-a", "dev-b")}
    linhas = [linha(c, caso="dev-a", instrucao="v9") for c in ("contradito", "contradito", "inconclusivo")]
    linhas += [linha("inconclusivo", caso=i, instrucao="v10") for i in ("dev-a", "dev-b")]
    saiu = procurar.versoes(linhas, corpus)
    assert "| Esperado | v9 | v10 |" in saiu
    assert "| inconclusivo | 1 de 3 (2 contradito) | 1 de 1 |" in saiu
    assert "| inconclusivo | não medido | 1 de 1 |" in saiu


def test_a_tabela_da_falta_de_registro_sai_dos_resultados_guardados():
    """Se falhar: uv run python experimentos/procurar.py comparar, com os dois arquivos daqui (#80)."""
    linhas = [li for nome in ("sem-registro", "sem-registro-final") for li in procurar.ler_linhas(RAIZ / f"experimentos/resultados/{nome}.jsonl")]
    assert {li["conjunto"] for li in linhas} == {"desenvolvimento", "whatsapp"}  # nem a avaliação nem a reserva
    assert procurar.versoes(linhas, procurar.corpus_de(linhas)).strip() in (RAIZ / "docs/avaliacao.md").read_text("utf-8")
