"""Apoio da automação do CargoTrail: cliente de API, massa de teste e passos de tela reutilizáveis.

Endereço do sistema: variável de ambiente CARGOTRAIL_URL (padrão http://localhost:8000).
Tempo de trânsito usado nos casos com viagem: CT_TEMPO_TRANSITO_S (padrão 20, como no documento de casos).
"""
import os
import re
from datetime import date, timedelta

import requests
from playwright.sync_api import Page, expect

BASE = os.getenv("CARGOTRAIL_URL", "http://localhost:8000").rstrip("/")
TEMPO_TRANSITO_S = float(os.getenv("CT_TEMPO_TRANSITO_S", "20"))
SENHA = "Teste@123"
EMAILS = {"admin": "admin@cargotrail.test", "operador": "operador@cargotrail.test", "financeiro": "financeiro@cargotrail.test"}
PERFIL = {"admin": "Administrador", "operador": "Operador", "financeiro": "Financeiro"}

# Chaves de NF-e fictícias da massa de teste (NFE-01 a NFE-09)
NFE = {
    1: "35261011222333000181550010000001001200000004",
    2: "35261011222333000181550010000001011200001113",
    3: "35261011222333000181550010000001021200002222",
    4: "35261011222333000181550010000001031200003331",
    5: "35261011222333000181550010000001041200004440",
    6: "35261011222333000181550010000001051200005550",
    7: "35261011222333000181550010000001061200006669",
    8: "35261011222333000181550010000001071200007778",
    9: "35261011222333000181550010000001001200000005",  # dígito verificador inválido
}


# ------------------------------------------------------------------ API
class Api:
    """Cliente simples da API do CargoTrail, com o token de um perfil."""

    def __init__(self, perfil=None):
        self.s = requests.Session()
        self.token = None
        if perfil:
            self.entrar(perfil)

    def entrar(self, perfil, senha=SENHA):
        r = self.s.post(f"{BASE}/api/auth/login", json={"email": EMAILS[perfil], "senha": senha}, timeout=30)
        assert r.status_code == 200, f"Login de {perfil} falhou: {r.status_code} {r.text}"
        self.token = r.json()["token"]
        return self

    def chamar(self, metodo, caminho, corpo=None):
        cab = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        return self.s.request(metodo, BASE + caminho, json=corpo, headers=cab, timeout=90)

    def get(self, caminho):
        return self.chamar("GET", caminho)

    def post(self, caminho, corpo=None):
        return self.chamar("POST", caminho, corpo if corpo is not None else {})

    def put(self, caminho, corpo=None):
        return self.chamar("PUT", caminho, corpo if corpo is not None else {})

    def patch(self, caminho, corpo=None):
        return self.chamar("PATCH", caminho, corpo if corpo is not None else {})

    def delete(self, caminho):
        return self.chamar("DELETE", caminho)


def erro(resposta):
    """Mensagem de erro (campo 'erro') de uma resposta da API."""
    return resposta.json().get("erro", "")


# ------------------------------------------------------------------ preparação de dados (mesmas chamadas do painel do simulador)
def pedido_teste(api_admin, estado, **opcoes):
    """Cria um pedido de teste já no estado pedido (painel do simulador > Preparar pedido de teste)."""
    r = api_admin.post("/api/simulador/pedidos-teste", {"estado": estado, **opcoes})
    assert r.status_code == 201, f"Pedido de teste '{estado}' não criado: {r.status_code} {r.text}"
    return r.json()


def configurar_viagem(api_admin, **config):
    r = api_admin.put("/api/simulador/viagem", config)
    assert r.status_code == 200, r.text


def programar_cenario_api(api_admin, servico, modo, codigo=None, atraso_s=0, escopo="todas"):
    corpo = {"modo": modo, "codigo": codigo, "atraso_s": atraso_s, "escopo": escopo}
    r = api_admin.put(f"/api/simulador/cenarios/{servico}", corpo)
    assert r.status_code == 200, r.text


def historico(api_admin):
    """Histórico de requisições recebidas pelo simulador."""
    return api_admin.get("/api/simulador/historico").json()


def contratar_api(api_operador, pedido_id, transportadora_id=1, motorista_id=1, veiculo_id=1, frete=3500):
    r = api_operador.post(f"/api/pedidos/{pedido_id}/contratar",
                          {"transportadora_id": transportadora_id, "motorista_id": motorista_id, "veiculo_id": veiculo_id, "frete": frete})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ utilidades
def dv_modulo11(numero):
    """Dígito verificador (módulo 11) de uma chave de acesso, sobre os 43 primeiros dígitos."""
    soma, peso = 0, 2
    for ch in reversed(numero):
        soma += int(ch) * peso
        peso = 2 if peso == 9 else peso + 1
    resto = soma % 11
    return 0 if resto < 2 else 11 - resto


