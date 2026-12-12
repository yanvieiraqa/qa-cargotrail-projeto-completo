"""Módulo Execução: CT-e, CIOT e MDF-e (RN-EXE): 25 casos automatizados.

Pedidos em cada estado são criados pelo painel do simulador (mesma API do botão "Preparar pedido de teste").
Os casos "Pela API" usam o token do Operador.
"""
import re

from playwright.sync_api import expect

import suporte as s


def abrir_documentos(page, pedido_id, perfil="operador"):
    s.entrar_como(page, perfil)
    s.abrir_pedido(page, pedido_id)
    s.aba(page, "documentos")


def test_CT_EXE_01_emitir_cte_e_receber_autorizacao_da_sefaz(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "Contratado")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    doc = api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["documentos"][0]
    assert re.fullmatch(r"\d{44}", doc["chave"])
    assert doc["protocolo"]
    expect(linha).to_contain_text(doc["chave"])
    expect(linha).to_contain_text(doc["protocolo"])
    assert any(h["servico"] == "sefaz" and h["tipo"] == "CT-e" and h["resultado"] == "autorizado" for h in s.historico(api_admin))


def test_CT_EXE_02_cte_nao_pode_ser_emitido_sem_pedido_contratado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "Aguardando contratação")
    abrir_documentos(page, p["pedido_id"])
    expect(s.tid(page, "btn-emitir-cte")).to_be_disabled()
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/cte")
    assert r.status_code == 409
    assert s.erro(r) == "Pedido não contratado"


def test_CT_EXE_04_cte_rejeitado_mostra_codigo_e_motivo(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "Contratado")
    s.programar_cenario(page, "sefaz", "rejeitar", codigo="225", escopo="proxima")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Rejeitado")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("225")
    doc = api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["documentos"][0]
    assert doc["rejeicao_codigo"] == "225" and doc["rejeicao_motivo"]
    assert doc["protocolo"] is None                                   # nenhum protocolo gerado


def test_CT_EXE_05_corrigir_e_reenviar_um_cte_rejeitado(page, api_admin):
    p = s.pedido_teste(api_admin, "CT-e rejeitado")
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Rejeitado")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("225")
    s.botao_doc(linha, "reenviar").click()
    j = s.tid(page, "janela-reenvio")
    j.get_by_test_id("campo-correcao").fill("Esquema XML corrigido e dados conferidos")
    j.get_by_test_id("janela-ok").click()
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    expect(linha).to_contain_text("Correção: Esquema XML corrigido e dados conferidos")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_have_count(0)
    s.aba(page, "historico")
    expect(s.tid(page, "linha-do-tempo-eventos")).to_contain_text("CT-e autorizado")


def test_CT_EXE_06_sefaz_rejeita_por_duplicidade(page, api_admin):
    p = s.pedido_teste(api_admin, "Contratado")
    s.programar_cenario(page, "sefaz", "rejeitar", codigo="204", escopo="proxima")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Rejeitado")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("204")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("Duplicidade")
    expect(s.linhas_doc(page, "CT-e")).to_have_count(1)               # não existe mais de um CT-e para o pedido


def test_CT_EXE_07_segunda_emissao_de_cte_para_o_mesmo_pedido_e_bloqueada(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CT-e autorizado")
    abrir_documentos(page, p["pedido_id"])
    expect(s.tid(page, "btn-emitir-cte")).to_be_disabled()
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/cte")
    assert r.status_code == 409
    assert s.erro(r) == "Já existe CT-e ativo"
    assert [h for h in s.historico(api_admin) if h["servico"] == "sefaz"] == []      # o simulador não recebeu nova requisição


def test_CT_EXE_08_sefaz_fora_do_ar_deixa_o_cte_pendente_de_envio(page, api_admin):
    p = s.pedido_teste(api_admin, "Contratado")
    s.programar_cenario(page, "sefaz", "fora_do_ar")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    s.toast(page, "SEFAZ indisponível")
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Pendente de envio")
    expect(s.botao_doc(linha, "reenviar")).to_be_enabled()            # os dados não se perderam


def test_CT_EXE_09_reenviar_documento_pendente_sem_duplicar(page, api_admin):
    p = s.pedido_teste(api_admin, "CT-e pendente de envio")
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Pendente de envio")
    s.botao_doc(linha, "reenviar").click()
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    expect(s.linhas_doc(page, "CT-e")).to_have_count(1)
    envios = [h for h in s.historico(api_admin) if h["servico"] == "sefaz" and h["tipo"] == "CT-e"]
    assert len(envios) == 1 and envios[0]["resultado"] == "autorizado"


def test_CT_EXE_10_sefaz_demora_alem_do_tempo_limite(page, api_admin):
    p = s.pedido_teste(api_admin, "Contratado")
    s.programar_cenario(page, "sefaz", "demorar", atraso=40)           # o sistema espera no máximo 30 s
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    s.toast(page, "SEFAZ indisponível", timeout=70_000)
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Pendente de envio", timeout=70_000)
    expect(s.botao_doc(linha, "reenviar")).to_be_enabled()


def test_CT_EXE_11_chave_de_acesso_tem_44_digitos_e_digito_verificador_correto(page, api_admin):
    p = s.pedido_teste(api_admin, "CT-e autorizado")
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "CT-e").first
    chave = linha.locator("td").nth(2).inner_text().strip()
    assert len(chave) == 44 and chave.isdigit()
    assert s.dv_modulo11(chave[:43]) == int(chave[43])


