"""Diálogo obrigatório de troca das senhas padrão de fábrica (Fase B / B6).

Aberto logo após o login no PDV sempre que qualquer uma das três senhas da loja
(Login, Operacional ou Master) ainda conferir com o padrão de fábrica. Não pode
ser fechado com Esc nem pulado, e não depende de rede nem de impressora.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.loja_config_service import (
    CAMPO_SENHA_LOGIN,
    CAMPO_SENHA_MASTER,
    CAMPO_SENHA_OPERACIONAL,
    ROTULO_POR_CAMPO,
    SENHA_LOGIN_PADRAO,
    SENHA_MASTER_PADRAO,
    SENHA_OPERACIONAL_PADRAO,
    LojaConfigService,
)

_ERROS_SERVICE = (
    RegraDeNegocioError,
    RecursoNaoEncontradoError,
    NaoAutorizadoError,
    AcessoNegadoError,
)


class TrocaSenhaPadraoDialog(QDialog):
    """Exige a substituição de todas as senhas que ainda são padrão de fábrica."""

    def __init__(
        self,
        loja_config: LojaConfigService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._loja_config = loja_config
        self.setWindowTitle("Troca obrigatória das senhas de fábrica")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)

        pendentes = set(self._loja_config.senhas_padrao_pendentes())
        cpf_definido = self._loja_config.cpf_dono_definido()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        titulo = QLabel("Troca obrigatória das senhas padrão")
        titulo.setObjectName("dialogTitulo")
        layout.addWidget(titulo)

        aviso = QLabel(
            "Por segurança, substitua as senhas padrão de fábrica antes de iniciar a operação."
        )
        aviso.setWordWrap(True)
        layout.addWidget(aviso)

        formulario = QFormLayout()
        formulario.setSpacing(10)

        self._campo_cpf_dono: QLineEdit | None = None
        if CAMPO_SENHA_MASTER in pendentes:
            self._campo_cpf_dono = QLineEdit()
            self._campo_cpf_dono.setPlaceholderText("11 dígitos")
            rotulo_cpf = (
                "CPF do Dono atual"
                if cpf_definido
                else "Cadastrar CPF do Dono (11 dígitos)"
            )
            formulario.addRow(rotulo_cpf, self._campo_cpf_dono)

        self._campo_credencial_master: QLineEdit | None = None
        if CAMPO_SENHA_OPERACIONAL in pendentes and CAMPO_SENHA_MASTER not in pendentes:
            self._campo_credencial_master = QLineEdit()
            self._campo_credencial_master.setEchoMode(QLineEdit.EchoMode.Password)
            formulario.addRow("Senha Master (Dono) atual", self._campo_credencial_master)

        self._campo_credencial_login: QLineEdit | None = None
        if (
            CAMPO_SENHA_LOGIN in pendentes
            and CAMPO_SENHA_OPERACIONAL not in pendentes
            and CAMPO_SENHA_MASTER not in pendentes
        ):
            self._campo_credencial_login = QLineEdit()
            self._campo_credencial_login.setEchoMode(QLineEdit.EchoMode.Password)
            formulario.addRow(
                "Senha Operacional ou Master atual", self._campo_credencial_login
            )

        self._campos_senha: dict[str, QLineEdit] = {}
        for campo in (CAMPO_SENHA_MASTER, CAMPO_SENHA_OPERACIONAL, CAMPO_SENHA_LOGIN):
            if campo in pendentes:
                editor = QLineEdit()
                editor.setEchoMode(QLineEdit.EchoMode.Password)
                editor.setPlaceholderText("Mínimo de 4 dígitos, diferente da padrão")
                formulario.addRow(f"Nova {ROTULO_POR_CAMPO[campo]}", editor)
                self._campos_senha[campo] = editor

        layout.addLayout(formulario)

        self._label_erro = QLabel("")
        self._label_erro.setObjectName("labelErro")
        self._label_erro.setWordWrap(True)
        layout.addWidget(self._label_erro)

        self._botao_confirmar = QPushButton("Salvar senhas e continuar")
        self._botao_confirmar.setProperty("variante", "primario")
        self._botao_confirmar.clicked.connect(self._confirmar)
        layout.addWidget(self._botao_confirmar)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()
            return
        super().keyPressEvent(event)

    def reject(self) -> None:
        if self._loja_config.tem_senha_padrao():
            return
        super().reject()

    def _confirmar(self) -> None:
        self._label_erro.setText("")
        pendentes = set(self._loja_config.senhas_padrao_pendentes())
        try:
            cpf_limpo = ""
            nova_master = ""
            nova_operacional = ""
            nova_login = ""
            cred_master = ""
            cred_login = ""

            if CAMPO_SENHA_MASTER in pendentes:
                cpf_bruto = (
                    self._campo_cpf_dono.text().strip() if self._campo_cpf_dono else ""
                )
                if self._loja_config.cpf_dono_definido():
                    self._loja_config.validar_cpf_dono(cpf_bruto)
                    cpf_limpo = cpf_bruto
                else:
                    cpf_limpo = self._loja_config._validar_cpf_formato(cpf_bruto)
                nova_master = self._campos_senha[CAMPO_SENHA_MASTER].text().strip()
                self._loja_config._validar_formato(
                    nova_master, "Senha Master", SENHA_MASTER_PADRAO
                )

            if CAMPO_SENHA_OPERACIONAL in pendentes:
                if CAMPO_SENHA_MASTER not in pendentes:
                    cred_master = (
                        self._campo_credencial_master.text().strip()
                        if self._campo_credencial_master
                        else ""
                    )
                    self._loja_config.validar_senha_master(cred_master)
                nova_operacional = (
                    self._campos_senha[CAMPO_SENHA_OPERACIONAL].text().strip()
                )
                self._loja_config._validar_formato(
                    nova_operacional, "Senha Operacional", SENHA_OPERACIONAL_PADRAO
                )

            if CAMPO_SENHA_LOGIN in pendentes:
                if (
                    CAMPO_SENHA_OPERACIONAL not in pendentes
                    and CAMPO_SENHA_MASTER not in pendentes
                ):
                    cred_login = (
                        self._campo_credencial_login.text().strip()
                        if self._campo_credencial_login
                        else ""
                    )
                    if not (
                        self._loja_config.senha_operacional_confere(cred_login)
                        or self._loja_config.senha_master_confere(cred_login)
                    ):
                        raise AcessoNegadoError(
                            "Senha Operacional (Caixa) ou Senha Master (Dono) incorreta."
                        )
                nova_login = self._campos_senha[CAMPO_SENHA_LOGIN].text().strip()
                self._loja_config._validar_formato(
                    nova_login, "Senha de Login", SENHA_LOGIN_PADRAO
                )

            if CAMPO_SENHA_MASTER in pendentes:
                if not self._loja_config.cpf_dono_definido():
                    self._loja_config.definir_ou_alterar_cpf_dono(None, cpf_limpo)
                self._loja_config.alterar_senha_master(cpf_limpo, nova_master)

            if CAMPO_SENHA_OPERACIONAL in pendentes:
                aut_op = (
                    nova_master if CAMPO_SENHA_MASTER in pendentes else cred_master
                )
                self._loja_config.alterar_senha_operacional(aut_op, nova_operacional)

            if CAMPO_SENHA_LOGIN in pendentes:
                if CAMPO_SENHA_OPERACIONAL in pendentes:
                    aut_login = nova_operacional
                elif CAMPO_SENHA_MASTER in pendentes:
                    aut_login = nova_master
                else:
                    aut_login = cred_login
                self._loja_config.alterar_senha_login(aut_login, nova_login)
        except _ERROS_SERVICE as erro:
            self._label_erro.setText(str(erro))
            return

        self.accept()
