"""O fluxo de uma checagem, do recebimento à resposta. A ordem é fixa e está toda aqui.

    receber → filtrar → entender → buscar → abrir → concluir → conferir → responder → registrar

O modelo aparece em duas etapas e só devolve dados. Quem busca, abre, envia e para é o código.
Os passos seguem docs/arquitetura.md, e os controles, docs/seguranca-e-privacidade.md.
"""

from __future__ import annotations

import re
import threading
from collections import defaultdict, deque
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import resposta
from .conferencia import (
    Alegacao,
    Parecer,
    Reprovada,
    conferir_conclusao,
    conferir_entendimento,
    conferir_numeros,
    conferir_texto,
    fonte_velha,
    inteirar,
    sem_o_quando,
    so_acrescenta,
)
from .config import Config
from .enderecos import EnderecoRecusado, host_de, orgao_oficial, separar_links
from .evidencia import escolher
from .filtro import filtrar, tem_dado_pessoal
from .instrucoes import cabecalho
from .leitura import PaginaRecusada
from .parada import ChaveDeParada, Nivel
from .registro import Registro
from .tempo import antiga, como_novidade
from .texto import da_noticia, normalizar, tem_frase
from .tipos import (
    Busca,
    Canal,
    Conclusao,
    FalhaTecnica,
    Leitor,
    Mensagem,
    ModeloQueConclui,
    ModeloQueEntende,
    Pagina,
    PedidoDeConclusao,
    Recusa,
    ResultadoDeBusca,
    SaidaDoModelo,
    SemQuando,
    Trecho,
)

ENVIO_FALHOU = "envio_falhou"
TOKENS_DO_AVISO = 1_000  # o aviso leva a resposta anterior: passar do limite no meio jogaria fora uma resposta boa
PALAVRAS_DE_UMA_FONTE = 3  # diferentes, com três letras ou mais, fora as de baixo
_DE_TABELA = set(
    "data mes ano dia valor valores total media numero unidade periodo janeiro fevereiro marco abril maio junho julho "
    "agosto setembro outubro novembro dezembro jan fev mar abr mai jun jul ago set out nov dez".split()
)


@dataclass(frozen=True)
class Resultado:
    """O que aconteceu com uma mensagem. `respondida` quer dizer que o canal aceitou o envio."""

    estado: str
    causa: str = ""
    run_id: str = ""
    check_ids: tuple[str, ...] = ()


class _Parou(Exception):
    """O sistema está parado. `aqui`: foi esta execução que parou, então cabe avisar da pausa."""

    def __init__(self, causa: str, *, aqui: bool = False):
        super().__init__(causa)
        self.causa = causa
        self.aqui = aqui


class _Vez:
    """A vez de mexer no núcleo: uma linha de execução de cada vez. Quem vai esperar alguém de fora passa a vez."""

    def __init__(self):
        self._trava = threading.Condition(threading.Lock())

    def __enter__(self) -> None:
        self._trava.acquire()

    def __exit__(self, *_: object) -> None:
        self._trava.release()

    @contextmanager
    def passar(self) -> Iterator[None]:
        self._trava.release()
        try:
            yield
        finally:
            self._trava.acquire()

    def esperar_aviso(self) -> None:
        self._trava.wait()

    def avisar(self) -> None:
        """Quem espera só acorda quando esta linha passar a vez."""
        self._trava.notify_all()


@dataclass
class _Execucao:
    """Cada alegação recebe uma cópia, com o número dela. O que está nos quatro últimos campos é um só para todas."""

    run_id: str
    inicio: datetime
    referencia: date
    tentou_enviar: bool = False
    sites_da_mensagem: frozenset[str] = frozenset()  # não servem de fonte, a não ser os oficiais
    links_antigos: Sequence[resposta.LinkAntigo] = ()
    pagina_de: date | None = None  # veio só o link de uma página antiga: as alegações são dela, e valem para esse dia
    alegacao: int | None = None
    falhas: dict[int, str] = field(default_factory=dict)  # por alegação
    pagando: set[int | None] = field(default_factory=set)  # alegações com uma chamada paga lá fora, contada pelo pior caso
    sites: defaultdict[str, threading.Lock] = field(default_factory=lambda: defaultdict(threading.Lock))  # uma visita por vez em cada um
    acabou: threading.Event = field(default_factory=threading.Event)  # uma parada ou um defeito acabou com a mensagem


@dataclass(frozen=True)
class _Lida:
    """O que saiu de um endereço. Sem página, `motivo` diz por quê."""

    pagina: Pagina | None
    motivo: str
    ms: int


_SEM_RESPOSTA = {"conexao_falhou", "tempo_esgotado"}  # o servidor não respondeu. Recusar uma página é outra coisa


@dataclass
class _Medidor:
    """O que uma alegação já consumiu."""

    buscas: int = 0
    paginas: int = 0  # as que serviram
    enderecos: int = 0  # todos os que se tentou abrir
    largados: int = 0  # os que ainda abriam quando acabou o tempo de procurar
    hora_de_concluir: bool = False
    tokens: int = 0
    ultima_leitura: int = 0  # tokens
    vistas: set[str] = field(default_factory=set)
    mudos: set[str] = field(default_factory=set)  # sites que não responderam: tentar cada página gastaria o tempo todo


