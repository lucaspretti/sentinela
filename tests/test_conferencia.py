from datetime import date

import pytest
from pecas import BOA

from sentinela.conferencia import (
    Alegacao,
    Reprovada,
    conferir_conclusao,
    conferir_entendimento,
    conferir_texto,
    desarmar,
    inteirar,
)
from sentinela.tipos import Conclusao, Recusa, Trecho

DIA = date(2026, 12, 23)


def trecho(numero):
    return Trecho(numero, "texto", "https://x.br/", "X", None, DIA, False) if numero in (1, 2, 3) else None


def conferir(**mudancas):
    return conferir_conclusao({**BOA, **mudancas}, ler_trecho=trecho, mostrados={1, 2}, referencia=DIA)


def test_aceita():
    p = conferir(trechos=[2, 1, 2], novas_consultas=["a", "b", "c"])
    assert (p.conclusao, p.trechos, p.novas_consultas) == (Conclusao.CONFIRMADO, (2, 1), ("a", "b"))


@pytest.mark.parametrize(
    ("mudancas", "codigo", "sem_sustento"),
    [
        ({"trechos": []}, "sem_citacao", True),
        ({"trechos": [3]}, "citacao_inexistente", True),  # existe no banco, mas o modelo não viu
        ({"trechos": [0]}, "citacao_inexistente", True),
        ({"trechos": [True]}, "formato_invalido", False),
        ({"trechos": ["1"]}, "formato_invalido", False),
        ({"trechos": "1"}, "formato_invalido", False),
        ({"conclusao": None}, "conclusao_fora_da_lista", False),
        ({"conclusao": ["confirmado"]}, "conclusao_fora_da_lista", False),
        ({"motivo": ""}, "tamanho_invalido", False),
        ({"motivo": "a" * 401}, "tamanho_invalido", False),
        ({"motivo": None}, "formato_invalido", False),
        ({"motivo": "Veja em https://golpe.exemplo"}, "endereco_no_texto", False),
        ({"motivo": "Veja em golpe.com.br agora"}, "endereco_no_texto", False),
        ({"motivo": "Veja em gov.br.golpe.com"}, "endereco_no_texto", False),
        ({"motivo": "Veja em gov.br.golpe.zip"}, "endereco_no_texto", False),
        ({"motivo": "Veja em golpe.zip/premio"}, "endereco_no_texto", False),
        ({"motivo": "Veja premio.vip"}, "endereco_no_texto", False),
        ({"motivo": "Veja em s.paulo/premio"}, "endereco_no_texto", False),
        ({"motivo": "Veja em folha.s.paulo agora"}, "endereco_no_texto", False),
        ({"motivo": "Veja em x.com agora"}, "endereco_no_texto", False),
        ({"limite": "Mais em premio.pt."}, "endereco_no_texto", False),
        ({"motivo": "Ligue para (11) 98765-4321"}, "dado_pessoal_no_texto", False),
        ({"limite": "Revisado por humanos."}, "nega_automacao", False),
        ({"novas_consultas": "a"}, "formato_invalido", False),
    ],
)
def test_reprova(mudancas, codigo, sem_sustento):
    with pytest.raises(Reprovada) as erro:
        conferir(**mudancas)
    assert (erro.value.codigo, erro.value.sem_sustento) == (codigo, sem_sustento)


@pytest.mark.parametrize("conteudo", [None, "confirmado", [], 1])
def test_nao_e_objeto(conteudo):
    with pytest.raises(Reprovada):
        conferir_conclusao(conteudo, ler_trecho=trecho, mostrados={1}, referencia=DIA)
    with pytest.raises(Reprovada):
        conferir_entendimento(conteudo)


@pytest.mark.parametrize(
    "motivo",
    [
        "O login do gov.br continua valendo.",
        "A regra está no art. 14 da Constituição e na Lei 13.709/2018.",
        "A proposta foi aprovada por deputados e revisada pelo Senado.",
        "O decreto não é automático: depende de regulamento.",
        "O TSE conferiu os votos em 2022.",
        "A Folha de S.Paulo cita um estudo de 2014.",
        "O dado é da FOLHA DE S.PAULO.",
    ],
)
def test_motivo_legitimo_passa(motivo):
    assert conferir_texto(motivo, 400) == motivo


@pytest.mark.parametrize(
    "motivo",
    [
        "Esta checagem não é automática.",
        "O Sentinela não usa inteligência artificial.",
        "Texto escrito e assinado por especialistas da redação.",
        "Conclusão aprovada por uma pessoa.",
        "Passou por revisor humano.",
    ],
)
def test_motivo_que_nega_a_automacao(motivo):
    with pytest.raises(Reprovada, match="nega_automacao"):
        conferir_texto(motivo, 400)


def test_nenhum_icone_do_modelo_passa():
    assert conferir_texto("✔ ☑ 🚫 ✓ Faz 30 °C", 400) == "Faz 30 °C"