def fmt_moeda(valor):
    """3500 -> '3.500,00' (formato digitado nos campos de moeda)."""
    texto = f"{float(valor):,.2f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def reais(valor):
    """Expressão regular para 'R$ 3.500,00' (o navegador usa espaço sem quebra depois do R$)."""
    return re.compile(r"R\$\s*" + re.escape(valor))


def amanha_mais(dias):
    return (date.today() + timedelta(days=dias)).isoformat()


# ------------------------------------------------------------------ passos de tela: acesso
def tid(page: Page, nome):
    return page.get_by_test_id(nome)


def abrir_login(page: Page):
    page.goto(BASE + "/")
    expect(tid(page, "login-submit")).to_be_visible()


def preencher_login(page: Page, email, senha):
    tid(page, "campo-email").fill(email)
    tid(page, "campo-senha").fill(senha)
    with page.expect_response(re.compile(r"/api/auth/login")):
        tid(page, "login-submit").click()


def entrar(page: Page, perfil, senha=SENHA):
    """Login pela tela. Abre o sistema se ainda não estiver na tela de login."""
    if not page.url.startswith("http") or not tid(page, "login-submit").is_visible():
        abrir_login(page)
    preencher_login(page, EMAILS[perfil], senha)
    expect(tid(page, "usuario-perfil")).to_have_text(PERFIL[perfil])


def sair(page: Page):
    tid(page, "btn-sair").click()
    expect(tid(page, "login-submit")).to_be_visible()


def entrar_como(page: Page, perfil):
    """Garante o login com o perfil pedido (sai e entra de novo se estiver com outro)."""
    if page.url.startswith("http") and tid(page, "usuario-perfil").count():
        if tid(page, "usuario-perfil").inner_text().strip() == PERFIL[perfil]:
            return
        sair(page)
    entrar(page, perfil)


def menu(page: Page, item):
    tid(page, f"menu-{item}").click()


def ir_para(page: Page, hash_):
    """Equivale a digitar o caminho (ex.: #/simulador) na barra de endereço."""
    page.evaluate("h => { location.hash = h }", hash_)


# ------------------------------------------------------------------ passos de tela: pedido
def abrir_pedido(page: Page, pedido_id):
    menu(page, "pedidos")
    tid(page, f"link-pedido-{pedido_id}").click()
    expect(tid(page, "status-pedido")).to_be_visible()


def aba(page: Page, nome):
    """nome: dados, contratacao, documentos, viagem ou historico."""
    tid(page, f"aba-{nome}").click()


def status_pedido(page: Page, esperado, timeout=None):
    kw = {"timeout": timeout} if timeout else {}
    expect(tid(page, "status-pedido")).to_have_text(esperado, **kw)


def toast(page: Page, texto, timeout=None):
    kw = {"timeout": timeout} if timeout else {}
    expect(tid(page, "toasts")).to_contain_text(texto, **kw)


def escolher(select, texto):
    """Escolhe, num <select>, a opção cujo texto contém 'texto'."""
    valor = select.locator("option", has_text=texto).first.get_attribute("value")
    select.select_option(value=valor)


def contratar(page: Page, transportadora, motorista, veiculo, frete):
    aba(page, "contratacao")
    f = page.locator("#form-contratar")
    escolher(f.locator("select[name=transportadora_id]"), transportadora)
    escolher(f.locator("select[name=motorista_id]"), motorista)
    escolher(f.locator("select[name=veiculo_id]"), veiculo)
    f.locator("input[name=frete]").fill(fmt_moeda(frete))
    tid(page, "btn-contratar").click()


def erro_contratacao(page: Page):
    return page.locator("#form-contratar").get_by_test_id("erro-geral")


def linhas_doc(page: Page, tipo):
    """Linhas da tabela de documentos do tipo 'CT-e' ou 'MDF-e'."""
    return page.locator('[data-testid="tabela-documentos"] tbody tr').filter(has_text=tipo)


def status_doc(linha):
    return linha.locator('[data-testid^="doc-status-"]')


def botao_doc(linha, acao):
    """acao: reenviar, cancelar-doc, encerrar, ver ou xml."""
    return linha.locator(f'[data-testid^="btn-{acao}-"]')


def emitir_documento(page: Page, botao, tipo, esperado="Autorizado"):
    """Clica em btn-emitir-cte / btn-emitir-mdfe e espera o status do documento."""
    aba(page, "documentos")
    tid(page, f"btn-{botao}").click()
    expect(status_doc(linhas_doc(page, tipo).last)).to_have_text(esperado, timeout=40_000)


def gerar_ciot_ui(page: Page):
    aba(page, "documentos")
    tid(page, "btn-gerar-ciot").click()
    expect(tid(page, "ciot-numero")).to_have_text(re.compile(r"^\d+$"))


