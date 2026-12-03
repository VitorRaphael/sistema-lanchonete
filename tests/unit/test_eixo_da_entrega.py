"""O eixo da entrega do pedido, independente do eixo do dinheiro.

Regras (docs/plano-fase-0.md, "Modelo do pedido: dois eixos"):
- pedido não pago não tem situação de entrega;
- ao pagar, só itens prontos → SEM_PREPARO; algum item da chapa → EM_PREPARO;
- "Marcar como entregue" leva a ENTREGUE e "Desfazer" volta a EM_PREPARO,
  sem nunca tocar no status do dinheiro;
- totem e balcão dividem a mesma sequência de números (D02).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import (
    FormaPagamento,
    SituacaoPreparo,
    StatusComanda,
    TipoAtendimento,
)
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.services.comanda_service import (
    NA_FILA_AGUARDANDO_PAGAMENTO,
    NA_FILA_EM_PREPARO,
    ComandaService,
    ItemParaLancar,
)
from sistema_lanchonete.services.exceptions import RegraDeNegocioError
from sistema_lanchonete.services.pagamento_service import PagamentoService


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


@pytest.fixture
def refrigerante(uow, categoria):
    return uow.produtos.salvar(
        Produto(nome="Refrigerante lata", preco=Decimal("6.00"), categoria_id=categoria.id)
    )


@pytest.fixture
def misto(uow, categoria):
    return uow.produtos.salvar(
        Produto(
            nome="Misto quente",
            preco=Decimal("9.00"),
            categoria_id=categoria.id,
            tipo_atendimento=TipoAtendimento.PREPARO_LOCAL,
        )
    )


def _pagar(pagamentos, comanda, valor):
    pagamentos.registrar(comanda.id, FormaPagamento.PIX, Decimal(valor))


def test_produto_novo_nasce_pronto(uow, categoria):
    produto = uow.produtos.salvar(Produto(nome="Bala", preco=Decimal("1.00"), categoria_id=categoria.id))
    uow.commit()
    assert produto.tipo_atendimento is TipoAtendimento.PRONTO


def test_pedido_nao_pago_nao_tem_situacao_de_entrega(comandas, gerente, caixa_aberto, refrigerante):
    pedido = comandas.criar_pedido_balcao([ItemParaLancar(refrigerante.id, 1)])
    assert pedido.status is StatusComanda.ABERTA
    assert pedido.preparo is None


def test_so_itens_prontos_saem_sem_preparo(comandas, pagamentos, gerente, caixa_aberto, refrigerante):
    pedido = comandas.criar_pedido_balcao([ItemParaLancar(refrigerante.id, 2)])
    _pagar(pagamentos, pedido, "12.00")
    pedido = comandas.buscar(pedido.id)
    assert pedido.status is StatusComanda.FECHADA
    assert pedido.preparo is SituacaoPreparo.SEM_PREPARO
    assert comandas.fila() == []


def test_um_item_da_chapa_deixa_o_pedido_em_preparo(
    comandas, pagamentos, gerente, caixa_aberto, refrigerante, misto
):
    pedido = comandas.criar_pedido_balcao(
        [ItemParaLancar(refrigerante.id, 1), ItemParaLancar(misto.id, 1)]
    )
    _pagar(pagamentos, pedido, "15.00")
    assert comandas.buscar(pedido.id).preparo is SituacaoPreparo.EM_PREPARO
    [cartao] = comandas.fila()
    assert cartao.situacao == NA_FILA_EM_PREPARO
    assert cartao.numero == pedido.numero_pedido


def test_item_da_chapa_cancelado_nao_conta(comandas, pagamentos, gerente, caixa_aberto, refrigerante, misto):
    pedido = comandas.criar_pedido_balcao(
        [ItemParaLancar(refrigerante.id, 1), ItemParaLancar(misto.id, 1)]
    )
    [_, item_misto] = sorted(comandas.listar_itens(pedido.id), key=lambda i: i.id)
    item_misto.cancelado = True
    comandas.uow.commit()
    _pagar(pagamentos, pedido, "6.00")
    assert comandas.buscar(pedido.id).preparo is SituacaoPreparo.SEM_PREPARO


def test_marcar_entregue_e_desfazer_nao_mexem_no_dinheiro(
    comandas, pagamentos, gerente, caixa_aberto, misto
):
    pedido = comandas.criar_pedido_balcao([ItemParaLancar(misto.id, 1)])
    _pagar(pagamentos, pedido, "9.00")

    entregue = comandas.marcar_entregue(pedido.id)
    assert entregue.preparo is SituacaoPreparo.ENTREGUE
    assert entregue.entregue_em is not None
    assert entregue.status is StatusComanda.FECHADA
    assert comandas.fila() == []
    assert [c.id for c in comandas.entregues_recentes()] == [pedido.id]

    de_volta = comandas.desfazer_entrega(pedido.id)
    assert de_volta.preparo is SituacaoPreparo.EM_PREPARO
    assert de_volta.entregue_em is None
    assert de_volta.status is StatusComanda.FECHADA
    assert [c.comanda_id for c in comandas.fila()] == [pedido.id]
    assert comandas.entregues_recentes() == []


def test_nao_se_entrega_pedido_nao_pago_nem_duas_vezes(
    comandas, pagamentos, gerente, caixa_aberto, misto
):
    pedido = comandas.criar_pedido_balcao([ItemParaLancar(misto.id, 1)])
    with pytest.raises(RegraDeNegocioError):
        comandas.marcar_entregue(pedido.id)
    _pagar(pagamentos, pedido, "9.00")
    comandas.marcar_entregue(pedido.id)
    with pytest.raises(RegraDeNegocioError):
        comandas.marcar_entregue(pedido.id)


def test_nao_se_desfaz_o_que_nao_foi_entregue(comandas, pagamentos, gerente, caixa_aberto, misto):
    pedido = comandas.criar_pedido_balcao([ItemParaLancar(misto.id, 1)])
    _pagar(pagamentos, pedido, "9.00")
    with pytest.raises(RegraDeNegocioError):
        comandas.desfazer_entrega(pedido.id)


def test_totem_e_balcao_dividem_a_mesma_sequencia(comandas, gerente, caixa_aberto, refrigerante):
    item = [ItemParaLancar(refrigerante.id, 1)]
    primeiro = comandas.criar_pedido_balcao(item)
    segundo = comandas.criar_pedido_totem(item, "chave-1").comanda
    terceiro = comandas.criar_pedido_balcao(item)
    assert [primeiro.numero_pedido, segundo.numero_pedido, terceiro.numero_pedido] == [1, 2, 3]
    assert [primeiro.origem, segundo.origem] == ["BALCAO", "TOTEM"]


def test_fila_poe_aguardando_antes_de_em_preparo(
    comandas, pagamentos, gerente, caixa_aberto, refrigerante, misto
):
    pago = comandas.criar_pedido_balcao([ItemParaLancar(misto.id, 1)])
    _pagar(pagamentos, pago, "9.00")
    esperando = comandas.criar_pedido_totem([ItemParaLancar(refrigerante.id, 3)], "chave-2").comanda

    fila = comandas.fila()
    assert [(c.comanda_id, c.situacao) for c in fila] == [
        (esperando.id, NA_FILA_AGUARDANDO_PAGAMENTO),
        (pago.id, NA_FILA_EM_PREPARO),
    ]
    assert fila[0].total == Decimal("18.00")
    assert fila[0].quantidade_itens == 3
    assert fila[0].aguardando_pagamento


def test_pedido_balcao_sem_item_e_recusado(comandas, gerente, caixa_aberto):
    with pytest.raises(RegraDeNegocioError):
        comandas.criar_pedido_balcao([])


def test_pedido_balcao_sem_caixa_aberto_e_recusado(comandas, gerente, refrigerante):
    with pytest.raises(RegraDeNegocioError):
        comandas.criar_pedido_balcao([ItemParaLancar(refrigerante.id, 1)])
