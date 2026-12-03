"""O cabeçalho e a grade de Mesas, no desenho do mockup do Vitor.

Cartão branco com "Mesas" e o turno ao centro, os filtros e o "Totem N" logo
abaixo, e o "+ Pedido Balcão" no canto. Sem o painel da direita: as comandas sem
mesa abrem a partir dos botões do cabeçalho: o balcão numa janela, o totem na
tela própria dele (`tests/ui/test_totem_view.py`).
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from PySide6.QtWidgets import QDialog, QPushButton

from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.services.comanda_service import ItemParaLancar
from sistema_lanchonete.ui.views.mesas_view import MesasView


@pytest.fixture
def salao(qapp, comandas, uow, gerente, caixa_aberto):
    for numero in range(1, 6):
        uow.mesas.salvar(Mesa(numero=numero))
    uow.commit()
    view = MesasView(comandas)
    yield view
    view.deleteLater()


def test_so_ha_tres_filtros_e_nenhum_e_fechando(salao):
    assert list(salao._botoes_filtro) == ["todas", "livres", "ocupadas"]
    assert [b.text() for b in salao._botoes_filtro.values()] == ["TODAS  5", "LIVRES  5", "OCUPADAS  0"]


def test_o_turno_vai_embaixo_do_titulo(salao):
    assert "mesas" in salao._label_legenda.text().lower(), "sem turno, mostra quantas mesas há"

    salao.definir_identidade("Caixa Turno - Manhã")

    assert salao._label_legenda.text() == "Caixa Turno - Manhã"


def test_o_painel_da_direita_saiu(salao):
    for nome in ("_montar_painel_direito", "_mini_stats", "_label_total_aberto", "_barra_ocupacao", "_so_totem"):
        assert not hasattr(salao, nome), nome


def test_o_botao_de_pedido_balcao_continua_no_cabecalho(salao):
    assert salao._botao_pedido_balcao.text().strip().endswith("Pedido Balcão")


def test_o_botao_balcao_so_aparece_com_comanda_de_balcao_em_andamento(salao, comandas, produto):
    assert salao._botao_balcao.isHidden()

    balcao = comandas.abrir_balcao()
    comandas.lancar_item(balcao.id, produto.id, 1)
    salao.carregar_mesas()

    assert not salao._botao_balcao.isHidden()
    assert salao._botao_balcao.text() == "Balcão  1"


def test_o_botao_totem_conta_os_pedidos_e_pede_a_tela_do_totem(salao, comandas, produto):
    import uuid

    comandas.criar_pedido_totem([ItemParaLancar(produto.id, 2)], str(uuid.uuid4()))
    salao.carregar_mesas()
    assert salao._botao_totem.text() == "Totem  1"
    pedidos = []
    salao.totem_aberto.connect(lambda: pedidos.append(True))

    salao._botao_totem.click()

    assert pedidos == [True], "o Totem abre uma tela própria, não a listinha"
