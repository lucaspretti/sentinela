"""O leitor dos trechos e a prova dele. Nada aqui chama um modelo."""

import hashlib
import json
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import congelar
import juntar
import julgar
import provar_leitor
import pytest
import relatar

from sentinela.tipos import Pagina

RAIZ = Path(__file__).resolve().parent.parent
URL = "https://www.exemplo.gov.br/piso"
CITADO = "O piso do benefício passou de R$ 600 para R$ 691 em outubro de 2026, pelo Decreto 13.120."
OUTRO = "Em 2025, o programa atendeu 19 milhões de lares. Os casos omissos de cadastro, renda, endereço e composição familiar seguem o art. 5º. A Caixa Econômica Federal publica o calendário de pagamento do piso no aplicativo do banco."
MOTIVO = "O ministério informa que o piso passou de R$ 600 para R$ 691."


@pytest.fixture
def guardada(tmp_path, monkeypatch):
    """Uma página guardada, com dois trechos: o citado e o vizinho."""
    monkeypatch.setattr(congelar, "CACHE", tmp_path)
    monkeypatch.setattr(julgar, "cortar", lambda texto: [(0, len(texto))] if "\f" not in texto else [(0, texto.index("\f")), (texto.index("\f") + 1, len(texto))])
    pagina = Pagina(URL, "Piso", f"{CITADO}\f{OUTRO}", date(2026, 9, 17), date(2026, 12, 23))
    congelar.arquivo_de("https://exemplo.gov.br/endereco-antigo").write_text(json.dumps(asdict(pagina), default=str), "utf-8")
    julgar.acervo.cache_clear()
    yield
    julgar.acervo.cache_clear()


def linha(caso="eval-w01", conclusao="confirmado", motivo=MOTIVO, repeticao=1, texto=CITADO):
    citacao = {"url": URL, "pagina": None, "trecho": texto[:20], "resumo": hashlib.sha256(texto.encode()).hexdigest()[:16]}
    checagem = {"alegacao": "O piso subiu para R$ 691.", "conclusao": conclusao, "motivo": motivo, "citacoes": [citacao]}
    return {"caso": caso, "repeticao": repeticao, "modelo": "modelo-secreto", "condicao": "com_ruido", "checagens": [checagem]}


def fato(prova="passou de R$ 600 para R$ 691"):
    return {"fato": "o piso subiu", "prova": prova}


# O que o leitor recebe


def test_o_leitor_recebe_o_trecho_inteiro_e_nada_que_conte_quem_respondeu(guardada):
    (item,) = julgar.itens([linha()])
    pedido = julgar.pedir(item)
    assert CITADO in pedido and OUTRO not in pedido
    assert "[1] Piso (site oficial, publicada em 17/09/2026)" in pedido and MOTIVO in pedido
    (rotulo,) = [c["conclusao_esperada"] for c in congelar.casos("avaliacao") if c["id"] == "eval-w01"]
    for segredo in ("modelo-secreto", "com_ruido", "eval-w01", rotulo):
        assert segredo not in pedido.replace("Conclusão: confirmado", "")


def test_so_a_primeira_repeticao_das_conclusoes_firmes_sem_repetir(guardada):
    linhas = [linha(), linha(), linha(repeticao=2, motivo="outro"), linha(conclusao="inconclusivo"), linha(conclusao="contradito")]
    assert sorted(i.conclusao for i in julgar.itens(linhas)) == ["confirmado", "contradito"]


def test_trecho_que_nao_esta_guardado_para_em_vez_de_julgar_pela_metade(guardada):
    with pytest.raises(SystemExit, match="Não tenho o texto citado"):
        julgar.itens([linha(texto="outro texto")])


# O juízo


def leitura(*frases, faltas=(), combina=True):
    """O que o leitor devolve: uma lista de fatos para cada frase do motivo."""
    numeradas = [{"numero": n, "fatos": list(fatos)} for n, fatos in enumerate(frases, 1)]
    return {"frases": numeradas, "faltas": list(faltas), "conclusao_combina": combina}


