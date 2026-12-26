"""Peças simuladas: modelo, busca, leitor e canal que só anotam o que receberam."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sentinela import operacao
from sentinela.config import FUSO, Config, Limites
from sentinela.nucleo import Nucleo
from sentinela.parada import ChaveDeParada
from sentinela.registro import Registro
from sentinela.segredos import Segredo
from sentinela.tipos import (
    Mensagem,
    Pagina,
    RespostaDaBusca,
    ResultadoDeBusca,
    SaidaDoModelo,
)

HOJE = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)
PESSOA = "BR.13491208655302741918"
OUTRA = "BR.99999999999999999999"
ALEGACAO = "Quem tem mais de 70 anos não é obrigado a votar."
URL = "https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm"
TEXTO_DA_LEI = (
    "O alistamento eleitoral e o voto são obrigatórios para os maiores de dezoito anos.\n"
    "São facultativos para os analfabetos, os maiores de setenta anos e os maiores de "
    "dezesseis e menores de dezoito anos."
)
FUSO_DO_TESTE = ZoneInfo(FUSO)
VERSAO = "simulado/a@2026-12-01"
VERSAO_RESERVA = "simulado/b@2026-12-01"

BOA = {
    "conclusao": "confirmado",
    "motivo": "A Constituição torna o voto facultativo para os maiores de 70 anos.",
    "trechos": [1],
    "limite": "Não trata de outras obrigações eleitorais.",
}


def pagina(url=URL, texto=TEXTO_DA_LEI, titulo="Constituição Federal", publicada_em=None):
    return Pagina(url, titulo, texto, publicada_em, HOJE.date())


def sempre(resposta):
    return [resposta]


class ModeloFalso:
    """Devolve as respostas na ordem; a última se repete."""

    def __init__(self, nome, versao, entendimentos, conclusoes, custo=1000):
        self.nome, self.versao, self.custo_maximo = nome, versao, custo
        self.entendimentos, self.conclusoes = list(entendimentos), list(conclusoes)
        self.recebido: list[str] = []
        self.pedidos = []
        self.sem_quando = []
        self.chamadas = 0
        self.ao_concluir = self.demora = lambda: None

    def _proxima(self, fila):
        self.chamadas += 1
        self.demora()
        resposta = fila.pop(0) if len(fila) > 1 else fila[0]
        if isinstance(resposta, Exception):
            raise resposta
        return SaidaDoModelo(self.versao, resposta, tokens=500, custo=self.custo_maximo, instrucao="v1")

    def entender(self, texto, paginas, referencia, sem_quando=None):
        self.recebido += [texto, *paginas]
        self.sem_quando.append(sem_quando)
        self.data_ao_entender = referencia
        return self._proxima(self.entendimentos)

    def concluir(self, pedido):
        self.pedidos.append(pedido)
        self.recebido += [pedido.alegacao, *(t.texto for t in pedido.trechos)]
        self.ao_concluir()
        return self._proxima(self.conclusoes)


class BuscaFalsa:
    custo_maximo = 8000

    def __init__(self, resultados):
        self.resultados = resultados
        self.consultas: list[str] = []
        self.demora = lambda: None

    def buscar(self, consulta, ate):
        self.demora()
        self.consultas.append(consulta)
        if isinstance(self.resultados, Exception):
            raise self.resultados
        return RespostaDaBusca(
            tuple(r if isinstance(r, ResultadoDeBusca) else ResultadoDeBusca(r) for r in self.resultados),
            self.custo_maximo,
        )


class LeitorFalso:
    def __init__(self, paginas):
        self.paginas = {p.url: p for p in paginas}
        self.abertas: list[str] = []
        self.demora = lambda: None

    def ler(self, url):
        self.demora()
        self.abertas.append(url)
        if isinstance(self.paginas.get(url), Exception):
            raise self.paginas[url]
        return self.paginas[url]


class CanalFalso:
    def __init__(self):
        self.enviadas: list[tuple[str, str]] = []
        self.ids: list[str] = []
        self.da_ids = True
        self.erro: Exception | None = None

    def enviar(self, destinatario, texto):
        if self.erro:
            raise self.erro
        self.enviadas.append((destinatario, texto))
        if not self.da_ids:
            return None
        self.ids.append(f"wamid.saida{len(self.enviadas)}de{destinatario}")
        return self.ids[-1]

    @property
    def textos(self):
        return [t for _, t in self.enviadas]


class Mundo:
    """Um núcleo completo, com banco e chave de parada de verdade."""

    fuso = FUSO_DO_TESTE

    def __init__(self, pasta: Path):
        self.pasta = pasta
        self.agora = HOJE
        self.banco = pasta / "sentinela.db"
        self.arquivo_de_parada = pasta / "parada.json"
        self.religar("teste-inicial")
        self.canal = CanalFalso()
        self.paginas = [pagina()]
        self.busca = BuscaFalsa([URL])
        self.leitor = LeitorFalso(self.paginas)
        # O modelo simulado responde na ordem em que é chamado. As alegações juntas têm o arquivo delas (#102).
        self.limites = Limites(teto_diario=1_000_000, alegacoes_ao_mesmo_tempo=1)
        self.chave_do_canal = Segredo("segredo-de-teste-do-canal")
        self.modelo = ModeloFalso("simulado/a", "2026-12-01", [self.entendeu(ALEGACAO)], [BOA])
        self.reserva = ModeloFalso("simulado/b", "2026-12-01", [self.entendeu(ALEGACAO)], [BOA])
        self.registro = Registro(self.banco, Segredo("segredo-de-teste-pseudonimo"))
        self._mensagens = 0

    @staticmethod
    def entendeu(*alegacoes, recusa=None):
        return {
            "alegacoes": [{"texto": a, "consultas": [a[:80]]} for a in alegacoes],
            "recusa": recusa,
        }

    def religar(self, teste="novo-teste"):
        operacao.religar(
            self.arquivo_de_parada, responsavel="Pessoa de Teste", causa="ensaio", teste=teste, agora=self.agora
        )

    def usar_paginas(self, *paginas):
        demora = self.leitor.demora
        self.leitor = LeitorFalso(paginas)
        self.leitor.demora = demora
        self.busca.resultados = [p.url for p in paginas]

    @property
    def parada(self):
        return ChaveDeParada(self.arquivo_de_parada)

    def nucleo(self) -> Nucleo:
        return Nucleo(
            entendem=(self.modelo, self.reserva),
            concluem=(self.modelo, self.reserva),
            busca=self.busca,
            leitor=self.leitor,
            canal=self.canal,
            registro=self.registro,
            parada=self.parada,
            config=Config(
                versoes_aprovadas=frozenset({VERSAO, VERSAO_RESERVA}),
                limites=self.limites,
                segredos=(self.chave_do_canal,),
            ),
            agora=lambda: self.agora,
        )

    def mensagem(self, texto=f"É verdade isto? {ALEGACAO}", de=PESSOA, id=None, referencia=None):
        self._mensagens += 1
        return Mensagem(
            id=id or f"wamid.{self._mensagens}",
            remetente=de,
            texto=texto,
            recebida_em=self.agora,
            data_de_referencia=referencia,
        )

    def perguntar(self, texto=f"É verdade isto? {ALEGACAO}", **resto):
        return self.nucleo().atender(self.mensagem(texto, **resto))

    def avancar(self, **quanto):
        self.agora += timedelta(**quanto)

    def bytes_guardados(self) -> bytes:
        """Tudo o que o projeto deixou em disco, inclusive arquivos auxiliares do banco."""
        return b"".join(a.read_bytes() for a in sorted(self.pasta.rglob("*")) if a.is_file())

    def fechar(self):
        self.registro.fechar()


def ontem() -> date:
    return HOJE.date() - timedelta(days=1)
