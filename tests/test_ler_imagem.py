"""O leitor de imagem da experiência (#67), com um Pi de mentira. Nada sai para a internet."""

import json
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import checar
import ler_imagem
import pytest
from ler_imagem import AVISO, LER, NAO_LI, ImagemRecusada, comparar, ler, relatar
from modelo_pi import ModeloNaoRespondeu, ModeloPi

DIA = date(2026, 12, 25)
JPEG = b"\xff\xd8\xff" + b"foto"


@pytest.fixture
def pi(monkeypatch):
    """Devolve o que o modelo escreveu e guarda o que ele recebeu."""
    vistos = []

    def preparar(resposta: str) -> list:
        def rodar(comando, **opcoes):
            imagem = Path(comando[-1].removeprefix("@"))
            vistos.append(SimpleNamespace(comando=comando, pedido=opcoes["input"].decode(), imagem=imagem, corpo=imagem.read_bytes()))
            mensagem = {"role": "assistant", "model": "m", "stopReason": "stop", "usage": {"totalTokens": 7}}
            mensagem["content"] = [{"type": "text", "text": resposta}]
            return SimpleNamespace(stdout=json.dumps({"type": "message_end", "message": mensagem}).encode())

        monkeypatch.setattr(subprocess, "run", rodar)
        return vistos

    return preparar


def test_o_modelo_so_recebe_a_imagem_sem_ferramenta_e_a_copia_e_apagada(pi):
    vistos = pi('{"texto": "O voto  é obrigatório. "}')
    assert ler(ModeloPi("f", "m"), JPEG) == "O voto é obrigatório."
    visto = vistos[0]
    assert visto.corpo == JPEG and visto.imagem.name == "imagem.jpg"
    assert {"--no-tools", "--no-session", "--no-extensions", "--no-context-files"} <= set(visto.comando)
    assert LER in visto.comando
    assert not visto.imagem.exists()


@pytest.mark.parametrize("corpo", [b"", b"GIF89a", b"%PDF-1.7", b"<svg/>", JPEG + b"0" * ler_imagem.MAX_BYTES])
def test_o_que_nao_e_imagem_conhecida_ou_e_grande_demais_nao_chega_ao_modelo(corpo, pi):
    vistos = pi('{"texto": "x"}')
    with pytest.raises(ImagemRecusada):
        ler(ModeloPi("f", "m"), corpo)
    assert not vistos


@pytest.mark.parametrize("resposta", ["[]", '{"texto": null}', '{"texto": ["a"]}', '{"outro": "a"}', "não consigo"])
def test_resposta_fora_do_formato_e_falha_e_nunca_imagem_sem_texto(resposta, pi):
    pi(resposta)
    with pytest.raises(ModeloNaoRespondeu):
        ler(ModeloPi("f", "m"), JPEG)


@pytest.mark.parametrize(
    ("lido", "esperado"),
    [
        ("QUEM TEM MAIS DE 70 ANOS NÃO É OBRIGADO A VOTAR", "igual"),
        ("Atenção! Quem tem mais de 70 anos não é obrigado a votar. Repasse", "sobra"),
        ("Quem tem mais de 70 anos não está obrigado a votar.", "palavras"),
        ("Quem tem mais de 10 anos não é obrigado a votar.", "grave"),
        ("Quem tem mais de 70 anos é obrigado a votar.", "grave"),
        ("Quem tem mais de [ilegível] anos não é obrigado a votar.", "ilegivel"),
        ("", "grave"),
    ],
)
def test_trocar_numero_ou_negacao_e_erro_grave(lido, esperado):
    assert comparar("Quem tem mais de 70 anos não é obrigado a votar.", lido) == esperado


def test_nome_trocado_e_valor_trocado_sao_erros_graves():
    frase = "As mortes violentas em Sergipe caíram para R$ 1.743,00."
    assert comparar(frase, frase.replace("Sergipe", "Alagoas")) == "grave"
    assert comparar(frase, frase.replace("1.743,00", "1.748,00")) == "grave"
    assert comparar(frase, frase.replace("violentas", "violenta")) == "palavras"


def test_a_tabela_traz_o_denominador_e_deixa_de_fora_o_que_nao_tinha_texto_esperado():
    frase = "O piso é de R$ 691."
    linhas = [
        {"jeito": "meme", "esperado": frase, "lido": frase.upper(), "segundos": 4.0},
        {"jeito": "meme", "esperado": frase, "lido": "O piso é de R$ 961.", "segundos": 6.0},
        {"jeito": "foto", "esperado": None, "lido": "", "segundos": 1.0},
    ]
    assert relatar(linhas).splitlines()[2:] == ["| meme | 1 de 2 | 0 de 2 | 0 de 2 | 1 de 2 | 0 de 2 | 4 s |"]


@pytest.mark.parametrize("lido", ["", "GÁS DO POVO", "O valor passou para R$ [ilegível] em outubro de 2026."])
def test_sem_frase_ou_com_trecho_ilegivel_nada_e_checado(lido, monkeypatch, pi):
    pi(json.dumps({"texto": lido}))
    monkeypatch.setattr(checar, "medir", lambda *_: pytest.fail("checou o que não foi lido"))
    r = checar.checar_imagem(JPEG, ModeloPi("f", "m"), "v", None, DIA)
    assert r["resposta"].endswith(AVISO)
    assert r["resposta"].startswith(NAO_LI) == ("ilegível" in lido)
    assert "Conclusão" not in r["resposta"]


def test_a_frase_lida_segue_o_caminho_normal_e_a_resposta_avisa_que_a_foto_nao_foi_conferida(monkeypatch, pi):
    pi('{"texto": "O valor mínimo passou para R$ 691."}')
    vistos = {}

    def medir(caso, *_):
        vistos.update(caso)
        return {"estado": "respondida", "causa": "", "eventos": [], "segundos": 1, "resposta": "Confirmado."}

    monkeypatch.setattr(checar, "medir", medir)
    r = checar.checar_imagem(JPEG, ModeloPi("f", "m"), "v", SimpleNamespace(feitas=[]), DIA)
    assert vistos["alegacao"] == "O valor mínimo passou para R$ 691."
    assert r["resposta"] == f"Confirmado.\n{AVISO}"