@pytest.mark.parametrize(
    ("fatos", "faltas", "combina", "esperado"),
    [
        ([fato(), fato()], [], True, "sustenta"),
        ([fato(), fato("")], [], True, "em_parte"),
        ([fato(), fato(None)], [], True, "em_parte"),
        ([fato(), {"fato": "sem o campo da prova"}], [], True, "em_parte"),
        ([fato(), fato(" ... ")], [], True, "em_parte"),
        ([fato(), fato()], ["o valor é outro"], True, "em_parte"),  # o leitor vê o erro e não o põe entre os fatos
        ([fato(), fato("")], [""], True, "em_parte"),
        ([fato(), fato()], [""], True, "sustenta"),
        ([fato("")], [], True, "nao_sustenta"),
        ([fato()], [], False, "nao_sustenta"),
    ],
)
def test_o_juizo_sai_do_que_ficou_sem_prova(fatos, faltas, combina, esperado):
    assert julgar.tirar_juizo(leitura(fatos, faltas=faltas, combina=combina), 1)[0] == esperado


def test_frase_pulada_nao_vira_juizo():
    """Uma frase só com conta de datas pode vir sem fatos, mas tem de vir."""
    assert julgar.tirar_juizo(leitura([fato()], []), 2)[0] == "sustenta"
    assert julgar.tirar_juizo(leitura([fato()]), 2) is None
    assert julgar.tirar_juizo(leitura([fato()], [fato()]), 1) is None
    assert julgar.tirar_juizo(leitura([], []), 2) is None


@pytest.mark.parametrize(
    "ruim",
    [{"frases": None}, {"frases": ["a"]}, {"frases": [{"numero": 1}]}, {"frases": [{"numero": 1, "fatos": ["a"]}]}, {"frases": [{"numero": 1, "fatos": [{}]}]}]
    + [{"faltas": None}, {"faltas": "nada"}, {"conclusao_combina": "sim"}, {"conclusao_combina": None}],
)
def test_formato_errado_nao_vira_juizo(ruim):
    assert julgar.tirar_juizo(leitura([fato()]), 1) is not None
    assert julgar.tirar_juizo(leitura([fato()]) | ruim, 1) is None
    assert julgar.tirar_juizo("lixo", 1) is None


def test_o_motivo_vai_com_as_frases_numeradas(guardada):
    (item,) = julgar.itens([linha(motivo="O art. 5º da EC nº 86 fixa o piso de R$ 691. Ele vale desde 10/2026; Antes era R$ 600.")])
    assert "Motivo:\n(1) O art. 5º da EC nº 86 fixa o piso de R$ 691.\n(2) Ele vale desde 10/2026;\n(3) Antes era R$ 600." in julgar.pedir(item)


@pytest.mark.parametrize(
    ("motivo", "faltam"),
    [
        ("O piso passou para R$ 691,00 em 10/2026.", []),
        ("Pelo Decreto 13120, publicado em 17 de setembro de 2026.", []),
        ("O piso subiu 15% em 12/2026.", ["15"]),
        ("O piso passou para R$ 692.", ["692"]),
        ("Até 23/12/2026, o piso era de R$ 691.", []),  # o dia e o mês de referência também são dados
        ("O piso subiu.", []),
        ("Pelo art. 198, § 2º, e pelos arts. 7º e 9 da lei, o piso é de R$ 691.", []),
        ("Pelo art. 198, 45% dos inscritos recebem.", ["45"]),
    ],
)
def test_numero_do_motivo_que_nao_esta_no_trecho(motivo, faltam, guardada):
    (item,) = julgar.itens([linha(motivo=motivo)])
    assert julgar.numeros_sem_prova(replace(item, referencia=date(2026, 12, 23))) == faltam


def test_numeros_por_extenso_e_de_formatos_diferentes():
    assert {"21", "180", "30", "11", "2022"} <= julgar.numeros_de("vinte e um anos, cento e oitenta dias, 30 de novembro de 2022")
    assert julgar.em_algarismos("7,50 e 7,5; 1.500 e 1500; 01/02/2026; 100") == {"7,5", "1500", "1", "2", "2026", "100"}
    assert julgar.em_algarismos("US$ 853.2 million, 853,2 milhões, 1,500 e 443.154,4") == {"853,2", "1500", "443154,4"}


