"""A lista das comandas de balcão em andamento (as comandas sem mesa que não são do totem).

Desde 2026-12-01 os pedidos do totem têm tela própria (`TotemView`); esta lista
ficou só com o "Balcão N".

Substitui o painel "Comandas ativas" que morava na direita da grade de Mesas. A
grade ficou só com as mesas (mais limpa); quem precisa chegar a um pedido do
totem aguardando pagamento ou a uma comanda de balcão em andamento toca no botão
"Totem N" ou "Balcão N" do cabeçalho, e esta janela lista o que há.

O diálogo só escolhe: devolve a `Comanda` tocada em `escolhida` e quem o abriu
decide o que fazer com ela (a `MesasView` a abre na tela da mesa). Os valores vêm
prontos, calculados por quem monta a lista — nenhuma conta de dinheiro nasce aqui.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.ui.widgets.layout_utils import rolagem_vertical


@dataclass(frozen=True, slots=True)
class LinhaSemMesa:
    """Uma comanda da lista: o texto, o total (já formatado) e a comanda que ela abre."""

    comanda: Comanda
    rotulo: str
    total: str


class ComandasSemMesaDialog(QDialog):
    """Lista "Pedidos do totem" ou "Comandas do balcão", cada uma com o botão Abrir."""

    def __init__(self, titulo: str, linhas: list[LinhaSemMesa], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("comandasSemMesaDialog")
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(460)
        self._escolhida: Comanda | None = None

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(24, 20, 24, 20)
        coluna.setSpacing(12)
        cabecalho = QLabel(titulo)
        cabecalho.setObjectName("pagTitulo")
        coluna.addWidget(cabecalho)

        conteudo = QWidget()
        conteudo.setObjectName("mesaDetColuna")
        dentro = QVBoxLayout(conteudo)
        dentro.setContentsMargins(0, 0, 0, 0)
        dentro.setSpacing(8)
        self.botoes: list[QPushButton] = []
        for linha in linhas:
            dentro.addWidget(self._montar_linha(linha))
        if not linhas:
            vazio = QLabel("Nenhuma comanda por aqui.")
            vazio.setObjectName("mesaDetVazio")
            dentro.addWidget(vazio)
        dentro.addStretch()
        rolagem = rolagem_vertical(conteudo, "mesaDetRolagem")
        rolagem.setMinimumHeight(180)
        coluna.addWidget(rolagem)

        fechar = QPushButton("Fechar")
        fechar.setProperty("variante", "secundario")
        fechar.setCursor(Qt.CursorShape.PointingHandCursor)
        fechar.clicked.connect(self.reject)
        coluna.addWidget(fechar)

    @property
    def escolhida(self) -> Comanda | None:
        return self._escolhida

    def _montar_linha(self, linha: LinhaSemMesa) -> QWidget:
        quadro = QFrame()
        quadro.setObjectName("mesaDetEnvio")
        dentro = QHBoxLayout(quadro)
        dentro.setContentsMargins(14, 10, 14, 10)
        dentro.setSpacing(10)
        rotulo = QLabel(linha.rotulo)
        rotulo.setObjectName("mesaDetItemNome")
        dentro.addWidget(rotulo, 1)
        total = QLabel(linha.total)
        total.setObjectName("mesaDetItemTotal")
        dentro.addWidget(total)
        botao = QPushButton("Abrir")
        botao.setProperty("variante", "secundario")
        botao.setCursor(Qt.CursorShape.PointingHandCursor)
        botao.clicked.connect(lambda _=False, c=linha.comanda: self._escolher(c))
        dentro.addWidget(botao)
        self.botoes.append(botao)
        return quadro

    def _escolher(self, comanda: Comanda) -> None:
        self._escolhida = comanda
        self.accept()
