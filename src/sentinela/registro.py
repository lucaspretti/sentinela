"""O banco. Guarda a checagem, não a pessoa.

Três partes que não se ligam:

- técnica: execuções, chamadas e eventos, só com códigos e números;
- pública: alegação já filtrada, páginas, trechos e versões, que nunca mudam;
- de pessoas: contador do dia, autorizações, avisos pedidos e contatos de contestação.

Nenhuma linha da parte de pessoas aponta para uma execução. A ligação com uma checagem só
existe quando a pessoa pede aviso de correção ou contesta.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import hmac
import json
import os
import re
import sqlite3
import time
import uuid
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise
from pathlib import Path

from .enderecos import orgao_oficial
from .filtro import filtrar
from .segredos import Segredo
from .texto import QUEBRA_DE_PAGINA, cortar, normalizar, termos
from .tipos import Conclusao, Pagina, Trecho

DIAS_DE_MENSAGEM_VISTA = 8  # a Meta repete um aviso por até 7 dias
AUTORIZACOES = ("teste_interno", "melhoria")
TIPOS_DE_CORRECAO = ("forma", "acrescimo", "substancial")

PARECIDA = 0.6  # parte das palavras em comum para uma busca pela frase achar a checagem; bom senso, não medida

VERSAO_DO_BANCO = 3

_CODIGO = re.compile(r"[\w./:@+-]{1,100}")

_ESQUEMA = """
CREATE TABLE execucoes (
    run_id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE, canal TEXT NOT NULL,
    hora TEXT NOT NULL, estado TEXT, causa TEXT, duracao_ms INTEGER, coleta_us INTEGER
) STRICT;
-- Quantas mensagens por dia, sem nada que diga de quem.
CREATE TABLE entradas (
    dia TEXT NOT NULL, canal TEXT NOT NULL, estado TEXT NOT NULL, quantas INTEGER NOT NULL,
    PRIMARY KEY (dia, canal, estado)
) STRICT, WITHOUT ROWID;
-- `alegacao` é a ordem dela na mensagem. Vazia, o passo é da mensagem toda.
CREATE TABLE eventos (
    run_id TEXT NOT NULL REFERENCES execucoes, etapa TEXT NOT NULL, codigo TEXT NOT NULL,
    valor INTEGER NOT NULL, alegacao INTEGER
) STRICT;
CREATE TABLE chamadas (
    run_id TEXT NOT NULL REFERENCES execucoes, etapa TEXT NOT NULL, servico TEXT NOT NULL,
    instrucao TEXT NOT NULL, tokens INTEGER NOT NULL, custo INTEGER, -- vazio: não se sabe
    ms INTEGER NOT NULL, ok INTEGER NOT NULL, alegacao INTEGER
) STRICT;
CREATE TABLE itens (
    run_id TEXT NOT NULL REFERENCES execucoes, ordem INTEGER NOT NULL, resultado TEXT NOT NULL,
    check_id TEXT, versao INTEGER, PRIMARY KEY (run_id, ordem)
) STRICT;
-- `resumo` identifica a mensagem enviada até o canal confirmar, e então é apagado.
CREATE TABLE entregas (
    run_id TEXT PRIMARY KEY REFERENCES execucoes, dia TEXT NOT NULL, tipo TEXT NOT NULL,
    estado TEXT NOT NULL, confirmavel INTEGER NOT NULL DEFAULT 0, resumo TEXT UNIQUE
) STRICT;
CREATE TABLE gastos (dia TEXT PRIMARY KEY, microdolares INTEGER NOT NULL) STRICT;
CREATE TABLE mensagens_vistas (
    resumo TEXT PRIMARY KEY, dia TEXT NOT NULL
) STRICT, WITHOUT ROWID;

