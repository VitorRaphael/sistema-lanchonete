"""Passar o mouse em algo clicável o anima, e o efeito não fica para trás."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QEnterEvent
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QFrame, QLabel, QPushButton

from sistema_lanchonete.ui.animacao_hover import DURACAO_MS, AnimadorDeHover, _EfeitoDeHover


def _esperar(qapp, ms: int) -> None:
    from PySide6.QtCore import QElapsedTimer

    relogio = QElapsedTimer()
    relogio.start()
    while relogio.elapsed() < ms:
        qapp.processEvents()


def _entrar(qapp, animador, widget) -> None:
    ponto = QPointF(1, 1)
    animador.eventFilter(widget, QEnterEvent(ponto, ponto, ponto))


def _sair(animador, widget) -> None:
    animador.eventFilter(widget, QEvent(QEvent.Type.Leave))


def test_botao_ganha_efeito_ao_entrar_e_perde_ao_sair(qapp):
    animador = AnimadorDeHover()
    botao = QPushButton("Ok")
    botao.show()

    _entrar(qapp, animador, botao)
    assert isinstance(botao.graphicsEffect(), _EfeitoDeHover)
    _esperar(qapp, DURACAO_MS + 80)
    assert botao.graphicsEffect().blurRadius() > 0

    _sair(animador, botao)
    _esperar(qapp, DURACAO_MS + 120)
    assert botao.graphicsEffect() is None
    botao.close()


def test_cartao_com_cursor_de_mao_tambem_anima(qapp):
    animador = AnimadorDeHover()
    cartao = QFrame()
    cartao.setCursor(Qt.CursorShape.PointingHandCursor)
    _entrar(qapp, animador, cartao)
    assert isinstance(cartao.graphicsEffect(), _EfeitoDeHover)


def test_o_que_nao_e_clicavel_nao_anima(qapp):
    animador = AnimadorDeHover()
    rotulo = QLabel("texto")
    desligado = QPushButton("x")
    desligado.setEnabled(False)
    _entrar(qapp, animador, rotulo)
    _entrar(qapp, animador, desligado)
    assert rotulo.graphicsEffect() is None
    assert desligado.graphicsEffect() is None


def test_quem_se_marca_sem_animacao_fica_de_fora(qapp):
    animador = AnimadorDeHover()
    botao = QPushButton("x")
    botao.setProperty("semAnimacaoHover", True)
    _entrar(qapp, animador, botao)
    assert botao.graphicsEffect() is None


def test_o_mouse_que_volta_antes_do_fim_mantem_o_efeito(qapp):
    animador = AnimadorDeHover()
    botao = QPushButton("x")
    botao.show()
    _entrar(qapp, animador, botao)
    _esperar(qapp, DURACAO_MS + 40)
    _sair(animador, botao)
    _esperar(qapp, 40)
    _entrar(qapp, animador, botao)
    _esperar(qapp, DURACAO_MS + 150)
    assert isinstance(botao.graphicsEffect(), _EfeitoDeHover)
    assert botao.graphicsEffect().blurRadius() > 0
    botao.close()


def test_cartao_de_mesa_anima_sozinho_e_sem_efeito_de_sombra(qapp):
    """Passar o mouse rápido por várias mesas não deixa efeito nem brilho para
    trás: o cartão se anima por conta própria, dentro dos próprios limites."""
    from sistema_lanchonete.domain.mesa import Mesa
    from sistema_lanchonete.ui.views.mesas_view import _CartaoMesa, _ResumoMesa

    animador = AnimadorDeHover()
    cartoes = [_CartaoMesa(_ResumoMesa(mesa=Mesa(numero=n), status="livre")) for n in range(1, 6)]
    # Sem `show()`: um cartão visível sob o ponteiro (o `offscreen` o deixa em
    # 0,0) receberia um Enter de verdade no meio do teste.
    for _ in range(3):
        for cartao in cartoes:
            _entrar(qapp, animador, cartao)
            cartao.enterEvent(QEnterEvent(QPointF(1, 1), QPointF(1, 1), QPointF(1, 1)))
            cartao.leaveEvent(QEvent(QEvent.Type.Leave))
    _esperar(qapp, 260)
    assert all(c.graphicsEffect() is None for c in cartoes)
    assert all(c._brilho == 0.0 for c in cartoes)
