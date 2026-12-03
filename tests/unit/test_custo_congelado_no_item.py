"""O custo congelado na linha da venda, e a hora do lançamento (`e7c3b5a90d14`).

O que está trancado aqui é uma propriedade só, dita de vários ângulos: **o lucro
de uma venda passada não muda quando o cadastro muda.** Antes desta revisão
`itens_comanda` congelava o preço de venda e não o custo, então todo relatório de
lucro lia `produtos.custo` de HOJE — mudar o custo de um produto reescrevia
retroativamente a margem de todas as vendas dele, e o app do dono (V2 Fase 4)
mostraria um faturamento estável com um lucro que se mexe sozinho.

A segunda propriedade, que é a que dá honestidade à primeira: **ausência não é
zero.** `custo_unit_congelado IS NULL` quer dizer "nesta venda não sabíamos o
custo" — nunca "custou zero". Vale para item anterior à migração e para item de
produto sem custo informado, que era o estado dos 193 produtos do cardápio real.
"""
from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.services.cardapio_service import margem_percentual
from sistema_lanchonete.services.comanda_service import ComandaService


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def comanda(comandas, gerente, caixa_aberto, mesa):
    return comandas.abrir_por_mesa(mesa.id)


@pytest.fixture
def com_custo(uow, categoria):
    """Produto de R$ 10,00 que custa R$ 4,00 — margem de 60%."""
    return uow.produtos.salvar(
        Produto(
            nome="X-Burger",
            preco=Decimal("10.00"),
            custo=Decimal("4.00"),
            categoria_id=categoria.id,
        )
    )


@pytest.fixture
def sem_custo(uow, categoria):
    """Produto sem custo informado — o estado de todo o cardápio real."""
    return uow.produtos.salvar(
        Produto(nome="Refri", preco=Decimal("6.50"), custo=None, categoria_id=categoria.id)
    )


# ----------------------------------------------------------------------
# O congelamento
# ----------------------------------------------------------------------


def test_o_custo_do_cadastro_e_copiado_na_linha_da_venda(comandas, comanda, com_custo):
    item = comandas.lancar_item(comanda.id, com_custo.id, 2)

    assert item.custo_unit_congelado == Decimal("4.00")
    # A outra metade da comparação, congelada no MESMO instante.
    assert item.preco_unit_congelado == Decimal("10.00")


def test_mudar_o_custo_do_produto_nao_mexe_na_venda_ja_lancada(
    comandas, comanda, com_custo, uow
):
    """O teste que é a razão de a coluna existir.

    Antes desta revisão não havia o que afirmar aqui: o custo da venda ERA o
    custo do cadastro, então o lucro de ontem mudava hoje sem ninguém mexer na
    venda.
    """
    item = comandas.lancar_item(comanda.id, com_custo.id, 1)

    com_custo.custo = Decimal("9.00")  # o fornecedor aumentou
    uow.produtos.salvar(com_custo)
    uow.commit()
    uow.session.refresh(item)

    assert item.custo_unit_congelado == Decimal("4.00")
    assert com_custo.custo == Decimal("9.00")


def test_mudar_o_preco_do_produto_tambem_nao_mexe(comandas, comanda, com_custo, uow):
    """Cinto do §3.6, agora com as duas colunas juntas: uma venda fechada é um
    retrato dos dois lados, e não de um só."""
    item = comandas.lancar_item(comanda.id, com_custo.id, 1)

    com_custo.preco = Decimal("18.00")
    com_custo.custo = Decimal("7.00")
    uow.produtos.salvar(com_custo)
    uow.commit()
    uow.session.refresh(item)

    assert item.preco_unit_congelado == Decimal("10.00")
    assert item.custo_unit_congelado == Decimal("4.00")


# ----------------------------------------------------------------------
# Ausência não é zero
# ----------------------------------------------------------------------


