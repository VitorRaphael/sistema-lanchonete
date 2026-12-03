"""B2.3 — pedidos do totem pagos pelo app do atendente (temporário).

Até o totem ter API de pagamento própria, o garçom recebe no celular os
pedidos que o totem gerou e cobra por lá. Antes de dar ao app um painel com
essas comandas, este arquivo prova que o caminho de pagamento que o atendente
já tem serve para elas sem regra nova: pagar uma comanda do totem pela API do
atendente dispara o MESMO `ImpressaoService.imprimir_ao_quitar` que o PDV chama
ao quitar (`MainWindow._imprimir_recibo`) — a produção, que esperava o
pagamento, vai para a cozinha, e o recibo sai na impressora padrão.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from sistema_lanchonete.api.app import criar_app
from sistema_lanchonete.api.contexto import montar
from sistema_lanchonete.api.rotas import HEADER_DO_TOKEN
from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.impressora import Impressora
from sistema_lanchonete.repository.base import Base
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.pareamento_service import Papel, PareamentoService


@pytest.fixture
def session():
    """A `Session` que atravessa threads — mesma razão de `test_api_local.py`.

    O `TestClient` roda a rota numa thread do pool; com o pool padrão do banco
    em memória, cada thread veria um banco vazio diferente.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db_session:
        yield db_session


@pytest.fixture
def caixa_do_gerente(uow, gerente):
    """Turno aberto pelo gerente: é dele a identidade que o servidor assume."""
    return uow.caixas.salvar(
        Caixa(
            valor_abertura=Decimal("100.00"),
            aberto_em=datetime(2026, 11, 22, 17, 0),
            aberto_por_id=gerente.id,
        )
    )


@pytest.fixture
def impressoras(uow, categoria):
    """A chapa recebe a categoria do produto; o caixa é a padrão (via, pré-conta, recibo)."""
    chapa = uow.impressoras.salvar(Impressora(nome="Chapa", colunas=32, ativa=True, padrao=False))
    caixa = uow.impressoras.salvar(Impressora(nome="Caixa", colunas=32, ativa=True, padrao=True))
    categoria.impressora_id = chapa.id
    uow.categorias.salvar(categoria)
    uow.commit()
    return chapa, caixa


@pytest.fixture
def api(uow, driver):
    """O app inteiro sobre a Session da suíte, com o driver de impressão falso."""

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto, "impressao", ImpressaoService(uow, contexto.auth, abrir_driver=driver)
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        yield cliente


@pytest.fixture
def cabecalho_atendente(uow):
    return {HEADER_DO_TOKEN: PareamentoService(uow).gerar(Papel.ATENDENTE)}


@pytest.fixture
def cabecalho_totem(uow):
    return {HEADER_DO_TOKEN: PareamentoService(uow).gerar(Papel.TOTEM)}


def _pedido_do_totem(api, cabecalho_totem, produto, quantidade=1, nome_cliente=None):
    corpo = {
        "chave": str(uuid.uuid4()),
        "itens": [{"produto_id": produto.id, "quantidade": quantidade}],
    }
    if nome_cliente is not None:
        corpo["nome_cliente"] = nome_cliente
    resposta = api.post("/api/v1/totem/pedidos", headers=cabecalho_totem, json=corpo)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


# ----------------------------------------------------------------------
# 1. A prova: pagar pedido do totem pela API do atendente é o quitar do PDV
# ----------------------------------------------------------------------


