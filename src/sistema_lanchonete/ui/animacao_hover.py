"""A animação de "passar o mouse": o botão (ou cartão) clicável se levanta e
ganha uma sombra suave, em ~160ms, e desce de volta ao sair.

O QSS não anima (`transition` não existe nele), então a animação é feita aqui,
por um filtro de eventos ÚNICO no `QApplication`: nenhuma tela precisa saber
dele, e botão novo já nasce animado.

Custo (máquina fraca): o efeito de sombra do Qt redesenha o widget num pixmap a
cada repintura, o que seria caro em dezenas de widgets. Por isso ele só existe
no widget que está sob o mouse: nasce no `Enter`, e é destruído quando a volta
termina. Fora do mouse, o widget é pintado como sempre.

Quem é animado: todo `QPushButton` habilitado e todo widget que declarou
`PointingHandCursor` (os cartões de mesa, por exemplo) — ou seja, tudo que o
operador pode clicar. Um widget que não queira, marca `semAnimacaoHover=True`.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QPushButton, QWidget

from sistema_lanchonete.core.resilience import nao_deixa_escapar

DURACAO_MS = 160
_RAIO_MAXIMO_PX = 20.0
_ELEVACAO_MAXIMA_PX = 5.0
_OPACIDADE_MAXIMA = 85


class _EfeitoDeHover(QGraphicsDropShadowEffect):
    """A sombra que cresce com `progresso` (0 = nada, 1 = levantado)."""

    def __init__(self, alvo: QWidget) -> None:
        super().__init__(alvo)
        self.animacao = QVariantAnimation(self)
        self.animacao.setDuration(DURACAO_MS)
        self.animacao.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animacao.valueChanged.connect(self._aplicar)
        self.animacao.finished.connect(self._ao_terminar)
        self._aplicar(0.0)

    def _aplicar(self, progresso: float) -> None:
        self.setBlurRadius(_RAIO_MAXIMO_PX * progresso)
        self.setOffset(0, _ELEVACAO_MAXIMA_PX * progresso)
        self.setColor(QColor(30, 20, 5, int(_OPACIDADE_MAXIMA * progresso)))

    def _ao_terminar(self) -> None:
        # Só some quando a volta acabou E o mouse não voltou. Destruir o efeito
        # de dentro do sinal da própria animação é arriscado: fica para o
        # próximo ciclo do laço de eventos.
        if self.animacao.endValue() == 0.0:
            QTimer.singleShot(0, self._remover)

    @nao_deixa_escapar()
    def _remover(self) -> None:
        alvo = self.parent()
        if isinstance(alvo, QWidget) and alvo.graphicsEffect() is self and self.animacao.endValue() == 0.0:
            alvo.setGraphicsEffect(None)

    def ir_para(self, destino: float) -> None:
        self.animacao.stop()
        self.animacao.setStartValue(float(self.animacao.currentValue() or 0.0))
        self.animacao.setEndValue(destino)
        self.animacao.start()


class AnimadorDeHover(QObject):
    """Filtro de eventos do aplicativo inteiro. Instale uma vez, no boot."""

    @nao_deixa_escapar(retorno=False)
    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:  # noqa: N802 (override Qt)
        tipo = evento.type()
        if tipo == QEvent.Type.Enter and isinstance(objeto, QWidget):
            efeito = objeto.graphicsEffect()
            if isinstance(efeito, _EfeitoDeHover):
                efeito.ir_para(1.0)  # o mouse voltou antes de a descida acabar
            elif self._animavel(objeto):
                self._entrar(objeto)
        elif tipo in (QEvent.Type.Leave, QEvent.Type.Hide, QEvent.Type.EnabledChange) and isinstance(objeto, QWidget):
            self._sair(objeto)
        return False

    @staticmethod
    def _animavel(widget: QWidget) -> bool:
        if not widget.isEnabled() or widget.property("semAnimacaoHover") or widget.graphicsEffect() is not None:
            return False
        return isinstance(widget, QPushButton) or widget.cursor().shape() == Qt.CursorShape.PointingHandCursor

    @staticmethod
    def _entrar(widget: QWidget) -> None:
        efeito = _EfeitoDeHover(widget)
        widget.setGraphicsEffect(efeito)
        efeito.ir_para(1.0)

    @staticmethod
    def _sair(widget: QWidget) -> None:
        efeito = widget.graphicsEffect()
        if not isinstance(efeito, _EfeitoDeHover):
            return
        efeito.ir_para(0.0)
