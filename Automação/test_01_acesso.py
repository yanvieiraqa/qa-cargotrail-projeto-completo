"""Módulo Acesso (RN-ACE): 6 casos automatizados."""
import re

from playwright.sync_api import expect

import suporte as s

MSG_GENERICA = "E-mail ou senha inválidos"


def test_CT_ACE_01_login_com_credenciais_validas(page):
    s.abrir_login(page)
    s.preencher_login(page, s.EMAILS["admin"], s.SENHA)
    expect(s.tid(page, "usuario-nome")).to_have_text("Administrador")
    expect(s.tid(page, "usuario-perfil")).to_have_text("Administrador")
    for item in ("painel", "cadastros", "usuários", "pedidos", "simulador"):   # menu completo
        expect(s.tid(page, f"menu-{item}")).to_be_visible()


def test_CT_ACE_02_login_com_senha_incorreta(page):
    s.abrir_login(page)
    s.preencher_login(page, s.EMAILS["operador"], "Errada@999")
    expect(s.tid(page, "erro-login")).to_have_text(MSG_GENERICA)
    expect(s.tid(page, "login-submit")).to_be_visible()      # continua na tela de login
    expect(s.tid(page, "usuario-perfil")).to_have_count(0)


def test_CT_ACE_03_email_inexistente_mostra_mesma_mensagem_generica(page):
    s.abrir_login(page)
    s.preencher_login(page, s.EMAILS["operador"], "Errada@999")
    expect(s.tid(page, "erro-login")).to_have_text(MSG_GENERICA)
    mensagem_senha_errada = s.tid(page, "erro-login").inner_text()

    s.abrir_login(page)
    s.preencher_login(page, "ninguem@cargotrail.test", s.SENHA)
    expect(s.tid(page, "erro-login")).to_have_text(MSG_GENERICA)
    assert s.tid(page, "erro-login").inner_text() == mensagem_senha_errada     # exatamente a mesma mensagem


def test_CT_ACE_05_bloqueio_da_conta_apos_5_tentativas(page):
    s.abrir_login(page)
    for _ in range(4):
        s.preencher_login(page, s.EMAILS["operador"], "Errada@999")
        expect(s.tid(page, "erro-login")).to_have_text(MSG_GENERICA)
    s.preencher_login(page, s.EMAILS["operador"], "Errada@999")                  # 5ª tentativa
    expect(s.tid(page, "erro-login")).to_contain_text("Conta bloqueada")
    s.preencher_login(page, s.EMAILS["operador"], s.SENHA)                        # senha correta também é recusada
    expect(s.tid(page, "erro-login")).to_contain_text("Conta bloqueada")
    expect(s.tid(page, "usuario-perfil")).to_have_count(0)


def test_CT_ACE_07_operador_nao_acessa_cadastros_nem_simulador(page, api_operador):
    s.entrar(page, "operador")
    expect(s.tid(page, "menu-cadastros")).to_have_count(0)
    expect(s.tid(page, "menu-simulador")).to_have_count(0)
    for caminho in ("#/cadastros/transportadoras", "#/simulador"):
        s.ir_para(page, caminho)
        expect(s.tid(page, "acesso-negado")).to_have_text("Seu perfil não tem acesso a esta área.")
    r = api_operador.post("/api/transportadoras", {"razao_social": "Teste Ltda", "cnpj": "56.789.012/0001-00"})
    assert r.status_code == 403


def test_CT_ACE_08_financeiro_acessa_somente_o_pagamento(page):
    s.entrar(page, "financeiro")
    expect(s.tid(page, "menu").locator("a")).to_have_count(2)                     # só Painel e Pagamentos
    expect(s.tid(page, "menu-painel")).to_be_visible()
    expect(s.tid(page, "menu-pagamentos")).to_be_visible()
    for caminho in ("#/pedidos", "#/pedidos/1"):
        s.ir_para(page, caminho)
        expect(s.tid(page, "acesso-negado")).to_be_visible()
    s.menu(page, "pagamentos")
    expect(s.tid(page, "tabela-pagamentos")).to_be_visible()
