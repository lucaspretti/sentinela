"""Que checagem a mensagem recebe. Regra fixa, sem modelo e sem abrir página. Nada sai para a internet (#73)."""

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import checar
import pytest
from entrada import PERGUNTAS, Caminho, desembrulhar, escolher
from ler_imagem import AVISO
from provar_entrada import relatar
from rede import HTML, Rede

from sentinela.enderecos import proibe_programas
from sentinela.leitura import PaginaRecusada

DIA = date(2026, 12, 25)
RAIZ = Path(__file__).resolve().parent.parent
NOTICIA, LOJA, FECHADO, SEM_ENDERECO, DUVIDA = Caminho.NOTICIA, Caminho.LOJA, Caminho.SEM_PROGRAMAS, Caminho.SEM_ENDERECO, Caminho.DUVIDA


def _escolher(mensagem: str, *na_lista: str):
    return escolher(mensagem, lambda host: host in na_lista)


@pytest.mark.parametrize(
    ("mensagem", "caminho"),
    [
        ("O salário mínimo de 2027 vai ser R$ 1.743", NOTICIA),
        ("Governo dá 50% de desconto no IPVA de quem compra carro elétrico", NOTICIA),
        ("Loja vende celular falso no centro de São Paulo, diz Procon", NOTICIA),
        ("A vacina da dengue é segura?", NOTICIA),
        ("A loja Tal Coisa é confiável?", SEM_ENDERECO),
        ("Posso comprar nessa loja nova do shopping?", SEM_ENDERECO),
        ("Posso comprar arma sem registro em 2027?", NOTICIA),
        ("É verdade que a loja Tal Coisa deu golpe em mil clientes?", NOTICIA),
        ("Loja vende celular falso, diz Procon https://jornal.example/loja-celular", NOTICIA),
        ("essa loja é golpe? https://marca.example/", LOJA),
        ("olha esse produto que eu comprei ontem https://marca.example/pato", DUVIDA),
        # Daqui até o próximo comentário, os defeitos que a revisão do Neon achou
        ("loja http://127.0.0.1", NOTICIA),  # o núcleo recusa o endereço e explica
        ("É confiável esse site? https://marca.example/", LOJA),
        ("É golpe essa loja? https://marca.example/", LOJA),
        ("Posso confiar nessa loja?", SEM_ENDERECO),
        ("Esse site é golpe marca.com.br/oferta?", LOJA),
        ("Esse site falso do INSS é golpe mesmo? https://jornal.example/tecnologia/site-falso-do-inss/", NOTICIA),
        ("Vacina é segura, diz site https://jornal.example/saude/vacina", NOTICIA),
        ("https://produto.mercado.example/MLB-3849-fone-_JM", LOJA),
        ("https://lojadopato.example/2025-camisa-oficial", LOJA),
        ("https://marca.example/2025-camisa-oficial", DUVIDA),
        ("https://minhaloja.example/brasil/", LOJA),
        ("https://jornal.example/nacional/policia-apreende-500kg-de-drogas/", DUVIDA),
        # Fim
        ("https://bit.ly/3xyz", DUVIDA),
        ("loja https://bit.ly/3xyz", SEM_ENDERECO),  # o encurtador não é a loja
        ("Tênis com 50% OFF, compre já https://bit.ly/3xyz", SEM_ENDERECO),
        ("https://www.gov.br/mds/pt-br/noticias/bolsa-familia", NOTICIA),
        ("https://www.gov.br/loja/produtos/x", NOTICIA),  # órgão público, seja qual for a pasta
        ("https://jornal.example/2026/12/25/governo-anuncia", NOTICIA),
        ("https://jornal.example/politica/noticia/2026-12/governo-anuncia", NOTICIA),
        ("https://jornal.example/economia/governo-anuncia/", NOTICIA),
        ("https://noticias.portal.example/ultimas/governo.htm", NOTICIA),
        ("https://jornal.example/noticias/loja-de-brinquedos-fecha", NOTICIA),
        ("https://marca.example/products/pato-de-corda?variant=123", LOJA),
        ("https://marca.example/produto/pato-de-corda", LOJA),
        ("https://marca.example/pato-de-corda/p", LOJA),
        ("https://marca.example/pato-de-corda/p/MLB123", LOJA),
        ("https://marca.example/pato-de-corda?skuId=9", LOJA),
        ("https://marca.example/br/p/mulher/vestidos/vestido-de-pato/87019068", LOJA),
        ("https://marca.example/garrafa-de-pato-1l", LOJA),
        ("https://boletim.example/p/o-que-muda-em-2027", DUVIDA),
        ("https://jornal.example/salario-minimo-nao-muda-em-janeiro/", NOTICIA),
        ("https://jornal.example/leilao-do-5g-termina-hoje", DUVIDA),
        ("https://lojadopato.example/pato-de-corda", LOJA),
        ("https://pato.shop/", LOJA),
        ("https://boletim.example/p/o-que-muda-em-janeiro", DUVIDA),  # boletim por e-mail também usa /p/
        ("https://workshop.example/curso", DUVIDA),
        ("https://marca.example/", DUVIDA),
        ("https://marca.example/pato-de-corda-amarelo-com-chapeu", DUVIDA),  # loja e jornal escrevem assim
        ("marca.com.br", DUVIDA),
        ("https://marca.example/ essa loja é confiável?", LOJA),
        ("marca.com.br é um site confiável?", LOJA),
        ("posso comprar nesse site? marca.com.br", LOJA),
        ("Compre já com frete grátis https://marca.example/", LOJA),
        ("O governo vai dar um carro para cada família https://blog.example/carro", NOTICIA),
        ("https://marca.example/produto/x https://jornal.example/2026/12/25/y", DUVIDA),
        ("https://marca.example/produto/x https://outra.example/produto/y", DUVIDA),
    ],
)
def test_o_caminho_sai_do_endereco_e_das_palavras(mensagem, caminho):
    assert _escolher(mensagem).caminho == caminho


