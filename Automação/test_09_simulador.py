"""Módulo Painel do simulador (RN-SIM): 1 caso automatizado."""
from playwright.sync_api import expect

import suporte as s


def test_CT_SIM_01_programar_a_sefaz_para_rejeitar_com_o_codigo_escolhido(page, api_admin):
    p = s.pedido_teste(api_admin, "Contratado")
    # Administrador: menu Simulador > seção SEFAZ > Rejeitar, código 204, "Todas as chamadas", Aplicar
    s.programar_cenario(page, "sefaz", "rejeitar", codigo="204", escopo="todas")
    expect(s.tid(page, "cenario-atual-sefaz")).to_contain_text("204")
    # Operador emite o CT-e do pedido de teste
    s.entrar_como(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.aba(page, "documentos")
    s.tid(page, "btn-emitir-cte").click()
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Rejeitado")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("204")
