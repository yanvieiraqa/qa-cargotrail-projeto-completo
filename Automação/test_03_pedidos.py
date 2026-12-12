"""Módulo Pedido e carga (RN-PED): 3 casos automatizados."""
import re

from playwright.sync_api import expect

import suporte as s


def test_CT_PED_07_vincular_nfe_valida_ao_pedido(page, api_admin):
    p = s.pedido_teste(api_admin, "Rascunho")                      # Rascunho sem NF-e
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.tid(page, "input-nfe").fill(s.NFE[1])
    s.tid(page, "btn-vincular-nfe").click()
    s.toast(page, "NF-e vinculada.")
    expect(s.tid(page, "nfe-chave")).to_have_text(s.NFE[1])


def test_CT_PED_10_nfe_ja_vinculada_a_outro_pedido_ativo(page, api_admin, api_operador):
    # P-A: pedido ativo com a NFE-01 já vinculada
    r = api_operador.post("/api/pedidos", {"embarcador_id": 1, "origem": "São Paulo/SP", "destino": "Belo Horizonte/MG", "distancia_km": 600,
                                            "produto": "Bebidas", "peso_kg": 20000, "valor_carga": 150000, "nfe_chave": s.NFE[1]})
    assert r.status_code == 201, r.text
    pedido_a = r.json()["id"]
    # P-B: pedido em Rascunho
    pedido_b = s.pedido_teste(api_admin, "Rascunho")["pedido_id"]

    s.entrar(page, "operador")
    s.abrir_pedido(page, pedido_b)
    s.tid(page, "input-nfe").fill(s.NFE[1])
    s.tid(page, "btn-vincular-nfe").click()
    expect(s.tid(page, "erro-nfe")).to_have_text(re.compile(rf"NF-e já vinculada ao pedido {pedido_a}$"))
    expect(s.tid(page, "nfe-chave")).to_have_text("—")


def test_CT_PED_15_cancelar_pedido_com_cte_autorizado_e_bloqueado(page, api_admin):
    p = s.pedido_teste(api_admin, "CT-e autorizado")
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.tid(page, "btn-cancelar-pedido").click()
    s.toast(page, "Cancele o CT-e antes de cancelar o pedido")
    s.status_pedido(page, "Contratado")                             # o status não muda
