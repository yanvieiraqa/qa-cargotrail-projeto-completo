"""Módulo Comprovação de entrega (RN-COM): 4 casos automatizados."""
import re

from playwright.sync_api import expect

import suporte as s


def abrir_viagem(page, pedido_id):
    s.entrar(page, "operador")
    s.abrir_pedido(page, pedido_id)
    s.aba(page, "viagem")


def test_CT_COM_01_confirmar_entrega_com_todos_os_dados(page, api_admin):
    p = s.pedido_teste(api_admin, "No ponto de entrega")
    abrir_viagem(page, p["pedido_id"])
    s.confirmar_entrega(page, nome="Marcos Almeida", cpf="529.982.247-25")
    expect(s.tid(page, "estado-viagem")).to_have_text("Entregue")
    comprovante = s.tid(page, "comprovante")
    expect(comprovante).to_contain_text("Marcos Almeida")
    expect(comprovante).to_contain_text("529.982.247-25")
    expect(comprovante).to_contain_text(re.compile(r"\d{2}/\d{2}/\d{4}"))     # data e hora automáticas


def test_CT_COM_04_entrega_com_avaria_exige_descricao(page, api_admin):
    p = s.pedido_teste(api_admin, "No ponto de entrega")
    abrir_viagem(page, p["pedido_id"])
    s.confirmar_entrega(page, divergencia="Avaria", descricao="", desconto="200,00")
    expect(s.tid(page, "janela-entrega").get_by_test_id("erro-descricao")).to_have_text("Descreva a divergência")
    expect(s.tid(page, "janela-entrega")).to_be_visible()                      # a confirmação foi recusada
    s.tid(page, "janela-entrega").get_by_test_id("janela-cancelar").click()
    expect(s.tid(page, "estado-viagem")).to_have_text("No ponto de entrega")


def test_CT_COM_07_comprovante_confirmado_nao_pode_ser_editado_nem_excluido(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "Entregue")
    abrir_viagem(page, p["pedido_id"])
    comprovante = s.tid(page, "comprovante")
    expect(comprovante).to_be_visible()
    expect(comprovante.get_by_role("button")).to_have_count(0)                 # sem botões de editar ou excluir
    vid = p["viagem_id"]
    antes = api_operador.get(f"/api/viagens/{vid}/comprovante").json()
    r_put = api_operador.put(f"/api/viagens/{vid}/comprovante", {"recebedor_nome": "Outra Pessoa"})
    r_del = api_operador.delete(f"/api/viagens/{vid}/comprovante")
    assert r_put.status_code in (404, 405, 409)
    assert r_del.status_code in (404, 405, 409)
    assert api_operador.get(f"/api/viagens/{vid}/comprovante").json() == antes   # o comprovante continua igual
    expect(comprovante).to_contain_text(antes["recebedor_nome"])


def test_CT_COM_08_comprovacao_so_com_a_viagem_no_ponto_de_entrega(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "Em trânsito", sem_avanco_automatico=True)
    abrir_viagem(page, p["pedido_id"])
    expect(s.tid(page, "btn-confirmar-entrega")).to_be_disabled()
    r = api_operador.post(f"/api/viagens/{p['viagem_id']}/comprovante",
                          {"recebedor_nome": "Marcos Almeida", "recebedor_cpf": "529.982.247-25", "divergencia": "Nenhuma"})
    assert r.status_code == 409
    assert s.erro(r) == "Viagem fora do ponto de entrega"
    expect(s.tid(page, "estado-viagem")).to_have_text("Em trânsito")
