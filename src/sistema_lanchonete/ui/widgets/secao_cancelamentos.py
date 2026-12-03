"""Histórico de itens cancelados do turno: UMA tabela, sem totalizadores.

Reusada por `CaixaView` (turno em andamento) e por `HistoricoCaixaView`
(fechamentos passados) — para os dois a leitura vem do mesmo
`CaixaService.resumo_cancelamentos`, então o jeito de mostrar não diverge.

Cada linha é uma AÇÃO de cancelamento — "cancelei 3 bananas às 17:59" é uma
linha de quantidade 3, e não três linhas de quantidade 1 (ver
`agrupar_cancelamentos_por_acao`) — com horário, item, quantidade, valor e
motivo. Quando passam do que cabe, a tabela rola numa barra à direita.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.services.caixa_service import ResumoCancelamentos, agrupar_cancelamentos_por_acao
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.widgets.tabelas import limpar_tabela

_COLUNAS = ["Horário", "Item", "Qtd", "Valor", "Motivo"]
_COL_HORARIO, _COL_ITEM, _COL_QTD, _COL_VALOR, _COL_MOTIVO = range(len(_COLUNAS))
_ALINHADO_A_DIREITA = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


class SecaoCancelamentos(QWidget):
    """Título + a tabela do histórico de cancelamentos (ou o aviso de que não há)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Sem objectName, este QWidget herda a regra global `QWidget { background:
        # bg_marca }` do app inteiro e pinta um retângulo preto atrás do título e
        # da mensagem quando embutido num card mais claro (ex.: CaixaView) — o
        # objectName dá um seletor pra zerar esse fundo via QSS (ver qss_app.py).
        self.setObjectName("secaoCancelamentos")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        titulo = QLabel("Itens Cancelados no Turno")
        titulo.setObjectName("cancelamentosTitulo")
        layout.addWidget(titulo)

        self._vazio = QLabel("Nenhum item cancelado neste turno.")
        self._vazio.setObjectName("cancelamentosVazio")
        layout.addWidget(self._vazio)

        self._tabela = QTableWidget(0, len(_COLUNAS))
        self._tabela.setObjectName("caixaTabela")
        self._tabela.setHorizontalHeaderLabels(_COLUNAS)
        self._tabela.verticalHeader().setVisible(False)
        self._tabela.verticalHeader().setDefaultSectionSize(52)
        self._tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tabela.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        # A barra vertical aparece sozinha quando os cancelamentos passam do que
        # cabe; a horizontal nunca: Item e Motivo dividem a sobra.
        self._tabela.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cabecalho = self._tabela.horizontalHeader()
        cabecalho.setSectionResizeMode(_COL_HORARIO, QHeaderView.ResizeMode.ResizeToContents)
        cabecalho.setSectionResizeMode(_COL_ITEM, QHeaderView.ResizeMode.Stretch)
        cabecalho.setSectionResizeMode(_COL_QTD, QHeaderView.ResizeMode.ResizeToContents)
        cabecalho.setSectionResizeMode(_COL_VALOR, QHeaderView.ResizeMode.ResizeToContents)
        cabecalho.setSectionResizeMode(_COL_MOTIVO, QHeaderView.ResizeMode.Stretch)
        for coluna in (_COL_QTD, _COL_VALOR):
            self._tabela.horizontalHeaderItem(coluna).setTextAlignment(_ALINHADO_A_DIREITA)
        layout.addWidget(self._tabela, 1)

        self.limpar()

    def limpar(self) -> None:
        """Estado vazio: o aviso no lugar da tabela.

        É o que aparece num turno sem cancelamento e também o que a `CaixaView`
        usa quando o caixa fecha — sem isto, os cancelados do turno encerrado
        ficavam na tela até alguém abrir o próximo.
        """
        limpar_tabela(self._tabela)
        self._tabela.setVisible(False)
        self._vazio.setVisible(True)

    def carregar(self, resumo: ResumoCancelamentos) -> None:
        acoes = agrupar_cancelamentos_por_acao(resumo.detalhado)
        if not acoes:
            self.limpar()
            return

        self._vazio.setVisible(False)
        self._tabela.setVisible(True)
        limpar_tabela(self._tabela, linhas=len(acoes))
        for linha, acao in enumerate(acoes):
            self._tabela.setItem(linha, _COL_HORARIO, QTableWidgetItem(acao.quando.strftime("%H:%M")))
            self._tabela.setItem(linha, _COL_ITEM, QTableWidgetItem(acao.produto_nome))
            quantidade = QTableWidgetItem(f"{acao.quantidade}x")
            quantidade.setTextAlignment(_ALINHADO_A_DIREITA)
            self._tabela.setItem(linha, _COL_QTD, quantidade)
            valor = QTableWidgetItem(formatar_reais(acao.valor))
            valor.setTextAlignment(_ALINHADO_A_DIREITA)
            self._tabela.setItem(linha, _COL_VALOR, valor)
            self._tabela.setItem(linha, _COL_MOTIVO, QTableWidgetItem(acao.motivo or "—"))