def test_pagar_pedido_do_totem_pela_api_do_atendente_imprime_cozinha_e_recibo_como_o_pdv(
    api,
    uow,
    driver,
    monkeypatch,
    cabecalho_atendente,
    cabecalho_totem,
    caixa_do_gerente,
    produto,
    impressoras,
):
    chamadas_ao_quitar: list[int] = []
    quitar_original = ImpressaoService.imprimir_ao_quitar

    def espiao(self, comanda_id):
        chamadas_ao_quitar.append(comanda_id)
        return quitar_original(self, comanda_id)

    monkeypatch.setattr(ImpressaoService, "imprimir_ao_quitar", espiao)

    criado = _pedido_do_totem(api, cabecalho_totem, produto, quantidade=2, nome_cliente="Vitor")
    comanda_id = criado["comanda_id"]
    # Na criação só a via do cliente sai, no caixa; a chapa não viu nada.
    assert driver.cupons_de("Chapa") == 0
    assert driver.cupons_de("Caixa") == 1

    # O atendente lê a conta do totem pela rota de pagamento de sempre.
    conta = api.get(f"/api/v1/comandas/{comanda_id}/pagamento", headers=cabecalho_atendente)
    assert conta.status_code == 200
    assert conta.json()["mesa_numero"] is None
    assert conta.json()["total"] == "20.00"

    # "Fechar conta" do totem não imprime nem muda a comanda; depois paga tudo.
    fechada = api.post(f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho_atendente)
    assert fechada.status_code == 200
    assert fechada.json()["status"] == "ABERTA"
    assert driver.cupons_de("Chapa") == 0
    cupons_no_caixa = driver.cupons_de("Caixa")

    paga = api.post(
        f"/api/v1/comandas/{comanda_id}/pagamentos",
        headers=cabecalho_atendente,
        json={"forma": "PIX", "valor": "20,00", "chave": str(uuid.uuid4())},
    )

    assert paga.status_code == 201
    corpo = paga.json()
    assert corpo["comanda_fechada"] is True
    assert corpo["impressao"]["sucesso"] is True
    # O mesmo caminho único do PDV, uma vez.
    assert chamadas_ao_quitar == [comanda_id]
    # Cozinha: a produção que esperava o pagamento, com o número do totem.
    assert driver.cupons_de("Chapa") == 1
    assert "TOTEM T-001" in driver.texto_de("Chapa")
    assert "X-Burger" in driver.texto_de("Chapa")
    # Caixa: o recibo, e nada mais.
    assert driver.cupons_de("Caixa") == cupons_no_caixa + 1
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(comanda_id))
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "FECHADA"


# ----------------------------------------------------------------------
# 2. GET /api/v1/totem/comandas — o painel "Totem · N aguardando"
# ----------------------------------------------------------------------

ROTA = "/api/v1/totem/comandas"


def _lista(api, cabecalho_atendente):
    resposta = api.get(ROTA, headers=cabecalho_atendente)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_painel_do_totem_sem_pedido_devolve_lista_vazia(api, cabecalho_atendente, caixa_do_gerente):
    assert _lista(api, cabecalho_atendente) == {"versao_contrato": 1, "comandas": []}


def test_painel_do_totem_traz_so_comanda_do_totem(
    api, uow, auth, gerente, mesa, cabecalho_atendente, cabecalho_totem, caixa_do_gerente, produto
):
    """Mesa e balcão do PDV ficam de fora: o painel é só do que o totem gerou."""
    from sistema_lanchonete.services.comanda_service import ComandaService

    na_mesa = api.post(
        "/api/v1/pedidos",
        headers=cabecalho_atendente,
        json={"mesa_id": mesa.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]},
    )
    assert na_mesa.status_code == 201
    pdv = ComandaService(uow, auth)
    balcao = pdv.abrir_balcao()
    pdv.lancar_item(balcao.id, produto.id, 1)
    do_totem = _pedido_do_totem(api, cabecalho_totem, produto)

    corpo = _lista(api, cabecalho_atendente)

    assert [c["id"] for c in corpo["comandas"]] == [do_totem["comanda_id"]]


def test_painel_do_totem_traz_numero_nome_total_abertura_e_unidades(
    api, uow, cabecalho_atendente, cabecalho_totem, caixa_do_gerente, produto, categoria
):
    """O total é o da conta de pagamento (item cancelado fora) e as unidades
    contam só o que não foi cancelado."""
    from sistema_lanchonete.domain.produto import Produto
    from tests.conftest import PIN_LOGIN

    refri = uow.produtos.salvar(Produto(nome="Refri", preco=Decimal("7.50"), categoria_id=categoria.id))
    uow.commit()
    criado = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={
            "chave": str(uuid.uuid4()),
            "nome_cliente": "Vitor",
            "itens": [
                {"produto_id": produto.id, "quantidade": 2},
                {"produto_id": refri.id, "quantidade": 1},
                {"produto_id": refri.id, "quantidade": 3},
            ],
        },
    ).json()
    comanda_id = criado["comanda_id"]
    cancelado = uow.itens.listar_por_comanda(comanda_id)[-1]
    resposta = api.post(
        f"/api/v1/comandas/{comanda_id}/itens/{cancelado.id}/cancelar",
        headers=cabecalho_atendente,
        json={"motivo": "Cliente desistiu", "senha": PIN_LOGIN},
    )
    assert resposta.status_code == 200, resposta.text

    (linha,) = _lista(api, cabecalho_atendente)["comandas"]
    conta = api.get(f"/api/v1/comandas/{comanda_id}/pagamento", headers=cabecalho_atendente).json()

    assert linha["id"] == comanda_id
    assert linha["numero"] == "T-001" == criado["numero"]
    assert linha["nome_cliente"] == "Vitor"
    # Texto, nunca número, e igual ao da conta de pagamento: 2 × 10,00 + 1 × 7,50.
    assert linha["total"] == "27.50" == conta["total"]
    assert isinstance(linha["total"], str)
    assert linha["quantidade_itens"] == 3
    aberta_em = uow.comandas.buscar_por_id(comanda_id).aberta_em
    assert datetime.fromisoformat(linha["aberta_em"]) == aberta_em


