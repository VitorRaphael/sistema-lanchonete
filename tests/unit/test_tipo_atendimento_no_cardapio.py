"""A dona decide no Cardápio o que vai para a chapa (P8).

Produto novo nasce pronto; o formulário grava a escolha e a edição a mantém
quando não se fala dela.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import TipoAtendimento
from sistema_lanchonete.services.cardapio_service import CardapioService


@pytest.fixture
def cardapio(uow, auth, gerente):
    return CardapioService(uow, auth)


def test_produto_novo_nasce_pronto(cardapio, categoria):
    produto = cardapio.criar_produto("Coxinha", Decimal("7.50"), categoria.id)
    assert produto.tipo_atendimento is TipoAtendimento.PRONTO


def test_produto_da_chapa_e_gravado(cardapio, categoria):
    produto = cardapio.criar_produto(
        "Misto quente", Decimal("9"), categoria.id, tipo_atendimento=TipoAtendimento.PREPARO_LOCAL
    )
    assert cardapio.buscar_produto(produto.id).tipo_atendimento is TipoAtendimento.PREPARO_LOCAL


def test_editar_sem_falar_do_preparo_mantem_e_falando_troca(cardapio, categoria):
    produto = cardapio.criar_produto(
        "Misto quente", Decimal("9"), categoria.id, tipo_atendimento=TipoAtendimento.PREPARO_LOCAL
    )
    cardapio.atualizar_produto(produto.id, "Misto quente", Decimal("10"), None, categoria.id)
    assert cardapio.buscar_produto(produto.id).tipo_atendimento is TipoAtendimento.PREPARO_LOCAL

    cardapio.atualizar_produto(
        produto.id, "Misto quente", Decimal("10"), None, categoria.id, tipo_atendimento=TipoAtendimento.PRONTO
    )
    assert cardapio.buscar_produto(produto.id).tipo_atendimento is TipoAtendimento.PRONTO
