"""O retrato que sobe (V2 Fase 3).

O que estes testes protegem é o número que o dono vai ver de casa: dinheiro em
texto, item cancelado visível, e nome escrito em vez de id.
"""

from datetime import datetime
from decimal import Decimal

from sistema_lanchonete.domain.enums import FormaPagamento, StatusCaixa, TipoMovimento
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.nuvem.documentos import (
    documento_da_venda,
    documento_do_movimento,
    documento_do_turno,
    id_do_documento,
    instante,
    reais,
)
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.pagamento_service import PagamentoService
from tests.conftest import PIN_GERENTE

import pytest


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


def test_dinheiro_sai_como_texto_de_duas_casas():
    """JSON só tem float, e float vira centavo errado no fechamento."""
    assert reais(Decimal("38")) == "38.00"
    assert reais(Decimal("2.345")) == "2.35"  # ROUND_HALF_UP, igual ao resto do sistema
    assert isinstance(reais(10), str)


def test_ausencia_de_valor_nao_vira_zero():
    """Gaveta não contada não é gaveta vazia."""
    assert reais(None) is None


def test_instante_sai_em_iso_sem_fuso():
    assert instante(datetime(2026, 9, 25, 14, 30, 5)) == "2026-09-25T14:30:05"
    assert instante(None) is None


def test_o_id_do_documento_e_derivado_e_nao_sorteado():
    """É o que faz o reenvio sobrescrever em vez de duplicar a venda no dashboard."""
    assert id_do_documento("VENDA", 17) == "venda-17"
    assert id_do_documento("VENDA", 17) == id_do_documento("VENDA", 17)


def test_a_venda_sobe_com_totais_prontos_e_nomes_escritos(
    uow, comandas, mesa, produto, gerente, caixa_aberto
):
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=3)
    comanda.fechada_em = datetime(2026, 9, 25, 21, 0)
    uow.commit()

    documento = documento_da_venda(comanda)

    assert documento["mesa"] == mesa.numero
    assert documento["itens"][0]["produto"] == "X-Burger"
    assert documento["itens"][0]["categoria"] == "Lanches"
    assert documento["itens"][0]["total"] == "30.00"
    assert documento["valor_bruto"] == "30.00"
    assert documento["valor_total"] == "30.00"
    assert documento["fechada_em"] == "2026-09-25T21:00:00"


def test_o_item_cancelado_entra_marcado_e_fora_do_total(
    uow, comandas, mesa, produto, gerente, caixa_aberto
):
    """O cancelamento é o que o dono não vê de casa — esconder seria o pior erro."""
    comanda = comandas.abrir_por_mesa(mesa.id)
    item = comandas.lancar_item(comanda.id, produto.id, quantidade=2)
    comandas.cancelar_item(item.id, "Cliente desistiu", PIN_GERENTE)
    comandas.lancar_item(comanda.id, produto.id, quantidade=1)
    uow.commit()

    documento = documento_da_venda(comanda)
    cancelados = [linha for linha in documento["itens"] if linha["cancelado"]]

    assert len(cancelados) == 1
    assert cancelados[0]["motivo_cancelamento"] == "Cliente desistiu"
    assert documento["valor_total"] == "10.00"


def test_documento_da_venda_nao_publica_valor_desconto(
    uow, comandas, mesa, produto, gerente, caixa_aberto
):
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=5)
    uow.commit()

    documento = documento_da_venda(comanda)

    assert documento["valor_bruto"] == "50.00"
    assert "valor_desconto" not in documento
    assert documento["valor_total"] == "50.00"


def test_o_pagamento_sobe_com_a_forma_e_o_troco(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=1)
    pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal("10.00"))
    uow.commit()

    documento = documento_da_venda(comanda)

    assert documento["pagamentos"][0]["forma"] == "DINHEIRO"
    assert documento["pagamentos"][0]["valor"] == "10.00"


