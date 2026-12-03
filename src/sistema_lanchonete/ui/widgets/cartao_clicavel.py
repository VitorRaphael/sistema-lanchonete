"""Base dos cartões clicáveis do app (mesa, módulo da Central de Loja).

Um `QFrame` que emite `clicado` e se anima ao passar o mouse: um véu claro e um
aro escuro por cima do que o QSS pintou, em ~140ms. A animação é do PRÓPRIO
cartão e desenha só dentro dos limites dele. Por isso não usa o efeito de
sombra do Qt (usado nos botões por `animacao_hover`): num quadro com dezenas de
cartões e o mouse correndo por cima, o efeito redesenhava tudo e o conteúdo
tremia para fora da caixa.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QEnterEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QFrame, QWidget

from sistema_lanchonete.core.resilience import nao_deixa_escapar


class CartaoClicavel(QFrame):
    clicado = Signal()

    def __init__(self, raio: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._raio = raio
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # A animação global (sombra) fica de fora: este cartão tem a dele.
        self.setProperty("semAnimacaoHover", True)
        self._brilho = 0.0
        self._animacao = QVariantAnimation(self)
        self._animacao.setDuration(140)
        self._animacao.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animacao.valueChanged.connect(self._definir_brilho)

    def _definir_brilho(self, valor: float) -> None:
        self._brilho = float(valor)
        self.update()

    def _animar_para(self, destino: float) -> None:
        self._animacao.stop()
        self._animacao.setStartValue(self._brilho)
        self._animacao.setEndValue(destino)
        self._animacao.start()

    @nao_deixa_escapar()
    def enterEvent(self, event: QEnterEvent) -> None:  # noqa: N802 (override Qt)
        self._animar_para(1.0)
        super().enterEvent(event)

    @nao_deixa_escapar()
    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802 (override Qt)
        self._animar_para(0.0)
        super().leaveEvent(event)

    @nao_deixa_escapar()
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (override Qt)
        super().paintEvent(event)
        if self._brilho <= 0.01:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, int(70 * self._brilho)))
        painter.drawRoundedRect(area, self._raio, self._raio)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, int(55 * self._brilho)), 3))
        painter.drawRoundedRect(area.adjusted(1, 1, -1, -1), self._raio - 1, self._raio - 1)

    @nao_deixa_escapar()
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (override Qt)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicado.emit()
        super().mousePressEvent(event)
