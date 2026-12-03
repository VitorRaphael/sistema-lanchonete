"""Pedido novo do totem aparece sozinho na fila, sem o caixa tocar em nada.

O servidor local avisa a janela pela `PonteDoServidor` (`pedido_recebido`), e
a janela recarrega a fila se ela estiver na tela. Fora dela, não mexe: a fila
é relida ao voltar.
"""

from __future__ import annotations

import uuid

import pytest

from sistema_lanchonete.services.comanda_service import ItemParaLancar
from sistema_lanchonete.ui.main_window import MainWindow


@pytest.fixture
def janela(qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios, gerente, caixa_aberto):
    tela = MainWindow(auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios)
    tela._navegar("Pedidos")  # a sessão já vem aberta pela fixture `gerente`
    yield tela
    tela.deleteLater()


def _pedido_do_totem(comandas, produto):
    return comandas.criar_pedido_totem([ItemParaLancar(produto.id, 1)], str(uuid.uuid4())).comanda


def test_pedido_do_totem_entra_na_fila_aberta(janela, comandas, produto):
    assert janela._paginas.currentWidget() is janela._fila_view
    assert janela._fila_view.cartoes == []

    comanda = _pedido_do_totem(comandas, produto)
    janela._ao_pedido_do_celular(comanda.id)

    assert [c.pedido.comanda_id for c in janela._fila_view.cartoes] == [comanda.id]


def test_fora_da_fila_o_pedido_aparece_ao_voltar(janela, comandas, produto):
    janela._mostrar_pagina(janela._caixa_view)
    comanda = _pedido_do_totem(comandas, produto)
    janela._ao_pedido_do_celular(comanda.id)
    assert janela._fila_view.cartoes == []

    janela._navegar("Pedidos")

    assert [c.pedido.comanda_id for c in janela._fila_view.cartoes] == [comanda.id]