CREATE TABLE alegacoes (
    claim_id TEXT PRIMARY KEY, texto TEXT NOT NULL, forma TEXT NOT NULL UNIQUE
) STRICT;
CREATE TABLE paginas (
    pagina_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES execucoes, url TEXT NOT NULL,
    titulo TEXT NOT NULL, texto TEXT NOT NULL, publicada_em TEXT, consultada_em TEXT NOT NULL,
    oficial INTEGER NOT NULL
) STRICT;
CREATE TABLE trechos (
    run_id TEXT NOT NULL, numero INTEGER NOT NULL, pagina_id INTEGER NOT NULL REFERENCES paginas,
    inicio INTEGER NOT NULL, fim INTEGER NOT NULL, PRIMARY KEY (run_id, numero)
) STRICT;
CREATE TABLE checagens (
    check_id TEXT PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES alegacoes,
    em_revisao INTEGER NOT NULL DEFAULT 0
) STRICT;
CREATE TABLE versoes (
    check_id TEXT NOT NULL REFERENCES checagens, versao INTEGER NOT NULL, run_id TEXT NOT NULL,
    conclusao TEXT NOT NULL, motivo TEXT NOT NULL, limite TEXT NOT NULL, buscas TEXT NOT NULL,
    trechos TEXT NOT NULL, verificado_em TEXT NOT NULL, tipo TEXT NOT NULL, nota TEXT NOT NULL,
    responsavel TEXT NOT NULL, PRIMARY KEY (check_id, versao)
) STRICT;
CREATE TRIGGER versao_nao_muda BEFORE UPDATE ON versoes
    BEGIN SELECT RAISE(ABORT, 'versão publicada não muda'); END;
CREATE TRIGGER versao_nao_some BEFORE DELETE ON versoes
    BEGIN SELECT RAISE(ABORT, 'versão publicada não muda'); END;