@pytest.mark.parametrize(("palavra", "caminho"), [("loja", LOJA), ("Loja:", LOJA), ("notícia", NOTICIA)])
def test_quem_responde_a_pergunta_decide(palavra, caminho):
    assert _escolher(f"{palavra} https://marca.example/").caminho == caminho
    assert _escolher(f"{palavra} marca.com.br").caminho == caminho


def test_da_loja_so_segue_o_nome_do_site():
    assert _escolher("https://www.marca.example/products/pato?fbclid=quem-clicou").loja == "marca.example"


def test_site_de_lista_oficial_vai_para_a_checagem_de_loja_mesmo_sem_cara_de_loja():
    assert _escolher("https://www.marca.example/", "marca.example").caminho == LOJA


@pytest.mark.parametrize("link", ["https://www.instagram.com/p/abc/", "https://m.facebook.com/x", "https://www.threads.com/@x", "https://fb.watch/x"])
def test_link_da_meta_pede_o_print_e_a_frase_que_veio_junto_e_checada(link):
    assert _escolher(link) == _escolher(f"{link} olha isso")
    assert _escolher(link).caminho == FECHADO
    assert _escolher(f"{link} essa loja é confiável?").caminho == FECHADO
    for jeito in (link, link.removeprefix("https://")):
        com_frase = _escolher(f"O salário mínimo vai ser R$ 1.743 {jeito}")
        assert (com_frase.caminho, com_frase.fechado) == (NOTICIA, True)


@pytest.mark.parametrize("embrulho", ["https://l.instagram.com/?u={}&e=AT0", "https://l.facebook.com/l.php?h=x&u={}", "https://lm.facebook.com/l.php?u={}"])
def test_o_link_copiado_de_um_anuncio_traz_o_da_loja_dentro(embrulho, checagens):
    link = embrulho.format("https%3A%2F%2Fmarca.example%2Fproducts%2Fpato%3Ffbclid%3Dx")
    assert desembrulhar(link) == "https://marca.example/products/pato?fbclid=x"
    assert checar.receber(link, None, "v", DIA, {})["loja"] == "marca.example"
    assert desembrulhar("https://l.instagram.com/?u=javascript%3Aalert") == "https://l.instagram.com/?u=javascript%3Aalert"