def test_CT_EXE_13_icms_na_mesma_uf_18_por_cento(page, api_admin):
    p = s.pedido_teste(api_admin, "Contratado", origem="Campinas/SP", destino="Santos/SP", distancia_km=100, frete=1000)
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    expect(linha).to_contain_text(re.compile(r"ICMS 18%: R\$\s*180,00"))
    s.botao_doc(linha, "ver").click()
    expect(s.tid(page, "detalhe-documento")).to_contain_text("180,00")


def test_CT_EXE_14_icms_entre_ufs_diferentes_12_por_cento(page, api_admin):
    p = s.pedido_teste(api_admin, "Contratado")                          # SP -> MG, frete R$ 3.500,00
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-cte").click()
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    expect(linha).to_contain_text(re.compile(r"ICMS 12%: R\$\s*420,00"))
    s.botao_doc(linha, "ver").click()
    expect(s.tid(page, "detalhe-documento")).to_contain_text("420,00")


def test_CT_EXE_16_cancelar_cte_dentro_do_prazo(page, api_admin):
    p = s.pedido_teste(api_admin, "CT-e autorizado", idade_cte_dias=1)
    abrir_documentos(page, p["pedido_id"])
    s.cancelar_documento_ui(page, "CT-e", "Erro de digitação no frete")
    expect(s.status_doc(s.linhas_doc(page, "CT-e").first)).to_have_text("Cancelado")
    s.status_pedido(page, "Contratado")
    expect(s.tid(page, "btn-emitir-cte")).to_be_enabled()               # pode receber um novo CT-e


def test_CT_EXE_17_cancelar_cte_fora_do_prazo_e_bloqueado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CT-e autorizado", idade_cte_dias=8)   # prazo: 7 dias
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "CT-e").first
    expect(s.botao_doc(linha, "cancelar-doc")).to_be_disabled()
    r = api_operador.post(f"/api/documentos/{p['cte_id']}/cancelar", {"motivo": "Teste de prazo"})
    assert r.status_code == 409
    assert s.erro(r) == "Prazo de cancelamento expirado"
    expect(s.status_doc(linha)).to_have_text("Autorizado")


def test_CT_EXE_19_cancelar_cte_com_mdfe_ativo_e_bloqueado(page, api_admin):
    p = s.pedido_teste(api_admin, "MDF-e autorizado")
    abrir_documentos(page, p["pedido_id"])
    s.botao_doc(s.linhas_doc(page, "CT-e").first, "cancelar-doc").click()
    j = s.tid(page, "janela-motivo")
    j.get_by_test_id("campo-motivo").fill("Tentativa com MDF-e ativo")
    j.get_by_test_id("janela-ok").click()
    expect(j.get_by_test_id("erro-geral")).to_have_text("Cancele o MDF-e antes")
    j.get_by_test_id("janela-cancelar").click()
    expect(s.status_doc(s.linhas_doc(page, "CT-e").first)).to_have_text("Autorizado")
    expect(s.status_doc(s.linhas_doc(page, "MDF-e").first)).to_have_text("Autorizado")


def test_CT_EXE_20_gerar_ciot_com_cte_autorizado(page, api_admin):
    p = s.pedido_teste(api_admin, "CT-e autorizado")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-gerar-ciot").click()
    s.toast(page, "gerado")
    expect(s.tid(page, "ciot-numero")).to_have_text(re.compile(r"^\d+$"))