def cancelar_documento_ui(page: Page, tipo, motivo="Cancelamento solicitado pelo teste"):
    aba(page, "documentos")
    botao_doc(linhas_doc(page, tipo).last, "cancelar-doc").click()
    j = tid(page, "janela-motivo")
    j.get_by_test_id("campo-motivo").fill(motivo)
    j.get_by_test_id("janela-ok").click()


def encerrar_mdfe_ui(page: Page):
    aba(page, "documentos")
    botao_doc(linhas_doc(page, "MDF-e").last, "encerrar").click()
    expect(status_doc(linhas_doc(page, "MDF-e").last)).to_have_text("Encerrado")


def iniciar_viagem_ui(page: Page, aguardar_chegada=True):
    aba(page, "viagem")
    tid(page, "btn-iniciar-viagem").click()
    expect(tid(page, "estado-viagem")).to_have_text("Em trânsito")
    if aguardar_chegada:
        aguardar_chegada_ui(page)


def aguardar_chegada_ui(page: Page):
    aba(page, "viagem")
    expect(tid(page, "estado-viagem")).to_have_text("No ponto de entrega", timeout=int((TEMPO_TRANSITO_S + 40) * 1000))


def confirmar_entrega(page: Page, nome="Marcos Almeida", cpf="529.982.247-25", divergencia="Nenhuma", descricao="", desconto=""):
    aba(page, "viagem")
    tid(page, "btn-confirmar-entrega").click()
    j = tid(page, "janela-entrega")
    j.get_by_test_id("campo-recebedor_nome").fill(nome)
    j.get_by_test_id("campo-recebedor_cpf").fill(cpf)
    if divergencia != "Nenhuma":
        j.get_by_test_id("campo-divergencia").select_option(divergencia)
    if descricao:
        j.get_by_test_id("campo-descricao").fill(descricao)
    if desconto:
        j.get_by_test_id("campo-desconto").fill(desconto)
    j.get_by_test_id("janela-ok").click()


def criar_pedido_ui(page: Page, nfe=None, origem="São Paulo/SP", destino="Belo Horizonte/MG", km="600", produto="Bebidas", peso="20000", valor="150.000,00"):
    """Menu Pedidos > Novo pedido. Devolve o número do pedido criado."""
    menu(page, "pedidos")
    tid(page, "btn-novo-pedido").click()
    j = tid(page, "janela-pedido")
    j.get_by_test_id("campo-embarcador_id").select_option(label="Alfa Alimentos Ltda")
    j.get_by_test_id("campo-origem").fill(origem)
    j.get_by_test_id("campo-destino").fill(destino)
    j.get_by_test_id("campo-distancia_km").fill(km)
    j.get_by_test_id("campo-produto").fill(produto)
    j.get_by_test_id("campo-peso_kg").fill(peso)
    j.get_by_test_id("campo-valor_carga").fill(valor)
    if nfe:
        j.get_by_test_id("campo-nfe_chave").fill(nfe)
    j.get_by_test_id("janela-ok").click()
    expect(page).to_have_url(re.compile(r"#/pedidos/\d+$"))
    status_pedido(page, "Rascunho")
    return int(re.search(r"/pedidos/(\d+)$", page.url).group(1))


def enviar_para_contratacao(page: Page):
    aba(page, "dados")
    tid(page, "btn-enviar-contratacao").click()
    status_pedido(page, "Aguardando contratação")


# ------------------------------------------------------------------ passos de tela: simulador e pagamento
def programar_cenario(page: Page, servico, modo, codigo=None, atraso=None, escopo="todas"):
    """Como Administrador: menu Simulador, escolhe o cenário do serviço (sefaz, ciot ou pagamento) e clica em Aplicar."""
    entrar_como(page, "admin")
    menu(page, "simulador")
    f = page.locator(f'form[data-servico="{servico}"]')
    f.locator("select[name=modo]").select_option(modo)
    if codigo:
        f.locator("select[name=codigo]").select_option(codigo)
    if atraso is not None:
        f.locator("input[name=atraso_s]").fill(str(atraso))
    f.locator("select[name=escopo]").select_option(escopo)
    tid(page, f"btn-aplicar-{servico}").click()
    toast(page, "Cenário gravado.")


def pagar(page: Page, viagem_id):
    """Como Financeiro: menu Pagamentos e clique em Liberar pagamento / Tentar novamente (a confirmação é aceita)."""
    menu(page, "pagamentos")
    tid(page, f"btn-pagar-{viagem_id}").click()


def situacao_pagamento(page: Page, viagem_id, esperado, timeout=None):
    kw = {"timeout": timeout} if timeout else {}
    expect(tid(page, f"pag-situacao-{viagem_id}")).to_have_text(esperado, **kw)


def viagem_id_do_pedido(api, pedido_id):
    return api.get(f"/api/pedidos/{pedido_id}").json()["viagem"]["id"]
