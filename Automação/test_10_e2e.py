"""Ponta a ponta (CT-E2E): 8 casos automatizados.

Os fluxos usam só a tela. O tempo de trânsito é configurado pela API do painel do simulador
(padrão 20 s, como no documento de casos; para acelerar: variável CT_TEMPO_TRANSITO_S).
"""
import pytest
from playwright.sync_api import expect

import suporte as s

TRA_01, MOT_01, VEI_01 = "TransMinas", "João da Silva", "ABC1D23"
MOT_04, VEI_04 = "Marcos Vieira", "DEF4G56"


@pytest.fixture(autouse=True)
def tempo_de_transito(api_admin):
    s.configurar_viagem(api_admin, tempo_transito_s=s.TEMPO_TRANSITO_S)


def criar_e_contratar(page, nfe, motorista=MOT_01, veiculo=VEI_01, frete=3500):
    """Operador: cria o pedido (SP→MG, 600 km, 20.000 kg), vincula a NF-e, envia para contratação e contrata."""
    s.entrar_como(page, "operador")
    pedido_id = s.criar_pedido_ui(page, nfe=nfe)
    s.enviar_para_contratacao(page)
    s.contratar(page, TRA_01, motorista, veiculo, frete)
    s.status_pedido(page, "Contratado")
    return pedido_id


def emitir_cte_ciot_mdfe(page):
    s.emitir_documento(page, "emitir-cte", "CT-e")
    s.gerar_ciot_ui(page)
    s.emitir_documento(page, "emitir-mdfe", "MDF-e")


def concluir_operacao(page, **entrega):
    """Inicia a viagem, espera a chegada, confirma a entrega e encerra o MDF-e."""
    s.iniciar_viagem_ui(page)
    s.confirmar_entrega(page, **entrega)
    expect(s.tid(page, "estado-viagem")).to_have_text("Entregue")
    s.encerrar_mdfe_ui(page)


def pagar_como_financeiro(page, api_operador, pedido_id):
    vid = s.viagem_id_do_pedido(api_operador, pedido_id)
    s.entrar_como(page, "financeiro")
    s.pagar(page, vid)
    s.situacao_pagamento(page, vid, "Pago")
    return vid


def conferir_concluido(page, pedido_id):
    s.entrar_como(page, "operador")
    s.abrir_pedido(page, pedido_id)
    s.status_pedido(page, "Concluído")


def test_CT_E2E_01_fluxo_completo_feliz_do_pedido_ao_pagamento(page, api_operador):
    pedido_id = criar_e_contratar(page, s.NFE[1])
    emitir_cte_ciot_mdfe(page)
    concluir_operacao(page, nome="Marcos Almeida", cpf="529.982.247-25")
    pagar_como_financeiro(page, api_operador, pedido_id)
    conferir_concluido(page, pedido_id)
    s.aba(page, "historico")
    eventos = s.tid(page, "linha-do-tempo-eventos")
    for texto in ("Pedido criado", "Contratação confirmada", "CT-e autorizado", "CIOT gerado", "MDF-e autorizado",
                  "Viagem iniciada", "Chegada ao ponto de entrega", "Entrega comprovada", "MDF-e encerrado", "Pagamento aprovado"):
        expect(eventos).to_contain_text(texto)


def test_CT_E2E_02_fluxo_com_cte_rejeitado_corrigido_e_concluido(page, api_admin, api_operador):
    s.programar_cenario_api(api_admin, "sefaz", "rejeitar", codigo="225", escopo="proxima")    # só a primeira chamada
    pedido_id = criar_e_contratar(page, s.NFE[1])
    s.emitir_documento(page, "emitir-cte", "CT-e", esperado="Rejeitado")
    linha = s.linhas_doc(page, "CT-e").last
    expect(linha.locator('[data-testid^="doc-rejeicao-"]')).to_contain_text("225")
    s.botao_doc(linha, "reenviar").click()
    j = s.tid(page, "janela-reenvio")
    j.get_by_test_id("campo-correcao").fill("Esquema XML corrigido")
    j.get_by_test_id("janela-ok").click()
    expect(s.status_doc(linha)).to_have_text("Autorizado")
    s.gerar_ciot_ui(page)
    s.emitir_documento(page, "emitir-mdfe", "MDF-e")
    concluir_operacao(page)
    pagar_como_financeiro(page, api_operador, pedido_id)
    conferir_concluido(page, pedido_id)
    s.aba(page, "historico")
    expect(s.tid(page, "linha-do-tempo-eventos")).to_contain_text("CT-e rejeitado (código 225)")    # o histórico guarda a rejeição