-- WITHOUT ROWID aqui e em mensagens_vistas: a ordem de chegada casaria com a das execuções.
CREATE TABLE contadores (
    chave TEXT PRIMARY KEY, dia TEXT NOT NULL, pedidos INTEGER NOT NULL
) STRICT, WITHOUT ROWID;
CREATE TABLE autorizacoes (pessoa TEXT PRIMARY KEY, motivo TEXT NOT NULL) STRICT;
CREATE TABLE textos_autorizados (
    pessoa TEXT NOT NULL REFERENCES autorizacoes ON DELETE CASCADE, texto TEXT NOT NULL
) STRICT;
CREATE TABLE avisos_pedidos (
    check_id TEXT NOT NULL REFERENCES checagens, pessoa TEXT NOT NULL, destinatario TEXT NOT NULL,
    PRIMARY KEY (check_id, pessoa)
) STRICT;
CREATE TABLE contestacoes (
    contestacao_id TEXT PRIMARY KEY, check_id TEXT NOT NULL REFERENCES checagens,
    apontamento TEXT NOT NULL, vezes INTEGER NOT NULL, avaliacao TEXT, procede INTEGER,
    estado TEXT NOT NULL, caso_de_teste TEXT, aberta_em TEXT NOT NULL, encerrada_em TEXT
) STRICT;
CREATE TABLE evidencias (
    check_id TEXT NOT NULL, contestacao_id TEXT NOT NULL REFERENCES contestacoes, url TEXT NOT NULL,
    PRIMARY KEY (check_id, url)
) STRICT;
CREATE TABLE contatos (
    contestacao_id TEXT NOT NULL REFERENCES contestacoes, pessoa TEXT NOT NULL, contato TEXT NOT NULL,
    PRIMARY KEY (contestacao_id, pessoa)
) STRICT;
"""


@dataclass(frozen=True)
class Mudanca:
    """O que uma pessoa fez numa versão. A primeira versão, que é do modelo, não tem nenhuma."""

    tipo: str  # um de TIPOS_DE_CORRECAO
    em: date
    nota: str
    antes: Conclusao | None = None  # a conclusão que valia, se esta mudança a trocou


@dataclass(frozen=True)
class Versao:
    check_id: str
    numero: int
    run_id: str
    alegacao: str
    conclusao: Conclusao
    motivo: str
    limite: str
    buscas: tuple[str, ...]
    trechos: tuple[int, ...]
    verificado_em: date
    tipo: str
    nota: str
    situacao: str  # vigente, em_revisao ou substituida
    checada_em: date  # o dia da checagem pelo modelo; `verificado_em` é o dia desta versão
    mudancas: tuple[Mudanca, ...]  # da primeira correção até esta versão


def _novo_id() -> str:
    return uuid.uuid4().hex


def _em_comum(a: set[str], b: set[str]) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0


def _codigo(texto: str) -> str:
    """O registro técnico só aceita códigos. Qualquer outra coisa vira "invalido"."""
    return texto if _CODIGO.fullmatch(texto) else "invalido"


def conferir_versao(banco: sqlite3.Connection) -> bool:
    """Diz se o banco já tem o esquema. Um de outra versão é recusado, não adivinhado."""
    if not banco.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
        return False
    versao = banco.execute("PRAGMA user_version").fetchone()[0]
    if versao != VERSAO_DO_BANCO:
        raise ValueError(f"banco na versão {versao}, e o programa espera a {VERSAO_DO_BANCO}")
    return True


def _coleta(metodo):
    """Soma o tempo gasto gravando números, para o painel mostrar quanto custa medir."""

    @functools.wraps(metodo)
    def medido(self, *args, **nomeados):
        inicio = time.perf_counter_ns()
        try:
            return metodo(self, *args, **nomeados)
        finally:
            self._coleta_ns += time.perf_counter_ns() - inicio

    return medido


class Registro:
    def __init__(self, caminho: Path, chave_de_pseudonimo: Segredo | None):
        """Sem a chave, dá para corrigir uma checagem, mas não para guardar nada de ninguém."""
        self._chave = chave_de_pseudonimo.revelar().encode() if chave_de_pseudonimo else None
        os.close(os.open(caminho, os.O_CREAT | os.O_RDWR, 0o600))  # só o dono lê
        # Mais de uma linha de execução usa esta conexão, uma por vez: quem garante a fila é o núcleo (#102).
        self.banco = sqlite3.connect(caminho, isolation_level=None, check_same_thread=False)
        self.banco.row_factory = sqlite3.Row
        # secure_delete sobrescreve o que foi apagado; sem WAL, não sobra cópia num segundo arquivo.
        for ajuste in ("secure_delete = ON", "journal_mode = DELETE", "foreign_keys = ON", "busy_timeout = 5000"):
            self.banco.execute(f"PRAGMA {ajuste}").fetchall()
        if not conferir_versao(self.banco):
            self.banco.executescript(f"BEGIN; {_ESQUEMA}; PRAGMA user_version = {VERSAO_DO_BANCO}; COMMIT;")
        self._coleta_ns = 0

    @classmethod
    def existente(cls, caminho: Path, chave_de_pseudonimo: Segredo | None) -> Registro:
        """Para os comandos: um caminho errado não cria um banco vazio nem mexe em outro arquivo."""
        if not caminho.is_file():
            raise ValueError(f"não achei {caminho}")
        banco = sqlite3.connect(f"{caminho.resolve().as_uri()}?mode=ro", uri=True)
        try:
            eh_nosso = conferir_versao(banco)
        except sqlite3.OperationalError:  # ocupado ou sem permissão: não é prova de que o arquivo é outro
            raise
        except sqlite3.DatabaseError:
            eh_nosso = False
        finally:
            banco.close()
        if not eh_nosso:
            raise ValueError(f"{caminho} não é um banco do Sentinela")
        return cls(caminho, chave_de_pseudonimo)

    @property
    def guarda_pessoas(self) -> bool:
        return self._chave is not None

    def fechar(self) -> None:
        self.banco.close()

    @contextlib.contextmanager
    def transacao(self) -> Iterator[sqlite3.Connection]:
        self.banco.execute("BEGIN IMMEDIATE")
        try:
            yield self.banco
            self.banco.execute("COMMIT")  # também pode falhar, e aí a transação precisa ser desfeita
        except BaseException:
            if self.banco.in_transaction:
                self.banco.execute("ROLLBACK")
            raise

    # Parte técnica

    def primeira_vez(self, id_da_mensagem: str, dia: date) -> bool:
        """Marca antes de processar: uma queda no meio perde a resposta, mas nunca responde duas vezes.

        Guarda só o resumo do id, porque o id do WhatsApp traz o telefone dentro.
        """
        limite = (dia - timedelta(days=DIAS_DE_MENSAGEM_VISTA)).isoformat()
        resumo = self._pseudonimo("mensagem", id_da_mensagem)
        with self.transacao() as banco:
            banco.execute("DELETE FROM mensagens_vistas WHERE dia < ?", (limite,))
            banco.execute("DELETE FROM contadores WHERE dia < ?", (dia.isoformat(),))
            banco.execute("UPDATE entregas SET resumo = NULL WHERE resumo IS NOT NULL AND dia < ?", (limite,))
            novas = banco.execute("INSERT OR IGNORE INTO mensagens_vistas VALUES (?, ?)", (resumo, dia.isoformat()))
            return novas.rowcount == 1

    def abrir_execucao(self, canal: str, agora: datetime) -> str:
        """A hora vai sem minutos, para não casar com o instante em que alguém escreveu."""
        run_id = _novo_id()
        self._coleta_ns = 0
        self.banco.execute(
            "INSERT INTO execucoes (run_id, request_id, canal, hora) VALUES (?, ?, ?, ?)",
            (run_id, _novo_id(), _codigo(canal), agora.strftime("%Y-%m-%dT%H")),
        )
        return run_id

    def fechar_execucao(self, run_id: str, estado: str, causa: str, duracao_ms: int) -> None:
        self.banco.execute(
            "UPDATE execucoes SET estado = ?, causa = ?, duracao_ms = ?, coleta_us = ? WHERE run_id = ?",
            (estado, _codigo(causa) if causa else "", duracao_ms, self._coleta_ns // 1000, run_id),
        )

    def contar_entrada(self, dia: date, canal: str, estado: str) -> None:
        self.banco.execute(
            "INSERT INTO entradas VALUES (?, ?, ?, 1) ON CONFLICT DO UPDATE SET quantas = quantas + 1",
            (dia.isoformat(), _codigo(canal), _codigo(estado)),
        )

    @_coleta
    def item(self, run_id: str, ordem: int, resultado: str, check_id: str | None, versao: int | None) -> None:
        """O que aconteceu com cada alegação da mensagem."""
        self.banco.execute(
            "INSERT INTO itens VALUES (?, ?, ?, ?, ?)", (run_id, ordem, _codigo(resultado), check_id, versao)
        )

    @_coleta
    def tentar_entrega(self, run_id: str, dia: date, tipo: str) -> None:
        """Gravada antes do envio: se o programa cair durante, a tentativa aparece."""
        self.banco.execute(
            "INSERT INTO entregas (run_id, dia, tipo, estado) VALUES (?, ?, ?, 'tentada')",
            (run_id, dia.isoformat(), _codigo(tipo)),
        )

    @_coleta
    def fim_da_tentativa(self, run_id: str, *, aceita: bool, id_externo: str | None) -> None:
        self.banco.execute(
            "UPDATE entregas SET estado = ?, confirmavel = ?, resumo = ? WHERE run_id = ?",
            (
                "aceita" if aceita else "nao_enviada",
                int(id_externo is not None),
                self._pseudonimo("entrega", id_externo) if id_externo is not None else None,
                run_id,
            ),
        )

    def confirmar_entrega(self, id_externo: str, estado: str) -> bool:
        """Aplica o que o canal informou depois. Falso quando a mensagem não é nossa ou já terminou."""
        if estado not in ("aceita", "confirmada", "falhou"):
            raise ValueError("estado de entrega desconhecido")
        mudou = self.banco.execute(
            "UPDATE entregas SET estado = ?1, resumo = CASE ?1 WHEN 'aceita' THEN resumo END WHERE resumo = ?2",
            (estado, self._pseudonimo("entrega", id_externo)),
        )
        return mudou.rowcount == 1

    @_coleta
    def evento(self, run_id: str, etapa: str, codigo: str, valor: int = 1, alegacao: int | None = None) -> None:
        self.banco.execute("INSERT INTO eventos VALUES (?, ?, ?, ?, ?)", (run_id, etapa, _codigo(codigo), valor, alegacao))

    def codigos(self, run_id: str) -> list[str]:
        return [li["codigo"] for li in self.banco.execute("SELECT codigo FROM eventos WHERE run_id = ?", (run_id,))]

    @_coleta
    def chamada(
        self, run_id: str, etapa: str, servico: str, *, ms: int, ok: bool, custo: int | None = None,
        instrucao: str = "-", tokens: int = 0, alegacao: int | None = None,
    ) -> None:  # fmt: skip
        """`custo` vazio é "não se sabe": a chamada falhou e pode ter sido cobrada."""
        self.banco.execute(
            "INSERT INTO chamadas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, etapa, _codigo(servico), _codigo(instrucao), tokens, custo, ms, int(ok), alegacao),
        )

    # Gasto

    def reservar_gasto(self, dia: date, valor: int, teto: int) -> bool:
        """Conta o custo máximo antes da chamada. Se passar do teto, não reserva."""
        with self.transacao() as banco:
            if self.gasto_do_dia(dia) + valor > teto:
                return False
            banco.execute(
                "INSERT INTO gastos VALUES (?, ?) ON CONFLICT (dia) DO UPDATE SET microdolares = microdolares + ?",
                (dia.isoformat(), valor, valor),
            )
            return True

    def acertar_gasto(self, dia: date, reservado: int, real: int) -> None:
        self.banco.execute(
            "UPDATE gastos SET microdolares = microdolares + ? WHERE dia = ?", (real - reservado, dia.isoformat())
        )

    def gasto_do_dia(self, dia: date) -> int:
        linha = self.banco.execute("SELECT microdolares FROM gastos WHERE dia = ?", (dia.isoformat(),)).fetchone()
        return linha["microdolares"] if linha else 0

    # Páginas e trechos

    def guardar_pagina(self, run_id: str, pagina: Pagina) -> list[int]:
        """Guarda o texto e numera os trechos em sequência dentro da execução."""
        with self.transacao() as banco:
            pagina_id = banco.execute(
                "INSERT INTO paginas (run_id, url, titulo, texto, publicada_em, consultada_em, oficial)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    pagina.url,
                    pagina.titulo,
                    pagina.texto,
                    pagina.publicada_em and pagina.publicada_em.isoformat(),
                    pagina.consultada_em.isoformat(),
                    int(orgao_oficial(pagina.url)),
                ),
            ).lastrowid
            ultimo = banco.execute(
                "SELECT COALESCE(MAX(numero), 0) AS n FROM trechos WHERE run_id = ?", (run_id,)
            ).fetchone()["n"]
            linhas = [
                (run_id, n, pagina_id, inicio, fim) for n, (inicio, fim) in enumerate(cortar(pagina.texto), ultimo + 1)
            ]
            banco.executemany("INSERT INTO trechos VALUES (?, ?, ?, ?, ?)", linhas)
            return [linha[1] for linha in linhas]

    def trechos(self, run_id: str, numeros: Iterable[int]) -> list[Trecho]:
        """Lê do texto guardado, na ordem pedida. É isto que prova que a citação existe."""
        paginas: dict[int, sqlite3.Row] = {}
        achados = []
        for numero in numeros:
            corte = self.banco.execute(
                "SELECT * FROM trechos WHERE run_id = ? AND numero = ?", (run_id, numero)
            ).fetchone()
            if not corte:
                continue
            id_ = corte["pagina_id"]
            if id_ not in paginas:
                paginas[id_] = self.banco.execute("SELECT * FROM paginas WHERE pagina_id = ?", (id_,)).fetchone()
            pagina = paginas[id_]
            em_pdf = QUEBRA_DE_PAGINA in pagina["texto"]
            achados.append(
                Trecho(
                    numero=numero,
                    texto=pagina["texto"][corte["inicio"] : corte["fim"]].strip(),
                    url=pagina["url"],
                    titulo=pagina["titulo"],
                    publicada_em=date.fromisoformat(pagina["publicada_em"]) if pagina["publicada_em"] else None,
                    consultada_em=date.fromisoformat(pagina["consultada_em"]),
                    oficial=bool(pagina["oficial"]),
                    pagina=pagina["texto"].count(QUEBRA_DE_PAGINA, 0, corte["inicio"]) + 1 if em_pdf else None,
                )
            )
        return achados

    def trechos_da_execucao(self, run_id: str) -> list[Trecho]:
        linhas = self.banco.execute("SELECT numero FROM trechos WHERE run_id = ? ORDER BY numero", (run_id,)).fetchall()
        return self.trechos(run_id, [li["numero"] for li in linhas])

    def trecho(self, run_id: str, numero: int) -> Trecho | None:
        return next(iter(self.trechos(run_id, [numero])), None)

    # Checagens e versões

    def criar_checagem(
        self,
        run_id: str,
        alegacao: str,
        *,
        conclusao: Conclusao,
        motivo: str,
        limite: str,
        buscas: Sequence[str],
        trechos: Sequence[int],
        em: date,
    ) -> Versao:
        check_id = _novo_id()
        with self.transacao() as banco:
            banco.execute(
                "INSERT OR IGNORE INTO alegacoes VALUES (?, ?, ?)", (_novo_id(), alegacao, normalizar(alegacao))
            )
            banco.execute(
                "INSERT INTO checagens (check_id, claim_id) SELECT ?, claim_id FROM alegacoes WHERE forma = ?",
                (check_id, normalizar(alegacao)),
            )
            self._gravar_versao(check_id, 1, run_id, conclusao, motivo, limite, buscas, trechos, em)
        return self.versao_vigente(check_id)

    def nova_versao(self, check_id: str, *, conclusao, motivo, limite, trechos, em, tipo, nota, responsavel) -> None:
        """Dentro de uma transação aberta por quem chama. A anterior continua no banco."""
        atual = self.versao_vigente(check_id)
        self._gravar_versao(
            check_id, atual.numero + 1, atual.run_id, conclusao, motivo, limite, atual.buscas, trechos, em, tipo,
            nota, responsavel,
        )  # fmt: skip

    def _gravar_versao(
        self, check_id, numero, run_id, conclusao, motivo, limite, buscas, trechos, em, tipo="original", nota="",
        responsavel="",
    ) -> None:  # fmt: skip
        self.banco.execute(
            "INSERT INTO versoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                check_id, numero, run_id, str(conclusao), motivo, limite, json.dumps(list(buscas), ensure_ascii=False),
                json.dumps(list(trechos)), em.isoformat(), tipo, nota, responsavel,
            ),
        )  # fmt: skip

    def historico(self, check_id: str) -> list[Versao]:
        """Todas as versões, da primeira à vigente, cada uma com a sua marca."""
        linhas = self.banco.execute(
            "SELECT versoes.*, em_revisao, alegacoes.texto AS alegacao FROM versoes"
            " JOIN checagens USING (check_id) JOIN alegacoes USING (claim_id) WHERE check_id = ? ORDER BY versao",
            (check_id,),
        ).fetchall()
        if not linhas:
            raise KeyError("checagem desconhecida")
        feitas = [
            Mudanca(
                li["tipo"],
                date.fromisoformat(li["verificado_em"]),
                li["nota"],
                Conclusao(anterior["conclusao"]) if anterior["conclusao"] != li["conclusao"] else None,
            )
            for anterior, li in pairwise(linhas)
        ]
        return [
            Versao(
                check_id=check_id,
                numero=li["versao"],
                run_id=li["run_id"],
                alegacao=li["alegacao"],
                conclusao=Conclusao(li["conclusao"]),
                motivo=li["motivo"],
                limite=li["limite"],
                buscas=tuple(json.loads(li["buscas"])),
                trechos=tuple(json.loads(li["trechos"])),
                verificado_em=date.fromisoformat(li["verificado_em"]),
                tipo=li["tipo"],
                nota=li["nota"],
                situacao=(
                    "substituida" if li is not linhas[-1] else "em_revisao" if li["em_revisao"] else "vigente"
                ),
                checada_em=date.fromisoformat(linhas[0]["verificado_em"]),
                mudancas=tuple(feitas[:anteriores]),
            )
            for anteriores, li in enumerate(linhas)
        ]

    def versao_vigente(self, check_id: str) -> Versao:
        return self.historico(check_id)[-1]

    def procurar_checagens(self, termo: str, maximo: int = 10) -> list[Versao]:
        """Pelo começo do id ou pelas palavras da alegação. A resposta enviada não traz id: quem contesta cita a frase."""
        linhas = self.banco.execute(
            "SELECT check_id, texto FROM checagens JOIN alegacoes USING (claim_id) ORDER BY checagens.rowid DESC"
        ).fetchall()
        if re.fullmatch(r"[0-9a-f]{8,32}", termo):
            achadas = [li["check_id"] for li in linhas if li["check_id"].startswith(termo)]
        else:
            # A pessoa escreve duas palavras ou cola a mensagem inteira: vale o lado mais curto.
            pedido = termos(termo)
            notas = {li["check_id"]: _em_comum(pedido, termos(li["texto"])) for li in linhas}
            achadas = sorted((c for c, nota in notas.items() if nota >= PARECIDA), key=lambda c: -notas[c])
        return [self.versao_vigente(c) for c in achadas[:maximo]]

    def reaproveitavel(self, alegacao: str) -> Versao | None:
        """A última checagem corrigida ou em revisão para a mesma alegação, palavra por palavra.

        Checagem que ninguém corrigiu não é reaproveitada: reuso sem validação é da issue #15.
        """
        linha = self.banco.execute(
            "SELECT check_id FROM checagens JOIN alegacoes USING (claim_id) JOIN versoes USING (check_id)"
            " WHERE forma = ? AND (versao > 1 OR em_revisao) ORDER BY em_revisao DESC, versoes.rowid DESC LIMIT 1",
            (normalizar(alegacao),),
        ).fetchone()
        return self.versao_vigente(linha["check_id"]) if linha else None

    def marcar_revisao(self, check_id: str, em_revisao: bool) -> None:
        self.banco.execute("UPDATE checagens SET em_revisao = ? WHERE check_id = ?", (int(em_revisao), check_id))

    def em_revisao(self, check_id: str) -> bool:
        return self.versao_vigente(check_id).situacao == "em_revisao"

    # Pessoas

    def _pseudonimo(self, finalidade: str, valor: str) -> str:
        if self._chave is None:
            raise ValueError("sem a chave de pseudônimo, nada de ninguém é guardado")
        return hmac.new(self._chave, f"{finalidade}|{valor}".encode(), hashlib.sha256).hexdigest()

    def chave_do_contador(self, identificador: str, dia: date) -> str:
        """Muda todo dia: o contador de hoje não se liga ao de ontem."""
        return self._pseudonimo(f"contador|{dia.isoformat()}", identificador)

    def pseudonimos(self, identificador: str, dia: date) -> set[str]:
        return {self._pseudonimo("pessoa", identificador), self.chave_do_contador(identificador, dia)}

    def contar_pedido(self, identificador: str, dia: date) -> int:
        return self.banco.execute(
            "INSERT INTO contadores VALUES (?, ?, 1) ON CONFLICT (chave) DO UPDATE SET pedidos = pedidos + 1"
            " RETURNING pedidos",
            (self.chave_do_contador(identificador, dia), dia.isoformat()),
        ).fetchall()[0]["pedidos"]

    def autorizar(self, identificador: str, motivo: str) -> None:
        if motivo not in AUTORIZACOES:
            raise ValueError("motivo de autorização desconhecido")
        self.banco.execute(
            "INSERT INTO autorizacoes VALUES (?, ?) ON CONFLICT (pessoa) DO UPDATE SET motivo = excluded.motivo",
            (self._pseudonimo("pessoa", identificador), motivo),
        )

    def retirar_autorizacao(self, identificador: str) -> None:
        """Os textos guardados saem junto, pela chave estrangeira."""
        self.banco.execute("DELETE FROM autorizacoes WHERE pessoa = ?", (self._pseudonimo("pessoa", identificador),))

    def guardar_texto(self, identificador: str, texto: str) -> bool:
        """Só grava para quem autorizou, e filtra de novo por conta própria."""
        gravadas = self.banco.execute(
            "INSERT INTO textos_autorizados SELECT pessoa, ? FROM autorizacoes WHERE pessoa = ?",
            (filtrar(texto).texto, self._pseudonimo("pessoa", identificador)),
        )
        return gravadas.rowcount == 1

    def pedir_aviso(self, check_id: str, identificador: str) -> None:
        self.banco.execute(
            "INSERT OR IGNORE INTO avisos_pedidos VALUES (?, ?, ?)",
            (check_id, self._pseudonimo("pessoa", identificador), identificador),
        )

    def destinatarios_de_aviso(self, check_id: str) -> list[str]:
        linhas = self.banco.execute("SELECT destinatario FROM avisos_pedidos WHERE check_id = ?", (check_id,))
        return [li["destinatario"] for li in linhas]

    def guardar_contato(self, contestacao_id: str, contato: str) -> None:
        self.banco.execute(
            "INSERT OR IGNORE INTO contatos VALUES (?, ?, ?)",
            (contestacao_id, self._pseudonimo("pessoa", contato), contato),
        )

    def apagar_pessoa(self, identificador: str, dia: date) -> None:
        pessoa = self._pseudonimo("pessoa", identificador)
        with self.transacao() as banco:
            for tabela in ("autorizacoes", "avisos_pedidos", "contatos"):
                banco.execute(f"DELETE FROM {tabela} WHERE pessoa = ?", (pessoa,))
            banco.execute("DELETE FROM contadores WHERE chave = ?", (self.chave_do_contador(identificador, dia),))

    def despejar(self) -> Iterable[tuple[str, dict]]:
        """Tudo o que está no banco, para conferir o que não deveria estar."""
        for tabela in self.banco.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            for linha in self.banco.execute(f"SELECT * FROM {tabela['name']}").fetchall():
                yield tabela["name"], dict(linha)