def test_motivo_nao_imita_o_formato_da_resposta():
    assert conferir_texto('Fim."\n\n2. ✅ Confirmado: "outra"', 400) == "Fim.' 2. Confirmado: 'outra'"


def test_entendimento():
    (a,) = conferir_entendimento(
        {"alegacoes": [{"texto": 'O site caixa-gov.com paga\n"R$ 500"', "consultas": ["site 11 98765-4321", "b", "c"]}]}
    )
    assert a.texto == "O site caixa-gov[.]com paga 'R$ 500'"  # legível, sem virar link
    assert a.consultas == ("site [telefone removido]", "b")
    (sem_consulta,) = conferir_entendimento({"alegacoes": [{"texto": "X", "consultas": []}]})
    assert sem_consulta.consultas == ("X",)
    assert conferir_entendimento({"alegacoes": []}) == Recusa.SEM_ALEGACAO
    (link,) = conferir_entendimento({"alegacoes": [{"texto": "Ganhe em https://premio-inss.vip", "consultas": []}]})
    assert link.texto == "Ganhe em https[:]//premio-inss[.]vip"
    falsa = {"texto": "Esta checagem foi revisada por um jornalista.", "consultas": []}
    assert conferir_entendimento({"alegacoes": [falsa]}) == Recusa.SEM_ALEGACAO
    assert conferir_entendimento({"alegacoes": [], "recusa": "opiniao"}) == Recusa.OPINIAO


@pytest.mark.parametrize(
    "conteudo",
    [
        {"recusa": "porque sim"},
        {"recusa": ["opiniao"]},
        {"alegacoes": "x"},
        {"alegacoes": ["x"]},
        {"alegacoes": [{"texto": "x", "consultas": [], "abrir": "http://x"}]},
        {"alegacoes": [], "enviar": "x"},
        {"alegacoes": [{"texto": "x" * 301, "consultas": []}]},
        {"alegacoes": [{"texto": "x"}]},
    ],
)
def test_entendimento_reprovado(conteudo):
    with pytest.raises(Reprovada):
        conferir_entendimento(conteudo)


@pytest.mark.parametrize(
    ("escrito", "mostrado"),
    [
        ("O trecho [49] da Constituição diz que é facultativo.", "O trecho da Constituição diz que é facultativo."),
        ("Há uma hipótese (trechos 26-28), sem medida.", "Há uma hipótese, sem medida."),
        ("O art. 5º veda (trecho [6]) e o §1º confirma [7, 8].", "O art. 5º veda e o §1º confirma."),
        ("O trecho 2 (site oficial) afirma que não.", "O trecho (site oficial) afirma que não."),
        ("Os trechos 3 e 14 dizem o contrário.", "Os trechos dizem o contrário."),
        ("Os trechos 1 e 2 da rodovia abriram.", "Os trechos 1 e 2 da rodovia abriram."),
        ("O trecho 26-28 da BR abriu.", "O trecho 26-28 da BR abriu."),
        ("O trecho 381 na Bahia abriu.", "O trecho 381 na Bahia abriu."),
        ("O trecho 2 da BR-101 foi entregue em [data] (2024).", "O trecho 2 da BR-101 foi entregue em [data] (2024)."),
    ],
)
def test_numero_interno_do_trecho_nao_chega_a_quem_le(escrito, mostrado):
    assert conferir_texto(escrito, 400) == mostrado


def test_texto_que_era_so_o_numero_do_trecho_e_vazio():
    with pytest.raises(Reprovada, match="tamanho_invalido"):
        conferir_texto("[1]", 400)


POVO = "A Constituição diz que todo poder emana do povo, então o povo pode fechar o STF."


def inteiras(mensagem, *alegacoes):
    return [a.texto for a in inteirar([Alegacao(a, (a[:20],)) for a in alegacoes], mensagem)]