def test_CT_E2E_03_fluxo_com_sefaz_fora_do_ar_e_recuperacao(page, api_admin, api_operador):
    s.programar_cenario_api(api_admin, "sefaz", "fora_do_ar")
    pedido_id = criar_e_contratar(page, s.NFE[1])
    s.emitir_documento(page, "emitir-cte", "CT-e", esperado="Pendente de envio")
    s.programar_cenario(page, "sefaz", "autorizar")                          # Administrador volta a SEFAZ para Autorizar
    s.entrar_como(page, "operador")
    s.abrir_pedido(page, pedido_id)
    s.aba(page, "documentos")
    s.botao_doc(s.linhas_doc(page, "CT-e").last, "reenviar").click()
    expect(s.status_doc(s.linhas_doc(page, "CT-e").last)).to_have_text("Autorizado")
    expect(s.linhas_doc(page, "CT-e")).to_have_count(1)                      # só existe um CT-e
    s.gerar_ciot_ui(page)
    s.emitir_documento(page, "emitir-mdfe", "MDF-e")
    concluir_operacao(page)
    pagar_como_financeiro(page, api_operador, pedido_id)
    conferir_concluido(page, pedido_id)
    envios = [h for h in s.historico(api_admin) if h["servico"] == "sefaz" and h["tipo"] == "CT-e" and h["resultado"] == "autorizado"]
    assert len(envios) == 1                                                  # sem documentos duplicados


def test_CT_E2E_04_fluxo_com_avaria_e_desconto_no_pagamento(page, api_operador):
    pedido_id = criar_e_contratar(page, s.NFE[1])
    emitir_cte_ciot_mdfe(page)
    s.iniciar_viagem_ui(page, aguardar_chegada=False)
    tid = s.tid
    tid(page, "btn-registrar-ocorrencia").click()                            # ocorrência de avaria durante a viagem
    j = tid(page, "janela-ocorrencia")
    j.get_by_test_id("campo-tipo").select_option("Avaria")
    j.get_by_test_id("campo-descricao").fill("Caixas amassadas durante o transporte")
    j.get_by_test_id("janela-ok").click()
    expect(tid(page, "tabela-ocorrencias")).to_contain_text("Avaria")
    s.aguardar_chegada_ui(page)
    s.confirmar_entrega(page, divergencia="Avaria", descricao="Caixas danificadas na entrega", desconto="200,00")
    expect(tid(page, "estado-viagem")).to_have_text("Entregue")
    s.encerrar_mdfe_ui(page)
    vid = s.viagem_id_do_pedido(api_operador, pedido_id)
    s.entrar_como(page, "financeiro")
    s.menu(page, "pagamentos")
    expect(tid(page, f"pag-{vid}").locator("td").nth(4)).to_have_text(s.reais("3.300,00"))
    s.pagar(page, vid)
    s.situacao_pagamento(page, vid, "Pago")
    pagamento = s.Api("financeiro").get(f"/api/viagens/{vid}/pagamento").json()
    assert pagamento["tentativas"][-1]["valor"] == 3300.0                    # valor pago: R$ 3.300,00
    conferir_concluido(page, pedido_id)


def test_CT_E2E_05_fluxo_com_pagamento_recusado_e_repetido(page, api_admin, api_operador):
    s.programar_cenario_api(api_admin, "pagamento", "rejeitar", escopo="proxima")   # recusa só a primeira tentativa
    pedido_id = criar_e_contratar(page, s.NFE[1])
    emitir_cte_ciot_mdfe(page)
    concluir_operacao(page)
    vid = s.viagem_id_do_pedido(api_operador, pedido_id)
    s.entrar_como(page, "financeiro")
    s.pagar(page, vid)
    s.toast(page, "Pagamento recusado")
    s.situacao_pagamento(page, vid, "Pendente")
    s.programar_cenario(page, "pagamento", "autorizar")                      # Administrador volta o serviço para Aprovar
    s.entrar_como(page, "financeiro")
    s.menu(page, "pagamentos")
    expect(s.tid(page, f"btn-pagar-{vid}")).to_have_text("Tentar novamente")
    s.tid(page, f"btn-pagar-{vid}").click()
    s.situacao_pagamento(page, vid, "Pago")
    cobrancas = [h for h in s.historico(api_admin) if h["servico"] == "pagamento"]
    assert [h["resultado"] for h in cobrancas].count("aprovado") == 1        # uma única cobrança aprovada
    assert not any(h.get("repetida") for h in cobrancas)
    conferir_concluido(page, pedido_id)