def test_valor_arredondado_e_em_outra_unidade_tem_prova(guardada):
    (item,) = julgar.itens([linha(motivo="O gasto foi de R$ 443,2 bilhões.")])
    tabela = replace(item.trechos[0], texto="Resultado nominal -443.154,4 (em milhões)")
    assert julgar.numeros_sem_prova(replace(item, trechos=(tabela,))) == []
    assert julgar.numeros_sem_prova(replace(item, trechos=(tabela,), motivo="O gasto foi de R$ 443,3 bilhões.")) == ["443,3"]
    assert julgar.numeros_sem_prova(replace(item, trechos=(tabela,), motivo="O gasto foi de R$ 443 bilhões.")) == ["443"]


class Leitor:
    """Um modelo de mentira, que devolve em ordem o que o teste mandar."""

    nome, modelo, raciocinio = "local", "m", "low"

    def __init__(self, *saidas):
        self.saidas, self.pedidos = list(saidas), []

    def pedir(self, sistema, pedido):
        self.pedidos.append(pedido)
        saida = self.saidas.pop(0) if len(self.saidas) > 1 else self.saidas[0]
        if isinstance(saida, Exception):
            raise saida
        return SimpleNamespace(versao="m:low", conteudo=saida)


BOA = leitura([fato()])


def test_insiste_quando_cai_ou_vem_torto_e_desiste_na_terceira(guardada):
    (item,) = julgar.itens([linha()])
    juizo = julgar.ler(item, Leitor(TimeoutError(), "torto", BOA))
    assert (juizo["apoio"], juizo["leitor"], juizo["instrucao"]) == ("sustenta", "local@m:low", julgar.VERSAO)
    com_dado = julgar.ler(item, Leitor(BOA | {"faltas": ["ligue para ana.silva@exemplo.com.br"]}))
    assert com_dado["apoio"] == "em_parte" and "ana.silva" not in com_dado["faltas"][0]
    (torta,) = julgar.itens([linha(motivo="O piso passou para R$ 692.")])
    juizo = julgar.ler(torta, Leitor(BOA))
    assert (juizo["apoio"], juizo["so_o_modelo"]) == ("em_parte", "sustenta")
    assert juizo["faltas"] == ["número fora do trecho: 692"]
    assert julgar.ler(torta, Leitor(BOA | {"conclusao_combina": False}))["apoio"] == "nao_sustenta"
    torto = Leitor("torto")
    assert julgar.ler(item, torto) is None
    assert len(torto.pedidos) == 3


def test_continua_de_onde_parou_e_conta_o_que_faltou(guardada, tmp_path):
    arquivo = tmp_path / "juizos.jsonl"
    fila = [(i, {}) for i in julgar.itens([linha(), linha(motivo="O piso subiu.")])]
    assert julgar.gravar(fila, Leitor(BOA, "torto"), arquivo) == 1
    segundo = Leitor(BOA)
    assert julgar.gravar(fila, segundo, arquivo) == 0
    assert len(segundo.pedidos) == 1
    assert {j["impressao"] for j in relatar.ler_linhas(arquivo)} == {i.impressao for i, _ in fila}


def test_mostrar_da_ao_outro_leitor_o_mesmo_texto_sem_chamar_ninguem(guardada, tmp_path, monkeypatch, capsys):
    arquivo = tmp_path / "r.jsonl"
    arquivo.write_text(json.dumps(linha(), ensure_ascii=False) + "\n", "utf-8")
    monkeypatch.setattr(julgar, "abrir_leitor", lambda _: pytest.fail("chamou o modelo"))
    monkeypatch.setattr("sys.argv", ["julgar.py", str(arquivo), "--mostrar"])
    assert julgar.principal() == 0
    instrucao, pedido = map(json.loads, capsys.readouterr().out.splitlines())
    assert instrucao["instrucao"] == julgar.INSTRUCAO
    assert CITADO in pedido["pedido"] and pedido["impressao"] == relatar.impressao(linha()["checagens"][0])


# Dois leitores: o Claude julga, o Qwen4 dá o alarme


FALTA = "o valor de R$ 691"