def test_o_turno_sobe_sem_recalcular_diferenca(uow, caixa_aberto, gerente):
    """A diferença é regra do CaixaService: uma segunda fórmula viraria dois relatórios."""
    caixa_aberto.status = StatusCaixa.FECHADO
    caixa_aberto.fechado_em = datetime(2026, 9, 25, 23, 0)
    caixa_aberto.valor_contado_dinheiro = Decimal("340.00")
    uow.commit()

    documento = documento_do_turno(caixa_aberto)

    assert documento["status"] == "FECHADO"
    assert documento["valor_abertura"] == "100.00"
    assert documento["valor_contado_dinheiro"] == "340.00"
    assert documento["valor_contado_maquininha"] is None
    assert "diferenca" not in documento


def test_o_movimento_sobe_separado_da_venda(uow, caixa_aberto, gerente):
    """Sangria e despesa somem de um dashboard montado só sobre vendas."""
    movimento = uow.movimentos.salvar(
        MovimentoCaixa(
            tipo=TipoMovimento.SANGRIA,
            valor=Decimal("200.00"),
            descricao="Retirada do meio-dia",
            registrado_em=datetime(2026, 9, 25, 12, 0),
            caixa_id=caixa_aberto.id,
            usuario_id=gerente.id,
        )
    )
    uow.commit()

    documento = documento_do_movimento(movimento)

    assert documento["movimento"] == "SANGRIA"
    assert documento["valor"] == "200.00"
    assert documento["operador"] == "Gerente"
    assert documento["turno_id"] == caixa_aberto.id


# ----------------------------------------------------------------------
# Custo e lucro na linha (`e7c3b5a90d14`)
# ----------------------------------------------------------------------


def test_a_linha_sobe_com_custo_e_lucro_prontos(
    uow, comandas, mesa, gerente, caixa_aberto, categoria
):
    """O lucro é calculado AQUI, e não no dashboard.

    Mesma regra do `total` da linha: a definição de lucro mora num lugar só. Se o
    app do dono subtraísse por conta própria, a primeira mudança de regra (um
    desconto que entra no custo, por exemplo) teria que ser feita em dois lugares
    e divergiria no primeiro esquecimento.
    """
    from sistema_lanchonete.domain.produto import Produto

    lanche = uow.produtos.salvar(
        Produto(
            nome="X-Bacon",
            preco=Decimal("15.00"),
            custo=Decimal("6.00"),
            categoria_id=categoria.id,
        )
    )
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, lanche.id, quantidade=3)
    uow.commit()

    linha = documento_da_venda(comanda)["itens"][0]

    assert linha["preco_unitario"] == "15.00"
    assert linha["custo_unitario"] == "6.00"
    assert linha["custo_total"] == "18.00"
    assert linha["lucro_total"] == "27.00"  # (15 - 6) * 3
    assert linha["total"] == "45.00"


def test_custo_desconhecido_sobe_como_nulo_e_nao_como_lucro_cheio(
    uow, comandas, mesa, produto, gerente, caixa_aberto
):
    """A fixture `produto` não tem custo informado — o estado do cardápio real.

    O `None` aqui é o que impede o dashboard de somar essa venda como lucro
    integral. Se subisse `"45.00"` de lucro sobre custo nenhum, o app do dono
    mostraria a margem mais otimista possível exatamente onde não há informação, e
    ninguém saberia que aquele número foi inventado.
    """
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=2)
    uow.commit()

    linha = documento_da_venda(comanda)["itens"][0]

    assert linha["custo_unitario"] is None
    assert linha["custo_total"] is None
    assert linha["lucro_total"] is None
    # O que é conhecido continua subindo normalmente.
    assert linha["total"] == "20.00"


def test_a_hora_do_lancamento_sobe_na_linha(
    uow, comandas, mesa, produto, gerente, caixa_aberto
):
    comanda = comandas.abrir_por_mesa(mesa.id)
    item = comandas.lancar_item(comanda.id, produto.id, quantidade=1)
    uow.commit()

    linha = documento_da_venda(comanda)["itens"][0]

    assert linha["lancado_em"] == instante(item.lancado_em)
    assert linha["lancado_em"] is not None