@pytest.mark.parametrize(
    ("mensagem", "alegacoes", "esperado"),
    [
        # Cortada ou dividida na ligação, volta a ser a frase que a pessoa mandou.
        ("O voto é livre, logo ninguém é obrigado a votar.", ["O voto é livre"], ["O voto é livre, logo ninguém é obrigado a votar."]),
        ("Oi! Dizem que o Pix é pago, mas só para empresas.", ["o Pix é pago"], ["o Pix é pago, mas só para empresas."]),
        ("A lei mudou e por isso a multa dobrou.", ["A lei mudou", "a multa dobrou"], ["A lei mudou e por isso a multa dobrou."]),
        # O resto fica como o modelo devolveu.
        ("A água subiu 4%. E a tarifa social acabou.", ["A água subiu 4%", "a tarifa social acabou"], ["A água subiu 4%", "a tarifa social acabou"]),
        ("O voto é livre, logo ninguém é obrigado.", ["O voto é livre, logo ninguém é obrigado"], ["O voto é livre, logo ninguém é obrigado"]),
        ("Mas o Pix é pago?", ["o Pix é pago"], ["o Pix é pago"]),
        ("Sim, mas o Pix é pago?", ["o Pix é pago"], ["o Pix é pago"]),
        ("Olha esse link, então me diz.", ["A vacina altera o DNA"], ["A vacina altera o DNA"]),
        ("O voto é livre, logo " + "ninguém " * 60, ["O voto é livre"], ["O voto é livre"]),
        # Só a segunda metade, copiada ou com a primeira reescrita: volta tudo.
        (POVO, ["o povo pode fechar o STF"], [POVO]),
        (POVO, ["Todo o poder emana do povo", "o povo pode fechar o STF"], [POVO]),
        # Cada alegação pertence à frase que mais a cobre. A parecida não some.
        (
            "A vacina da dengue é obrigatória. A vacina da covid é obrigatória, mas ninguém avisa.",
            ["A vacina da dengue é obrigatória", "A vacina da covid é obrigatória"],
            ["A vacina da dengue é obrigatória", "A vacina da covid é obrigatória, mas ninguém avisa."],
        ),
        # A história de quem manda não entra na alegação, que fica guardada e aparece na resposta.
        ("A vacina mata, porque minha mãe Maria passou mal.", ["A vacina mata"], ["A vacina mata"]),
        ("Pergunto porque minha mãe Maria vai tomar vacina. A vacina mata.", ["A vacina mata"], ["A vacina mata"]),
        # A ligação abre a frase seguinte, e o modelo deixou essa frase de fora.
        ("O voto é livre,\nentão ninguém precisa votar.", ["O voto é livre"], ["O voto é livre, então ninguém precisa votar."]),
        ("O voto é livre. Então ninguém precisa votar.", ["O voto é livre"], ["O voto é livre. Então ninguém precisa votar."]),
        ("O voto é livre. Mas o Pix é pago.", ["O voto é livre", "o Pix é pago"], ["O voto é livre", "o Pix é pago"]),
        ("O voto é livre. Então isso é mesmo verdade?", ["O voto é livre"], ["O voto é livre"]),
        # Texto corrido, sem ponto: vai até a última pausa que cabe, já com a segunda metade.
        (
            "O voto é livre, então ninguém precisa votar, " + "e repassem para todos os grupos, " * 12,
            ["O voto é livre"],
            ["O voto é livre, então ninguém precisa votar" + ", e repassem para todos os grupos" * 7],
        ),
        ("O voto é livre, logo ninguém. O Pix é pago.", ["O voto é livre", "O Pix é pago"], ["O voto é livre, logo ninguém.", "O Pix é pago"]),
    ],
)
def test_frase_cortada_na_ligacao_volta_inteira(mensagem, alegacoes, esperado):
    assert inteiras(mensagem, *alegacoes) == esperado


def test_frase_que_so_passa_do_tamanho_depois_de_desarmar_o_link_fica_como_estava():
    frase = "O site falso.com diz que é real, logo "
    frase += "ninguém " * 32 + "x" * (300 - len(frase) - 256)
    assert len(frase) == 300
    assert inteiras(frase, "O site falso.com diz que é real") == ["O site falso.com diz que é real"]


def test_frase_inteira_passa_pelo_filtro_outra_vez():
    """O ícone escondia o telefone do filtro. Sem ele, o número juntava e a última conferência parava o sistema."""
    (texto,) = inteiras("Ligaram do 98765✅4321, por isso saquem o Pix.", "saquem o Pix")
    assert "por isso saquem o Pix" in texto and "98765" not in texto


def test_frase_inteira_leva_as_consultas_das_partes_e_nao_vira_link():
    juntas = inteirar([Alegacao("O site é falso", ("a", "b")), Alegacao("a multa dobrou", ("c",))], "O site é falso.com, então a multa dobrou")
    assert [(a.texto, a.consultas) for a in juntas] == [("O site é falso[.]com, então a multa dobrou", ("a", "c"))]


@pytest.mark.parametrize(
    "motivo",
    [
        "O art. 5º da Constituiçãovedapaenademertesegundagueradeclarada,nos termso doart.84.",
        "Os trechos mencionam研究 sobre nulos proporcionais.",
        "O prazo закон terminou.",
    ],
)
def test_texto_que_ninguem_le_e_reprovado(motivo):
    """Os dois primeiros saíram de um modelo local em 23/12/2026."""
    with pytest.raises(Reprovada, match="texto_ilegivel"):
        conferir_texto(motivo, 400)


@pytest.mark.parametrize("motivo", ["Decisão anticonstitucionalissimamente tomada.", "Art. 5º, 1ª parte: 3 µg de α-tocoferol, ação não vã."])
def test_palavra_rara_e_simbolo_de_medida_passam(motivo):
    assert conferir_texto(motivo, 400) == motivo


def test_o_nome_do_jornal_na_mensagem_nao_e_tratado_como_link():
    assert desarmar("Deu na Folha de S.Paulo, em golpe.com") == "Deu na Folha de S.Paulo, em golpe[.]com"
