"""Troca obrigatória das senhas padrão de fábrica após login no PDV (Fase B / B6)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeyEvent

from sistema_lanchonete.services.exceptions import NaoAutorizadoError
from sistema_lanchonete.services.loja_config_service import (
    CAMPO_SENHA_LOGIN,
    CAMPO_SENHA_MASTER,
    CAMPO_SENHA_OPERACIONAL,
    SENHA_LOGIN_PADRAO,
    SENHA_MASTER_PADRAO,
    SENHA_OPERACIONAL_PADRAO,
)
from sistema_lanchonete.ui.main_window import MainWindow
from sistema_lanchonete.ui.widgets.cpf_dono_dialog import CpfDonoDialog
from sistema_lanchonete.ui.widgets.troca_senha_padrao_dialog import TrocaSenhaPadraoDialog

CPF_DONO = "12345678901"
NOVA_MASTER = "998877"
NOVA_OPERACIONAL = "55667788"
NOVA_LOGIN = "11223344"


def _digitar_cpf(dialogo: CpfDonoDialog, texto: str) -> None:
    for caractere in texto:
        dialogo.keyPressEvent(
            QKeyEvent(
                QKeyEvent.Type.KeyPress,
                Qt.Key.Key_0,
                Qt.KeyboardModifier.NoModifier,
                caractere,
            )
        )


def test_com_senha_padrao_abre_dialogo_bloqueia_esc_troca_e_olho_revela_nova(
    qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios, gerente
):
    janela = MainWindow(
        auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios
    )
    dialogos_vistos: list[TrocaSenhaPadraoDialog] = []
    indice_durante_dialogo: list[int] = []
    esc_bloqueado: list[bool] = []
    padrao_recusada: list[str] = []

    def interagir() -> None:
        abertos = [
            d for d in janela.findChildren(TrocaSenhaPadraoDialog) if d.isVisible()
        ]
        assert len(abertos) == 1
        dlg = abertos[0]
        dialogos_vistos.append(dlg)
        indice_durante_dialogo.append(janela._pilha_raiz.currentIndex())

        # Esc e reject() não podem fechar o diálogo enquanto houver senha padrão
        dlg.keyPressEvent(
            QKeyEvent(
                QKeyEvent.Type.KeyPress,
                Qt.Key.Key_Escape,
                Qt.KeyboardModifier.NoModifier,
            )
        )
        dlg.reject()
        esc_bloqueado.append(dlg.isVisible() and dlg.result() != dlg.DialogCode.Accepted)

        # Tentar manter a senha padrão é recusado
        assert dlg._campo_cpf_dono is not None
        dlg._campo_cpf_dono.setText(CPF_DONO)
        dlg._campos_senha[CAMPO_SENHA_MASTER].setText(SENHA_MASTER_PADRAO)
        dlg._campos_senha[CAMPO_SENHA_OPERACIONAL].setText(NOVA_OPERACIONAL)
        dlg._campos_senha[CAMPO_SENHA_LOGIN].setText(NOVA_LOGIN)
        dlg._confirmar()
        padrao_recusada.append(dlg._label_erro.text())

        # Preenche senhas novas válidas e confirma
        dlg._campos_senha[CAMPO_SENHA_MASTER].setText(NOVA_MASTER)
        dlg._confirmar()

    QTimer.singleShot(0, interagir)
    janela._login_view.autenticado.emit(gerente)
    qapp.processEvents()

    assert len(dialogos_vistos) == 1
    assert indice_durante_dialogo == [0], "o diálogo tem que abrir antes das telas de operação"
    assert esc_bloqueado == [True], "Esc ou reject não podem fechar o diálogo obrigatório"
    assert padrao_recusada and "padrão" in padrao_recusada[0].lower()
    assert janela._pilha_raiz.currentIndex() == 1

    # Depois da troca: senhas velhas não entram e as novas entram
    for senha_velha in (SENHA_LOGIN_PADRAO, SENHA_OPERACIONAL_PADRAO, SENHA_MASTER_PADRAO):
        with pytest.raises(NaoAutorizadoError):
            auth.login_como(gerente.id, senha_velha)

    for senha_nova in (NOVA_LOGIN, NOVA_OPERACIONAL, NOVA_MASTER):
        assert auth.login_como(gerente.id, senha_nova).id == gerente.id

    # O botão de olho na tela de Configurações revela a nova senha
    config_view = janela._configuracoes_view
    for campo, esperado in (
        (CAMPO_SENHA_LOGIN, NOVA_LOGIN),
        (CAMPO_SENHA_OPERACIONAL, NOVA_OPERACIONAL),
        (CAMPO_SENHA_MASTER, NOVA_MASTER),
    ):
        def preencher_cpf() -> None:
            cartoes = config_view.findChildren(CpfDonoDialog)
            assert cartoes
            _digitar_cpf(cartoes[0], CPF_DONO)
            cartoes[0]._confirmar()

        QTimer.singleShot(0, preencher_cpf)
        config_view._olhos[campo].click()
        qapp.processEvents()
        assert config_view._valores[campo].text() == esperado


def test_sem_senha_padrao_nao_abre_dialogo_no_login(
    qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios, gerente
):
    auth.loja_config.definir_ou_alterar_cpf_dono(None, CPF_DONO)
    auth.loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, NOVA_LOGIN)
    auth.loja_config.alterar_senha_operacional(SENHA_MASTER_PADRAO, NOVA_OPERACIONAL)
    auth.loja_config.alterar_senha_master(CPF_DONO, NOVA_MASTER)

    janela = MainWindow(
        auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios
    )
    abriu = []

    def checar() -> None:
        abriu.extend(janela.findChildren(TrocaSenhaPadraoDialog))

    QTimer.singleShot(0, checar)
    janela._login_view.autenticado.emit(gerente)
    qapp.processEvents()

    assert abriu == []
    assert janela._pilha_raiz.currentIndex() == 1


def test_no_pvd_teste_a_senha_de_fabrica_nao_abre_dialogo_no_login(
    qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios, gerente,
    monkeypatch,
):
    """Pedido do Vitor (2026-11-23): no PVD teste as senhas de fábrica valem, e o
    login segue direto para o PDV em vez de obrigar a troca."""
    from sistema_lanchonete.services import loja_config_service as modulo

    monkeypatch.setattr(modulo, "pasta_de_teste", lambda: True)
    assert auth.loja_config.tem_senha_padrao() is True

    janela = MainWindow(
        auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios
    )
    abriu = []

    def checar() -> None:
        for dialogo in janela.findChildren(TrocaSenhaPadraoDialog):
            abriu.append(dialogo)
            dialogo.done(0)  # sem isto, o vermelho travaria a suíte no exec()

    QTimer.singleShot(0, checar)
    janela._login_view.autenticado.emit(gerente)
    qapp.processEvents()

    assert abriu == []
    assert janela._pilha_raiz.currentIndex() == 1
