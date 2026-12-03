"""Modal de cancelamento (item ou pedido inteiro): motivo + PIN de gerente.

O motivo tem atalhos prontos (D03): um toque preenche o campo, que continua
editável para escrever outro. O motivo fica gravado no pedido e vai para o
relatório: é o rastro que impede o pedido de "sumir".

Porte visual do modal `Cancelar` do front-end web
(`GESTOR COMERCIAL/.../desktop/js/app.js`, função `confirmarCancelamento`).
Reautenticação por PIN, não a sessão corrente — o atendente pode estar
logado, mas só um gerente autoriza um cancelamento (§3.1). Quem valida o
PIN e o motivo de verdade é `ComandaService.cancelar_item`/`cancelar`; este
modal só coleta os dois campos.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

# Os motivos mais comuns no balcão de uma lanchonete: um toque e está escrito.
MOTIVOS_PRONTOS = (
    "Cliente desistiu",
    "Pedido duplicado",
    "Pedido errado",
    "Produto em falta",
    "Cliente não veio pagar",
)


class CancelamentoDialog(QDialog):
    """Modal genérico de cancelamento: motivo obrigatório + PIN de gerente."""

    def __init__(self, titulo: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)

        layout = QVBoxLayout(self)
        formulario = QFormLayout()

        atalhos_de_motivo = QGridLayout()
        atalhos_de_motivo.setSpacing(6)
        self.botoes_de_motivo: list[QPushButton] = []
        for indice, motivo in enumerate(MOTIVOS_PRONTOS):
            botao = QPushButton(motivo)
            botao.setProperty("variante", "pilula-secundario")
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            botao.setAutoDefault(False)
            # Método ligado, e não `lambda` com `self`: o PySide guarda o método
            # por referência fraca, e o modal fechado não fica preso na memória.
            botao.clicked.connect(self._ao_tocar_num_motivo)
            atalhos_de_motivo.addWidget(botao, *divmod(indice, 2))
            self.botoes_de_motivo.append(botao)
        layout.addLayout(atalhos_de_motivo)

        self._campo_motivo = QLineEdit()
        self._campo_motivo.setPlaceholderText("Toque num motivo acima ou escreva outro")
        formulario.addRow("Motivo", self._campo_motivo)

        self._campo_pin_gerente = QLineEdit()
        self._campo_pin_gerente.setEchoMode(QLineEdit.EchoMode.Password)
        formulario.addRow("PIN do gerente", self._campo_pin_gerente)

        layout.addLayout(formulario)

        botoes = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botoes.button(QDialogButtonBox.StandardButton.Ok).setText("Cancelar")
        botoes.button(QDialogButtonBox.StandardButton.Cancel).setText("Voltar")
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        layout.addWidget(botoes)

    def _ao_tocar_num_motivo(self) -> None:
        botao = self.sender()
        if isinstance(botao, QPushButton):
            self._escolher_motivo(botao.text())

    def _escolher_motivo(self, texto: str) -> None:
        self._campo_motivo.setText(texto)
        self._campo_pin_gerente.setFocus()

    def resultado(self) -> tuple[str, str]:
        motivo = self._campo_motivo.text().strip()
        pin_gerente = self._campo_pin_gerente.text().strip()
        return motivo, pin_gerente
