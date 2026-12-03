"""Ajudantes dos testes de tela que respondem a diálogos modais."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog

from sistema_lanchonete.domain.enums import FormaPagamento
from sistema_lanchonete.ui.widgets.pagamento_dialog import PagamentoDialog
from tests.conftest import PIN_GERENTE


@contextmanager
def respondendo(tipo: type[QDialog], acao: Callable[[QDialog], None]) -> Iterator[list[QDialog]]:
    """Responde ao primeiro diálogo `tipo` que abrir dentro do bloco.

    Devolve a lista dos diálogos respondidos, para o teste conferir QUAL janela
    o botão abriu. O relógio tem teto (esperar um diálogo que nunca vem TRAVA a
    suíte dentro do `exec()`) e é parado no `finally` (um `QTimer` de 0 ms
    esquecido rouba o foco dos testes seguintes).
    """
    relogio = QTimer()
    respondidos: list[QDialog] = []
    voltas = {"n": 0}

    def procurar() -> None:
        voltas["n"] += 1
        modal = QApplication.activeModalWidget()
        if isinstance(modal, tipo):
            relogio.stop()
            respondidos.append(modal)
            acao(modal)
        elif voltas["n"] > 300:
            relogio.stop()
            if modal is not None:  # o diálogo errado ficaria preso no exec(): fecha para o teste reprovar
                modal.reject()

    relogio.timeout.connect(procurar)
    relogio.start(0)
    try:
        yield respondidos
    finally:
        relogio.stop()
        relogio.deleteLater()


def autorizar(motivo: str = "cliente desistiu", pin: str = PIN_GERENTE) -> Callable[[QDialog], None]:
    """Responde ao diálogo de cancelamento com motivo e PIN de gerente."""

    def _acao(modal: QDialog) -> None:
        modal._campo_motivo.setText(motivo)
        modal._campo_pin_gerente.setText(pin)
        modal.accept()

    return _acao


def pagar(valor: str, forma: FormaPagamento = FormaPagamento.PIX, *, fechar: bool = False) -> Callable[[QDialog], None]:
    """Responde ao `PagamentoDialog`: digita o valor, escolhe a forma e registra."""

    def _acao(modal: PagamentoDialog) -> None:
        modal._escolher_forma(forma)
        modal._campo_valor.definir_valor(Decimal(valor))
        modal.processar_pagamento()
        if fechar and modal.isVisible():
            modal.reject()

    return _acao
