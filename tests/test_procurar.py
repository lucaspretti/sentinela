"""A medição com a busca de verdade (#75), ensaiada sem internet e sem modelo."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import procurar
import pytest
from busca_agy import BuscaAgy, BuscaFalhou
from medir import BLOQUEADOS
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


def test_separa_a_releitura_da_pagina_aberta_da_pagina_nova():
    """A #111 relê o que já está aberto. Só a hora em que cada página abriu diz se a segunda rodada trouxe outra."""

    def leitura_de(alegacao, segunda, quando, trechos, conclusao):
        return procurar.Leitura(alegacao, segunda, quando, trechos, conclusao)

    leituras = [
        leitura_de("a", False, 10, {"r1": "velha"}, "inconclusivo"),
        leitura_de("b", False, 11, {"r1": "velha"}, "inconclusivo"),
        leitura_de("c", False, 12, {"r1": "velha"}, "contradito"),
        leitura_de("a", True, 20, {"r1": "velha", "r2": "aberta"}, "contradito"),
        leitura_de("b", True, 30, {"r3": "nova"}, "inconclusivo"),
    ]
    assert procurar.segundas_rodadas(leituras, {"velha": 1, "aberta": 2, "nova": 25}) == [
        {"alegacao": "a", "antes": "inconclusivo", "depois": "contradito", "trechos_novos": 1, "paginas_novas": []},
        {"alegacao": "b", "antes": "inconclusivo", "depois": "inconclusivo", "trechos_novos": 1, "paginas_novas": ["nova"]},
    ]


def test_o_modelo_que_anota_guarda_a_rodada_e_a_conclusao():
    modelo = procurar.ModeloQueAnota(SimpleNamespace(concluir=lambda pedido: SaidaDoModelo("m", {"conclusao": "contradito"}, 1, 0, "v")))
    modelo.concluir(PedidoDeConclusao("x", [trecho()], DIA, None, False))
    (feita,) = modelo.leituras
    assert (feita.alegacao, feita.segunda_rodada, feita.conclusao) == ("x", True, "contradito")
    assert list(feita.trechos.values()) == [URL]


def test_o_relatorio_conta_as_segundas_rodadas_e_o_acerto_de_um_jeito_so():
    segunda = {"alegacao": "x", "trechos_novos": 1, "antes": "inconclusivo"}
    linhas = [
        linha("contradito", "zap", caso="a", segundas_rodadas=[segunda | {"depois": "contradito", "paginas_novas": []}]),
        linha("inconclusivo", "zap", caso="b", segundas_rodadas=[segunda | {"depois": "inconclusivo", "paginas_novas": ["u"]}]),
        linha("confirmado", "zap", caso="c", segundas_rodadas=[]),
    ]
    corpus = {i: CASO | {"id": i, "conclusao_esperada": c} for i, c in {"a": "contradito", "b": "contradito", "c": "confirmado"}.items()}
    texto = procurar.relatar(linhas, [], corpus)
    assert "| contradito | 1 de 2 | 1 contradito, 1 inconclusivo |" in texto and "| confirmado | 1 de 1 | 1 confirmado |" in texto
    assert "| Com página nova | 1 de 3 | b | 0 |" in texto
    assert "| Só com as já abertas (#111) | 1 de 3 | a | 1 (a) |" in texto
    assert "Só na frase limpa" not in texto


def test_anota_o_que_aconteceu_com_cada_endereco():
    def ler(url):
        if url == "a":
            return pagina
        raise PaginaRecusada("site_recusou") if url == "b" else OSError

    pagina = SimpleNamespace(url="a, redirecionada")
    leitor = procurar.LeitorQueAnota(SimpleNamespace(ler=ler))
    assert leitor.ler("a") is pagina and list(leitor.abriu_em) == [pagina.url]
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
    assert set(procurar.CONJUNTOS) == {"desenvolvimento", "whatsapp", "whatsapp-2"}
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


def test_as_tabelas_da_segunda_rodada_de_mensagens_saem_dos_resultados_guardados():
    """Se falhar: uv run python experimentos/procurar.py relatar, com os dois arquivos daqui (#115)."""
    linhas, leituras = (procurar.ler_linhas(RAIZ / f"experimentos/resultados/{nome}.jsonl") for nome in ("whatsapp-2", "whatsapp-2-leitura"))
    assert len(linhas) == 24 and {(li["conjunto"], li["condicao"]) for li in linhas} == {("whatsapp-2", "zap")}
    assert procurar.relatar(linhas, leituras, procurar.corpus_de(linhas)).strip() in (RAIZ / "docs/avaliacao.md").read_text("utf-8")


def test_pagina_de_checagem_de_fora_do_brasil_tambem_e_barrada():
    """A do Observador passou na #115: o veredito não pode chegar pronto."""
    for url in ("https://observador.pt/factchecks/fact-check-luz-de-graca/", "https://www.reuters.com/fact-check/portugues/x"):
        assert BLOQUEADOS.search(url)
    assert not BLOQUEADOS.search("https://observador.pt/2026/06/29/brasil-aprova/")


def test_a_tabela_da_falta_de_registro_sai_dos_resultados_guardados():
    """Se falhar: uv run python experimentos/procurar.py comparar, com os dois arquivos daqui (#80)."""
    linhas = [li for nome in ("sem-registro", "sem-registro-final") for li in procurar.ler_linhas(RAIZ / f"experimentos/resultados/{nome}.jsonl")]
    assert {li["conjunto"] for li in linhas} == {"desenvolvimento", "whatsapp"}  # nem a avaliação nem a reserva
    assert procurar.versoes(linhas, procurar.corpus_de(linhas)).strip() in (RAIZ / "docs/avaliacao.md").read_text("utf-8")