@pytest.mark.parametrize(
    ("host", "proibe"),
    [("instagram.com", True), ("www.instagram.com", True), ("naoinstagram.com", False), ("instagram.com.golpe.example", False), ("about.fb.com", False)],
)
def test_so_o_site_da_meta_e_da_meta(host, proibe):
    assert proibe_programas(host) is proibe


def test_o_leitor_nao_abre_a_meta_nem_quando_outro_site_manda_para_la():
    nomes = {"curto.example": ["93.184.216.34"], "www.instagram.com": ["93.184.216.35"]}
    paginas = {"curto.example/x": (302, {"Location": "http://www.instagram.com/p/abc/"}, b""), "www.instagram.com/p/abc/": (200, HTML, b"post")}
    with Rede(nomes, paginas) as rede:
        for url, tentativas in (("http://www.instagram.com/p/abc/", []), ("http://curto.example/x", ["93.184.216.34"])):
            with pytest.raises(PaginaRecusada) as recusa:
                rede.leitor().ler(url)
            assert recusa.value.motivo == "site_proibe_programas"
            assert rede.tentativas == tentativas


def test_a_tabela_publicada_sai_dos_links_guardados_e_a_regra_ainda_escolhe_igual():
    """Se a regra mudou, estes links viraram ajuste: a prova é refeita com outros (`provar_entrada.py --colher`)."""
    linhas = [json.loads(li) for li in (RAIZ / "experimentos/resultados/entrada.jsonl").read_text("utf-8").splitlines()]
    assert relatar(linhas) in (RAIZ / "docs/avaliacao.md").read_text("utf-8")
    assert [_escolher(li["link"]).caminho for li in linhas] == [li["caminho"] for li in linhas]


@pytest.fixture
def checagens(monkeypatch):
    """Anota o que cada checagem recebeu, sem checar nada."""
    recebido = {}
    base = {"estado": "respondida", "causa": "", "eventos": [], "segundos": 1, "resposta": "Resposta."}
    monkeypatch.setattr(checar, "medir", lambda caso, *_: recebido.update(noticia=caso["alegacao"]) or dict(base))
    monkeypatch.setattr(checar, "checar_loja", lambda loja, meios: recebido.update(loja=loja) or {"loja": loja, "titulo": "nova", "resposta": "Loja."})
    monkeypatch.setattr(checar, "BuscaAgy", lambda: SimpleNamespace(feitas=[]))
    return recebido


def test_cada_mensagem_chega_a_checagem_dela(checagens):
    assert checar.receber("https://marca.example/products/x", None, "v", DIA, {})["resposta"] == "Loja."
    assert checagens == {"loja": "marca.example"}
    checagens.clear()
    assert checar.receber("O salário mínimo vai ser R$ 1.743", None, "v", DIA, {})["resposta"] == "Resposta."
    assert checagens == {"noticia": "O salário mínimo vai ser R$ 1.743"}


@pytest.mark.parametrize("mensagem", ["https://www.instagram.com/p/abc/", "https://marca.example/", "A loja Tal Coisa é confiável?"])
def test_quando_pergunta_nada_e_checado(mensagem, checagens):
    r = checar.receber(mensagem, None, "v", DIA, {})
    assert not checagens
    assert r["resposta"] == PERGUNTAS[r["caminho"]]
    assert r["resposta"].endswith("Resposta automática do Sentinela.")


def test_a_resposta_diz_que_o_link_da_meta_nao_foi_aberto(checagens):
    r = checar.receber("O salário mínimo vai ser R$ 1.743 https://www.instagram.com/p/abc/", None, "v", DIA, {})
    assert r["resposta"] == f"Resposta.\n{checar.NAO_ABRI}"


def test_o_print_de_um_anuncio_vai_para_a_checagem_de_loja(checagens, monkeypatch):
    monkeypatch.setattr(checar, "ler_duas_vezes", lambda *_: ("Compre já! marca.com.br",) * 2)
    r = checar.receber_imagem(b"", None, "v", DIA, {})
    assert checagens == {"loja": "marca.com.br"}
    assert r["resposta"] == f"Loja.\n{AVISO}"
