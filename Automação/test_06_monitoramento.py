"""Módulo Monitoramento da viagem (RN-MON): 5 casos automatizados."""
import re

from playwright.sync_api import expect

import suporte as s


def abrir_viagem(page, pedido_id):
    s.entrar(page, "operador")
    s.abrir_pedido(page, pedido_id)
    s.aba(page, "viagem")


def test_CT_MON_01_iniciar_viagem_com_mdfe_autorizado(page, api_admin):
    p = s.pedido_teste(api_admin, "MDF-e autorizado")                    # início automático desligado (padrão)
    abrir_viagem(page, p["pedido_id"])
    expect(s.tid(page, "estado-viagem")).to_have_text("Aguardando saída")
    s.tid(page, "btn-iniciar-viagem").click()
    expect(s.tid(page, "estado-viagem")).to_have_text("Em trânsito")
    s.aba(page, "historico")
    evento = s.tid(page, "linha-do-tempo-eventos").locator("li").filter(has_text="Viagem iniciada")
    expect(evento).to_contain_text("Operador")                           # nome de quem iniciou
    expect(evento).to_contain_text(re.compile(r"\d{2}/\d{2}/\d{4}"))    # data e hora


def test_CT_MON_02_iniciar_viagem_sem_mdfe_autorizado_e_bloqueado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CIOT gerado")
    abrir_viagem(page, p["pedido_id"])
    expect(s.tid(page, "btn-iniciar-viagem")).to_be_disabled()
    r = api_operador.post(f"/api/viagens/{p['viagem_id']}/iniciar")
    assert r.status_code == 409
    assert s.erro(r) == "MDF-e autorizado é obrigatório"
    expect(s.tid(page, "estado-viagem")).to_have_text("Aguardando saída")


def test_CT_MON_03_viagem_passa_sozinha_de_em_transito_para_no_ponto_de_entrega(page, api_admin):
    p = s.pedido_teste(api_admin, "MDF-e autorizado")
    s.configurar_viagem(api_admin, tempo_transito_s=20)
    abrir_viagem(page, p["pedido_id"])
    s.tid(page, "btn-iniciar-viagem").click()
    expect(s.tid(page, "estado-viagem")).to_have_text("Em trânsito")
    # sem clicar em nada: a tela se atualiza sozinha perto dos 20 segundos
    expect(s.tid(page, "estado-viagem")).to_have_text("No ponto de entrega", timeout=60_000)
    s.aba(page, "historico")
    evento = s.tid(page, "linha-do-tempo-eventos").locator("li").filter(has_text="Chegada ao ponto de entrega")
    expect(evento).to_contain_text("Sistema")                            # origem da mudança


def test_CT_MON_04_estados_da_viagem_nao_podem_ser_pulados(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "MDF-e autorizado")
    s.entrar(page, "operador")
    for estado in ("No ponto de entrega", "Entregue"):
        r = api_operador.patch(f"/api/viagens/{p['viagem_id']}/estado", {"estado": estado})
        assert r.status_code == 409
        assert s.erro(r) == "Transição de estado inválida"
    s.abrir_pedido(page, p["pedido_id"])
    s.aba(page, "viagem")
    expect(s.tid(page, "estado-viagem")).to_have_text("Aguardando saída")


def test_CT_MON_05_viagem_so_vira_entregue_com_o_comprovante_confirmado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "No ponto de entrega")
    abrir_viagem(page, p["pedido_id"])
    expect(page.get_by_role("button", name=re.compile("entregue", re.I))).to_have_count(0)   # não há atalho para "Entregue"
    r = api_operador.patch(f"/api/viagens/{p['viagem_id']}/estado", {"estado": "Entregue"})
    assert r.status_code == 409
    expect(s.tid(page, "estado-viagem")).to_have_text("No ponto de entrega")
