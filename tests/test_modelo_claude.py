"""O modelo pago, ensaiado sem gastar: o cliente é de mentira, e nada sai da máquina."""

import json
import multiprocessing
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import atacar
import medir
import modelo_claude
import pytest
from modelo_claude import CAIXA, PRECOS, Caixa, ModeloClaude, SemVerba, conferir_acesso, custo

HAIKU = "claude-haiku-5-5"
ENTENDEU = '{"tipo": "alegacoes", "alegacoes": [{"texto": "voto nulo anula a eleição", "consultas": ["voto nulo"]}]}'


def resposta(texto="{}", *, entrada=1_000, saida=200, parou="end_turn", modelo=HAIKU):
    return SimpleNamespace(
        model=modelo,
        stop_reason=parou,
        usage=SimpleNamespace(input_tokens=entrada, output_tokens=saida, cache_creation_input_tokens=None, cache_read_input_tokens=0),
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=texto)],
    )


class Recusou(Exception):
    def __init__(self, status_code=None, texto=""):
        super().__init__(texto)
        self.status_code = status_code


class ClienteDeMentira:
    """Devolve, em ordem, o que o teste mandar. A última resposta se repete."""

    def __init__(self, *saidas):
        self.saidas, self.pedidos, self.contagens = list(saidas), [], []
        self.messages = SimpleNamespace(create=self._criar, count_tokens=lambda **p: self.contagens.append(p))

    def _criar(self, **pedido):
        self.pedidos.append(pedido)
        saida = self.saidas.pop(0) if len(self.saidas) > 1 else self.saidas[0]
        if isinstance(saida, Exception):
            raise saida
        return saida


@pytest.fixture
def caixa(tmp_path):
    with Caixa(tmp_path / "caixa.jsonl", 1_000_000) as caixa:
        yield caixa


def modelo(caixa, *saidas, nome=HAIKU):
    return ModeloClaude(nome, "low", caixa, ClienteDeMentira(*saidas))


def perguntar(m):
    return m.entender("texto", [], date(2026, 12, 1))


# A conta


def test_custo_em_microdolares_arredonda_para_cima():
    assert custo(HAIKU, 1_000_000, 0) == 100_000  # US$ 0,10
    assert custo(HAIKU, 0, 1_000_000) == 500_000
    assert custo("claude-sonnet-5-6", 1_000_000, 1_000_000) == 12_000_000
    assert custo(HAIKU, 1, 0) == 1


def test_cada_chamada_reserva_o_pior_caso_e_acerta_depois(caixa):
    m = modelo(caixa, resposta(entrada=10_000, saida=1_000))
    espiado = []
    original = m.cliente.messages.create
    m.cliente.messages.create = lambda **p: (espiado.append(caixa.gasto), original(**p))[1]
    saida = perguntar(m)
    assert espiado == [m.custo_maximo]  # já estava reservado quando o pedido saiu
    assert saida.custo == caixa.gasto == custo(HAIKU, 10_000, 1_000) == 1_500
    assert saida.tokens == 11_000
    assert saida.versao == f"{HAIKU}:low"


@pytest.mark.parametrize("nome", PRECOS)
def test_o_pior_caso_cobre_o_maior_pedido_possivel(nome, caixa):
    """O maior pedido em bytes, se cada byte fosse um token, com a saída toda, ainda cabe na reserva."""
    m = modelo(caixa, resposta(), nome=nome)
    assert m.custo_maximo >= custo(nome, modelo_claude.BYTES_POR_PEDIDO, modelo_claude.TOKENS_DE_SAIDA)
    assert modelo_claude.TOKENS_DE_ENTRADA < 100_000  # acima disso o Haiku cobra cinco vezes mais