def test_painel_do_totem_mantem_a_conta_com_pagamento_parcial(
    api, cabecalho_atendente, cabecalho_totem, caixa_do_gerente, produto, impressoras
):
    """Pago em parte ainda está aguardando; o total continua o da conta."""
    criado = _pedido_do_totem(api, cabecalho_totem, produto, quantidade=2)
    comanda_id = criado["comanda_id"]
    api.post(f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho_atendente)
    parcial = api.post(
        f"/api/v1/comandas/{comanda_id}/pagamentos",
        headers=cabecalho_atendente,
        json={"forma": "PIX", "valor": "5,00"},
    )
    assert parcial.json()["comanda_fechada"] is False

    (linha,) = _lista(api, cabecalho_atendente)["comandas"]
    conta = api.get(f"/api/v1/comandas/{comanda_id}/pagamento", headers=cabecalho_atendente).json()

    assert linha["id"] == comanda_id
    assert linha["total"] == "20.00" == conta["total"]


def test_painel_do_totem_tira_o_pedido_quitado(
    api, cabecalho_atendente, cabecalho_totem, caixa_do_gerente, produto, impressoras
):
    pago = _pedido_do_totem(api, cabecalho_totem, produto)
    esperando = _pedido_do_totem(api, cabecalho_totem, produto)
    api.post(f"/api/v1/comandas/{pago['comanda_id']}/fechar-conta", headers=cabecalho_atendente)
    quitou = api.post(
        f"/api/v1/comandas/{pago['comanda_id']}/pagamentos",
        headers=cabecalho_atendente,
        json={"forma": "DINHEIRO", "valor": "10,00"},
    )
    assert quitou.json()["comanda_fechada"] is True

    corpo = _lista(api, cabecalho_atendente)

    assert [c["id"] for c in corpo["comandas"]] == [esperando["comanda_id"]]


def test_painel_do_totem_tira_o_pedido_cancelado(
    api, cabecalho_atendente, cabecalho_totem, caixa_do_gerente, produto, impressoras
):
    from tests.conftest import PIN_LOGIN

    cancelado = _pedido_do_totem(api, cabecalho_totem, produto)
    esperando = _pedido_do_totem(api, cabecalho_totem, produto)
    resposta = api.post(
        f"/api/v1/comandas/{cancelado['comanda_id']}/cancelar",
        headers=cabecalho_atendente,
        json={"motivo": "Cliente foi embora", "senha": PIN_LOGIN},
    )
    assert resposta.status_code == 200, resposta.text

    corpo = _lista(api, cabecalho_atendente)

    assert [c["id"] for c in corpo["comandas"]] == [esperando["comanda_id"]]


def test_painel_do_totem_traz_o_mais_antigo_primeiro(
    api, uow, cabecalho_atendente, cabecalho_totem, caixa_do_gerente, produto
):
    """A ordem é a da abertura, e não a do id: quem espera há mais tempo vem antes."""
    primeiro = _pedido_do_totem(api, cabecalho_totem, produto)["comanda_id"]
    segundo = _pedido_do_totem(api, cabecalho_totem, produto)["comanda_id"]
    terceiro = _pedido_do_totem(api, cabecalho_totem, produto)["comanda_id"]
    for comanda_id, hora in ((primeiro, 19), (segundo, 20), (terceiro, 18)):
        comanda = uow.comandas.buscar_por_id(comanda_id)
        comanda.aberta_em = datetime(2026, 11, 22, hora, 0)
        uow.comandas.salvar(comanda)
    uow.commit()

    corpo = _lista(api, cabecalho_atendente)

    assert [c["id"] for c in corpo["comandas"]] == [terceiro, primeiro, segundo]
    assert [c["numero"] for c in corpo["comandas"]] == ["T-003", "T-001", "T-002"]


