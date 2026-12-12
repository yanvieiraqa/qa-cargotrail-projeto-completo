"""Módulo Pagamento do frete (RN-PAG): 10 casos automatizados."""
import re

from playwright.sync_api import expect

import suporte as s


def abrir_pagamentos(page):
    s.entrar_como(page, "financeiro")
    s.menu(page, "pagamentos")
    expect(s.tid(page, "tabela-pagamentos")).to_be_visible()


def test_CT_PAG_01_liberar_pagamento_apos_entrega_comprovada_e_mdfe_encerrado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "MDF-e encerrado")
    abrir_pagamentos(page)
    s.situacao_pagamento(page, p["viagem_id"], "Pronto para pagar")
    s.tid(page, f"btn-pagar-{p['viagem_id']}").click()                    # a confirmação é aceita automaticamente
    s.situacao_pagamento(page, p["viagem_id"], "Pago")
    assert api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["status"] == "Concluído"


def test_CT_PAG_02_pagamento_sem_entrega_comprovada_e_bloqueado(page, api_admin, api_financeiro):
    p = s.pedido_teste(api_admin, "No ponto de entrega")
    abrir_pagamentos(page)
    expect(s.tid(page, f"btn-pagar-{p['viagem_id']}")).to_be_disabled()
    r = api_financeiro.post(f"/api/viagens/{p['viagem_id']}/pagamento")
    assert r.status_code == 409
    assert s.erro(r) == "Entrega não comprovada"


def test_CT_PAG_03_pagamento_com_mdfe_ainda_nao_encerrado_e_bloqueado(page, api_admin, api_financeiro):
    p = s.pedido_teste(api_admin, "Entregue")                              # entrega comprovada, MDF-e ainda autorizado
    abrir_pagamentos(page)
    expect(s.tid(page, f"btn-pagar-{p['viagem_id']}")).to_be_disabled()
    r = api_financeiro.post(f"/api/viagens/{p['viagem_id']}/pagamento")
    assert r.status_code == 409
    assert s.erro(r) == "MDF-e não encerrado"


def test_CT_PAG_04_valor_do_pagamento_e_igual_ao_frete_contratado(page, api_admin):
    p = s.pedido_teste(api_admin, "MDF-e encerrado", frete=3500)
    abrir_pagamentos(page)
    celulas = s.tid(page, f"pag-{p['viagem_id']}").locator("td")
    expect(celulas.nth(2)).to_have_text(s.reais("3.500,00"))               # frete
    expect(celulas.nth(3)).to_have_text(s.reais("0,00"))                   # desconto
    expect(celulas.nth(4)).to_have_text(s.reais("3.500,00"))               # valor a pagar


def test_CT_PAG_05_desconto_por_avaria_e_aplicado_ao_valor_do_pagamento(page, api_admin, api_financeiro):
    p = s.pedido_teste(api_admin, "MDF-e encerrado", frete=3500, divergencia="Avaria", desconto=200)
    abrir_pagamentos(page)
    celulas = s.tid(page, f"pag-{p['viagem_id']}").locator("td")
    expect(celulas.nth(2)).to_have_text(s.reais("3.500,00"))
    expect(celulas.nth(3)).to_have_text(s.reais("200,00"))
    expect(celulas.nth(4)).to_have_text(s.reais("3.300,00"))
    s.tid(page, f"btn-pagar-{p['viagem_id']}").click()
    s.situacao_pagamento(page, p["viagem_id"], "Pago")
    pagamento = api_financeiro.get(f"/api/viagens/{p['viagem_id']}/pagamento").json()
    assert pagamento["tentativas"][-1]["status"] == "Pago"
    assert pagamento["tentativas"][-1]["valor"] == 3300.0                  # valor enviado ao serviço simulado


def test_CT_PAG_07_pagamento_em_duplicidade_e_bloqueado(page, api_admin, api_financeiro):
    p = s.pedido_teste(api_admin, "Concluído")                             # viagem já paga
    abrir_pagamentos(page)
    s.situacao_pagamento(page, p["viagem_id"], "Pago")
    expect(s.tid(page, f"btn-pagar-{p['viagem_id']}")).to_be_disabled()
    r = api_financeiro.post(f"/api/viagens/{p['viagem_id']}/pagamento")
    assert r.status_code == 409
    assert s.erro(r) == "Viagem já paga"
    assert [h for h in s.historico(api_admin) if h["servico"] == "pagamento"] == []      # nenhuma nova cobrança


def test_CT_PAG_08_pagamento_recusado_pelo_servico_simulado_continua_pendente(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "MDF-e encerrado")
    s.programar_cenario(page, "pagamento", "rejeitar", escopo="proxima")
    abrir_pagamentos(page)
    s.tid(page, f"btn-pagar-{p['viagem_id']}").click()
    s.toast(page, "Pagamento recusado")
    s.situacao_pagamento(page, p["viagem_id"], "Pendente")
    assert api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["status"] != "Concluído"


def test_CT_PAG_09_repetir_pagamento_recusado_ate_ser_aprovado(page, api_admin, api_financeiro, api_operador):
    p = s.pedido_teste(api_admin, "MDF-e encerrado")
    vid = p["viagem_id"]
    s.programar_cenario_api(api_admin, "pagamento", "rejeitar")
    r = api_financeiro.post(f"/api/viagens/{vid}/pagamento")                # primeira tentativa: recusada
    assert r.status_code == 200 and r.json()["situacao"] == "Pendente"
    s.programar_cenario_api(api_admin, "pagamento", "autorizar")            # serviço de volta ao padrão (aprovar)

    abrir_pagamentos(page)
    s.situacao_pagamento(page, vid, "Pendente")
    expect(s.tid(page, f"btn-pagar-{vid}")).to_have_text("Tentar novamente")
    s.tid(page, f"btn-pagar-{vid}").click()
    s.situacao_pagamento(page, vid, "Pago")
    linha = s.tid(page, f"pag-{vid}")
    expect(linha).to_contain_text("2 tentativa(s)")
    linha.locator("summary").click()
    expect(linha).to_contain_text("Recusado")
    assert api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["status"] == "Concluído"


def test_CT_PAG_11_operador_nao_libera_pagamentos(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "MDF-e encerrado")
    s.entrar(page, "operador")
    expect(s.tid(page, "menu-pagamentos")).to_have_count(0)
    r = api_operador.post(f"/api/viagens/{p['viagem_id']}/pagamento")
    assert r.status_code == 403
    assert s.erro(r) == "Acesso negado"


def test_CT_PAG_14_pedido_muda_para_concluido_somente_depois_do_pagamento_aprovado(page, api_admin):
    p = s.pedido_teste(api_admin, "MDF-e encerrado")
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.status_pedido(page, "Em execução")
    s.sair(page)
    s.entrar(page, "financeiro")
    s.pagar(page, p["viagem_id"])
    s.situacao_pagamento(page, p["viagem_id"], "Pago")
    s.sair(page)
    s.entrar(page, "operador")
    s.abrir_pedido(page, p["pedido_id"])
    s.status_pedido(page, "Concluído")