class Nucleo:
    def __init__(
        self,
        *,
        entendem: Sequence[ModeloQueEntende],
        concluem: Sequence[ModeloQueConclui],
        busca: Busca,
        leitor: Leitor,
        canal: Canal,
        registro: Registro,
        parada: ChaveDeParada,
        config: Config,
        agora: Callable[[], datetime],
    ):
        """`entendem` e `concluem` trazem o modelo principal primeiro e a reserva depois."""
        self._entendem = entendem
        self._concluem = concluem
        self._busca = busca
        self._leitor = leitor
        self._canal = canal
        self._registro = registro
        self._parada = parada
        self._config = config
        self._limites = config.limites
        self._agora = agora
        self._fuso = ZoneInfo(config.fuso)
        self._vez = _Vez()

    # Entrada

    def atender(self, mensagem: Mensagem) -> Resultado:
        with self._vez:
            return self._atender(mensagem)

    def _atender(self, mensagem: Mensagem) -> Resultado:
        hoje = self._hoje()
        # Marcada antes de tudo: o que chega durante a parada não volta como fila depois.
        nova = self._registro.primeira_vez(mensagem.id, hoje)
        self._registro.contar_entrada(hoje, mensagem.canal, "recebida" if nova else "repetida")
        if not nova:
            return Resultado("repetida")
        resultado = self._barrar(mensagem, hoje)
        if resultado:
            self._registro.contar_entrada(hoje, mensagem.canal, resultado.estado)
            return resultado

        inicio = self._agora()
        # A hora vai no fuso do projeto, como os dias das outras contas.
        execucao = _Execucao(
            self._registro.abrir_execucao(mensagem.canal, inicio.astimezone(self._fuso)),
            inicio,
            mensagem.data_de_referencia or hoje,
        )
        resultado = self._executar(execucao, mensagem)
        self._registro.fechar_execucao(execucao.run_id, resultado.estado, resultado.causa, self._ms_desde(inicio))
        return resultado

    def _barrar(self, mensagem: Mensagem, hoje: date) -> Resultado | None:
        """O que nem chega a abrir uma execução."""
        estado = self._parada.estado()
        if estado.nivel >= Nivel.TUDO:
            return Resultado("parada", estado.causa)
        if self._agora() - mensagem.recebida_em > timedelta(hours=self._limites.idade_maxima_horas):
            return Resultado("vencida")
        excesso = self._registro.contar_pedido(mensagem.remetente, hoje) - self._limites.pedidos_por_pessoa_por_dia
        if excesso > 0:
            if excesso == 1 and estado.nivel < Nivel.RESPOSTAS:
                self._avisar(mensagem, resposta.LIMITE)
            return Resultado("limite_por_pessoa")
        if estado.nivel >= Nivel.RESPOSTAS:
            self._avisar_pausa(mensagem)
            return Resultado("parada", estado.causa)
        return None

    def _executar(self, ex: _Execucao, mensagem: Mensagem) -> Resultado:
        try:
            return self._checar(ex, mensagem)
        except _Parou as parou:
            if parou.aqui:
                self._avisar_pausa(mensagem, ex)
            return Resultado("parada", parou.causa, ex.run_id)
        except FalhaTecnica as falha:
            if falha.causa == ENVIO_FALHOU:  # pode ter chegado: um segundo texto confundiria
                self._evento(ex, "responder", ENVIO_FALHOU)
                return Resultado(ENVIO_FALHOU, "", ex.run_id)
            causa = falha.causa
        except Exception as erro:  # o texto do erro pode trazer a mensagem ou uma chave: só o tipo fica
            causa = f"erro_{type(erro).__name__}"
        self._evento(ex, "execucao", causa)
        self._avisar(mensagem, resposta.FALHA, ex)
        return Resultado("falha_tecnica", causa, ex.run_id)

    # O fluxo

    def _checar(self, ex: _Execucao, mensagem: Mensagem) -> Resultado:
        if len(mensagem.texto) > self._limites.caracteres_por_mensagem:
            return self._recusar(ex, mensagem, "mensagem_grande", resposta.MENSAGEM_GRANDE)

        texto, links = separar_links(mensagem.texto)
        filtrado = filtrar(texto)
        for tipo, quantos in filtrado.removidos.items():
            self._evento(ex, "filtro", f"removido:{tipo}", quantos)
        lidos = links[: self._limites.links_por_mensagem]
        abertas = {n: p for n, link in enumerate(lidos, 1) if (p := self._abrir(ex, "link", link))}
        paginas = [filtrar(da_noticia(p.titulo, p.texto)[: self._limites.caracteres_por_link]).texto for p in abertas.values()]
        ex.sites_da_mensagem = _sites([*links, *(p.url for p in abertas.values())])
        velhas = {n: p.publicada_em for n, p in abertas.items() if antiga(p.publicada_em, ex.referencia)}
        ex.links_antigos = [resposta.LinkAntigo(dia, n if len(links) > 1 else None) for n, dia in velhas.items()]
        if velhas:
            self._evento(ex, "link", "pagina_antiga", len(velhas))
            # De duas páginas, não se sabe de qual saiu a alegação. E, com "é hoje!" ao lado do link, quem diz que é novo é a pessoa.
            if len(abertas) == 1 and not tem_frase(filtrado.texto) and not como_novidade(filtrado.texto):
                (ex.pagina_de,) = velhas.values()
        if links and not paginas and not tem_frase(filtrado.texto):
            return self._recusar(ex, mensagem, "link_nao_aberto", resposta.LINK_NAO_ABERTO)

        entendido = self._entender(ex, filtrado.texto, paginas)
        if isinstance(entendido, Recusa):
            return self._recusar(ex, mensagem, str(entendido), resposta.RECUSAS[entendido])

        alegacoes = entendido[: self._limites.alegacoes_por_mensagem]
        if len(entendido) > len(alegacoes):
            self._evento(ex, "alegacao", "alem_do_limite", len(entendido) - len(alegacoes))
        itens = self._checar_todas(ex, alegacoes)
        self._guardar_se_autorizado(mensagem, filtrado.texto)
        if all(isinstance(i, resposta.NaoChecada) and i.razao == resposta.FALHA_NO_ITEM for i in itens):
            raise FalhaTecnica(ex.falhas[len(itens)])
        self._responder(ex, mensagem, itens, sobraram=len(entendido) > len(alegacoes))
        checadas = tuple(i.versao.check_id for i in itens if isinstance(i, resposta.Checada))
        return Resultado("respondida" if checadas else "sem_fonte", "", ex.run_id, checadas)

    def _entender(self, ex: _Execucao, texto: str, paginas: Sequence[str]) -> Recusa | list[Alegacao]:
        medidor = _Medidor()
        codigo = ""
        for _ in range(2):
            saida = self._chamar(ex, medidor, "entender", self._entendem, texto, paginas, ex.referencia)
            try:
                entendido = conferir_entendimento(saida.conteudo, so_o_link=bool(paginas) and not tem_frase(texto))
                if isinstance(entendido, Recusa):
                    return entendido
                return self._com_o_quando(ex, medidor, inteirar(entendido, texto), texto, paginas)
            except Reprovada as reprovada:
                codigo = reprovada.codigo
                self._evento(ex, "entender", codigo)
                if not self._cabe_outra(medidor):
                    break
        raise FalhaTecnica(codigo)

    def _com_o_quando(
        self, ex: _Execucao, medidor: _Medidor, alegacoes: list[Alegacao], texto: str, paginas: Sequence[str]
    ) -> list[Alegacao]:
        """A mensagem diz quando foi, e a alegação não: o modelo olha de novo, uma vez. O código não escreve a alegação."""
        palavras = sem_o_quando(alegacoes, texto)
        if not palavras or not self._cabe_outra(medidor):
            return alegacoes
        self._evento(ex, "entender", "sem_o_quando")
        falta = SemQuando(palavras, tuple(a.texto for a in alegacoes))
        try:
            saida = self._chamar(ex, medidor, "entender", self._entendem, texto, paginas, ex.referencia, falta)
            refeito = conferir_entendimento(saida.conteudo)
        except (FalhaTecnica, Reprovada):
            return alegacoes  # o que ele já tinha separado continua valendo
        if isinstance(refeito, Recusa) or not so_acrescenta(refeito, alegacoes, texto):
            return alegacoes
        return inteirar(refeito, texto)

    def _recusar(self, ex: _Execucao, mensagem: Mensagem, causa: str, texto: str) -> Resultado:
        self._avisar(mensagem, texto, ex)
        return Resultado("recusada", causa, ex.run_id)

    def _checar_todas(self, ex: _Execucao, alegacoes: Sequence[Alegacao]) -> list[resposta.Item]:
        """Cada uma tem as próprias buscas, páginas e contas. Só a espera pelos de fora acontece ao mesmo tempo."""
        pares = [(replace(ex, alegacao=ordem), a) for ordem, a in enumerate(alegacoes, 1)]
        juntas = min(len(pares), self._limites.alegacoes_ao_mesmo_tempo)
        if juntas < 2:
            return [self._item(*par) for par in pares]
        with self._vez.passar(), ThreadPoolExecutor(juntas) as linhas:
            pedidos = [linhas.submit(self._na_vez, *par) for par in pares]
        erros = [e for p in pedidos if (e := p.exception())]
        if erros:  # se foi daqui que parou, é esse que conta: ele manda o aviso da pausa
            raise next((e for e in erros if isinstance(e, _Parou) and e.aqui), erros[0])
        return [p.result() for p in pedidos]

    def _na_vez(self, ex: _Execucao, alegacao: Alegacao) -> resposta.Item:
        with self._vez:
            try:
                return self._item(ex, alegacao)
            except BaseException:
                ex.acabou.set()  # as outras não pagam por uma resposta que não vai sair
                raise

    def _item(self, ex: _Execucao, alegacao: Alegacao) -> resposta.Item:
        """Uma falha numa alegação não apaga as outras."""
        try:
            item = self._checar_alegacao(ex, alegacao)
        except FalhaTecnica as falha:
            ex.falhas[ex.alegacao] = falha.causa
            self._evento(ex, "alegacao", falha.causa)
            item = resposta.NaoChecada(alegacao.texto, resposta.FALHA_NO_ITEM)
        if isinstance(item, resposta.Checada):
            resultado = "nova" if item.versao.numero == 1 else "reaproveitada"
            self._registro.item(ex.run_id, ex.alegacao, resultado, item.versao.check_id, item.versao.numero)
        else:
            self._registro.item(ex.run_id, ex.alegacao, resposta.CODIGOS[item.razao], None, None)
        return item

    def _checar_alegacao(self, ex: _Execucao, alegacao: Alegacao) -> resposta.Item:
        anterior = self._registro.reaproveitavel(alegacao.texto)
        if anterior and anterior.situacao == "em_revisao":
            return resposta.NaoChecada(alegacao.texto, resposta.EM_REVISAO)
        if anterior:
            fontes = self._fontes(anterior.run_id, anterior.trechos)
            if not any(self._suspensa(f.url) for f in fontes):
                self._evento(ex, "alegacao", "versao_corrigida")
                return resposta.Checada(anterior, fontes)

        medidor = _Medidor()
        numeros: list[int] = []
        buscas: list[str] = []  # só as que foram feitas
        consultas: Sequence[str] = alegacao.consultas
        parecer: Parecer | None = None
        for ultima_rodada in (False, True):
            vagas = self._limites.paginas_por_alegacao + ultima_rodada * self._limites.paginas_da_segunda_busca
            try:
                feitas, novos = self._buscar_e_abrir(ex, medidor, consultas, vagas)
                buscas += feitas
                numeros += novos
                if not numeros:
                    self._evento(ex, "alegacao", "sem_fonte")
                    return resposta.NaoChecada(alegacao.texto, resposta.SEM_FONTE)
                if parecer and not novos:  # ler de novo gastaria o mesmo para dizer o mesmo
                    break
                parecer = self._concluir(ex, medidor, alegacao, numeros, pode_pedir_busca=not ultima_rodada)
            except FalhaTecnica as falha:
                if not parecer:
                    raise
                self._evento(ex, "alegacao", falha.causa)  # a primeira rodada continua valendo
                break
            consultas = parecer.novas_consultas
            if parecer.conclusao != Conclusao.INCONCLUSIVO or not consultas or not self._cabe_outra(medidor):
                break

        versao = self._registro.criar_checagem(
            ex.run_id,
            alegacao.texto,
            conclusao=parecer.conclusao,
            motivo=parecer.motivo,
            limite=parecer.limite,
            buscas=buscas,
            trechos=parecer.trechos,
            em=self._hoje(),
        )
        return resposta.Checada(versao, self._fontes(versao.run_id, versao.trechos))

    def _buscar_e_abrir(self, ex: _Execucao, medidor: _Medidor, consultas: Sequence[str], vagas: int):
        """As buscas feitas e os trechos guardados. `vagas` soma as rodadas."""
        feitas: list[str] = []
        numeros: list[int] = []
        for consulta in consultas:
            if medidor.buscas >= self._limites.buscas_por_alegacao or self._cheio(medidor, vagas) or self._chega(ex, medidor):
                break
            medidor.buscas += 1
            feitas.append(consulta)
            fila = deque(self._pesquisar(ex, consulta))
            while not self._chega(ex, medidor) and (leva := self._leva(ex, medidor, fila, vagas)):
                for achado, lida in zip(leva, self._abrir_juntas(ex, medidor, leva), strict=True):
                    numeros += self._aproveitar(ex, medidor, achado, lida)
        if medidor.largados and not medidor.paginas:  # não é falta de fonte: faltou tempo
            raise FalhaTecnica("tempo_esgotado")
        return feitas, numeros

    def _cheio(self, medidor: _Medidor, vagas: int, a_caminho: int = 0) -> bool:
        """Endereço que não serve não gasta vaga, para a página que prova não ficar na fila, mas tem limite."""
        teto = vagas + self._limites.enderecos_sem_uso
        return medidor.paginas + a_caminho >= vagas or medidor.enderecos + a_caminho >= teto

    def _chega(self, ex: _Execucao, medidor: _Medidor) -> bool:
        """Com alguma página lida, o tempo que resta fica para o modelo. Sem nenhuma, vale tentar até o fim."""
        if not medidor.paginas or self._segundos_que_restam(ex, self._limites.segundos_para_concluir) > 0:
            return False
        if not medidor.hora_de_concluir:
            self._evento(ex, "buscar", "hora_de_concluir")
        medidor.hora_de_concluir = True
        return True

    def _leva(self, ex: _Execucao, medidor: _Medidor, fila: deque[ResultadoDeBusca], vagas: int) -> list[ResultadoDeBusca]:
        """Os próximos da fila que vão abrir juntos, um por site. São os mesmos que abririam um de cada vez, na mesma ordem."""
        leva: list[ResultadoDeBusca] = []
        while fila and len(leva) < self._limites.paginas_ao_mesmo_tempo and not self._cheio(medidor, vagas, len(leva)):
            achado = fila[0]
            if achado.url in medidor.vistas:
                fila.popleft()
                continue
            try:
                suspensa = self._suspensa(achado.url)
                site = _casa(achado.url)
            except EnderecoRecusado as recusado:
                motivo = recusado.motivo
            else:
                if site in map(_casa, (a.url for a in leva)):
                    break  # duas do mesmo site, só uma depois da outra
                if suspensa:
                    motivo = "fonte_suspensa"
                elif _sites([achado.url]) & ex.sites_da_mensagem:  # um boato não é prova dele mesmo
                    motivo = "site_da_mensagem"
                else:
                    motivo = "site_sem_resposta" if host_de(achado.url) in medidor.mudos else ""
            fila.popleft()
            if motivo:
                medidor.vistas.add(achado.url)
                self._evento(ex, "buscar", motivo)
            else:
                leva.append(achado)
        medidor.enderecos += len(leva)
        return leva

    def _aproveitar(self, ex: _Execucao, medidor: _Medidor, achado: ResultadoDeBusca, lida: _Lida) -> list[int]:
        """Os trechos guardados, se a página serve de fonte."""
        pagina, motivo = lida.pagina, ""
        repetida = achado.url in medidor.vistas  # outra da mesma leva veio parar aqui, por um redirecionamento
        medidor.vistas.add(achado.url)
        if not pagina:
            if lida.motivo in _SEM_RESPOSTA:
                medidor.mudos.add(host_de(achado.url))
            return []
        if repetida or (pagina.url != achado.url and pagina.url in medidor.vistas):
            motivo = "pagina_repetida"
        elif _sites([pagina.url]) & ex.sites_da_mensagem:  # chegou lá por um redirecionamento
            motivo = "site_da_mensagem"
        elif self._suspensa(pagina.url):  # chegou lá por um redirecionamento
            motivo = "fonte_suspensa"
        elif any(d and d > ex.referencia for d in (pagina.publicada_em, pagina.criado_em, achado.data_estimada)):
            motivo = "fonte_posterior"
        elif len(pagina.url) > resposta.MAX_URL or not pagina.texto.strip():
            motivo = "pagina_sem_uso"
        elif not _tem_assunto(pagina):
            motivo = "pagina_sem_assunto"
        medidor.vistas.add(pagina.url)
        if motivo:
            self._evento(ex, "abrir", motivo)
            return []
        medidor.paginas += 1
        return self._registro.guardar_pagina(ex.run_id, replace(pagina, titulo=_titulo_seguro(pagina)))

    def _suspensa(self, url: str) -> bool:
        return self._parada.estado().suspensa(host_de(url))

    def _pesquisar(self, ex: _Execucao, consulta: str):
        reservado = self._antes_de_pagar(ex, self._busca.custo_maximo, consulta)
        inicio = self._agora()
        try:
            with self._chamada_paga(ex):
                achados = self._busca.buscar(consulta, ex.referencia)
        except Exception:
            self._chamada(ex, "buscar", "busca", ms=self._ms_desde(inicio), ok=False)
            self._evento(ex, "buscar", "busca_falhou")
            raise FalhaTecnica("busca_falhou") from None
        self._registro.acertar_gasto(reservado, self._busca.custo_maximo, achados.custo)
        self._chamada(
            ex, "buscar", "busca", ms=self._ms_desde(inicio), ok=True, custo=achados.custo
        )
        return achados.resultados

    def _abrir(self, ex: _Execucao, etapa: str, url: str) -> Pagina | None:
        self._seguir(ex)
        lida = self._ler(url)
        self._anotar(ex, etapa, lida)
        return lida.pagina

    def _abrir_juntas(self, ex: _Execucao, medidor: _Medidor, leva: Sequence[ResultadoDeBusca]) -> list[_Lida]:
        """Só a leitura acontece ao mesmo tempo, e nunca duas no mesmo site, nem com outra alegação."""
        self._seguir(ex)
        inicio = self._agora()
        desistiu = threading.Event()
        juntas = ThreadPoolExecutor(len(leva))
        try:
            pedidos = [juntas.submit(self._ler_na_fila, ex, ex.sites[_casa(achado.url)], desistiu, achado.url) for achado in leva]
            faltam = set(pedidos)
            while faltam:
                alguma = medidor.paginas or any(p.result().pagina for p in pedidos if p not in faltam)
                reserva = self._limites.segundos_para_concluir if alguma else 0
                prazo = max(0, self._segundos_que_restam(ex, reserva))
                with self._vez.passar():
                    prontas, faltam = wait(faltam, prazo, FIRST_COMPLETED)
                if not prontas:
                    break
        finally:
            desistiu.set()  # quem ainda esperava a vez do site não abre mais
            juntas.shutdown(wait=False, cancel_futures=True)  # quem não chegou a tempo acaba sozinho, no prazo do leitor
        medidor.largados += len(faltam)
        lidas = [_Lida(None, "largada", self._ms_desde(inicio)) if p in faltam else p.result() for p in pedidos]
        for lida in lidas:
            self._anotar(ex, "fonte", lida)
        return lidas

    def _ler_na_fila(self, ex: _Execucao, site: threading.Lock, desistiu: threading.Event, url: str) -> _Lida:
        with site:  # a espera pode ter sido longa: ainda é para abrir?
            if desistiu.is_set() or ex.acabou.is_set() or self._parada.estado().nivel >= Nivel.RESPOSTAS:
                return _Lida(None, "largada", 0)
            return self._ler(url)

    def _ler(self, url: str) -> _Lida:
        inicio = self._agora()
        pagina, motivo = None, ""
        try:
            pagina = self._leitor.ler(url)
        except PaginaRecusada as recusada:
            motivo = recusada.motivo
        except Exception:
            motivo = "leitura_falhou"
        return _Lida(pagina, motivo, self._ms_desde(inicio))

    def _anotar(self, ex: _Execucao, etapa: str, lida: _Lida) -> None:
        if lida.motivo:
            self._evento(ex, etapa, lida.motivo)
        if lida.pagina and lida.pagina.paginas_perdidas:
            self._evento(ex, etapa, "paginas_perdidas", lida.pagina.paginas_perdidas)
        self._chamada(ex, "abrir", etapa, ms=lida.ms, ok=lida.pagina is not None)

    def _concluir(
        self, ex: _Execucao, medidor: _Medidor, alegacao: Alegacao, numeros: Sequence[int], *, pode_pedir_busca: bool
    ) -> Parecer:
        assunto = " ".join([alegacao.texto, *alegacao.consultas])
        trechos = escolher(self._registro.trechos(ex.run_id, numeros), assunto, self._limites.tokens_de_evidencia)
        problema: Reprovada | None = None
        for _ in range(2):
            pedido = PedidoDeConclusao(
                alegacao.texto, trechos, ex.referencia, problema and problema.codigo, pode_pedir_busca,
                problema and problema.recusada, ex.pagina_de,
            )  # fmt: skip
            saida = self._chamar(ex, medidor, "concluir", self._concluem, pedido)
            try:
                return self._conferir_a_ordem(ex, medidor, pedido, self._ler_conclusao(ex, saida, pedido))
            except Reprovada as reprovada:
                problema = reprovada
                self._evento(ex, "conferir", reprovada.codigo)
                if not self._cabe_outra(medidor):
                    break
        if not problema.sem_sustento:
            raise FalhaTecnica(problema.codigo)
        return _sem_ligacao(trechos)

    def _ler_conclusao(self, ex: _Execucao, saida: SaidaDoModelo, pedido: PedidoDeConclusao) -> Parecer:
        parecer = conferir_conclusao(
            saida.conteudo,
            ler_trecho=lambda n: self._registro.trecho(ex.run_id, n),
            mostrados={t.numero for t in pedido.trechos},
            referencia=ex.referencia,
        )
        citados = self._registro.trechos(ex.run_id, parecer.trechos)
        fontes = [f"{cabecalho(t, ex.referencia)}\n{t.texto}" for t in citados]  # sem o endereço: quem faz a página o escolhe
        return conferir_numeros(parecer, fontes, pedido.alegacao, ex.referencia, pedido.pagina_de)

    def _conferir_a_ordem(self, ex: _Execucao, medidor: _Medidor, pedido: PedidoDeConclusao, parecer: Parecer) -> Parecer:
        """Vai confirmar com fonte de bem antes do que a alegação conta: o modelo olha de novo, uma vez. É aviso, não trava."""
        citados = self._registro.trechos(ex.run_id, parecer.trechos)
        velha = fonte_velha(parecer, citados, pedido.alegacao, pedido.pagina_de or ex.referencia)
        if not velha or not self._cabe_outra(medidor, TOKENS_DO_AVISO):
            return parecer
        self._evento(ex, "avisar", "fonte_de_antes")
        pedido = replace(pedido, problema_anterior="fonte_de_antes", recusada=velha)
        vale = parecer
        for _ in range(2):
            try:
                saida = self._chamar(ex, medidor, "concluir", self._concluem, pedido)
            except FalhaTecnica:
                break  # ninguém olhou de novo
            try:
                return self._ler_conclusao(ex, saida, pedido)
            except Reprovada as reprovada:
                self._evento(ex, "conferir", reprovada.codigo)
                if not isinstance(saida.conteudo, dict) or saida.conteudo.get("conclusao") == Conclusao.CONFIRMADO:
                    break
                vale = _sem_ligacao(pedido.trechos)  # o "confirmado" que ele abandonou não volta
                if not reprovada.recusada or not self._cabe_outra(medidor, TOKENS_DO_AVISO):
                    break
                pedido = replace(pedido, problema_anterior=reprovada.codigo, recusada=reprovada.recusada)
        return vale

    # Modelos, gasto e parada

    def _chamar(self, ex: _Execucao, medidor: _Medidor, etapa: str, modelos: Sequence, *entrada) -> SaidaDoModelo:
        for modelo in modelos:
            reservado = self._antes_de_pagar(ex, modelo.custo_maximo, *_textos(entrada))
            inicio = self._agora()
            try:
                with self._chamada_paga(ex):
                    saida: SaidaDoModelo = getattr(modelo, etapa)(*entrada)
            except Exception:  # a reserva de gasto fica: a chamada pode ter sido cobrada
                self._chamada(ex, etapa, modelo.nome, ms=self._ms_desde(inicio), ok=False)
                self._evento(ex, etapa, "fornecedor_falhou")
                continue
            servico = f"{modelo.nome}@{saida.versao}"
            self._registro.acertar_gasto(reservado, modelo.custo_maximo, saida.custo)
            self._chamada(
                ex, etapa, servico, ms=self._ms_desde(inicio), ok=True,
                custo=saida.custo, instrucao=saida.instrucao, tokens=saida.tokens,
            )  # fmt: skip
            if servico not in self._config.versoes_aprovadas:
                self._parar(ex, Nivel.RESPOSTAS, "modelo_nao_aprovado")
            medidor.tokens += saida.tokens
            medidor.ultima_leitura = saida.tokens
            if medidor.tokens > self._limites.tokens_por_alegacao:
                raise FalhaTecnica("tokens_demais")
            return saida
        raise FalhaTecnica("fornecedores_fora")

    def _cabe_outra(self, medidor: _Medidor, a_mais: int = 0) -> bool:
        """Outra leitura do tamanho da última passaria do limite? Então não se paga por ela."""
        return medidor.tokens + medidor.ultima_leitura + a_mais <= self._limites.tokens_por_alegacao

    def _antes_de_pagar(self, ex: _Execucao, custo_maximo: int, *textos: str) -> date:
        """Confere a parada, as chaves e o teto antes de cada chamada que sai do sistema."""
        self._seguir(ex)
        if any(s.esta_em(t) for s in self._config.segredos for t in textos):
            self._parar(ex, Nivel.TUDO, "chave_em_texto")
        hoje = self._hoje()
        while not self._registro.reservar_gasto(hoje, custo_maximo, self._limites.teto_diario):
            if not ex.pagando:
                self._parar(ex, Nivel.RESPOSTAS, "teto_diario")
            self._vez.esperar_aviso()  # outra alegação pode gastar menos do que reservou
            self._seguir(ex)
        return hoje

    @contextmanager
    def _chamada_paga(self, ex: _Execucao) -> Iterator[None]:
        ex.pagando.add(ex.alegacao)
        try:
            with self._vez.passar():
                yield
        finally:
            ex.pagando.discard(ex.alegacao)
            self._vez.avisar()

    def _ligado(self) -> None:
        estado = self._parada.estado()
        if estado.nivel >= Nivel.RESPOSTAS:
            raise _Parou(estado.causa)

    def _seguir(self, ex: _Execucao) -> None:
        self._ligado()
        if ex.acabou.is_set():
            raise FalhaTecnica("mensagem_encerrada")
        if self._segundos_que_restam(ex) < 0:
            raise FalhaTecnica("tempo_esgotado")

    def _segundos_que_restam(self, ex: _Execucao, reserva: int = 0) -> float:
        return self._limites.segundos_por_mensagem - reserva - (self._agora() - ex.inicio).total_seconds()

    def _evento(self, ex: _Execucao, etapa: str, codigo: str, valor: int = 1) -> None:
        self._registro.evento(ex.run_id, etapa, codigo, valor, ex.alegacao)

    def _chamada(self, ex: _Execucao, etapa: str, servico: str, **medidas: object) -> None:
        self._registro.chamada(ex.run_id, etapa, servico, alegacao=ex.alegacao, **medidas)

    def _parar(self, ex: _Execucao, nivel: Nivel, causa: str) -> None:
        self._parada.parar(nivel, causa)
        self._evento(ex, "parada", causa)
        raise _Parou(causa, aqui=True)

    # Saída

    def _responder(self, ex: _Execucao, mensagem: Mensagem, itens: Sequence[resposta.Item], *, sobraram: bool) -> None:
        texto = resposta.curta(itens, sobraram=sobraram, antigos=ex.links_antigos)
        defeito = self._defeito(texto, itens)
        if defeito:
            self._parar(ex, Nivel.TUDO if defeito == "chave_em_texto" else Nivel.RESPOSTAS, defeito)
        self._ligado()  # última leitura da chave de parada, colada no envio
        self._enviar(mensagem, texto, ex, tipo="resposta")

    def _defeito(self, texto: str, itens: Sequence[resposta.Item]) -> str | None:
        """O que nunca pode sair. Já foi impedido antes; se chegou aqui, algo quebrou: para tudo."""
        checadas = [i for i in itens if isinstance(i, resposta.Checada)]
        if checadas and not texto.endswith(resposta.aviso([c.versao for c in checadas])):
            return "resposta_sem_aviso"
        if any(resposta.mudanca(c.versao) not in texto for c in checadas):
            return "resposta_sem_aviso"
        if not all(c.fontes for c in checadas):
            return "resposta_sem_fonte"
        links = [resposta.fonte_mostrada(c).url for c in checadas]
        if any(link not in texto for link in links):
            return "resposta_sem_fonte"
        for c in checadas:
            if [f.numero for f in c.fontes] != list(c.versao.trechos):
                return "citacao_publicada_inexistente"
        sem_enderecos = texto
        for url in sorted(links, key=len, reverse=True):  # um pode conter o outro
            sem_enderecos = sem_enderecos.replace(url, "")
        if tem_dado_pessoal(sem_enderecos):
            return "dado_pessoal_na_resposta"
        if any(s.esta_em(texto) for s in self._config.segredos):
            return "chave_em_texto"
        if len(texto) > resposta.MAX_RESPOSTA:
            raise FalhaTecnica("resposta_grande")
        return None

    def _fontes(self, run_id: str, numeros: Sequence[int]) -> list[Trecho]:
        return self._registro.trechos(run_id, numeros)

    def _enviar(self, mensagem: Mensagem, texto: str, ex: _Execucao | None, *, tipo: str) -> None:
        """Só responde a quem escreveu, e tenta uma vez: repetir poderia mandar em dobro."""
        if ex:
            self._registro.tentar_entrega(ex.run_id, self._hoje(), tipo)
            ex.tentou_enviar = True
        try:
            id_externo = self._canal.enviar(mensagem.remetente, texto)
        except Exception:
            if ex:
                self._registro.fim_da_tentativa(ex.run_id, aceita=False, id_externo=None)
            raise FalhaTecnica(ENVIO_FALHOU) from None
        if ex:
            self._registro.fim_da_tentativa(ex.run_id, aceita=True, id_externo=id_externo)

    def _avisar(self, mensagem: Mensagem, texto: str, ex: _Execucao | None = None, *, ate: Nivel = Nivel.LIGADO) -> None:
        """Um texto fixo, sem conclusão. Se não sair, não há mais o que fazer."""
        if ex and ex.tentou_enviar:
            return  # o que falhou foi depois do envio: um segundo texto chegaria em dobro
        if self._parada.estado().nivel <= ate:
            try:
                self._enviar(mensagem, texto, ex, tipo="servico")
            except FalhaTecnica:
                pass

    def _avisar_pausa(self, mensagem: Mensagem, ex: _Execucao | None = None) -> None:
        self._avisar(mensagem, resposta.PAUSA, ex, ate=Nivel.RESPOSTAS)

    def _guardar_se_autorizado(self, mensagem: Mensagem, texto_filtrado: str) -> None:
        self._registro.guardar_texto(mensagem.remetente, texto_filtrado)

    def _ms_desde(self, inicio: datetime) -> int:
        return round((self._agora() - inicio).total_seconds() * 1000)

    def _hoje(self) -> date:
        return self._agora().astimezone(self._fuso).date()


