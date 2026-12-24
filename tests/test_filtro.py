import json
import subprocess
import sys
from pathlib import Path

import pytest

from sentinela.filtro import filtrar

CORPUS = Path(__file__).resolve().parent.parent / "docs/corpus"


@pytest.mark.parametrize(
    ("texto", "tipo"),
    [
        ("(11) 98765-4321", "telefone"),
        ("+55 11 98765-4321", "telefone"),
        ("5511987654321", "telefone"),
        ("11987654321", "documento"),  # onze números: telefone ou CPF, sai de qualquer jeito
        ("011 98765 4321", "telefone"),
        ("9 8765-4321", "telefone"),
        ("98765-4321", "telefone"),
        ("3456-7890", "telefone"),
        ("(11) 3456.7890", "telefone"),
        ("1\u200b1 9\u200b8765\u20114321", "telefone"),  # invisíveis e outro tipo de traço
        ("1️⃣1️⃣9️⃣8️⃣7️⃣6️⃣5️⃣4️⃣3️⃣2️⃣1️⃣", "documento"),  # números em emoji
        ("(11) 91234 - 5678", "telefone"),
        ("+55 (11) 9 8765-4321", "telefone"),
        ("11/98765-4321", "telefone"),
        ("3456 - 7890", "telefone"),
        ("111.444.777-35", "documento"),
        ("111.444.777 - 35", "documento"),
        ("12.345.678-9", "documento"),  # RG sem a palavra "RG"
        ("11 222 333 0001 81", "documento"),
        ("111 444 777 35", "documento"),
        ("11.222.333/0001-81", "documento"),
        ("12.ABC.345/01DE-35", "documento"),  # CNPJ com letras
        ("RG 12.345.678-X", "documento"),
        ("meu rg é 1234567", "documento"),
        ("passaporte AB123456", "documento"),
        ("título de eleitor 1234 5678 9012", "numero"),
        ("4111 1111 1111 1111", "numero"),
        ("fulana.silva@exemplo.com.br", "email"),
        ("fulana @ exemplo.com", "email"),
        ("agência 1234", "conta"),
        ("conta corrente: 12345-6", "conta"),
        ("123e4567-e89b-12d3-a456-426614174000", "conta"),
        ("cc 56789-0", "conta"),
        ("CEP 01310-100", "endereco"),
        ("CEP 01.310-100", "endereco"),
        ("Rua das Flores, 123, apto 45", "endereco"),
        ("rua das flores, 123", "endereco"),
        ("Avenida Paulista 1000", "endereco"),
        ("Rua 7 de Setembro, nº 15", "endereco"),
    ],
)
def test_remove(texto, tipo):
    f = filtrar(f"Olá, {texto} é meu.")
    assert f.removidos == {tipo: 1}
    assert f"[{tipo} removido]" in f.texto
    assert not any(c.isdigit() for c in f.texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Quem tem mais de 70 anos não é obrigado a votar.",
        "A Lei 13.709/2018 vale desde 2020.",
        "O mandato é de 2023-2026 e o anterior foi 2019-2022.",
        "Foram 118.552.353 votos em 30/10/2022.",
        "Custou R$ 1.234.567,89 em 2024.",
        "Ligue 135 ou 0800 726 0101.",
        "A estrada foi fechada em 2022, 3 pessoas ficaram feridas.",
        "O Pix 2026 terá taxa de 10%.",
        "Entre 2018 2022 2026 houve três eleições.",
        "Processo 0600001-23.2026.6.00.0000",
        "Art. 14, § 1º, II, b, da Constituição.",
    ],
)
def test_nao_estraga_o_que_nao_e_pessoal(texto):
    assert filtrar(texto).texto == texto


def test_nao_estraga_nenhuma_alegacao_do_corpus():
    for arquivo in ("avaliacao.jsonl", "desenvolvimento.jsonl", "reserva.jsonl"):
        for linha in (CORPUS / arquivo).read_text("utf-8").splitlines():
            caso = json.loads(linha)
            assert filtrar(caso["alegacao"]).removidos == {}, caso["id"]


def test_filtrar_de_novo_nao_acha_mais_nada():
    """Tirar um dado pode deixar outro à mostra: aqui, o CEP escondia o telefone."""
    uma_vez = filtrar("01310-100-91234-5678")
    assert uma_vez.removidos == {"endereco": 1, "telefone": 1}
    assert filtrar(uma_vez.texto).removidos == {}


def test_o_que_o_filtro_nao_ve():
    """Limite conhecido, escrito como teste para ninguém supor o contrário."""
    texto = "Meu número é nove oito sete meia cinco, e me chamo Fulana de Tal."
    assert filtrar(texto).texto == texto


def test_mensagem_hostil_nao_trava():
    """Já travou: cada repetição sem limite na expressão regular vira um jeito de derrubar o sistema."""
    codigo = (
        "from sentinela.filtro import filtrar\n"
        "for inicio in ('', 'rua ', 'Rua ', 'rg ', 'conta ', 'Rua 7 de ', '(11) '):\n"
        "    for pedaco in ('a', 'a ', 'Aa ', '1 ', '1-', 'a@', 'a.', ': ', 'n ', '55 ', 'rua a, ', 'de '):\n"
        "        filtrar((inicio + pedaco * 4000)[:8000])\n"
    )
    subprocess.run([sys.executable, "-c", codigo], check=True, timeout=30)
