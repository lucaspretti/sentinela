"""A medição da pergunta tirada de um link antigo (#97)."""

import pytest
import velhas
from pecas import BOA, HOJE, URL, BuscaFalsa, ModeloFalso, pagina

from sentinela.leitura import PaginaRecusada

LINK = "https://jornal.exemplo.com/piso"


def pergunta(caso, afirmacao, instrucao="v1", consultas=("Selic",)):
    return {"etapa": velhas.PERGUNTA, "instrucao": instrucao, "caso": caso, "afirmacoes": [afirmacao], "consultas": list(consultas)}


def resposta(caso, conclusao, instrucao="v1", alegacao="A gasolina subiu."):
    checagens = [{"conclusao": conclusao, "alegacao": alegacao}] if conclusao else []
    return {"etapa": velhas.RESPOSTA, "instrucao": instrucao, "caso": caso, "checagens": checagens, "causa": "", "estado": "sem_fonte"}


def coluna(relato, linha, lado=1):
    return next(li for li in relato.split("\n") if li.startswith(f"| {linha}")).split(" | ")[lado].split(" (")[0]


def test_conta_o_ano_so_na_afirmacao_principal():
    com = pergunta("ve-02", "A gasolina subiu 5,18% em junho de 2022.", consultas=("gasolina junho 2022",))
    sem = pergunta("ve-02", "A gasolina sobe 5,18% a partir de hoje.")
    outro = pergunta("ve-02", "A gasolina subiu 5,18% em 2026.")
    segunda = pergunta("ve-02", "A gasolina sobe hoje.") | {"afirmacoes": ["A gasolina sobe hoje.", "O diesel subiu em 2022."]}
    relato = velhas.relatar([com, sem, outro, segunda, pergunta("ve-02", "Em 2022, a gasolina subiu.", "v2")])
    assert coluna(relato, "Notícia velha: a afirmação diz o ano") == "1 de 4"
    assert coluna(relato, "Notícia velha: a afirmação diz o ano", 2) == "1 de 1"
    assert coluna(relato, "Notícia velha: alguma busca") == "1 de 4"


def test_o_que_vale_sempre_nao_devia_ganhar_ano():
    relato = velhas.relatar([pergunta("vg-04", "Em 2021, o voto era obrigatório."), pergunta("vg-04", "O voto é obrigatório."), pergunta("vs-01", "Em 2020, a lei mudou.")])
    assert coluna(relato, "Fato que vale sempre") == "1 de 2"
    assert coluna(relato, "Página sem data") == "1 de 1"


@pytest.mark.parametrize(
    ("caso", "conclusao", "certa"),
    [
        ("ve-02", "confirmado", True),
        ("ve-02", "enganoso_por_contexto", False),
        ("ve-02", "", False),  # sem fonte: não saiu confirmada
        ("vt-04", "confirmado", False),  # a mesma notícia, contada como de hoje
        ("vt-04", "enganoso_por_contexto", True),
        ("vt-04", "", True),
    ],
)
def test_a_mesma_noticia_e_certa_no_dia_dela_e_errada_hoje(caso, conclusao, certa):
    casos = {c["id"]: c for c in velhas.casos()}
    assert velhas.certa(casos[caso], resposta(caso, conclusao)) is certa


def test_vale_a_afirmacao_principal_e_nao_a_primeira_que_deu_para_checar():
    """Num caso real, a principal ficou sem fonte e a segunda saiu confirmada: a conta dizia que a notícia tinha saído confirmada."""
    li = resposta("vr-06", "confirmado") | {"resposta": '1. Não checado: "Dois milhões."\nNão encontrei fonte.\n\n2. ✅ Confirmado: "Um milhão."'}
    assert velhas.conclusao(li) == "principal_nao_checada"
    ao_contrario = resposta("vr-06", "confirmado") | {"resposta": '1. ✅ Confirmado: "Dois milhões."\n\n2. Não checado: "Um milhão."'}
    assert velhas.conclusao(ao_contrario) == "confirmado"


def test_confirmada_sem_o_ano_nao_conta_como_completa():
    linhas = [resposta("ve-02", "confirmado"), resposta("ve-02", "confirmado", alegacao="A gasolina subiu em junho de 2022.")]
    relato = velhas.relatar(linhas)
    assert coluna(relato, "Notícia velha e verdadeira: saiu confirmada") == "2 de 2"
    assert coluna(relato, "Notícia velha e verdadeira: confirmada e com o ano") == "1 de 2"
    assert "| ve-02 | confirmado; confirmado |" in relato


def test_todo_caso_velho_tem_o_ano_marcado_antes_e_a_mensagem_leva_o_link():
    casos = velhas.casos()
    assert len({c["id"] for c in casos}) == len(casos)
    for c in casos:
        assert c["mensagem"].endswith(c["url"])
        assert bool(c.get("anos")) or c["grupo"] not in ("velha", "como_nova")