def test_CT_E2E_06_fluxo_com_cancelamento_do_cte_e_nova_emissao(page, api_operador):
    pedido_id = criar_e_contratar(page, s.NFE[1])
    s.emitir_documento(page, "emitir-cte", "CT-e")
    chave_antiga = s.linhas_doc(page, "CT-e").last.locator("td").nth(2).inner_text().strip()
    s.cancelar_documento_ui(page, "CT-e", "Cancelamento antes do MDF-e")
    expect(s.status_doc(s.linhas_doc(page, "CT-e").first)).to_have_text("Cancelado")
    s.status_pedido(page, "Contratado")                                      # o pedido voltou para Contratado
    s.emitir_documento(page, "emitir-cte", "CT-e")                           # novo CT-e
    expect(s.linhas_doc(page, "CT-e")).to_have_count(2)
    expect(s.status_doc(s.linhas_doc(page, "CT-e").first)).to_have_text("Cancelado")
    nova_chave = s.linhas_doc(page, "CT-e").last.locator("td").nth(2).inner_text().strip()
    assert nova_chave != chave_antiga                                        # nova chave de acesso
    s.gerar_ciot_ui(page)
    s.emitir_documento(page, "emitir-mdfe", "MDF-e")
    concluir_operacao(page)
    pagar_como_financeiro(page, api_operador, pedido_id)
    conferir_concluido(page, pedido_id)


def test_CT_E2E_07_fluxo_curto_pedido_cancelado_antes_do_cte(page, api_operador):
    primeiro = criar_e_contratar(page, s.NFE[2])
    s.aba(page, "dados")
    s.tid(page, "btn-cancelar-pedido").click()
    j = s.tid(page, "janela-motivo")
    j.get_by_test_id("campo-motivo").fill("Cliente desistiu da carga")
    j.get_by_test_id("janela-ok").click()
    s.status_pedido(page, "Cancelado")

    # segundo pedido com a mesma NFE-02: precisa ser aceita
    segundo = s.criar_pedido_ui(page, nfe=s.NFE[2])
    assert segundo != primeiro
    expect(s.tid(page, "nfe-chave")).to_have_text(s.NFE[2])
    # motorista e veículo do primeiro pedido ficaram livres: o segundo pedido consegue contratá-los de novo
    s.enviar_para_contratacao(page)
    s.contratar(page, TRA_01, MOT_01, VEI_01, 3500)
    s.status_pedido(page, "Contratado")


def test_CT_E2E_08_dois_pedidos_simultaneos_nao_se_misturam(page, api_operador):
    # Pedido 1: MOT-01/VEI-01 | Pedido 2: MOT-04/VEI-04
    p1 = criar_e_contratar(page, s.NFE[1], MOT_01, VEI_01)
    p2 = criar_e_contratar(page, s.NFE[2], MOT_04, VEI_04)
    for p in (p1, p2):
        s.abrir_pedido(page, p)
        emitir_cte_ciot_mdfe(page)
        s.iniciar_viagem_ui(page, aguardar_chegada=False)                     # as duas viagens ficam em andamento juntas
    for p in (p1, p2):
        dados = api_operador.get(f"/api/pedidos/{p}").json()
        assert dados["viagem"]["estado"] in ("Em trânsito", "No ponto de entrega")
    receptores = {p1: ("Marcos Almeida", "529.982.247-25"), p2: ("Ana Beatriz Lima", "111.444.777-35")}
    for p in (p1, p2):
        s.abrir_pedido(page, p)
        s.aguardar_chegada_ui(page)
        s.confirmar_entrega(page, nome=receptores[p][0], cpf=receptores[p][1])
        expect(s.tid(page, "estado-viagem")).to_have_text("Entregue")
        expect(s.tid(page, "comprovante")).to_contain_text(receptores[p][0])
        s.encerrar_mdfe_ui(page)
    # cada pedido tem os seus próprios documentos, chaves e eventos
    d1, d2 = (api_operador.get(f"/api/pedidos/{p}").json() for p in (p1, p2))
    chaves1, chaves2 = {d["chave"] for d in d1["documentos"]}, {d["chave"] for d in d2["documentos"]}
    assert len(chaves1) == len(chaves2) == 2 and chaves1.isdisjoint(chaves2)
    assert d1["viagem"]["ciot"] != d2["viagem"]["ciot"]
    vid1, vid2 = d1["viagem"]["id"], d2["viagem"]["id"]
    s.entrar_como(page, "financeiro")
    s.menu(page, "pagamentos")
    for vid in (vid1, vid2):
        expect(s.tid(page, f"pag-{vid}").locator("td").nth(4)).to_have_text(s.reais("3.500,00"))
    for vid in (vid1, vid2):
        s.tid(page, f"btn-pagar-{vid}").click()
        s.situacao_pagamento(page, vid, "Pago")
    for p in (p1, p2):
        assert api_operador.get(f"/api/pedidos/{p}").json()["status"] == "Concluído"
