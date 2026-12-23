"""Nenhum teste fala com a internet: só o próprio computador é alcançável."""

import socket

import pytest

from pecas import Mundo


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch):
    conectar = socket.socket.connect

    def so_local(self, endereco):
        if self.family in (socket.AF_INET, socket.AF_INET6) and endereco[0] != "127.0.0.1":
            raise AssertionError(f"teste tentou sair para {endereco[0]}")
        return conectar(self, endereco)

    def sem_dns(host, *resto, **nomeados):
        if host not in ("127.0.0.1", "localhost"):
            raise AssertionError(f"teste tentou resolver {host}")
        return resolver(host, *resto, **nomeados)

    resolver = socket.getaddrinfo
    monkeypatch.setattr(socket.socket, "connect", so_local)
    monkeypatch.setattr(socket, "getaddrinfo", sem_dns)


@pytest.fixture
def mundo(tmp_path):
    m = Mundo(tmp_path)
    yield m
    m.fechar()
