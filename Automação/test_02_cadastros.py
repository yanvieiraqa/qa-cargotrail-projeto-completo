"""Módulo Cadastros (RN-CAD): 3 casos automatizados."""
import re

from playwright.sync_api import expect

import suporte as s


def test_CT_CAD_06_cadastrar_transportadora_com_rntrc_valido(page):
    s.entrar(page, "admin")
    s.menu(page, "cadastros")
    s.tid(page, "aba-transportadoras").click()
    s.tid(page, "btn-novo").click()
    j = s.tid(page, "janela-cadastro")
    j.get_by_test_id("campo-razao_social").fill("Delta Cargas Ltda")
    j.get_by_test_id("campo-cnpj").fill("56.789.012/0001-00")
    j.get_by_test_id("campo-rntrc").fill("12345678")
    j.get_by_test_id("campo-rntrc_validade").fill(s.amanha_mais(365))
    # o sistema também exige estes três campos (não constam nos dados do caso)
    j.get_by_test_id("campo-email").fill("contato@delta.test")
    j.get_by_test_id("campo-telefone").fill("(11) 4000-0000")
    j.get_by_test_id("campo-cep").fill("01310-100")
    j.get_by_test_id("janela-ok").click()
    s.toast(page, "Cadastro criado.")
    linha = page.locator('[data-testid="tabela-transportadoras"] tbody tr').filter(has_text="Delta Cargas Ltda")
    expect(linha).to_contain_text("Ativo")
    expect(linha).to_contain_text("12345678")
    expect(linha).not_to_contain_text("vencido")


def test_CT_CAD_08_transportadora_com_rntrc_vencido_fica_bloqueada_para_contratacao(page, api_admin):
    p = s.pedido_teste(api_admin, "Aguardando contratação")
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.aba(page, "contratacao")
    opcao = page.locator('#form-contratar select[name=transportadora_id] option', has_text="Rota Norte")   # TRA-02
    expect(opcao).to_be_disabled()
    expect(opcao).to_have_text(re.compile(r"bloqueada.*RNTRC vencido", re.I))


def test_CT_CAD_22_inativar_cadastro_em_viagem_ativa_e_bloqueado(page, api_admin):
    p = s.pedido_teste(api_admin, "Em trânsito", sem_avanco_automatico=True)
    s.entrar(page, "admin")
    s.menu(page, "cadastros")
    alvos = [("motoristas", p["motorista_id"]), ("veiculos", p["veiculo_id"]), ("transportadoras", p["transportadora_id"])]
    for aba, rid in alvos:
        s.tid(page, f"aba-{aba}").click()
        with page.expect_response(re.compile(r"/api/\w+/\d+/inativar$")) as resposta:
            s.tid(page, f"btn-inativar-{rid}").click()
        assert resposta.value.status == 409
        assert resposta.value.json()["erro"] == "Cadastro em viagem ativa"
        s.toast(page, "Cadastro em viagem ativa")
