"""A grade de mesas: seis fileiras de dez, sem rolar para o lado. Ver §9.24 e §9.35.

O desenho do Vitor (2026-11-24) é fixo: as sessenta mesas do salão em seis
fileiras de dez cartões, e os cartões esticam para preencher o quadro.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget
from PySide6.QtCore import Qt

from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.ui.views.mesas_view import COLUNAS_DA_GRADE, MesasView, _CartaoMesa

MESAS_DO_SALAO = 60
ALTURA_DA_PAGINA_PX = 900
# A largura da página de conteúdo em cada resolução: a janela maximizada,
# menos a sidebar (212px) e as margens da coluna de conteúdo (24px de cada
# lado) — `MainWindow._montar_shell`. É dentro dela que a tela de Mesas mora.
PAGINAS = {
    "1280": 1280 - 212 - 48,
    "1366": 1366 - 212 - 48,
    "1440": 1440 - 212 - 48,
    "1600": 1600 - 212 - 48,
    "1920": 1920 - 212 - 48,
}


@pytest.fixture
def salao(qapp, comandas, gerente, produto, caixa_aberto, uow):
    """As sessenta mesas do food truck, uma delas ocupada, numa página de
    conteúdo do tamanho que a janela tem."""
    mesas = [uow.mesas.salvar(Mesa(numero=numero)) for numero in range(1, MESAS_DO_SALAO + 1)]
    comanda = comandas.abrir_por_mesa(mesas[2].id)
    comandas.lancar_item(comanda.id, produto.id, 2)

    pagina = QWidget()
    layout = QVBoxLayout(pagina)
    layout.setContentsMargins(0, 0, 0, 0)
    view = MesasView(comandas)
    layout.addWidget(view)
    pagina.show()
    yield pagina, view
    pagina.close()
    pagina.deleteLater()


def _na_largura(qapp, pagina: QWidget, largura: int) -> None:
    pagina.setFixedSize(largura, ALTURA_DA_PAGINA_PX)
    # Várias voltas: a `QScrollArea` só decide a barra vertical depois de o
    # layout de dentro se acomodar (mesmo cuidado de `test_mesas_ocupadas_
    # em_vermelho.py`).
    for _ in range(10):
        qapp.processEvents()


def _rolagem_da_grade(view: MesasView) -> QScrollArea:
    return next(r for r in view.findChildren(QScrollArea) if r.widget().findChildren(_CartaoMesa))


def _cartoes(view: MesasView) -> list[_CartaoMesa]:
    cartoes = _rolagem_da_grade(view).widget().findChildren(_CartaoMesa)
    assert len(cartoes) == MESAS_DO_SALAO
    return cartoes


def _colunas(cartoes: list[_CartaoMesa]) -> int:
    return len({c.x() for c in cartoes})


def _fileiras(cartoes: list[_CartaoMesa]) -> int:
    return len({c.y() for c in cartoes})


@pytest.mark.parametrize("resolucao", PAGINAS)
def test_sessenta_mesas_ficam_em_seis_fileiras_de_dez(qapp, salao, resolucao):
    pagina, view = salao
    _na_largura(qapp, pagina, PAGINAS[resolucao])
    cartoes = _cartoes(view)
    assert COLUNAS_DA_GRADE == 10
    assert _colunas(cartoes) == 10
    assert _fileiras(cartoes) == 6


@pytest.mark.parametrize("resolucao", PAGINAS)
def test_nenhuma_mesa_fica_atras_da_borda_direita(qapp, salao, resolucao):
    pagina, view = salao
    _na_largura(qapp, pagina, PAGINAS[resolucao])
    rolagem = _rolagem_da_grade(view)
    area = rolagem.viewport().width()

    cortadas = [c for c in _cartoes(view) if c.x() + c.width() > area]
    assert not cortadas
    assert rolagem.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert rolagem.horizontalScrollBar().maximum() == 0


def test_os_cartoes_preenchem_a_altura_do_quadro(qapp, salao):
    pagina, view = salao
    _na_largura(qapp, pagina, PAGINAS["1920"])
    rolagem = _rolagem_da_grade(view)
    cartoes = _cartoes(view)
    assert rolagem.verticalScrollBar().maximum() == 0
    fundo = max(c.y() + c.height() for c in cartoes)
    assert fundo == rolagem.viewport().height()


def test_redimensionar_nao_recria_cartao(qapp, salao):
    pagina, view = salao
    _na_largura(qapp, pagina, PAGINAS["1366"])
    antes = set(map(id, _cartoes(view)))
    for resolucao in ("1920", "1280", "1366"):
        _na_largura(qapp, pagina, PAGINAS[resolucao])
    assert set(map(id, _cartoes(view))) == antes