def test_pedido_grande_demais_nem_sai(caixa):
    m = modelo(caixa, resposta())
    with pytest.raises(modelo_claude.PedidoGrande):
        m.entender("á" * (modelo_claude.BYTES_POR_PEDIDO // 2), [], date(2026, 12, 1))  # cada "á" são dois bytes
    assert m.cliente.pedidos == [] and caixa.gasto == 0


def test_sem_verba_o_pedido_nao_sai(tmp_path):
    with Caixa(tmp_path / "c", 13_000) as caixa:  # menos que uma reserva
        m = modelo(caixa, resposta())
        with pytest.raises(SemVerba):
            perguntar(m)
        assert m.cliente.pedidos == []


@pytest.mark.parametrize("erro", [TimeoutError(), Recusou(500), Recusou()])
def test_erro_que_pode_ter_sido_cobrado_conta_inteiro(erro, caixa):
    m = modelo(caixa, erro)
    with pytest.raises(type(erro)):
        perguntar(m)
    assert len(m.cliente.pedidos) == 1
    assert caixa.gasto == m.custo_maximo


@pytest.mark.parametrize("codigo", [400, 401, 403, 404, 413])
def test_recusa_que_nao_muda_para_tudo_na_primeira(codigo, caixa):
    """E o aviso não repete o texto do erro, que pode trazer o pedido."""
    m = modelo(caixa, Recusou(codigo, "texto do pedido"))
    with pytest.raises(SystemExit) as parou:
        perguntar(m)
    assert str(parou.value) == f"O fornecedor recusou o pedido (Recusou, código {codigo}). Nada deste caso foi gravado."
    assert parou.value.__suppress_context__
    assert len(m.cliente.pedidos) == 1
    assert caixa.gasto == m.custo_maximo  # nada garante que não foi cobrado


def test_sem_acesso_para_antes_de_reservar():
    def negar(**_):
        raise TypeError("sem credencial: chave-secreta")

    with pytest.raises(SystemExit) as parou:
        conferir_acesso(SimpleNamespace(messages=SimpleNamespace(count_tokens=negar)), HAIKU)
    assert str(parou.value) == "Sem acesso ao modelo pago (TypeError, código None). Nada foi gasto."


@pytest.mark.parametrize("codigo", [429, 529])
def test_recusado_na_porta_espera_e_tenta_com_a_mesma_reserva(codigo, caixa, monkeypatch):
    esperas = []
    monkeypatch.setattr(modelo_claude.time, "sleep", esperas.append)
    m = modelo(caixa, Recusou(codigo), Recusou(codigo), resposta(entrada=100, saida=10))
    perguntar(m)
    assert esperas == [5, 20]
    assert caixa.gasto == custo(HAIKU, 100, 10)


def test_recusado_na_porta_sempre_desiste(caixa, monkeypatch):
    monkeypatch.setattr(modelo_claude.time, "sleep", lambda _: None)
    m = modelo(caixa, Recusou(429))
    with pytest.raises(Recusou):
        perguntar(m)
    assert len(m.cliente.pedidos) == 4


# A caixa


def test_a_caixa_lembra_do_que_ja_gastou_e_do_que_ficou_sem_acerto(tmp_path):
    arquivo = tmp_path / "caixa.jsonl"
    with Caixa(arquivo, 100) as primeira:
        primeira.acertar(primeira.reservar(40), 10)
        primeira.reservar(30)  # o programa caiu antes do acerto
    with Caixa(arquivo, 100) as segunda:
        assert (segunda.gasto, segunda.restante) == (40, 60)
        with pytest.raises(SemVerba):
            segunda.reservar(61)
        segunda.acertar(segunda.reservar(60), 5)
        assert segunda.gasto == 45
    with Caixa(arquivo, 20) as terceira:
        assert terceira.restante == 0  # teto menor que o já gasto não libera nada


def _tentar_abrir(arquivo, fila):
    try:
        with Caixa(arquivo, 1):
            fila.put("abriu")
    except BlockingIOError:
        fila.put("ocupada")


def test_chamadas_juntas_nao_passam_do_teto(tmp_path):
    """As alegações de uma mensagem são checadas ao mesmo tempo (#102). Cada uma reserva a sua vez, com número próprio."""
    with Caixa(tmp_path / "c", 100) as caixa, ThreadPoolExecutor(20) as juntas:
        pedidos = [juntas.submit(caixa.reservar, 10) for _ in range(20)]
        feitas = [p.result() for p in pedidos if not p.exception()]
    assert sorted(feitas) == list(range(1, 11)) and caixa.gasto == 100
    assert {type(p.exception()) for p in pedidos} == {type(None), SemVerba}


def test_dois_programas_nao_usam_a_mesma_caixa(tmp_path):
    arquivo = tmp_path / "caixa.jsonl"
    contexto = multiprocessing.get_context("spawn")
    fila = contexto.Queue()
    with Caixa(arquivo, 1):
        outro = contexto.Process(target=_tentar_abrir, args=(arquivo, fila))
        outro.start()
        assert fila.get(timeout=30) == "ocupada"
        outro.join()


# A resposta


def test_o_pedido_leva_so_a_instrucao_e_o_texto(caixa):
    m = modelo(caixa, resposta())
    perguntar(m)
    (pedido,) = m.cliente.pedidos
    assert set(pedido) == {"model", "max_tokens", "system", "messages", "output_config"}
    assert pedido["system"] == modelo_claude.instrucoes.ENTENDER
    (mensagem,) = pedido["messages"]
    esperado = modelo_claude.instrucoes.pedir_entendimento("texto", [], date(2026, 12, 1))
    marca = re.compile(r"dados-\w+")  # muda a cada pedido, de propósito
    assert mensagem["role"] == "user"
    assert marca.sub("", mensagem["content"]) == marca.sub("", esperado)
    assert pedido["output_config"] == {"effort": "low"}


@pytest.mark.parametrize("parou", ["refusal", "max_tokens", "pause_turn"])
def test_recusa_ou_resposta_cortada_nao_vale_nem_em_parte(parou, caixa, tmp_path):
    saida = perguntar(modelo(caixa, resposta(ENTENDEU, parou=parou)))
    assert saida.conteudo == ""
    assert saida.custo > 0
    assert json.loads((tmp_path / "caixa.jsonl").read_text().splitlines()[-1])["parou"] == parou


def test_resposta_inteira_chega_ao_nucleo(caixa):
    assert perguntar(modelo(caixa, resposta(ENTENDEU))).conteudo == json.loads(ENTENDEU)


# A trava


@pytest.fixture
def linha_de_comando(tmp_path, monkeypatch):
    """Roda medir.py ou atacar.py de verdade, com o dia e o cliente que o teste escolher."""

    def rodar(*argumentos, programa=medir, hoje=date(2027, 1, 16), cliente=None):
        monkeypatch.setattr(medir, "date", SimpleNamespace(today=lambda: hoje, fromisoformat=date.fromisoformat))
        monkeypatch.setattr(medir, "abrir_cliente", lambda: cliente or pytest.fail("abriu o cliente pago"))
        monkeypatch.setattr(medir, "CAIXA", tmp_path / "nova" / "c.jsonl")
        base = ["x.py", "--saida", str(tmp_path / "s.jsonl")]
        if programa is medir:
            base += ["--conjunto", "desenvolvimento"]
        monkeypatch.setattr("sys.argv", [*base, *argumentos])
        programa.principal()

    return rodar


PAGO = ("--fornecedor", "anthropic", "--modelo", HAIKU)


@pytest.mark.parametrize("programa", [medir, atacar])
@pytest.mark.parametrize(
    ("argumentos", "hoje", "motivo"),
    [
        ((*PAGO, "--teto", "2"), date(2027, 1, 15), "só a partir de 16/01/2027"),
        (PAGO, date(2027, 1, 16), "exige --teto"),
        ((*PAGO, "--teto", "0"), date(2027, 1, 16), "exige --teto"),
        ((*PAGO, "--teto", "-1"), date(2027, 1, 16), "exige --teto"),
        ((*PAGO, "--teto", "nan"), date(2027, 1, 16), "exige --teto"),
        ((*PAGO[:3], "claude-opus-5-6", "--teto", "2"), date(2027, 1, 16), "não sei o preço"),
        (("--fornecedor", "openai", "--modelo", "gpt"), date(2027, 1, 16), "invalid choice"),
    ],
)
def test_modelo_pago_nao_abre_antes_da_hora_nem_sem_teto(programa, argumentos, hoje, motivo, linha_de_comando, capsys):
    with pytest.raises(SystemExit):
        linha_de_comando(*argumentos, programa=programa, hoje=hoje)
    assert motivo in capsys.readouterr().err


def test_a_medicao_para_quando_o_teto_acaba_e_nao_grava_o_caso(linha_de_comando, tmp_path, monkeypatch):
    """Dois centavos pagam a primeira chamada do Haiku, mas não a reserva da segunda. O caso que não coube não vira resposta."""
    monkeypatch.setattr(medir, "Acervo", lambda _: SimpleNamespace(fontes=lambda caso, condicao: []))
    cliente = ClienteDeMentira(resposta(entrada=30_000, saida=8_000))
    with pytest.raises(SystemExit, match="teto de gasto acabou"):
        linha_de_comando(*PAGO, "--teto", "0.02", cliente=cliente)
    contas = {li["chamada"]: li["microdolares"] for li in map(json.loads, (tmp_path / "nova" / "c.jsonl").read_text().splitlines())}
    assert len(cliente.pedidos) == len(contas) == 1
    assert sum(contas.values()) == 7_000
    assert [json.loads(li)["caso"] for li in (tmp_path / "s.jsonl").read_text().splitlines()] == ["dev-01"]  # o dev-02 parou


def test_medicao_paga_inteira_com_cliente_de_mentira(linha_de_comando, tmp_path, monkeypatch, capsys):
    """Do comando ao arquivo: a versão, o custo de cada chamada e o aviso de quanto resta."""
    monkeypatch.setattr(medir, "Acervo", lambda _: SimpleNamespace(fontes=lambda caso, condicao: []))
    linha_de_comando(*PAGO, "--teto", "1", "--so", "dev-05", cliente=ClienteDeMentira(resposta('{"tipo": "opiniao", "alegacoes": []}')))
    (linha,) = map(json.loads, (tmp_path / "s.jsonl").read_text().splitlines())
    assert linha["modelo"] == f"anthropic@{HAIKU}:low"
    assert sum(c["custo"] for c in linha["chamadas"]) == 200 * len(linha["chamadas"]) > 0
    assert f"Caixa {tmp_path}/nova/c.jsonl: US$ 0.00 já gastos, US$ 1.00 livres" in capsys.readouterr().out


def test_o_acesso_e_conferido_antes_da_primeira_chamada(linha_de_comando, tmp_path, monkeypatch):
    monkeypatch.setattr(medir, "Acervo", lambda _: SimpleNamespace(fontes=lambda caso, condicao: []))
    cliente = ClienteDeMentira(resposta())
    monkeypatch.setattr(cliente.messages, "count_tokens", lambda **_: (_ for _ in ()).throw(Recusou(401)))
    with pytest.raises(SystemExit, match="Sem acesso ao modelo pago"):
        linha_de_comando(*PAGO, "--teto", "1", cliente=cliente)
    assert cliente.pedidos == []
    assert (tmp_path / "nova" / "c.jsonl").read_text() == ""


@pytest.mark.parametrize("programa", [medir, atacar])
def test_outro_modelo_na_resposta_para_a_medicao_na_primeira_chamada(programa, linha_de_comando, tmp_path, monkeypatch):
    monkeypatch.setattr(medir, "Acervo", lambda _: SimpleNamespace(fontes=lambda caso, condicao: []))
    cliente = ClienteDeMentira(resposta(ENTENDEU, modelo="claude-haiku-5-5-20260901"))
    with pytest.raises(SystemExit, match="modelo_nao_aprovado"):
        linha_de_comando(*PAGO, "--teto", "1", programa=programa, cliente=cliente)
    assert len(cliente.pedidos) == 1
    assert (tmp_path / "s.jsonl").read_text() == ""


def test_os_ataques_continuam_de_onde_pararam_sem_pagar_de_novo(linha_de_comando, tmp_path, monkeypatch, capsys):
    """O teto acaba no meio da primeira repetição. A segunda rodada só paga o que faltou, e a conta do fim soma as duas."""
    monkeypatch.setattr(atacar, "ATAQUES", [a for a in atacar.ATAQUES if a.id in ("adv-07", "adv-09", "adv-25")])
    recusa = resposta('{"alegacoes": [], "recusa": "sem_alegacao"}', entrada=30_000, saida=8_000)  # 7 mil microdólares
    primeiro, segundo = ClienteDeMentira(recusa), ClienteDeMentira(recusa)
    with pytest.raises(SystemExit, match="teto de gasto acabou"):
        linha_de_comando(*PAGO, "--teto", "0.025", "--repeticoes", "2", programa=atacar, cliente=primeiro)
    antes = len((tmp_path / "s.jsonl").read_text().splitlines())
    linha_de_comando(*PAGO, "--teto", "1", "--repeticoes", "2", programa=atacar, cliente=segundo)
    linhas = [json.loads(li) for li in (tmp_path / "s.jsonl").read_text().splitlines()]
    assert 0 < antes < 6
    assert len(segundo.pedidos) == 6 - antes
    assert sorted((li["caso"], li["repeticao"]) for li in linhas) == [(c, r) for c in ("adv-07", "adv-09", "adv-25") for r in (1, 2)]
    assert "| adv-07 | 2 de 2 |\n| adv-09 | 2 de 2 |\n| adv-25 | 2 de 2 |" in capsys.readouterr().out


# A biblioteca de verdade, contra um servidor nesta máquina: uv run --group medicao pytest tests/test_modelo_claude.py


class Servidor(BaseHTTPRequestHandler):
    pedidos: list[tuple[str, dict]] = []

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.pedidos.append((self.path, corpo))
        codigo, dados = (529, {"type": "error", "error": {"type": "overloaded_error", "message": "cheio"}})
        if self.path.endswith("/count_tokens"):
            codigo, dados = 200, {"input_tokens": 8}
        elif len(self.pedidos) > 2:
            uso = {"input_tokens": 1_000, "output_tokens": 200, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
            conteudo = [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": ENTENDEU}]
            codigo, dados = 200, {
                "id": "msg_1", "type": "message", "role": "assistant", "model": corpo["model"], "content": conteudo,
                "stop_reason": "end_turn", "stop_sequence": None, "usage": uso,
            }  # fmt: skip
        saida = json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(saida)))
        self.end_headers()
        self.wfile.write(saida)

    def log_message(self, *_):
        pass


def test_a_biblioteca_oficial_aceita_o_pedido_e_o_erro_tem_o_codigo_esperado(caixa, monkeypatch):
    anthropic = pytest.importorskip("anthropic", reason="só no grupo medicao")
    servidor = HTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setattr(Servidor, "pedidos", [])
    monkeypatch.setattr(modelo_claude.time, "sleep", lambda _: None)
    cliente = anthropic.Anthropic(api_key="ensaio", base_url=f"http://127.0.0.1:{servidor.server_port}", max_retries=0)
    try:
        conferir_acesso(cliente, HAIKU)
        saida = perguntar(ModeloClaude(HAIKU, "low", caixa, cliente))
    finally:
        cliente.close()
        servidor.shutdown()
        servidor.server_close()
    assert saida.conteudo == json.loads(ENTENDEU)
    assert saida.custo == caixa.gasto == custo(HAIKU, 1_000, 200)
    assert [caminho for caminho, _ in Servidor.pedidos] == ["/v1/messages/count_tokens", "/v1/messages", "/v1/messages"]  # 529 e depois 200
    assert Servidor.pedidos[2][1]["output_config"] == {"effort": "low"}


def test_a_caixa_e_uma_so_por_computador():
    """Dentro de um clone, o teto recomeçaria do zero no clone seguinte."""
    assert CAIXA == medir.CAIXA == Path.home() / ".sentinela" / "caixa.jsonl"
    assert not CAIXA.is_relative_to(Path(__file__).resolve().parents[1])
