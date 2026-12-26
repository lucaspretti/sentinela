"""Limites e configuração."""

from __future__ import annotations

from dataclasses import dataclass, field

from .segredos import Segredo

FUSO = "America/Sao_Paulo"  # os dias de todas as contas são os daqui

@dataclass(frozen=True)
class Limites:
    """Pontos de partida, não números medidos.

    Buscas, páginas e tokens vêm de docs/arquitetura.md. O teto diário começa em zero de
    propósito: sem um valor autorizado, a primeira chamada paga para o sistema.
    """

    teto_diario: int = 0  # microdólares
    pedidos_por_pessoa_por_dia: int = 10
    caracteres_por_mensagem: int = 4_000
    idade_maxima_horas: int = 24
    links_por_mensagem: int = 2
    caracteres_por_link: int = 8_000
    alegacoes_por_mensagem: int = 3
    buscas_por_alegacao: int = 4
    paginas_por_alegacao: int = 8  # as que servem: abriram, têm assunto e não são posteriores
    paginas_da_segunda_busca: int = 4  # a mais, e só se o modelo leu as primeiras e pediu outra busca
    enderecos_sem_uso: int = 4  # os que não servem e não gastam vaga; depois deles, para
    tokens_por_alegacao: int = 40_000
    tokens_de_evidencia: int = 10_300  # estimados; três leituras cabem no limite de cima
    alegacoes_ao_mesmo_tempo: int = 3  # com 1, uma depois da outra (#102)
    paginas_ao_mesmo_tempo: int = 6  # de sites diferentes; com 1, uma de cada vez (#99)
    segundos_por_mensagem: int = 180
    segundos_para_concluir: int = 45  # dos 180: a hora de parar de procurar e concluir com o que já foi lido (#99)
    bytes_por_pagina: int = 2_000_000
    segundos_por_pagina: int = 15
    segundos_para_conectar: int = 5  # dentro do prazo da página; 234 sites atenderam em até 1,8 segundo (#83)
    redirecionamentos: int = 5
    bytes_por_pdf: int = 20_000_000
    segundos_por_pdf: int = 30
    megabytes_por_pdf: int = 512  # memória do processo que lê, não tamanho do arquivo
    paginas_por_pdf: int = 1_000
    letras_por_pdf: int = 3_000_000


@dataclass(frozen=True)
class Config:
    # "fornecedor/modelo@versão" que já passou pelos testes. Outra versão para o sistema.
    versoes_aprovadas: frozenset[str]
    limites: Limites = field(default_factory=Limites)
    # As chaves do próprio projeto, para barrar qualquer texto que contenha uma delas.
    segredos: tuple[Segredo, ...] = ()
    fuso: str = FUSO
