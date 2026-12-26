"""O painel interno: uma página só, sem programa dentro e sem nada carregado de fora.

Não mostra alegação, endereço nem pessoa. É para quem opera; a página pública é outra (#26).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from datetime import datetime
from html import escape

from .indicadores import DEFINICOES, VERSAO, Medida, Numeros, Situacao
from .parada import Estado, Nivel
from .resposta import ROTULOS

ETAPAS = {
    "entender": "Entender a mensagem",
    "buscar": "Buscar fontes",
    "abrir": "Abrir páginas",
    "concluir": "Concluir",
}
CAUSAS = {
    "fornecedores_fora": "Modelos fora do ar",
    "busca_falhou": "Busca fora do ar",
    "tempo_esgotado": "Passou do tempo",
    "mensagem_encerrada": "Parou porque outra alegação da mensagem parou tudo",
    "tokens_demais": "Passou do limite de texto do modelo",
    "resposta_grande": "Resposta grande demais",
    "envio_falhou": "Falha no envio",
    "interrompida": "Parou no meio, sem registro do fim",
    "conclusao_fora_da_lista": "Modelo devolveu conclusão fora da lista",
    "campo_fora_do_contrato": "Modelo pediu algo fora do contrato",
    "formato_invalido": "Modelo devolveu formato inválido",
    "tamanho_invalido": "Modelo devolveu texto do tamanho errado",
    "pagina_sem_assunto": "Página só de números, sem dizer do que são",
    "texto_ilegivel": "Modelo devolveu texto ilegível",
    "nega_automacao": "Modelo negou ser automático",
    "endereco_no_texto": "Modelo escreveu um link",
    "dado_pessoal_no_texto": "Modelo escreveu dado pessoal",
    "teto_diario": "Teto de gasto do dia",
    "modelo_nao_aprovado": "Versão do modelo não aprovada",
    "chave_em_texto": "Chave de acesso num texto",
    "chave_ilegivel": "Chave de parada ausente ou ilegível",
}

_ESTILO = """
:root { color-scheme: light dark; --plano:#f9f9f9; --carta:#fff; --tinta:#191919; --suave:#666; --grade:#e7e7e7;
  --base:#c2c2c2; --borda:rgba(11,11,11,.1); --s1:#257de0; --s2:#00b894; --ruim:#dc3c3d; --aviso:#fbb315 }
@media (prefers-color-scheme: dark) { :root { --plano:#0b0b0b; --carta:#191919; --tinta:#efefef; --suave:#9c9c9c;
  --grade:#303030; --base:#474747; --borda:rgba(255,255,255,.1); --s1:#338ced; --s2:#00a888 } }
* { box-sizing: border-box; margin: 0 }
body { background: var(--plano); color: var(--tinta); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 24px 16px 48px }
main { max-width: 1040px; margin: auto; display: grid; gap: 16px }
h1 { font-size: 24px; line-height: 1.2 } h2 { font-size: 16px } p, small, .suave { color: var(--suave) } small { font-size: 13px }
.carta { background: var(--carta); border: 1px solid var(--borda); border-radius: 10px; padding: 16px; min-width: 0 }
.carta > p { font-size: 13px; margin-bottom: 12px }
.faixa { border-left: 4px solid var(--aviso); font-weight: 600 } .faixa.ruim { border-color: var(--ruim) }
.numeros { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px }
.numeros strong { display: block; font-size: 30px; line-height: 1.25; font-weight: 600 } .numeros strong.vazio { font-size: 20px; color: var(--suave) }
.dois { display: grid; grid-template-columns: 1fr 1fr; gap: 16px }
@media (max-width: 760px) { .numeros { grid-template-columns: 1fr 1fr } .dois { grid-template-columns: 1fr } }
.legenda { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--suave); margin-bottom: 8px; list-style: none; padding: 0 }
.legenda li::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; background: var(--cor) }
.plano { display: grid; grid-template-columns: auto 1fr; gap: 0 8px; font-size: 12px; color: var(--suave) }
.eixo { display: flex; flex-direction: column; justify-content: space-between; height: 160px; text-align: right; font-variant-numeric: tabular-nums; line-height: 1; margin-top: -6px; margin-bottom: -6px; height: 172px }
.colunas { display: flex; height: 160px; border-bottom: 1px solid var(--base); background: linear-gradient(var(--grade) 1px, transparent 1px) 0 0 / 100% 50% }
.dia { flex: 1; min-width: 0; display: flex; align-items: flex-end; justify-content: center; position: relative; padding: 0 1px; outline-offset: -2px }
.pilha { width: 100%; max-width: 24px; display: flex; flex-direction: column-reverse; gap: 2px }
.pilha i { min-height: 2px; background: var(--cor) } .pilha i:last-child { border-radius: 4px 4px 0 0 }
.dia:hover, .dia:focus { background: var(--borda) }
.dica { display: none; position: absolute; bottom: 100%; left: 0; z-index: 1; white-space: nowrap; background: var(--carta); color: var(--tinta);
  border: 1px solid var(--base); border-radius: 6px; padding: 6px 10px; font-size: 12px; text-align: left; box-shadow: 0 4px 14px rgba(0,0,0,.15); pointer-events: none }
.dia:hover .dica, .dia:focus .dica { display: block } .dia:nth-child(n+16) .dica, .dia.fim .dica { left: auto; right: 0 }
.datas { grid-column: 2; display: flex; justify-content: space-between; padding-top: 4px }
.barras { display: grid; grid-template-columns: max-content 1fr; gap: 10px 12px; align-items: center; font-size: 14px }
.barras span { display: flex; align-items: center; gap: 8px; font-variant-numeric: tabular-nums } .barras i { height: 16px; min-width: 2px; border-radius: 0 4px 4px 0; background: var(--cor, var(--s1)) }
.rolar { overflow-x: auto } table { border-collapse: collapse; width: 100%; font-size: 14px }
th, td { text-align: left; padding: 7px 12px 7px 0; border-bottom: 1px solid var(--grade); vertical-align: top } th { font-weight: 600; color: var(--suave); font-size: 13px }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap } tr:last-child td { border-bottom: 0 }
summary { cursor: pointer; font-size: 13px; color: var(--suave); margin-top: 12px }
"""


def numero(valor: float, casas: int = 0) -> str:
    """No formato brasileiro: 1.234,5."""
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def dinheiro(micros: float) -> str:
    """Quatro casas só quando duas esconderiam o valor."""
    dolares = micros / 1_000_000
    return f"US$ {numero(dolares, 2 if dolares >= 1 or micros % 10_000 == 0 else 4)}"


def tempo(ms: float) -> str:
    if ms < 1000:
        return f"{numero(ms)} ms"
    if ms < 60_000:
        return f"{numero(ms / 1000, 1)} s"
    minutos, segundos = divmod(round(ms / 1000), 60)
    return f"{minutos} min {segundos} s"


def taxa(fracao: float) -> str:
    """Uma falha em mil não aparece como 0%."""
    if 0 < fracao < 0.001:
        return "menos de 0,1%"
    return f"{numero(fracao * 100, 1)}%"


def valor(medida: Medida) -> str:
    if medida.situacao != Situacao.MEDIDO:
        return str(medida.situacao).capitalize()
    formatos = {"numero": numero, "taxa": taxa, "dinheiro": dinheiro, "tempo": tempo, "dias": lambda v: f"{numero(v)} dias"}
    return formatos[medida.definicao.formato](medida.valor)


def conta(medida: Medida) -> str:
    """A fração por trás da taxa, ou sobre quantos casos o tempo foi medido."""
    if medida.situacao != Situacao.MEDIDO:
        return ""
    if medida.definicao.formato in ("tempo", "dias"):
        return f"em {numero(medida.todo)} casos"
    if medida.todo is None:
        return ""
    if medida.id == "custo_por_checagem":
        return f"{dinheiro(medida.parte)} em {numero(medida.todo)}"
    if medida.id == "coleta":
        return f"{tempo(medida.parte)} de {tempo(medida.todo)}"
    return f"{numero(medida.parte)} de {numero(medida.todo)}"


def _numero(rotulo: str, medida: Medida, embaixo: str) -> str:
    vazio = "" if medida.situacao == Situacao.MEDIDO else ' class="vazio"'
    return f'<div class="carta"><h2>{escape(rotulo)}</h2><strong{vazio}>{escape(valor(medida))}</strong><small>{escape(embaixo)}</small></div>'


def _tabela(cabecalho: Sequence[str], linhas: Iterable[Sequence[str]], numericas: int) -> str:
    """As últimas `numericas` colunas são números, alinhados à direita."""
    primeira = len(cabecalho) - numericas

    def celulas(marca: str, textos: Sequence[str]) -> str:
        return "".join(f"<{marca}{' class="n"' if i >= primeira else ''}>{escape(t)}</{marca}>" for i, t in enumerate(textos))

    corpo = "".join(f"<tr>{celulas('td', li)}</tr>" for li in linhas)
    return f'<div class="rolar"><table><thead><tr>{celulas("th", cabecalho)}</tr></thead><tbody>{corpo}</tbody></table></div>'


def _colunas(dias: Sequence[tuple[str, list[tuple[str, str, float]]]], formato) -> str:
    """Colunas empilhadas. Cada dia mostra os valores ao passar o mouse ou ao receber o foco."""
    teto = _teto_redondo(max((sum(v for *_, v in partes) for _, partes in dias), default=0))
    colunas = []
    for i, (dia, partes) in enumerate(dias):
        total = sum(v for *_, v in partes)
        pilha = "".join(f'<i style="--cor:var(--{cor});flex:{v}"></i>' for _, cor, v in partes if v)
        dica = "<br>".join([f"<b>{dia}</b>", *(f"{escape(nome)}: {escape(formato(v))}" for nome, _, v in partes)])
        fala = f"{dia}: " + ", ".join(f"{nome} {formato(v)}" for nome, _, v in partes)
        fim = " fim" if i >= len(dias) / 2 else ""
        colunas.append(
            f'<div class="dia{fim}" tabindex="0" role="img" aria-label="{escape(fala)}">'
            f'<div class="pilha" style="height:{100 * total / teto:.2f}%">{pilha}</div><div class="dica">{dica}</div></div>'
        )
    marcas = "".join(f"<span>{escape(formato(teto * f))}</span>" for f in (1, 0.5, 0))
    pontas = [dias[0][0], dias[-1][0]] if len(dias) > 1 else [dias[0][0]]
    return (
        f'<div class="plano"><div class="eixo" aria-hidden="true">{marcas}</div><div class="colunas">{"".join(colunas)}</div>'
        f'<div class="datas" aria-hidden="true">{"".join(f"<span>{p}</span>" for p in pontas)}</div></div>'
    )


def _teto_redondo(maximo: float) -> float:
    """O topo do eixo: um número redondo, cuja metade também é inteira."""
    potencia = 10 ** (len(str(math.ceil(maximo))) - 1)
    passos = (2, 4, 6, 8, 10) if potencia == 1 else (1, 2, 3, 4, 5, 6, 8, 10)
    return next(potencia * p for p in passos if potencia * p >= maximo)


def _barras(itens: Sequence[tuple[str, int]], cor: str) -> str:
    maior = max((n for _, n in itens), default=0) or 1
    return '<div class="barras">' + "".join(
        f'<div>{escape(nome)}</div><span><i style="--cor:var(--{cor});width:{85 * n / maior:.1f}%"></i>{numero(n)}</span>'
        for nome, n in itens
    ) + "</div>"  # fmt: skip


def _parada(estado: Estado | None) -> str:
    if estado is None:
        return "Chave de parada não informada."
    if estado.nivel == Nivel.LIGADO:
        return "Sistema ligado."
    causa = CAUSAS.get(estado.causa, estado.causa.replace("_", " ") or "sem causa registrada")
    return f"Sistema parado, nível {int(estado.nivel)}: {causa}."


def montar(numeros: Numeros, *, parada: Estado | None, agora: datetime) -> str:
    m = numeros.medidas
    periodo = f"{numeros.de:%d/%m/%Y} a {numeros.ate:%d/%m/%Y}"
    parado = parada is not None and parada.nivel != Nivel.LIGADO
    partes = [
        f"<header><h1>Painel do Sentinela</h1><p>{periodo}. Feito em {agora:%d/%m/%Y às %H:%M}. "
        "Uso interno: não publicar.</p></header>",
        f'<div class="carta faixa{" ruim" if parado else ""}">{escape(_parada(parada))}</div>' if parado or parada is None else "",
        '<div class="carta faixa">Dados de teste, com modelo e busca simulados. Não é uso real.</div>' if numeros.testes else "",
        '<section class="numeros" aria-label="Resumo">',
        _numero("Checagens", m["checagens"], f"de {numero(m['alegacoes'].valor)} alegações recebidas"),
        _numero("Falhas", m["falhas"], conta(m["falhas"]) + (" execuções" if m["falhas"].todo else "")),
        _numero("Custo", m["custo"], f"{valor(m['custo_por_checagem'])} por checagem" if m["custo_por_checagem"].todo else ""),
        _numero("Tempo", m["tempo_mediano"], _resumo_do_tempo(m["tempo_p95"], m["tempo_mediano"])),
        "</section>",
        _execucoes(numeros),
        '<div class="dois">',
        _conclusoes(numeros),
        _falhas(numeros),
        "</div>",
        '<div class="dois">',
        _etapas(numeros),
        _custos(numeros),
        "</div>",
        _todos(numeros),
    ]
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        '<meta name="robots" content="noindex"><title>Painel do Sentinela</title>'
        f"<style>{_ESTILO}</style></head><body><main>{''.join(partes)}</main></body></html>\n"
    )


def _resumo_do_tempo(p95: Medida, mediana: Medida) -> str:
    if p95.situacao == Situacao.MEDIDO:
        return f"ou menos, em metade dos casos. Em 95%, até {tempo(p95.valor)}"
    return f"ou menos, em metade dos {numero(mediana.todo)} casos" if mediana.todo else ""


def _execucoes(numeros: Numeros) -> str:
    series = (("Respondidas", "s1"), ("Sem checagem possível", "s2"), ("Falharam", "ruim"))
    dias = [
        (f"{d.dia:%d/%m}", [(nome, cor, v) for (nome, cor), v in zip(series, (d.respondidas, d.outras, d.falhas), strict=True)])
        for d in numeros.dias
    ]
    legenda = "".join(f'<li style="--cor:var(--{cor})">{nome}</li>' for nome, cor in series)
    tabela = _tabela(
        ("Dia", *(nome for nome, _ in series), "Custo"),
        ([dia, *(numero(v) for *_, v in partes), dinheiro(d.custo)] for (dia, partes), d in zip(dias, numeros.dias, strict=True)),
        4,
    )
    return (
        '<section class="carta"><h2>Mensagens processadas por dia</h2>'
        "<p>“Sem checagem possível” junta recusas, falta de fonte e pausa. Não são falhas.</p>"
        f'<ul class="legenda">{legenda}</ul>{_colunas(dias, numero)}<details><summary>Ver em tabela</summary>{tabela}</details></section>'
    )


def _conclusoes(numeros: Numeros) -> str:
    itens = [(ROTULOS[c], n) for c, n in numeros.conclusoes.items()]
    corpo = _barras(itens, "s1") if any(numeros.conclusoes.values()) else "<p>Nenhuma checagem no período.</p>"
    return f'<section class="carta"><h2>O que as checagens concluíram</h2><p>Primeira conclusão, antes de qualquer correção.</p>{corpo}</section>'


def _falhas(numeros: Numeros) -> str:
    itens = [(CAUSAS.get(c, c), n) for c, n in numeros.causas[:8]]
    corpo = _barras(itens, "ruim") if itens else "<p>Nenhuma falha no período.</p>"
    paradas = "".join(f"<li>{escape(CAUSAS.get(c, c))}: {numero(n)}</li>" for c, n in numeros.paradas)
    if paradas:
        corpo += f"<h2 style='margin-top:16px'>Paradas automáticas</h2><ul style='padding-left:18px'>{paradas}</ul>"
    return f'<section class="carta"><h2>Por que falhou</h2><p>Uma causa por execução.</p>{corpo}</section>'


def _etapas(numeros: Numeros) -> str:
    def t(ms: float | None) -> str:
        return "poucos casos" if ms is None else tempo(ms)

    linhas = [
        (ETAPAS[e.nome], numero(e.chamadas), numero(e.falharam), t(e.mediana), t(e.p95)) if e.chamadas else (ETAPAS[e.nome], "0", "0", "", "")
        for e in numeros.etapas
    ]
    return (
        '<section class="carta"><h2>Tempo de cada etapa</h2><p>Inclui as chamadas que falharam.</p>'
        f'{_tabela(("Etapa", "Chamadas", "Falharam", "Metade em até", "95% em até"), linhas, 4)}</section>'
    )


def _custos(numeros: Numeros) -> str:
    dias = [(f"{d.dia:%d/%m}", [("Custo", "s1", d.custo)]) for d in numeros.dias]
    corpo = _colunas(dias, dinheiro) if any(d.custo for d in numeros.dias) else "<p>Nenhum gasto no período.</p>"
    return f'<section class="carta"><h2>Custo por dia</h2><p>Só o que os fornecedores informaram.</p>{corpo}</section>'


def _todos(numeros: Numeros) -> str:
    linhas = []
    for medida in numeros.medidas.values():
        d = DEFINICOES[medida.id]
        mede = (f"{d.parte}, sobre {d.todo}" if d.todo else d.parte).replace("`", "")
        linhas.append((d.camada, d.nome, " ".join(filter(None, (f"{mede}.", medida.detalhe))), conta(medida), valor(medida)))
    return (
        '<section class="carta"><h2>Todos os números e a conta de cada um</h2>'
        f"<p>Definições na versão {VERSAO}. “Sem dados” não é zero: não houve caso para contar. "
        f"O banco ocupa {numero(numeros.bytes_do_banco / 1024)} KB.</p>"
        f'{_tabela(("Grupo", "Número", "O que mede", "Conta", "Valor"), linhas, 2)}</section>'
    )