def test_CT_EXE_21_ciot_nao_pode_ser_gerado_sem_cte_autorizado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "Contratado")
    abrir_documentos(page, p["pedido_id"])
    expect(s.tid(page, "btn-gerar-ciot")).to_be_disabled()
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/ciot")
    assert r.status_code == 409
    assert s.erro(r) == "CT-e autorizado é obrigatório"


def test_CT_EXE_24_emitir_mdfe_com_cte_autorizado_e_ciot(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CIOT gerado")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-mdfe").click()
    linha = s.linhas_doc(page, "MDF-e").first
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    doc = [d for d in api_operador.get(f"/api/pedidos/{p['pedido_id']}").json()["documentos"] if d["tipo_codigo"] == "MDFE"][0]
    assert re.fullmatch(r"\d{44}", doc["chave"]) and doc["protocolo"]
    expect(linha).to_contain_text(doc["chave"])
    expect(linha).to_contain_text(doc["protocolo"])
    s.status_pedido(page, "Em execução")


def test_CT_EXE_25_mdfe_nao_pode_ser_emitido_sem_ciot(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CT-e autorizado")
    abrir_documentos(page, p["pedido_id"])
    expect(s.tid(page, "btn-emitir-mdfe")).to_be_disabled()
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/mdfe")
    assert r.status_code == 409
    assert s.erro(r) == "CIOT é obrigatório"


def test_CT_EXE_26_mdfe_nao_pode_ser_emitido_sem_cte_autorizado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "CT-e pendente de envio")
    abrir_documentos(page, p["pedido_id"])
    expect(s.tid(page, "btn-emitir-mdfe")).to_be_disabled()
    r = api_operador.post(f"/api/pedidos/{p['pedido_id']}/mdfe")
    assert r.status_code == 409
    assert s.erro(r) == "CT-e autorizado é obrigatório"


def test_CT_EXE_27_mdfe_rejeitado_pela_sefaz(page, api_admin):
    p = s.pedido_teste(api_admin, "CIOT gerado")
    s.programar_cenario(page, "sefaz", "rejeitar", codigo="539", escopo="proxima")
    abrir_documentos(page, p["pedido_id"])
    s.tid(page, "btn-emitir-mdfe").click()
    linha = s.linhas_doc(page, "MDF-e").first
    expect(s.status_doc(linha)).to_have_text("Rejeitado")
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("539")
    s.status_pedido(page, "Contratado")
    s.aba(page, "viagem")
    expect(s.tid(page, "btn-iniciar-viagem")).to_be_disabled()          # a viagem não pode ser iniciada


def test_CT_EXE_30_cancelar_mdfe_dentro_do_prazo(page, api_admin):
    p = s.pedido_teste(api_admin, "MDF-e autorizado", idade_mdfe_horas=2)
    abrir_documentos(page, p["pedido_id"])
    s.cancelar_documento_ui(page, "MDF-e", "Dados da viagem incorretos")
    expect(s.status_doc(s.linhas_doc(page, "MDF-e").first)).to_have_text("Cancelado")
    s.status_pedido(page, "Contratado")


def test_CT_EXE_31_cancelar_mdfe_fora_do_prazo_e_bloqueado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "MDF-e autorizado", idade_mdfe_horas=25)     # prazo: 24 horas
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "MDF-e").first
    expect(s.botao_doc(linha, "cancelar-doc")).to_be_disabled()
    r = api_operador.post(f"/api/documentos/{p['mdfe_id']}/cancelar", {"motivo": "Teste de prazo"})
    assert r.status_code == 409
    assert s.erro(r) == "Prazo de cancelamento expirado"


def test_CT_EXE_33_encerrar_mdfe_depois_da_entrega_comprovada(page, api_admin):
    p = s.pedido_teste(api_admin, "Entregue")
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "MDF-e").first
    s.botao_doc(linha, "encerrar").click()                                # a confirmação é aceita automaticamente
    expect(s.status_doc(linha)).to_have_text("Encerrado")


def test_CT_EXE_34_encerrar_mdfe_sem_entrega_comprovada_e_bloqueado(page, api_admin, api_operador):
    p = s.pedido_teste(api_admin, "No ponto de entrega")
    abrir_documentos(page, p["pedido_id"])
    linha = s.linhas_doc(page, "MDF-e").first
    expect(s.botao_doc(linha, "encerrar")).to_be_disabled()
    r = api_operador.post(f"/api/documentos/{p['mdfe_id']}/encerrar")
    assert r.status_code == 409
    assert s.erro(r) == "Entrega não comprovada"
    expect(s.status_doc(linha)).to_have_text("Autorizado")