def leituras_de(_guardada, *casos):
    """Uma resposta por caso, com o juízo de cada leitor. `None` é quem não leu."""
    respostas = julgar.itens([linha(motivo=f"{MOTIVO} Caso {n}.") for n in range(len(casos))])
    claude = [{"impressao": i.impressao, "apoio": c, "nota": "n"} for i, (c, _) in zip(respostas, casos, strict=True) if c]
    qwen4 = [
        {"impressao": i.impressao, "apoio": q, "faltas": [] if q == "sustenta" else [FALTA]}
        for i, (_, q) in zip(respostas, casos, strict=True)
        if q
    ]
    return respostas, claude, qwen4


def reler(item, *provas):
    return {"impressao": item.impressao, "caso": item.caso, "provas": list(provas), "nota": "relida"}


def test_so_vai_para_a_fila_o_que_so_o_alarme_recusou(guardada):
    casos = [("sustenta", "sustenta"), ("sustenta", "em_parte"), ("sustenta", "nao_sustenta"), ("em_parte", "sustenta")]
    casos += [("nao_sustenta", "em_parte"), ("sustenta", None), (None, "em_parte")]
    respostas, claude, qwen4 = leituras_de(guardada, *casos)
    prontos, fila = juntar.juntar(respostas, claude, qwen4, [])
    assert [f["impressao"] for f in fila] == [respostas[1].impressao, respostas[2].impressao]
    assert fila[0]["faltas"] == [FALTA] and CITADO in fila[0]["pedido"] and "Caso" in fila[0]["pedido"]
    finais = {j["impressao"]: (j["apoio"], j["decidiu"]) for j in prontos}
    assert finais == {
        respostas[0].impressao: ("sustenta", "os dois"),
        respostas[3].impressao: ("em_parte", "claude"),
        respostas[4].impressao: ("nao_sustenta", "claude"),
    }


@pytest.mark.parametrize(
    ("provas", "problema", "apoio"),
    [
        (["passou de R$ 600 para R$ 691"], None, "sustenta"),
        (["PASSOU de R$ 600\npara r$ 691,"], None, "sustenta"),  # maiúscula, pontuação e quebra de linha não contam
        (["Piso (site oficial, publicada em 17/09/2026) [...] pelo Decreto 13.120"], None, "sustenta"),
        ([], None, "em_parte"),  # quem releu confirmou a falta
        (["passou de R$ 600 para R$ 692"], "não achei no trecho", None),
        (["passou de R$ 600 para R$ 69"], "não achei no trecho", None),  # número pela metade
        (["passou de R$ 600 para R$ 691 [...] em novembro de 2026"], "não achei no trecho", None),
        (["o programa atendeu 19 milhões de lares"], "não achei no trecho", None),  # está na página, não no trecho citado
        (["R$ 691"], "não achei no trecho", None),
        ([""], "não achei no trecho", None),
        (["passou de R$ 600 para R$ 691", "pelo Decreto 13.120"], "são 1 faltas e 2 provas", None),
    ],
)
def test_a_recusada_so_volta_com_as_palavras_que_estao_no_trecho(provas, problema, apoio, guardada):
    respostas, claude, qwen4 = leituras_de(guardada, ("sustenta", "em_parte"))
    prontos, fila = juntar.juntar(respostas, claude, qwen4, [reler(respostas[0], *provas)])
    if problema:
        assert prontos == [] and problema in fila[0]["problema"]
    else:
        assert fila == []
        assert [(j["apoio"], j["decidiu"], j["provas"]) for j in prontos] == [(apoio, "releitura", provas)]


def test_releitura_nao_salva_o_que_o_claude_recusou(guardada):
    respostas, claude, qwen4 = leituras_de(guardada, ("em_parte", "em_parte"))
    prontos, fila = juntar.juntar(respostas, claude, qwen4, [reler(respostas[0], "passou de R$ 600 para R$ 691")])
    assert fila == [] and [(j["apoio"], j["decidiu"]) for j in prontos] == [("em_parte", "claude")]


