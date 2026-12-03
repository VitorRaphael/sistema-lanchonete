"""O caminho de volta, do lado do servidor — V2 Fase 2.

O que estes testes trancam não é o contrato HTTP (isso é `test_api_local.py`),
é a promessa interna de `api/avisos.py`: a rota avisa **uma vez, com o id
certo, depois de gravar**, e um ouvinte quebrado **nunca** transforma um pedido
aceito em erro. A segunda parte é a que importa no food truck: um 500 sobre uma
venda já gravada faria o app reenviar e o cliente ganhar a comanda duplicada.

As fixtures vêm de `test_api_local` de propósito, importadas pelo nome. A mais
importante delas é a `session` com `StaticPool`, que é o que torna o banco em
memória visível para a rota noutra thread — e ela **não** pode morar num
`conftest.py` de `tests/integration/`, porque de lá passaria a valer também
para `test_backup` e `test_resiliencia_queda_energia`, que precisam do banco em
arquivo da suíte.
"""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from sistema_lanchonete.api.app import criar_app
from sistema_lanchonete.api.contexto import montar
from sistema_lanchonete.services.impressao_service import ImpressaoService

# noqa: F401 — são fixtures do pytest; o "não usado" aqui é uso.
from tests.integration.test_api_local import (  # noqa: F401
    _pedido,
    api,
    cabecalho,
    caixa_do_gerente,
    session,
    token,
)


@pytest.fixture
def avisos():
    """A lista que faz as vezes da ponte do Qt. Cada item é um `comanda_id`."""
    return []


@pytest.fixture
def api_que_avisa(uow, driver, avisos):
    """O mesmo app da suíte de contrato, com o caminho de volta ligado à lista."""

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto, "impressao", ImpressaoService(uow, contexto.auth, abrir_driver=driver)
        )
        yield contexto

    app = criar_app(abrir_contexto, avisos.append)
    with TestClient(app, raise_server_exceptions=False) as cliente:
        yield cliente


def test_pedido_avisa_o_pdv_com_a_comanda_que_mudou(
    api_que_avisa, cabecalho, mesa, produto, caixa_do_gerente, avisos
):
    resposta = api_que_avisa.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 201
    assert avisos == [resposta.json()["comanda_id"]]


def test_avisa_uma_vez_por_pedido_e_nao_por_item(
    api_que_avisa, cabecalho, mesa, produto, caixa_do_gerente, avisos
):
    """Três itens num envio são UMA mudança de tela, não três recargas."""
    api_que_avisa.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            mesa_id=mesa.id,
            itens=[
                {"produto_id": produto.id, "quantidade": 1},
                {"produto_id": produto.id, "quantidade": 2},
                {"produto_id": produto.id, "quantidade": 3},
            ],
        ),
    )

    assert len(avisos) == 1


def test_o_aviso_chega_depois_de_o_item_estar_gravado(
    uow, driver, cabecalho, mesa, produto, caixa_do_gerente
):
    """A ordem que faz a tela do PDV mostrar o pedido, e não a ausência dele.

    O ouvinte aqui faz o que a `MainWindow` faz: lê o banco quando é avisado.
    Se o aviso saísse antes da gravação, esta lista chegaria vazia — e no food
    truck o pai do Vitor veria a tela piscar sem nada de novo.
    """
    itens_vistos = []

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto, "impressao", ImpressaoService(uow, contexto.auth, abrir_driver=driver)
        )
        yield contexto

    def ouvinte(comanda_id):
        itens_vistos.extend(uow.itens.listar_por_comanda(comanda_id))

    with TestClient(criar_app(abrir_contexto, ouvinte), raise_server_exceptions=False) as cliente:
        resposta = cliente.post(
            "/api/v1/pedidos",
            headers=cabecalho,
            json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 2}]),
        )

    assert resposta.status_code == 201
    assert len(itens_vistos) == 1


def test_ouvinte_que_estoura_nao_derruba_o_pedido(
    uow, driver, cabecalho, mesa, produto, caixa_do_gerente
):
    """A regra do módulo: o 201 já foi decidido quando o aviso acontece.

    Uma tela do PDV com defeito não pode fazer o garçom reenviar o pedido.
    """

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto, "impressao", ImpressaoService(uow, contexto.auth, abrir_driver=driver)
        )
        yield contexto

    def ouvinte_quebrado(_comanda_id):
        raise RuntimeError("a tela de Mesas explodiu")

    app = criar_app(abrir_contexto, ouvinte_quebrado)
    with TestClient(app, raise_server_exceptions=False) as cliente:
        resposta = cliente.post(
            "/api/v1/pedidos",
            headers=cabecalho,
            json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
        )

    assert resposta.status_code == 201
    # E a venda está lá, inteira: o pedido não depende de quem escuta.
    assert uow.itens.listar_por_comanda(resposta.json()["comanda_id"])


def test_sem_ninguem_escutando_o_pedido_passa_igual(
    api, cabecalho, mesa, produto, caixa_do_gerente
):
    """O padrão mudo: servidor de pé sem janela do outro lado (e a suíte de contrato)."""
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 201