def _casa(url: str) -> str:
    return host_de(url).removeprefix("www.")


def _sites(urls: Sequence[str]) -> frozenset[str]:
    """Os sites destes endereços, fora os oficiais. O que não se consegue ler não conta: ele também não vira fonte."""
    sites = set()
    for url in urls:
        try:
            sites |= set() if orgao_oficial(url) else {_casa(url)}
        except EnderecoRecusado:
            continue
    return frozenset(sites)


def _titulo_seguro(pagina: Pagina) -> str:
    """O título é escrito por quem fez a página e aparece na resposta. Na dúvida, vai o domínio."""
    titulo = pagina.titulo.strip()
    if len(titulo) > resposta.MAX_TITULO:
        titulo = titulo[: resposta.MAX_TITULO - 1].rstrip() + "…"
    try:
        return conferir_texto(titulo, resposta.MAX_TITULO)
    except Reprovada:
        return host_de(pagina.url)


def _tem_assunto(pagina: Pagina) -> bool:
    """Uma página só de datas e números não diz do que são os números.

    Na #24, uma série do Banco Central em que negativo quer dizer superávit foi lida como déficit, e uma alegação
    verdadeira saiu como falsa. Quem abrisse o link também não teria como saber.
    """
    palavras = {p for p in normalizar(f"{pagina.titulo} {pagina.texto}").split() if len(p) > 2 and p.isalpha()}
    return len(palavras - _DE_TABELA) >= PALAVRAS_DE_UMA_FONTE


def _sem_ligacao(trechos: Sequence[Trecho]) -> Parecer:
    return Parecer(Conclusao.INCONCLUSIVO, resposta.SEM_LIGACAO, resposta.LIMITE_SEM_LIGACAO, (trechos[0].numero,))


def _textos(entrada: Sequence) -> list[str]:
    """Todo texto que vai a um modelo, para procurar chaves antes de mandar."""
    textos: list[str] = []
    for parte in entrada:
        if isinstance(parte, str):
            textos.append(parte)
        elif isinstance(parte, PedidoDeConclusao):
            textos += [parte.alegacao, *(f"{t.titulo} {t.url} {t.texto}" for t in parte.trechos)]
            textos += [parte.recusada.motivo] if parte.recusada else []
        elif isinstance(parte, SemQuando):
            textos += [*parte.palavras, *parte.alegacoes]
        elif not isinstance(parte, date):
            textos += parte
    return textos