def test_a_segunda_etapa_checa_o_que_a_primeira_gravou(monkeypatch):
    dito = {"alegacoes": [{"texto": "O piso subiu para R$ 691 em 2020.", "consultas": ["piso 2020"]}], "recusa": None}
    modelo, caso = ModeloFalso("local/x", "x:1", [dito], [BOA], custo=0), {"id": "x", "mensagem": LINK, "url": LINK}
    modelo.verba = 0
    monkeypatch.setattr(velhas, "carregar", lambda url: pagina(url, "O piso subiu."))
    antes = velhas.perguntar(caso, modelo, "local/x@x:1")
    assert (antes["afirmacoes"], antes["consultas"], antes["dito"]) == (["O piso subiu para R$ 691 em 2020."], ["piso 2020"], [dito])

    busca = BuscaFalsa([URL])
    busca.feitas, busca.custo_maximo = [], 0
    monkeypatch.setattr(velhas, "BuscaInsistente", lambda: busca)
    monkeypatch.setattr(velhas, "LeitorSeguro", lambda *_, **__: type("Leitor", (), {"ler": lambda self, url: pagina(url)})())
    feitas = modelo.chamadas
    r = velhas.responder(caso, antes["dito"], modelo, "local/x@x:1")
    assert busca.consultas[0] == "piso 2020" and modelo.chamadas == feitas + len(modelo.pedidos)  # não leu o link de novo
    assert r["checagens"][0]["alegacao"] == "O piso subiu para R$ 691 em 2020."


# A etapa `selo` (#104): as duas versões da instrução recebem a mesma prova


def selo(caso, conclusao, instrucao="v16", motivo="O prazo ia até maio.", vez=1):
    checagens = [{"conclusao": conclusao, "alegacao": "x", "motivo": motivo, "limite": ""}] if conclusao else []
    return {"etapa": velhas.SELO, "instrucao": instrucao, "caso": caso, "repeticao": vez, "checagens": checagens, "causa": "sem_fonte", "estado": "x"}


def test_a_busca_repetida_so_sai_para_a_internet_uma_vez():
    de_verdade = BuscaFalsa([])
    de_verdade.feitas = [{"consulta": "nova", "enderecos": [URL, URL]}]
    busca = velhas.BuscaRepetida({"velha": [LINK]}, de_verdade)
    achados = [[r.url for r in busca.buscar(q, HOJE.date()).resultados] for q in ("velha", "nova", "nova")]
    assert achados == [[LINK], [URL], [URL]] and de_verdade.consultas == ["nova"]
    assert [b["consulta"] for b in busca.feitas] == ["velha", "nova", "nova"]  # a próxima versão parte destas


def test_a_pagina_guardada_volta_igual_e_a_recusa_tambem(tmp_path):
    class Leitor:
        abertas = []

        def ler(self, url):
            self.abertas.append(url)
            if url != URL:
                raise PaginaRecusada("robots")
            return pagina(publicada_em=HOJE.date())

    leitor = velhas.LeitorQueGuarda(Leitor(), tmp_path / "provas")
    assert leitor.ler(URL) == leitor.ler(URL) == pagina(publicada_em=HOJE.date())
    for _ in range(2):
        with pytest.raises(PaginaRecusada) as recusada:
            leitor.ler(LINK)
        assert recusada.value.motivo == "robots"
    assert Leitor.abertas == [URL, LINK]


def test_o_selo_parte_sempre_da_mesma_leitura_do_link():
    def lida(instrucao, vez, dito):
        return pergunta("ve-02", "x", instrucao) | {"modelo": "m", "repeticao": vez, "dito": [dito]}

    linhas = [lida("v16", 1, "a"), lida("v16", 2, "b"), lida("v18", 1, "c")]
    assert velhas.o_que_leu(linhas, "m", "ve-02", 2, "") == ["a"]
    assert velhas.o_que_leu(linhas, "m", "ve-02", 2, "v16") == ["b"]
    assert velhas.o_que_leu(linhas, "m", "ve-02", 1, "v18") == ["c"]


def test_o_selo_so_mede_link_sozinho_de_pagina_antiga():
    casos = [c for c in velhas.casos() if velhas.desta_etapa(c, velhas.SELO)]
    assert {c["grupo"] for c in casos} == {"velha", "inedita", "vencida"} and len(casos) == 26
    assert all(c["mensagem"] == c["url"] for c in casos)


def test_a_tabela_do_selo():
    linhas = [
        selo("ve-02", "confirmado"), selo("ve-09", "enganoso_por_contexto"), selo("vn-01", "contradito"), selo("vn-02", ""),
        selo("ve-09", "confirmado", "v18"), selo("vn-01", "confirmado", "v18"),
        selo("vv-03", "confirmado", "v18", "A regra foi revogada em setembro de 2015."), selo("vv-03", "confirmado", "v18", vez=2),
    ]  # fmt: skip
    relato = velhas.relatar_selo([*linhas, pergunta("vn-01", "x"), resposta("ve-02", "confirmado")])
    assert (coluna(relato, "Notícia verdadeira: saiu confirmada"), coluna(relato, "Notícia verdadeira: saiu confirmada", 2)) == ("1 de 4", "2 de 2")
    assert coluna(relato, 'Notícia verdadeira: saiu "Enganoso"') == "2 de 4"
    assert coluna(relato, 'Só as que o conserto nunca viu: saiu "Enganoso"') == "1 de 2"
    assert coluna(relato, "Regra que já mudou: saiu confirmada", 2) == "2 de 2"
    assert coluna(relato, "Regra que já mudou: confirmada sem dizer", 2) == "1 de 2"
    assert "| vv-03 |  | confirmado; confirmado |" in relato


def test_o_que_e_so_do_selo_nao_entra_na_tabela_antiga():
    relato = velhas.relatar([pergunta("ve-02", "Em 2022, subiu."), pergunta("vn-01", "x", "v18"), selo("ve-02", "confirmado", "v18")])
    assert "v18" not in relato