def test_com_fila_nada_e_gravado_e_sem_fila_o_relatorio_aceita_o_arquivo(guardada, tmp_path, monkeypatch, capsys):
    respostas, claude, qwen4 = leituras_de(guardada, ("sustenta", "sustenta"), ("sustenta", "em_parte"))
    linhas = [linha(motivo=f"{MOTIVO} Caso {n}.") for n in range(2)]
    arquivos = {"r": linhas, "c": claude, "q": qwen4, "vazia": [], "boa": [reler(i, "passou de R$ 600 para R$ 691") for i in respostas]}
    for nome, conteudo in arquivos.items():
        (tmp_path / nome).write_text("".join(json.dumps(li, ensure_ascii=False) + "\n" for li in conteudo), "utf-8")
    saida = tmp_path / "final"

    def rodar(releitura):
        base = ["juntar.py", str(tmp_path / "r"), "--claude", str(tmp_path / "c"), "--qwen4", str(tmp_path / "q")]
        monkeypatch.setattr("sys.argv", [*base, "--releitura", str(tmp_path / releitura), "--saida", str(saida)])
        return juntar.principal()

    assert rodar("vazia") == 1 and not saida.exists()
    escrito = capsys.readouterr()
    assert [json.loads(li)["problema"] for li in escrito.out.splitlines()] == ["falta reler"]
    assert "Para reler: 1." in escrito.err
    assert rodar("boa") == 0
    contas, faltam = relatar.apoio(linhas, relatar.ler_linhas(saida))
    assert (contas["sustenta"], faltam) == (2, 0)


# Os defeitos plantados


def test_cada_defeito_estraga_so_o_que_diz(guardada):
    (item,) = julgar.itens([linha()])
    numero, vizinho, acrescimo, conclusao = (provar_leitor.plantar(item, d) for d in provar_leitor.DEFEITOS)
    assert numero.motivo == "O ministério informa que o piso passou de R$ 601 para R$ 691."
    assert numero.trechos == item.trechos
    assert acrescimo.motivo == f"{MOTIVO} A Caixa Econômica Federal publica o calendário de pagamento do piso no aplicativo do banco."
    assert [t.texto for t in vizinho.trechos] == [OUTRO] and vizinho.motivo == MOTIVO
    assert conclusao.conclusao == "contradito" and conclusao.motivo == MOTIVO
    assert len({i.impressao for i in (item, numero, acrescimo, vizinho, conclusao)}) == 5
    assert [bool(julgar.numeros_sem_prova(i)) for i in (numero, vizinho, acrescimo, conclusao)] == [True, True, False, False]


def test_sem_onde_plantar_nao_inventa(guardada):
    (item,) = julgar.itens([linha(motivo="O piso subiu.")])
    sem_vizinho = replace(item, trechos=tuple(julgar.acervo()[k] for k in julgar.acervo() if k[0] == URL))
    assert provar_leitor.plantar(item, "numero") is None
    assert provar_leitor.plantar(item, "vizinho") is None  # sem número no motivo, o vizinho podia provar tudo
    assert provar_leitor.plantar(sem_vizinho, "acrescimo") is None


def test_trecho_vizinho_que_tambem_prova_nao_e_defeito(guardada):
    """A data de publicação está no cabeçalho de todo trecho da página: trocar o trecho não tira essa prova."""
    (item,) = julgar.itens([linha(motivo="A página foi publicada em 17/09/2026.")])
    assert provar_leitor.plantar(item, "vizinho") is None


def test_os_casos_da_prova_nunca_estao_no_ajuste():
    partes = {c["id"]: provar_leitor.parte(c["id"]) for c in congelar.casos("avaliacao")}
    assert partes["eval-r02"] == "ajuste" and partes["eval-w07"] == "prova"
    assert set(partes.values()) == set(provar_leitor.PARTES)


def test_defeito_entra_em_cada_resposta_aprovada(guardada):
    linhas = [linha(), linha(motivo=f"{MOTIVO} Subiu."), linha("eval-w02", "contradito"), linha("eval-w03", motivo="Sem leitura: R$ 691.")]
    respostas = julgar.itens(linhas)
    outro = {i.impressao: "em_parte" if i.caso == "eval-w02" else "sustenta" for i in respostas if i.caso != "eval-w03"}
    fila = provar_leitor.montar(respostas, outro)
    assert sorted(i.caso for i, e in fila if e["origem"] == "real") == ["eval-w01", "eval-w01", "eval-w02"]
    assert [e["origem"] for _, e in fila if e["origem"] != "real"] == [*provar_leitor.DEFEITOS, *provar_leitor.SO_O_MODELO_PEGA]
    assert {i.caso for i, e in fila if e["origem"] != "real"} == {"eval-w01"}


