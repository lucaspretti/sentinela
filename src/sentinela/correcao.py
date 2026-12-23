"""Contestação e correção. Quem decide é uma pessoa, pela evidência, antes de ver quem pediu."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date

from .conferencia import MAX_LIMITE, MAX_MOTIVO, conferir_citacoes, conferir_texto
from .enderecos import analisar
from .filtro import filtrar
from .registro import TIPOS_DE_CORRECAO, Registro, _novo_id
from .tipos import Conclusao


class AvaliacaoPendente(Exception):
    """Ainda não há avaliação registrada, então a identidade não aparece e nada se decide."""


@dataclass(frozen=True)
class Caso:
    """O que se vê ao abrir uma contestação. Não traz quem pediu.

    O apontamento passa pelo filtro, mas pode trazer um nome escrito pela própria pessoa.
    """

    alegacao: str
    conclusao: Conclusao
    motivo: str
    fontes: tuple[str, ...]
    trechos: tuple[str, ...]
    apontamento: str
    evidencias: tuple[str, ...]
    vezes: int


class Correcoes:
    def __init__(self, registro: Registro, hoje: Callable[[], date]):
        self._registro = registro
        self._hoje = hoje
        self._banco = registro.banco

    def contestar(self, check_id: str, apontamento: str, *, contato: str, evidencias: Sequence[str] = ()) -> str:
        """Junta pedidos iguais numa análise só. O volume não muda nada; evidência nova, sim."""
        urls = {analisar(u).url for u in evidencias}
        with self._registro.transacao() as banco:
            conhecidas = {
                li["url"] for li in banco.execute("SELECT url FROM evidencias WHERE check_id = ?", (check_id,))
            }
            ultima = banco.execute(
                "SELECT contestacao_id, estado FROM contestacoes WHERE check_id = ? ORDER BY rowid DESC LIMIT 1",
                (check_id,),
            ).fetchone()
            novas = urls - conhecidas
            # Depois de uma correção, a versão é outra: contestá-la abre uma análise nova.
            if ultima and (ultima["estado"] == "aberta" or (ultima["estado"] == "mantida" and not novas)):
                contestacao = ultima["contestacao_id"]
                banco.execute("UPDATE contestacoes SET vezes = vezes + 1 WHERE contestacao_id = ?", (contestacao,))
                if novas:  # a avaliação feita sem ver esta evidência deixa de valer
                    banco.execute(
                        "UPDATE contestacoes SET avaliacao = NULL, procede = NULL WHERE contestacao_id = ?",
                        (contestacao,),
                    )
            else:
                contestacao = _novo_id()
                banco.execute(
                    "INSERT INTO contestacoes (contestacao_id, check_id, apontamento, vezes, estado, aberta_em)"
                    " VALUES (?, ?, ?, 1, 'aberta', ?)",
                    (contestacao, check_id, filtrar(apontamento[:2_000]).texto, self._hoje().isoformat()),
                )
            banco.executemany("INSERT INTO evidencias VALUES (?, ?, ?)", [(check_id, contestacao, u) for u in novas])
            self._registro.guardar_contato(contestacao, contato)
        return contestacao

    def _linha(self, contestacao: str):
        linha = self._banco.execute("SELECT * FROM contestacoes WHERE contestacao_id = ?", (contestacao,)).fetchone()
        if not linha:
            raise KeyError("contestação desconhecida")
        return linha

    def _aberta(self, contestacao: str):
        linha = self._linha(contestacao)
        if linha["estado"] != "aberta":
            raise ValueError("contestação encerrada")
        return linha

    def abrir(self, contestacao: str) -> Caso:
        linha = self._linha(contestacao)
        versao = self._registro.versao_vigente(linha["check_id"])
        trechos = self._registro.trechos(versao.run_id, versao.trechos)
        evidencias = self._banco.execute("SELECT url FROM evidencias WHERE contestacao_id = ?", (contestacao,))
        return Caso(
            alegacao=versao.alegacao,
            conclusao=versao.conclusao,
            motivo=versao.motivo,
            fontes=tuple(dict.fromkeys(t.endereco for t in trechos)),
            trechos=tuple(t.texto for t in trechos),
            apontamento=linha["apontamento"],
            evidencias=tuple(li["url"] for li in evidencias),
            vezes=linha["vezes"],
        )

    def suspender(self, contestacao: str) -> None:
        """Indício sério: a checagem sai de circulação enquanto é analisada."""
        self._registro.marcar_revisao(self._aberta(contestacao)["check_id"], True)

    def avaliar(self, contestacao: str, avaliacao: str, *, procede: bool) -> None:
        if not avaliacao.strip():
            raise ValueError("a avaliação precisa de texto")
        self._aberta(contestacao)
        self._banco.execute(
            "UPDATE contestacoes SET avaliacao = ?, procede = ? WHERE contestacao_id = ?",
            (avaliacao, int(procede), contestacao),
        )

    def _avaliada(self, contestacao: str):
        linha = self._linha(contestacao)
        if linha["avaliacao"] is None:
            raise AvaliacaoPendente
        return linha

    def contatos(self, contestacao: str) -> list[str]:
        self._avaliada(contestacao)
        linhas = self._banco.execute("SELECT contato FROM contatos WHERE contestacao_id = ?", (contestacao,))
        return [li["contato"] for li in linhas]

    def manter(self, contestacao: str) -> None:
        self._aberta(contestacao)
        linha = self._avaliada(contestacao)
        if linha["procede"]:
            raise ValueError("a avaliação diz que o erro procede: corrija")
        self._encerrar(contestacao, linha["check_id"], "mantida", None)

    def corrigir(
        self,
        contestacao: str,
        *,
        tipo: str,
        conclusao: Conclusao,
        motivo: str,
        limite: str,
        trechos: Sequence[int],
        nota: str,
        responsavel: str,
        caso_de_teste: str,
    ) -> None:
        """Publica uma versão nova. A anterior continua visível, marcada como substituída."""
        self._aberta(contestacao)
        linha = self._avaliada(contestacao)
        if not linha["procede"]:
            raise ValueError("a avaliação diz que o erro não procede")
        if tipo not in TIPOS_DE_CORRECAO:
            raise ValueError("tipo de correção desconhecido")
        if tipo != "forma" and not nota.strip():
            raise ValueError("falta a nota: o que estava errado, o correto e por quê")
        if not (responsavel.strip() and caso_de_teste.strip()):
            raise ValueError("faltam o responsável ou o caso que virou teste")
        atual = self._registro.versao_vigente(linha["check_id"])
        if tipo != "substancial" and conclusao != atual.conclusao:
            raise ValueError("mudar a conclusão é correção substancial")
        em = self._hoje()
        citacoes = conferir_citacoes(
            list(trechos), ler_trecho=lambda n: self._registro.trecho(atual.run_id, n), mostrados=None, referencia=em
        )
        with self._registro.transacao():
            self._registro.nova_versao(
                atual.check_id,
                conclusao=conclusao,
                motivo=conferir_texto(motivo, MAX_MOTIVO),
                limite=conferir_texto(limite, MAX_LIMITE),
                trechos=citacoes,
                em=em,
                tipo=tipo,
                nota=filtrar(nota).texto,
                responsavel=responsavel,
            )
            self._encerrar(contestacao, atual.check_id, "corrigida", caso_de_teste)

    def _encerrar(self, contestacao: str, check_id: str, estado: str, caso_de_teste: str | None) -> None:
        self._banco.execute(
            "UPDATE contestacoes SET estado = ?, caso_de_teste = ?, encerrada_em = ? WHERE contestacao_id = ?",
            (estado, caso_de_teste, self._hoje().isoformat(), contestacao),
        )
        self._registro.marcar_revisao(check_id, False)
