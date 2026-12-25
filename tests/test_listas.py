"""As cópias das listas oficiais: só o endereço e a data ficam (#69)."""

import json
from datetime import date

import listas
import loja
import pytest
from listas import carregar, guardar, interpretar_cert, interpretar_rj, interpretar_sp

HOJE = date(2026, 12, 25)


def sp(cru):
    return interpretar_sp(cru, loja.endereco_da_loja)


def test_da_lista_so_ficam_o_site_e_a_data():
    cru = r'{"Records":\[{"0":"698","strSite":"www.Loja.example ","strEmpresa":"Fulana de Tal","strCNPJ":"123.456.789-00","dtInclusao":"13\\/06\\/2023"}]}'
    assert sp(cru) == {"loja.example": date(2023, 6, 13)}
    assert sp(cru.replace("\\\\/", "\\/")) == {"loja.example": date(2023, 6, 13)}


def test_a_data_de_um_site_da_lista_nao_passa_para_outro():
    cru = '[{"strSite":"a.example","dtInclusao":""},{"strSite":"https://www.b.example/","strX":"","dtInclusao":"10/05/2024"}]'
    assert sp(cru) == {"b.example": date(2024, 5, 10)}


def test_perfil_na_lista_nao_condena_a_rede_inteira():
    cru = "".join(f'{{"strSite":"{s}","dtInclusao":"10/05/2024"}}' for s in ("www.rede.example/loja-x", "não informado", "m.loja.example"))
    assert sp(cru) == {"loja.example": date(2024, 5, 10)}


def test_do_jornal_so_vale_o_que_esta_na_lista():
    texto = "www.jornal.example\nLeia em outro.example hoje\nLista de sites não confiáveis:\nwww.falsa.example\n rede.example/loja \nhttps://m.outra.example/\nVeja mais em dois.example"
    assert interpretar_rj(texto, loja.endereco_da_loja) == {"falsa.example": listas.DIA_DO_RJ, "outra.example": listas.DIA_DO_RJ}
    assert interpretar_rj("www.falsa.example", loja.endereco_da_loja) == {}


def test_a_lista_do_jornal_acaba_no_rodape():
    texto = "Lista de sites não confiáveis:\nfalsa.example\nCOMPARTILHE\njornal.example\nprocon.example"
    assert interpretar_rj(texto, loja.endereco_da_loja) == {"falsa.example": listas.DIA_DO_RJ}


def test_o_www_da_lista_nao_esconde_a_loja():
    cru = json.dumps([{"DomainAddress": "www.falsa.example", "InsertDate": "2026-12-01T10:00:00", "DeleteDate": None}])
    achada = loja.achar_nas_listas(loja.endereco_da_loja("https://www.falsa.example/x"), {"cert": interpretar_cert(cru)})
    assert [i.lista for i in achada] == ["cert"]


def test_o_que_o_cert_ja_retirou_nao_fica():
    cru = json.dumps([{"DomainAddress": d, "InsertDate": "2026-12-01T10:00:00+00:00", "DeleteDate": f} for d, f in (("Falsa.example", None), ("limpa.example", "2026-12-02T10:00:00+00:00"))])
    assert interpretar_cert(cru) == {"falsa.example": date(2026, 12, 1)}


def test_a_lista_guardada_volta_igual_e_a_que_falta_nao_aparece(tmp_path):
    guardar(tmp_path / "cert.json", {"falsa.example": date(2026, 12, 1)}, HOJE)
    assert carregar(tmp_path, ("sp", "cert")) == {"cert": {"falsa.example": date(2026, 12, 1)}}


def test_copia_vazia_nao_apaga_a_lista_que_ja_havia(monkeypatch, tmp_path):
    (tmp_path / "cert.json").write_text("a de antes")
    monkeypatch.setattr(loja, "OFICIAIS", tmp_path)
    monkeypatch.setattr(loja, "baixar_cert", lambda: "[]")
    monkeypatch.setattr("sys.argv", ["loja.py", "--atualizar-lista", "cert"])
    with pytest.raises(SystemExit):
        loja.principal()
    assert (tmp_path / "cert.json").read_text() == "a de antes"
