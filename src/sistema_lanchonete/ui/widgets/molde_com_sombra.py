"""Moldura que dá profundidade a um cartão: a sombra suave que o mockup tem
em volta do menu lateral, do cabeçalho de Mesas e do quadro de mesas.

Por que não `QGraphicsDropShadowEffect`: o efeito redesenha o conteúdo inteiro
num pixmap a cada repintura, e o quadro de mesas tem sessenta cartões com
`:hover`. Num Celeron isso é a tela de Mesas engasgando a cada passada do
mouse. Aqui a sombra é desenhada UMA vez por repintura da moldura, com
retângulos arredondados translúcidos que vão ficando mais fracos para fora, e
o conteúdo continua sendo um widget comum, pintado pelo Qt como sempre.

A moldura reserva `FOLGA_PX` de cada lado para a sombra caber: é nessa folga
que o desenho acontece, então o cartão não precisa de margem própria.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from sistema_lanchonete.core.resilience import nao_deixa_escapar

FOLGA_PX = 14
_DESLOCAMENTO_Y_PX = 3
_OPACIDADE_MAXIMA = 7


class MoldeComSombra(QWidget):
    """Põe `conteudo` numa moldura com sombra. O conteúdo traz a própria cor e
    o próprio raio (via QSS); `raio` aqui só diz a curva em que a sombra segue."""

    def __init__(self, conteudo: QWidget, raio: int = 18, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.conteudo = conteudo
        self._raio = raio
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        camada = QVBoxLayout(self)
        camada.setContentsMargins(FOLGA_PX, FOLGA_PX - _DESLOCAMENTO_Y_PX, FOLGA_PX, FOLGA_PX + _DESLOCAMENTO_Y_PX)
        camada.addWidget(conteudo)

    @nao_deixa_escapar()
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (override Qt)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        base = QRectF(self.conteudo.geometry()).translated(0, _DESLOCAMENTO_Y_PX)
        for passo in range(FOLGA_PX, 0, -1):
            # Quanto mais longe do cartão, mais fraca: queda quadrática, que
            # parece desfoque e não degraus.
            opacidade = int(_OPACIDADE_MAXIMA * (1 - passo / (FOLGA_PX + 1)) ** 2) + 1
            painter.setBrush(QColor(40, 28, 10, opacidade))
            painter.drawRoundedRect(base.adjusted(-passo, -passo, passo, passo), self._raio + passo, self._raio + passo)