def test_painel_do_totem_e_so_do_atendente(api, cabecalho_atendente, cabecalho_totem, caixa_do_gerente):
    """Apesar do prefixo `/totem/`: o tablet do cliente não lê os pedidos dos outros."""
    sem_token = api.get(ROTA)
    assert sem_token.status_code == 401
    assert sem_token.json()["codigo"] == "NaoAutorizadoError"

    do_totem = api.get(ROTA, headers=cabecalho_totem)
    assert do_totem.status_code == 403
    assert do_totem.json()["codigo"] == "AcessoNegadoError"


# ----------------------------------------------------------------------
# 4. Pedido do totem não tem pré-conta (decisão do Vitor, 2026-11-22)
# ----------------------------------------------------------------------


def test_fechar_conta_do_totem_nao_imprime_pre_conta_e_quitar_imprime_cozinha_e_recibo_uma_vez(
    api,
    uow,
    driver,
    monkeypatch,
    cabecalho_atendente,
    cabecalho_totem,
    caixa_do_gerente,
    produto,
    impressoras,
):
    """O cliente do totem já levou a via com o total: a pré-conta seria papel a mais na fila."""
    chamadas_ao_quitar: list[int] = []
    quitar_original = ImpressaoService.imprimir_ao_quitar

    def espiao(self, comanda_id):
        chamadas_ao_quitar.append(comanda_id)
        return quitar_original(self, comanda_id)

    monkeypatch.setattr(ImpressaoService, "imprimir_ao_quitar", espiao)
    comanda_id = _pedido_do_totem(api, cabecalho_totem, produto)["comanda_id"]
    assert driver.cupons_de("Caixa") == 1  # a via do cliente, na criação

    fechada = api.post(f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho_atendente)

    assert fechada.status_code == 200
    assert fechada.json()["status"] == "ABERTA"
    # Nada foi ao papel: `impressao` vem `null` para o pedido do totem.
    assert fechada.json()["impressao"] is None
    assert driver.cupons_de("Caixa") == 1
    assert "CONFERÊNCIA" not in driver.texto_de("Caixa")
    assert driver.cupons_de("Chapa") == 0

    paga = api.post(
        f"/api/v1/comandas/{comanda_id}/pagamentos",
        headers=cabecalho_atendente,
        json={"forma": "PIX", "valor": "10,00"},
    )

    assert paga.status_code == 201
    assert paga.json()["comanda_fechada"] is True
    assert paga.json()["impressao"]["sucesso"] is True
    assert chamadas_ao_quitar == [comanda_id]
    assert driver.cupons_de("Chapa") == 1
    assert driver.cupons_de("Caixa") == 2  # via do cliente + recibo, sem pré-conta
    assert "CONFERÊNCIA" not in driver.texto_de("Caixa")


def test_fechar_conta_de_mesa_e_balcao_continua_imprimindo_a_pre_conta(
    api, uow, auth, gerente, mesa, driver, cabecalho_atendente, caixa_do_gerente, produto, impressoras
):
    from sistema_lanchonete.services.comanda_service import ComandaService

    na_mesa = api.post(
        "/api/v1/pedidos",
        headers=cabecalho_atendente,
        json={"mesa_id": mesa.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]},
    ).json()["comanda_id"]
    pdv = ComandaService(uow, auth)
    balcao = pdv.abrir_balcao()
    pdv.lancar_item(balcao.id, produto.id, 1)

    for comanda_id, cupons_esperados in ((na_mesa, 1), (balcao.id, 2)):
        fechada = api.post(f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho_atendente)

        assert fechada.status_code == 200
        assert fechada.json()["status"] == "ABERTA"
        assert fechada.json()["impressao"]["sucesso"] is True
        assert driver.cupons_de("Caixa") == cupons_esperados
    assert driver.texto_de("Caixa").count("CONFERÊNCIA") == 2