def test_produto_sem_custo_gera_item_sem_custo_conhecido(comandas, comanda, sem_custo):
    item = comandas.lancar_item(comanda.id, sem_custo.id, 1)

    assert item.custo_unit_congelado is None


def test_custo_zero_cadastrado_congela_zero_e_nao_none(comandas, comanda, uow, categoria):
    """As duas ausências separadas, lado a lado com o teste de cima.

    Sem este par, "produto sem custo gera item sem custo" poderia ser satisfeito
    tratando todo zero como ausente — e o gerente que afirma "este brinde não me
    custa nada" seria reescrito para "não sei quanto custa".
    """
    brinde = uow.produtos.salvar(
        Produto(
            nome="Brinde", preco=Decimal("1.00"), custo=Decimal("0.00"), categoria_id=categoria.id
        )
    )

    item = comandas.lancar_item(comanda.id, brinde.id, 1)

    assert item.custo_unit_congelado == Decimal("0.00")
    assert item.custo_unit_congelado is not None


def test_preencher_o_custo_depois_nao_conserta_a_venda_antiga(
    comandas, comanda, sem_custo, uow
):
    """E não deve conservar: o item foi vendido quando o custo era desconhecido.

    Este é o teste que impede o "conserto" tentador — varrer os itens sem custo e
    preenchê-los com o cadastro atual. Ele produziria um lucro histórico que
    parece medido e é chutado, indistinguível do que foi de fato observado.
    """
    item = comandas.lancar_item(comanda.id, sem_custo.id, 1)

    sem_custo.custo = Decimal("2.00")
    uow.produtos.salvar(sem_custo)
    uow.commit()
    uow.session.refresh(item)

    assert item.custo_unit_congelado is None


# ----------------------------------------------------------------------
# A hora do lançamento
# ----------------------------------------------------------------------


def test_o_item_guarda_a_hora_em_que_foi_lancado(comandas, comanda, com_custo):
    antes = datetime.now()
    item = comandas.lancar_item(comanda.id, com_custo.id, 1)
    depois = datetime.now()

    assert item.lancado_em is not None
    assert antes <= item.lancado_em <= depois


def test_a_hora_do_item_e_do_item_e_nao_da_comanda(comandas, comanda, com_custo, sem_custo):
    """Dois itens da mesma conta têm horas próprias.

    É a razão de a coluna não ser derivada de `comanda.aberta_em`: a pergunta que
    ela responde ("a que hora este produto sai mais") é por item, e a conta pode
    ficar aberta horas.
    """
    primeiro = comandas.lancar_item(comanda.id, com_custo.id, 1)
    segundo = comandas.lancar_item(comanda.id, sem_custo.id, 1)

    assert primeiro.lancado_em is not None
    assert segundo.lancado_em is not None
    assert primeiro.lancado_em <= segundo.lancado_em


# ----------------------------------------------------------------------
# `margem_percentual`: custo ausente não é margem cheia
# ----------------------------------------------------------------------


def test_margem_de_custo_ausente_e_desconhecida_e_nao_cem_por_cento():
    """O defeito que a conferência do banco revelou, isolado numa linha.

    Era `custo or ZERO`, e com isso os 193 produtos do cardápio real — todos sem
    custo — apareciam com 100% de margem: o número mais otimista possível,
    exatamente onde não havia informação.
    """
    assert margem_percentual(Decimal("10.00"), None) is None


@pytest.mark.parametrize(
    "preco, custo, esperado",
    [
        (Decimal("10.00"), Decimal("4.00"), 60.0),
        (Decimal("10.00"), Decimal("0.00"), 100.0),  # zero DIGITADO é margem cheia
        (Decimal("10.00"), Decimal("12.00"), -20.0),  # prejuízo continua visível
    ],
)
def test_margem_com_custo_informado_nao_mudou(preco, custo, esperado):
    assert margem_percentual(preco, custo) == pytest.approx(esperado)
