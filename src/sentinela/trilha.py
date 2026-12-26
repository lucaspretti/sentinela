"""Segue um caso de ponta a ponta: o que chegou a cada etapa, quanto custou, em que se baseou.

Mostra a alegação e as fontes, que já são públicas na checagem. Quem perguntou não aparece, e o
banco recusa a leitura das tabelas de pessoas.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .indicadores import PERMITIDO, abrir
from .painel import dinheiro, tempo

_VISIVEL = {
    **PERMITIDO,
    "execucoes": PERMITIDO["execucoes"] | {"request_id"},
    # ROWID aqui é só a ordem dos passos dentro da execução.
    "chamadas": PERMITIDO["chamadas"] | {"instrucao", "alegacao", "ROWID"},
    "eventos": PERMITIDO["eventos"] | {"alegacao", "ROWID"},
    "itens": PERMITIDO["itens"] | {"ordem", "versao"},
    "alegacoes": {"claim_id", "texto"},
    "versoes": PERMITIDO["versoes"] | {"motivo", "limite", "buscas", "trechos", "verificado_em", "nota"},
    "paginas": {"pagina_id", "url", "titulo", "texto", "publicada_em", "consultada_em", "oficial"},
    "trechos": {"run_id", "numero", "pagina_id", "inicio", "fim"},
}


def seguir(caminho: Path, identificador: str) -> str:
    """Aceita o começo do id de uma checagem, de uma execução ou de um pedido."""
    if not re.fullmatch(r"[0-9a-f]{8,32}", identificador):
        raise ValueError("o identificador tem de 8 a 32 letras de a até f e números")
    banco = abrir(caminho, _VISIVEL)
    try:
        runs = banco.execute(
            "SELECT run_id FROM execucoes WHERE run_id LIKE :i OR request_id LIKE :i"
            " UNION SELECT run_id FROM versoes WHERE versao = 1 AND check_id LIKE :i",
            {"i": f"{identificador}%"},
        ).fetchall()
        if len(runs) != 1:
            raise ValueError("nenhum caso com esse começo" if not runs else "mais de um caso com esse começo: use mais letras")
        return _contar(banco, runs[0]["run_id"])
    finally:
        banco.close()


def _contar(banco: sqlite3.Connection, run_id: str) -> str:
    def linhas(sql: str, *valores: object) -> list[sqlite3.Row]:
        return banco.execute(sql, valores).fetchall()

    (ex,) = linhas("SELECT run_id, request_id, canal, hora, estado, causa, duracao_ms, coleta_us FROM execucoes WHERE run_id = ?", run_id)
    fim = ex["estado"] or "sem registro do fim"
    saida = [
        f"Pedido {ex['request_id']}",
        f"Execução {run_id}",
        f"  {ex['hora'].replace('T', ' ')}h, canal {ex['canal']}: {fim}{f' ({ex['causa']})' if ex['causa'] else ''}",
    ]
    if ex["duracao_ms"] is not None:
        saida.append(f"  durou {tempo(ex['duracao_ms'])}, dos quais {tempo((ex['coleta_us'] or 0) / 1000)} registrando")

    # As alegações são checadas ao mesmo tempo: cada passo diz de qual é, e os de cada uma ficam juntos.
    varias = bool(linhas("SELECT 1 FROM chamadas WHERE run_id = ? AND alegacao > 1 LIMIT 1", run_id))

    def de_qual(passo: sqlite3.Row) -> str:
        return f"  [{passo['alegacao']}] " if varias and passo["alegacao"] else "  "

    por_alegacao = "WHERE run_id = ? ORDER BY coalesce(alegacao, 0), rowid"
    saida.append("Chamadas")
    for c in linhas(f"SELECT alegacao, etapa, servico, instrucao, tokens, custo, ms, ok FROM chamadas {por_alegacao}", run_id):
        custo = "custo desconhecido" if c["custo"] is None else dinheiro(c["custo"])
        partes = [c["etapa"], c["servico"], f"instrução {c['instrucao']}" if c["instrucao"] != "-" else ""]
        partes += [f"{c['tokens']} tokens" if c["tokens"] else "", "" if c["etapa"] == "abrir" else custo, tempo(c["ms"])]
        saida.append(de_qual(c) + ", ".join(filter(None, partes)) + ("" if c["ok"] else ", FALHOU"))

    eventos = linhas(f"SELECT alegacao, etapa, codigo, valor FROM eventos {por_alegacao}", run_id)
    if eventos:
        saida.append("Eventos")
        saida += [f"{de_qual(e)}{e['etapa']}: {e['codigo']}{f' × {e['valor']}' if e['valor'] > 1 else ''}" for e in eventos]

    for item in linhas("SELECT ordem, resultado, check_id, versao FROM itens WHERE run_id = ? ORDER BY ordem", run_id):
        saida.append(f"Alegação {item['ordem']}: {item['resultado']}")
        if item["check_id"]:
            saida += _checagem(linhas, item["check_id"], item["versao"])

    entrega = linhas("SELECT tipo, estado, confirmavel FROM entregas WHERE run_id = ?", run_id)
    saida.append("Entrega")
    for e in entrega:
        sem = "" if e["confirmavel"] or e["estado"] != "aceita" else ", e o canal não informa se entregou"
        saida.append(f"  {e['tipo']}: {e['estado']}{sem}")
    if not entrega:
        saida.append("  nada foi enviado")
    return "\n".join(saida)


def _checagem(linhas, check_id: str, usada: int) -> list[str]:
    saida = []
    for v in linhas(
        "SELECT versao, run_id, conclusao, motivo, limite, buscas, trechos, verificado_em, tipo, nota, texto"
        " FROM versoes JOIN checagens USING (check_id) JOIN alegacoes USING (claim_id) WHERE check_id = ? ORDER BY versao",
        check_id,
    ):
        if v["versao"] == 1:
            saida += [f"  checagem {check_id}", f'  "{v["texto"]}"', f"  buscas: {'; '.join(json.loads(v['buscas']))}"]
        marca = ", usada nesta resposta" if v["versao"] == usada else ""
        saida.append(f"  versão {v['versao']} ({v['tipo']}{marca}), {v['verificado_em']}: {v['conclusao']}")
        saida.append(f"    {v['motivo']}")
        if v["nota"]:
            saida.append(f"    nota: {v['nota']}")
        for numero in json.loads(v["trechos"]):
            for t in linhas(
                "SELECT url, titulo, publicada_em, consultada_em, oficial,"
                " CASE WHEN instr(paginas.texto, char(12)) THEN 1 + inicio"
                " - length(replace(substr(paginas.texto, 1, inicio), char(12), '')) END AS pagina, substr(paginas.texto, inicio + 1, min(fim - inicio, 200)) AS trecho"
                " FROM trechos JOIN paginas USING (pagina_id) WHERE trechos.run_id = ? AND numero = ?",
                v["run_id"],
                numero,
            ):
                oficial = ", site oficial" if t["oficial"] else ""
                publicada = f"publicada em {t['publicada_em']}, " if t["publicada_em"] else ""
                pagina = f", página {t['pagina']}" if t["pagina"] else ""
                saida.append(f"    [{numero}] {t['titulo']}{pagina}{oficial}, {publicada}consultada em {t['consultada_em']}")
                saida.append(f"        {t['url']}")
                saida.append(f'        "{" ".join(t["trecho"].split())}"')
    for c in linhas("SELECT vezes, estado, aberta_em, encerrada_em FROM contestacoes WHERE check_id = ? ORDER BY aberta_em", check_id):
        saida.append(f"  contestação: {c['vezes']} pedidos desde {c['aberta_em']}, {c['estado']}{f' em {c['encerrada_em']}' if c['encerrada_em'] else ''}")
    return saida