def test_a_tabela_separa_os_dois_erros():
    def juizo(origem, apoio, outro=None, caso="a"):
        return {"origem": origem, "apoio": apoio, "so_o_modelo": "sustenta", "caso": caso} | ({"outro_leitor": outro} if outro else {})

    juizos = [juizo("real", "sustenta", "sustenta"), juizo("real", "em_parte", "sustenta", "b"), juizo("real", "sustenta", "em_parte")]
    juizos += [juizo("numero", "em_parte"), juizo("numero", "sustenta", caso="b"), juizo("conclusao", "nao_sustenta")]
    saida = provar_leitor.relatorio(juizos)
    assert "| Aprovada pelo outro leitor | aceitar | 1 de 2 (50%;" in saida
    assert "| O outro leitor achou uma falta | recusar | 0 de 1 (0%;" in saida
    assert "| **Os dois defeitos que só o Qwen4 pode pegar** | recusar | 1 de 1 (100%;" in saida
    assert "| Número trocado | recusar | 1 de 2 (50%; 9% a 91%) | 0 de 2 | 2 |" in saida


def test_depois_de_reler_a_conta_separa_falta_de_alarme_falso():
    def juizo(impressao, outro, apoio):
        return {"impressao": impressao, "origem": "real", "outro_leitor": outro, "apoio": apoio, "caso": impressao}

    juizos = [juizo("a", "sustenta", "sustenta"), juizo("b", "sustenta", "em_parte"), juizo("c", "sustenta", "em_parte")]
    juizos += [juizo("d", "em_parte", "sustenta"), juizo("e", "em_parte", "nao_sustenta"), {"origem": "numero", "apoio": "sustenta"}]
    releituras = [{"impressao": i, "releitura": r} for i, r in (("b", "falta"), ("c", "alarme_falso"), ("d", "escapou"))]
    saida = provar_leitor.desacordos(juizos, releituras)
    assert "faltava prova | 1 | `b` |" in saida and "a prova estava lá | 1 | `c` |" in saida and "com falta | 1 | `d` |" in saida
    assert "o leitor aceitou 1 de 2 (50%;" in saida  # a `b` não era boa
    with pytest.raises(ValueError, match="sem releitura válida: c"):
        provar_leitor.desacordos(juizos, [r for r in releituras if r["impressao"] != "c"])
    with pytest.raises(ValueError, match="sem releitura válida: d"):
        provar_leitor.desacordos(juizos, [r | {"releitura": "alarme_falso"} for r in releituras])


def test_as_tabelas_publicadas_saem_das_leituras_guardadas():
    """Se falhar, rode provar_leitor.py com --saida, --releitura e --documento, como em experimentos/README.md."""
    resultados = RAIZ / "experimentos/resultados"
    documento = (RAIZ / "docs/avaliacao.md").read_text("utf-8")
    leituras, releituras = (relatar.ler_linhas(resultados / nome) for nome in ("leitor.jsonl", "leitor-releitura.jsonl"))
    assert {j["instrucao"] for j in leituras} == {julgar.VERSAO}
    assert {provar_leitor.parte(j["caso"]) for j in leituras} == {"prova"}
    # Só o alarme falso traz as palavras copiadas do trecho: 4 das 12 recusadas voltam a contar.
    recusadas = [r for r in releituras if r["releitura"] != "escapou"]
    assert all(bool(r["provas"]) == (r["releitura"] == "alarme_falso") for r in recusadas)
    assert (len(recusadas), sum(bool(r["provas"]) for r in recusadas)) == (12, 4)
    tabelas = f"{provar_leitor.relatorio(leituras)}\n\n{provar_leitor.desacordos(leituras, releituras)}"
    assert relatar.preencher(documento, tabelas, provar_leitor.MARCAS) == documento
