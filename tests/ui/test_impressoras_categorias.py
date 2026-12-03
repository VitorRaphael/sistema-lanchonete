"""Checklist de categorias da tela de Impressoras (A1-06): contador e reversão."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel

from sistema_lanchonete.services.cardapio_service import CardapioService
from sistema_lanchonete.services.exceptions import RegraDeNegocioError
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.ui.views.impressoras_view import ImpressorasView, _LinhaCategoria


@pytest.fixture
def tela(qapp, uow, auth, gerente):
    cardapio = CardapioService(uow, auth)
    cardapio.criar_impressora("Cozinha")
    cardapio.criar_categoria("Lanches")
    view = ImpressorasView(cardapio, ImpressaoService(uow, auth))
    view.resize(1366, 738)
    view.show()
    view.atualizar()
    view._tabela.selectRow(0)
    yield view, cardapio
    view.deleteLater()


def _contador_da_linha(view: ImpressorasView, linha: int = 0) -> str:
    return view._tabela.cellWidget(linha, 1).findChild(QLabel, "impressoraSubLabel").text()


def _clicar_na_categoria(view: ImpressorasView) -> _LinhaCategoria:
    linha = view.findChildren(_LinhaCategoria)[0]
    QTest.mouseClick(linha, Qt.MouseButton.LeftButton)
    return linha


def test_marcar_categoria_atualiza_o_contador_da_tabela(tela):
    view, cardapio = tela
    assert _contador_da_linha(view) == "0 CATEGORIAS"

    _clicar_na_categoria(view)

    assert _contador_da_linha(view) == "1 CATEGORIA"


def test_desmarcar_categoria_volta_o_contador(tela):
    view, cardapio = tela
    linha = _clicar_na_categoria(view)

    QTest.mouseClick(linha, Qt.MouseButton.LeftButton)

    assert _contador_da_linha(view) == "0 CATEGORIAS"


def test_falha_na_gravacao_reverte_o_checkbox(tela, monkeypatch):
    view, cardapio = tela

    def recusar(*_args, **_kwargs):
        raise RegraDeNegocioError("Categoria arquivada.")

    monkeypatch.setattr(cardapio, "associar_impressora", recusar)

    linha = _clicar_na_categoria(view)

    assert linha._marcada is False
    assert linha.property("marcada") == "false"
    assert _contador_da_linha(view) == "0 CATEGORIAS"
