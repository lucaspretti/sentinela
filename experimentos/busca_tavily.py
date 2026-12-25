"""Busca no índice do Tavily. Só para experiência (#69), com a conta grátis do operador, até a associação ter a dela.

Só pesquisa no que o Tavily já guardou, como quem usa um buscador. Não pede que ele abra endereço: site que recusou o nosso
programa fica recusado, e mandar outro entrar no lugar seria contornar.

A chave mora no cofre da máquina. É lida na hora, por este programa, e não vai para variável de ambiente, porque os outros
programas que o experimento chama herdariam. A consulta sai daqui: só texto público.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from medir import BLOQUEADOS

from sentinela.enderecos import EnderecoRecusado, analisar
from sentinela.filtro import filtrar, tem_dado_pessoal
from sentinela.segredos import Segredo

COFRE = ("life-secret", "get", "SAPIX_TAVILY_API_KEY")  # quando a associação tiver conta, muda só aqui
CASA = "api.tavily.com"
RESERVA = 200  # créditos do mês que ficam para o outro uso da mesma conta
CREDITOS_POR_BUSCA = 1  # `basic`; `advanced` custa 2 e não é usada


class BuscaFalhou(Exception):
    """`motivo` é um código nosso. Nunca leva a resposta do serviço nem a do cofre."""


def ler_chave() -> Segredo:
    try:
        saida = subprocess.run(COFRE, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20, check=False)
        valor = saida.stdout.strip() if saida.returncode == 0 else ""
        return Segredo(valor)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        raise BuscaFalhou("sem_chave") from None


def _serve(url: object) -> bool:
    try:
        if not isinstance(url, str) or analisar(url).esquema != "https" or BLOQUEADOS.search(url):
            return False
    except EnderecoRecusado:
        return False
    return not tem_dado_pessoal(re.sub(r"0{6,}", "", unquote(url)))  # o Reclame Aqui numera assuntos com uma fila de zeros


def _limpar(a: dict) -> dict:
    """Quem reclama às vezes deixa telefone ou CPF na página. Sai antes de ir para o disco ou para o modelo."""
    return {"url": a.get("url")} | {campo: filtrar(str(a.get(campo) or "")).texto for campo in ("title", "content")}


@dataclass(frozen=True)
class Achado:
    url: str
    titulo: str = field(repr=False)
    texto: str = field(repr=False)  # até três pedaços de uns 500 caracteres, copiados da página


@dataclass
class BuscaTavily:
    guardadas: Path | None = None  # pasta com as buscas já feitas: repetir uma não gasta crédito nem pede a chave
    chave: Segredo | None = None
    prazo: int = 30
    gastos: int = 0
    restam: int | None = None  # no mês, já sem a reserva
    _tranca: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def buscar(self, consulta: str, *, fora: tuple[str, ...] = (), so_em: tuple[str, ...] = (), quantos: int = 10) -> list[Achado]:
        achados = self._pesquisar(consulta, fora, so_em, quantos, inteiro=False)
        return [Achado(a["url"], a["title"], a["content"]) for a in achados]

    def pagina_guardada(self, consulta: str, endereco: str) -> str:
        """O texto inteiro que o índice tem de uma página, se ela aparecer na busca."""
        for a in self._pesquisar(consulta, (), (endereco.split("/")[2],), 10, inteiro=True):
            if a["url"].startswith(endereco):
                return a.get("raw_content") or ""
        raise BuscaFalhou("pagina_fora_do_indice")

    def _pesquisar(self, consulta: str, fora: tuple[str, ...], so_em: tuple[str, ...], quantos: int, *, inteiro: bool) -> list[dict]:
        pedido = {
            "query": consulta,
            "search_depth": "basic",
            "auto_parameters": False,  # senão o serviço pode trocar para a busca que custa o dobro
            "include_answer": False,  # resumo de outro modelo não é fonte
            "include_raw_content": inteiro,
            "max_results": quantos,
            "exclude_domains": list(fora),
            "include_domains": list(so_em),
        }
        # A página inteira não é guardada: a única que se pede assim traz CPF.
        guardada = self.guardadas / f"{hashlib.sha256(json.dumps(pedido).encode()).hexdigest()[:24]}.json" if self.guardadas and not inteiro else None
        if guardada and guardada.exists():
            lista = json.loads(guardada.read_text(encoding="utf-8"))
        else:
            lista = [a if inteiro else _limpar(a) for a in self._pagar(pedido) if isinstance(a, dict)]
            if guardada:
                guardada.parent.mkdir(parents=True, exist_ok=True)
                guardada.write_text(json.dumps(lista, ensure_ascii=False), encoding="utf-8")
        return [a for a in lista if _serve(a.get("url"))]

    def _pagar(self, pedido: dict) -> list:
        with self._tranca:
            if self.restam is None:
                self.restam = self._saldo() - RESERVA - self._recentes()
            if self.restam < CREDITOS_POR_BUSCA:
                raise BuscaFalhou("cota_reservada")
            self.restam -= CREDITOS_POR_BUSCA
            self.gastos += CREDITOS_POR_BUSCA
        lista = self._pedir("POST", "/search", pedido).get("results")
        if not isinstance(lista, list):
            raise BuscaFalhou("formato_invalido")
        return lista

    def _saldo(self) -> int:
        conta = self._pedir("GET", "/usage").get("account")
        try:
            return int(conta["plan_limit"]) - int(conta["plan_usage"])
        except (TypeError, KeyError, ValueError):
            raise BuscaFalhou("saldo_desconhecido") from None

    def _recentes(self) -> int:
        """O saldo do Tavily demora a contar o que acabou de ser gasto: 70 buscas depois, era o mesmo. Desconta as guardadas há menos de um dia."""
        ontem = time.time() - 86_400
        return sum(a.stat().st_mtime > ontem for a in self.guardadas.glob("*.json")) if self.guardadas else 0

    def _pedir(self, metodo: str, caminho: str, corpo: dict | None = None) -> dict:
        self.chave = self.chave or ler_chave()
        conexao = http.client.HTTPSConnection(CASA, timeout=self.prazo)  # não segue redirecionamento: a chave só vai para lá
        cabecalhos = {"Authorization": f"Bearer {self.chave.revelar()}", "Content-Type": "application/json"}
        try:
            conexao.request(metodo, caminho, json.dumps(corpo) if corpo is not None else None, cabecalhos)
            resposta = conexao.getresponse()
            lido = resposta.read()
            if resposta.status != 200:
                raise BuscaFalhou(f"http_{resposta.status}")
            conteudo = json.loads(lido)
        except (OSError, http.client.HTTPException, ValueError) as erro:
            raise BuscaFalhou(f"sem_resposta:{type(erro).__name__}") from None
        finally:
            conexao.close()
        if not isinstance(conteudo, dict):
            raise BuscaFalhou("formato_invalido")
        return conteudo
