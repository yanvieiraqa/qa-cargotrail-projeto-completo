"""Módulo Contratação (RN-CON): 11 casos automatizados.

Piso mínimo (600 km): Van R$ 1.320,00 | Truck R$ 2.400,00 | Carreta R$ 3.120,00.
"""
import re

from playwright.sync_api import expect

import suporte as s

TRA_01 = "TransMinas"
MOT_01, MOT_02, MOT_04 = "João da Silva", "Pedro Henrique", "Marcos Vieira"
VEI_01, VEI_03, VEI_04 = "ABC1D23", "CDE3456", "DEF4G56"


def abrir_pedido_para_contratar(page, api_admin, **opcoes):
    p = s.pedido_teste(api_admin, "Aguardando contratação", **opcoes)
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    return p


def test_CT_CON_01_contratar_com_todos_os_dados_validos(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin)
    s.contratar(page, TRA_01, MOT_01, VEI_01, 3500)
    s.toast(page, "Contratação confirmada.")
    s.status_pedido(page, "Contratado")
    expect(page.locator("h2").filter(has_text=re.compile(r"Viagem VIA-\d{4}"))).to_be_visible()
    expect(s.tid(page, "frete-valor")).to_have_text(s.reais("3.500,00"))


def test_CT_CON_02_transportadora_inativa_nao_pode_ser_contratada(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin)
    s.aba(page, "contratacao")
    opcao = page.locator("#form-contratar select[name=transportadora_id] option", has_text="Planalto")   # TRA-04
    expect(opcao).to_be_disabled()
    expect(opcao).to_have_text(re.compile(r"inativa", re.I))
    s.status_pedido(page, "Aguardando contratação")


def test_CT_CON_03_transportadora_com_rntrc_vencido_nao_pode_ser_contratada(page, api_admin, api_operador):
    p = abrir_pedido_para_contratar(page, api_admin)
    s.aba(page, "contratacao")
    opcao = page.locator("#form-contratar select[name=transportadora_id] option", has_text="Rota Norte")   # TRA-02
    expect(opcao).to_be_disabled()
    # tentativa pela API
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/contratar", {"transportadora_id": 2, "motorista_id": 1, "veiculo_id": 1, "frete": 3500})
    assert r.status_code == 409
    assert s.erro(r) == "RNTRC vencido"
    assert api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["status"] == "Aguardando contratação"


def test_CT_CON_07_categoria_da_cnh_incompativel_com_o_veiculo(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin)
    s.contratar(page, TRA_01, MOT_02, VEI_01, 3500)                  # MOT-02 tem CNH B; a carreta exige E
    expect(s.erro_contratacao(page)).to_have_text("Categoria da CNH incompatível com o veículo")
    s.status_pedido(page, "Aguardando contratação")


def test_CT_CON_08_peso_acima_da_capacidade_do_veiculo(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin)                    # 20.000 kg
    s.contratar(page, TRA_01, MOT_01, VEI_03, 5000)                  # Truck de 14.000 kg
    expect(s.erro_contratacao(page)).to_have_text("Peso acima da capacidade do veículo")
    s.status_pedido(page, "Aguardando contratação")


def test_CT_CON_09_peso_exatamente_igual_a_capacidade_do_veiculo(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin, peso_kg=14000)
    s.contratar(page, TRA_01, MOT_01, VEI_03, 2500)                  # piso do Truck: R$ 2.400,00
    s.toast(page, "Contratação confirmada.")
    s.status_pedido(page, "Contratado")


def test_CT_CON_10_frete_abaixo_do_piso_e_bloqueado_com_mensagem_clara(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin)
    s.contratar(page, TRA_01, MOT_01, VEI_01, 3000)
    expect(s.erro_contratacao(page)).to_contain_text("piso mínimo")
    expect(s.erro_contratacao(page)).to_contain_text("3.120,00")
    s.status_pedido(page, "Aguardando contratação")


def test_CT_CON_11_frete_exatamente_igual_ao_piso_minimo(page, api_admin):
    abrir_pedido_para_contratar(page, api_admin)
    s.contratar(page, TRA_01, MOT_01, VEI_01, 3120)
    s.toast(page, "Contratação confirmada.")
    s.status_pedido(page, "Contratado")


def test_CT_CON_14_motorista_ja_esta_em_outra_viagem_ativa(page, api_admin, api_operador):
    primeiro = s.pedido_teste(api_admin, "Aguardando contratação")["pedido_id"]
    s.contratar_api(api_operador, primeiro, transportadora_id=1, motorista_id=1, veiculo_id=1)      # MOT-01 + VEI-01 ocupados
    p = abrir_pedido_para_contratar(page, api_admin)
    s.contratar(page, TRA_01, MOT_01, VEI_04, 3500)                  # VEI-04 está livre
    expect(s.erro_contratacao(page)).to_have_text("Motorista em viagem ativa")
    s.status_pedido(page, "Aguardando contratação")


def test_CT_CON_15_veiculo_ja_esta_em_outra_viagem_ativa(page, api_admin, api_operador):
    primeiro = s.pedido_teste(api_admin, "Aguardando contratação")["pedido_id"]
    s.contratar_api(api_operador, primeiro, transportadora_id=1, motorista_id=1, veiculo_id=1)      # MOT-01 + VEI-01 ocupados
    abrir_pedido_para_contratar(page, api_admin)
    s.contratar(page, TRA_01, MOT_04, VEI_01, 3500)                  # MOT-04 está livre
    expect(s.erro_contratacao(page)).to_have_text("Veículo em viagem ativa")
    s.status_pedido(page, "Aguardando contratação")


def test_CT_CON_18_alterar_frete_depois_da_emissao_do_cte_e_bloqueado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CT-e autorizado")
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.aba(page, "contratacao")
    expect(s.tid(page, "btn-alterar-frete")).to_be_disabled()
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/frete", {"frete": 3600})
    assert r.status_code == 409
    assert s.erro(r) == "Frete não pode ser alterado após o CT-e"
    expect(s.tid(page, "frete-valor")).to_have_text(s.reais("3.500,00"))
