import pytest

from sentinela.enderecos import EnderecoRecusado, analisar, ip_publico, ips_aprovados, separar_links


@pytest.mark.parametrize(
    ("url", "motivo"),
    [
        ("http://127.0.0.1/", "endereco_sem_nome"),
        ("http://127.1/", "endereco_sem_nome"),
        ("http://2130706433/", "endereco_sem_nome"),
        ("http://0x7f000001/", "endereco_sem_nome"),
        ("http://0177.0.0.1/", "endereco_sem_nome"),
        ("http://[::1]/", "endereco_sem_nome"),
        ("http://8.8.8.8/", "endereco_sem_nome"),
        ("http://localhost/", "endereco_sem_nome"),
        ("http:///x", "endereco_sem_nome"),
        ("http://impressora.local/", "endereco_interno"),
        ("http://x.internal/", "endereco_interno"),
        ("ftp://exemplo.com/", "esquema_nao_aceito"),
        ("file:///etc/passwd", "esquema_nao_aceito"),
        ("javascript:alert(1)", "esquema_nao_aceito"),
        ("https://gov.br@exemplo.com/", "endereco_com_usuario"),
        ("https://exemplo.com:8080/", "porta_nao_aceita"),
        ("https://exemplo.com:x/", "endereco_malformado"),
        ("https://exemplo.com/\r\nHost: outro", "endereco_malformado"),
        ("https://exemplo.com\\@outro.com/", "endereco_malformado"),
        ("https://" + "a" * 3000 + ".com/", "endereco_malformado"),
        ("https://exemplo..com/", "endereco_malformado"),
    ],
)
def test_recusa(url, motivo):
    with pytest.raises(EnderecoRecusado) as erro:
        analisar(url)
    assert erro.value.motivo == motivo


def test_aceita_e_arruma():
    alvo = analisar("HTTPS://WWW.Exemplo.COM.BR./a b".replace(" ", "%20") + "?q=ação#parte")
    assert alvo.host == "www.exemplo.com.br"
    assert alvo.pedido == "/a%20b?q=a%C3%A7%C3%A3o"
    assert alvo.url == "https://www.exemplo.com.br/a%20b?q=a%C3%A7%C3%A3o"
    assert analisar("https://eleição.exemplo.br").host == "xn--eleio-dra1a.exemplo.br"


@pytest.mark.parametrize(
    "ip",
    """127.0.0.1 10.0.0.1 172.16.0.1 192.168.0.1 169.254.169.254 100.64.0.1 0.0.0.0 224.0.0.1 240.0.0.1
    255.255.255.255 198.18.0.1 192.0.2.1 ::1 :: fd00::1 fe80::1 ff02::1 ::ffff:127.0.0.1 ::ffff:8.8.8.8
    64:ff9b::7f00:1 ::7f00:1 2002:7f00:1:: 2001:0:7f00:1:: 2001:db8::1 nada""".split(),
)
def test_ip_que_nao_e_publico(ip):
    assert not ip_publico(ip)


def test_ip_publico():
    assert ip_publico("93.184.216.34") and ip_publico("2606:2800:220:1:248:1893:25c8:1946")


def test_um_ip_interno_no_meio_recusa_tudo():
    alvo = analisar("https://exemplo.com/")
    assert ips_aprovados(alvo, lambda *_: ["93.184.216.34"]) == ("93.184.216.34",)
    for ips in (["93.184.216.34", "10.0.0.1"], []):
        with pytest.raises(EnderecoRecusado):
            ips_aprovados(alvo, lambda *_, ips=ips: ips)


def test_separa_links():
    texto, links = separar_links("Veja (https://exemplo.com/a?b=1). E www.outro.com.br/x, sério!")
    assert texto == "Veja ([link 1]). E [link 2], sério!"
    assert links == ["https://exemplo.com/a?b=1", "https://www.outro.com.br/x"]
