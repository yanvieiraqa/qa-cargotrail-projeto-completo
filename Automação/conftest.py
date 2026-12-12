"""Configuração comum da automação do CargoTrail (Playwright + pytest).

Antes de CADA teste o sistema volta ao padrão (carga de dados, cenários do simulador e histórico),
usando a mesma API do botão "Restaurar padrão" do painel do simulador. Assim os testes não dependem
uns dos outros, como pede o documento de Casos de Teste.
"""
import pytest

from suporte import BASE, Api


@pytest.fixture(scope="session")
def base_url():
    return BASE


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "locale": "pt-BR", "viewport": {"width": 1366, "height": 768}}


@pytest.fixture(autouse=True)
def api_admin():
    """Sessão de API do Administrador, já com o sistema restaurado ao padrão."""
    api = Api("admin")
    r = api.post("/api/simulador/restaurar")
    assert r.status_code == 200, f"Não foi possível restaurar o padrão: {r.status_code} {r.text}"
    return api


@pytest.fixture
def api_operador(api_admin):
    return Api("operador")


@pytest.fixture
def api_financeiro(api_admin):
    return Api("financeiro")


@pytest.fixture(autouse=True)
def preparar_pagina(page):
    # confirm() do sistema (inativar, encerrar MDF-e, pagar, restaurar): aceita automaticamente
    page.on("dialog", lambda d: d.accept())
    page.set_default_timeout(15_000)
