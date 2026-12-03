"""Ações do topo de Relatórios (A1-05): só valem com um turno selecionado,
e os modais de fechamento fecham uma vez só."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from PySide6.QtWidgets import QDialogButtonBox

from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.ui.views.historico_caixa_view import _CancelamentosDialog
from sistema_lanchonete.ui.views.relatorios_view import RelatoriosView
from sistema_lanchonete.ui.widgets.comprovante_dialog import ComprovanteFechamentoDialog


@pytest.fixture
def turno_fechado_hoje(uow, caixas_service, gerente):
    caixa = uow.caixas.salvar(Caixa(valor_abertura=Decimal("100.00"), aberto_em=datetime.now()))
    caixas_service.fechar(caixa.id, Decimal("100.00"), Decimal("0"))
    return caixa


@pytest.fixture
def tela(qapp, caixas_service, auth, impressao, funcionarios, turno_fechado_hoje):
    relatorios = RelatoriosView(caixas_service, auth, impressao, funcionarios)
    relatorios.atualizar()
    return relatorios


def _botoes(tela):
    return tela._botao_cancelamentos, tela._botao_reimprimir


def test_botoes_ficam_desabilitados_sem_turno_selecionado(tela):
    assert tela._historico_view._tabela.rowCount() == 1
    assert [b.isEnabled() for b in _botoes(tela)] == [False, False]


def test_botoes_habilitam_ao_selecionar_um_turno_e_voltam_ao_trocar_de_mes(tela):
    tabela = tela._historico_view._tabela

    tabela.selectRow(0)
    assert [b.isEnabled() for b in _botoes(tela)] == [True, True]

    tela._historico_view._filtro._seletor_mes.setCurrentIndex(1)  # mês sem turnos
    assert [b.isEnabled() for b in _botoes(tela)] == [False, False]


def test_botoes_ficam_desabilitados_no_dashboard(tela):
    tela._historico_view._tabela.selectRow(0)

    tela._selecionar_aba(1)

    assert [b.isEnabled() for b in _botoes(tela)] == [False, False]


def _fechar_pelo_botao_close(dialogo):
    terminou: list[int] = []
    dialogo.finished.connect(terminou.append)
    dialogo.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close).click()
    return terminou


def test_comprovante_fecha_uma_vez_so_e_como_rejeitado(qapp, caixas_service, turno_fechado_hoje):
    dialogo = ComprovanteFechamentoDialog(turno_fechado_hoje, "texto")

    assert _fechar_pelo_botao_close(dialogo) == [0]


def test_cancelamentos_fecha_uma_vez_so_e_como_rejeitado(qapp, caixas_service, turno_fechado_hoje):
    resumo = caixas_service.resumo_cancelamentos(turno_fechado_hoje.id)
    dialogo = _CancelamentosDialog("Fechamento", resumo)

    assert _fechar_pelo_botao_close(dialogo) == [0]


def test_subtitulo_mostra_a_cidade_da_loja_e_nao_um_nome_fixo(tela, auth):
    """A1-09: "· unidade Centro" era fixo."""
    auth.loja_config.salvar_dados_da_loja(None, "Sorocaba", None)

    tela._selecionar_aba(0)

    assert tela._label_subtitulo.text().endswith("· unidade Sorocaba")
    assert "Centro" not in tela._label_subtitulo.text()


def test_subtitulo_sem_cidade_nao_traz_sufixo(tela):
    tela._selecionar_aba(0)

    assert tela._label_subtitulo.text() == tela._historico_view.periodo_atual()
