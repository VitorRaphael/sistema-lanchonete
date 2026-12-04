"""A seção "Atendimento pelo Celular" de Configurações — V2 Fase 1.

É por esta tela que o celular do garçom entra na rede do caixa: ela mostra um
QR com o endereço do PDV e o token, o app lê uma vez e guarda. O mesmo botão
que gera o QR é a ferramenta de quando um aparelho some — gerar de novo
invalida o anterior (ver `PareamentoService`).

O QR é desenhado aqui, na hora, e não guardado como arquivo: o endereço muda
quando o roteador dá outro IP à máquina, e um `.png` no disco seria um QR
desatualizado esperando para parear o garçom com um endereço que não existe
mais. O `qrcode` já está no projeto — veio com o `python-escpos`.

Esta é a única peça da Fase 1 que conhece Qt; tudo abaixo dela (`api/`) é
servidor puro, e essa cerca está explicada em `api/__init__.py`.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QShowEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.core.resilience import logger_do_app
from sistema_lanchonete.services.pareamento_service import Papel, PareamentoService

# O esquema que o app registra no celular. Quem lê o QR sem o app instalado vê
# um texto que não abre nada — de propósito: um `http://` aqui faria o
# navegador do cliente curioso abrir a API do caixa.
ESQUEMA = "sistemalanchonete://parear"

# Lado-alvo do QR na tela, em pixels. O desenho real é sempre um múltiplo inteiro
# do nº de módulos (ver `_pixmap_do_qr`): com 220 e ~49 módulos dava 4,49 px por
# módulo, quadradinhos de tamanhos diferentes que a câmera do app não decodificava.
LADO_DO_QR = 320

TEXTO_SEM_SERVIDOR = (
    "O servidor da rede local não está no ar, então o celular não tem como "
    "falar com o caixa agora. O PDV continua funcionando normalmente. "
    "Feche e abra o programa para tentar de novo."
)

TEXTO_SEM_PAREAMENTO = (
    "Gere o código para parear o celular do atendente. Ele lê o QR uma vez e "
    "guarda — não precisa repetir a cada turno."
)

# As duas portas do QR (B2.1): a câmera do próprio aparelho abre o app pelo
# link `sistemalanchonete://`, ou o app lê por dentro, na tela que lá se chama
# "Conectar ao caixa" (`mobile/src/telas/PareamentoTela.tsx`).
TEXTO_PAREADO = (
    "Aponte a câmera do celular do atendente para o código, ou abra o app e "
    "leia na tela “Conectar ao caixa”. Gerar um código novo desconecta os "
    "aparelhos que já estavam pareados."
)

TEXTO_SEM_PAREAMENTO_TOTEM = (
    "Gere o código para parear o tablet do totem de autoatendimento. "
    "Ele lê o QR uma vez e abre direto no cardápio do cliente."
)

TEXTO_PAREADO_TOTEM = (
    "Aponte a câmera do tablet do totem para o código, ou abra o app e leia "
    "na tela “Conectar ao caixa”. Os três tablets leem o mesmo código; gerar "
    "um código novo desconecta todos eles."
)


def url_de_pareamento(
    url_do_servidor: str, token: str, papel: Papel = Papel.ATENDENTE
) -> str:
    """O conteúdo do QR, exatamente como o contrato publica.

    O QR do atendente continua sem `papel` (compatibilidade com o app já
    instalado). O do totem carrega `papel=totem`.
    """
    if papel is Papel.TOTEM:
        return f"{ESQUEMA}?v=1&papel=totem&url={url_do_servidor}&token={token}"
    return f"{ESQUEMA}?v=1&url={url_do_servidor}&token={token}"


def _pixmap_do_qr(conteudo: str, lado: int = LADO_DO_QR) -> QPixmap | None:
    """Desenha o QR. `None` se o `qrcode` não estiver disponível.

    Degrada em vez de estourar, pelo mesmo contrato de `hardware/impressora_escpos.py`:
    uma dependência ausente tira o QR da tela, não a tela do ar — e o endereço
    continua escrito embaixo, para digitar à mão.
    """
    try:
        import qrcode
        from PIL import Image
    except ImportError:  # pragma: no cover - o pacote vem com o python-escpos
        logger_do_app().warning("Pacote `qrcode` ausente: a tela mostra só o endereço")
        return None

    # 1 px por módulo e depois ampliação por fator INTEIRO sem suavizar: cada
    # quadradinho sai do mesmo tamanho, nítido, e a câmera lê de primeira.
    codigo = qrcode.QRCode(box_size=1, border=4)
    codigo.add_data(conteudo)
    codigo.make(fit=True)
    modulos = codigo.modules_count + 2 * 4
    fator = max(2, lado // modulos)
    imagem = codigo.make_image().convert("RGB").resize(
        (modulos * fator, modulos * fator), Image.NEAREST
    )
    qimage = QImage(
        imagem.tobytes("raw", "RGB"),
        imagem.width,
        imagem.height,
        imagem.width * 3,
        QImage.Format.Format_RGB888,
    # `.copy()` obrigatório: a `QImage` acima aponta para o buffer temporário do
    # `tobytes()`, que o Python libera assim que esta linha termina. Sem a
    # cópia, o pixmap mostra lixo — ou derruba o processo.
    ).copy()
    # Sem `scaled()`: reamostrar para um lado qualquer volta a deformar os módulos.
    return QPixmap.fromImage(qimage)


class CartaoDePareamento(QWidget):
    """A seção inteira: título, QR, endereço e os botões de gerar/revogar."""

    def __init__(
        self,
        pareamento: PareamentoService,
        url_do_servidor: str | Callable[[], str] | None,
        parent: QWidget | None = None,
        *,
        papel: Papel = Papel.ATENDENTE,
    ) -> None:
        super().__init__(parent)
        self._pareamento = pareamento
        self._papel = papel
        # `None` quando o servidor não subiu (porta ocupada, por exemplo). A
        # tela precisa saber a diferença entre "ninguém pareou ainda" e "não há
        # servidor para parear com". Uma função em vez de texto quer dizer "o
        # endereço de agora": o roteador pode trocar o IP com o PDV aberto, e um
        # QR com o IP velho deixa o celular do garçom sem caixa (2026-11-25).
        self._url_do_servidor = url_do_servidor

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        titulo_texto = "TOTEM" if papel is Papel.TOTEM else "ATENDIMENTO PELO CELULAR"
        secao_titulo = QLabel(titulo_texto)
        secao_titulo.setObjectName("configSecaoTitulo")
        layout.addWidget(secao_titulo)

        cartao = QFrame()
        cartao.setObjectName("configCard")
        cartao_layout = QVBoxLayout(cartao)
        cartao_layout.setContentsMargins(20, 20, 20, 20)
        cartao_layout.setSpacing(4)

        self._descricao = QLabel("")
        self._descricao.setProperty("variante", "fraco")
        self._descricao.setWordWrap(True)
        cartao_layout.addWidget(self._descricao)
        cartao_layout.addSpacing(12)

        self._qr = QLabel("")
        self._qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cartao_layout.addWidget(self._qr)

        self._endereco = QLabel("")
        self._endereco.setProperty("variante", "fraco")
        self._endereco.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Selecionável com o mouse: quando a câmera não lê (luz ruim, tela
        # suja), o endereço é digitado à mão no app.
        self._endereco.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cartao_layout.addWidget(self._endereco)

        # O token escrito por extenso, e não só dentro do QR. É a segunda porta
        # do pareamento: câmera negada, lente quebrada ou tela riscada deixariam
        # o celular sem nenhum caminho até o caixa, e um aparelho inútil no meio
        # do salão é pior do que quarenta caracteres digitados uma vez na vida.
        # Quebra linha porque são ~43 caracteres e o cartão tem largura fixa.
        self._token = QLabel("")
        self._token.setObjectName("tokenDePareamento")
        self._token.setProperty("variante", "fraco")
        self._token.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._token.setWordWrap(True)
        self._token.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cartao_layout.addWidget(self._token)
        cartao_layout.addSpacing(12)

        linha = QHBoxLayout()
        linha.setSpacing(10)
        linha.addStretch()

        rotulo_revogar = (
            "Desconectar totem" if papel is Papel.TOTEM else "Desconectar celulares"
        )
        self._botao_revogar = QPushButton(rotulo_revogar)
        self._botao_revogar.setProperty("variante", "secundario")
        self._botao_revogar.clicked.connect(self._revogar)
        linha.addWidget(self._botao_revogar)

        self._botao_gerar = QPushButton("Gerar código")
        self._botao_gerar.clicked.connect(self._gerar)
        linha.addWidget(self._botao_gerar)
        cartao_layout.addLayout(linha)

        layout.addWidget(cartao)
        self.atualizar()

    def atualizar(self) -> None:
        """Redesenha a seção a partir do estado real (servidor + token gravado).

        Chamada no boot e depois de cada clique, e não um `if` espalhado por
        três handlers: o estado tem três formas (sem servidor, sem token,
        pareado) e é uma função só que decide como cada uma aparece.
        """
        url_do_servidor = (
            self._url_do_servidor() if callable(self._url_do_servidor) else self._url_do_servidor
        )
        if url_do_servidor is None:
            self._descricao.setText(TEXTO_SEM_SERVIDOR)
            self._qr.clear()
            self._endereco.setText("")
            self._token.setText("")
            self._botao_gerar.setEnabled(False)
            self._botao_revogar.setEnabled(False)
            return

        self._botao_gerar.setEnabled(True)
        token = self._pareamento.token_atual(self._papel)
        self._botao_revogar.setEnabled(token is not None)

        texto_sem = (
            TEXTO_SEM_PAREAMENTO_TOTEM
            if self._papel is Papel.TOTEM
            else TEXTO_SEM_PAREAMENTO
        )
        texto_com = TEXTO_PAREADO_TOTEM if self._papel is Papel.TOTEM else TEXTO_PAREADO

        if token is None:
            self._descricao.setText(texto_sem)
            self._qr.clear()
            self._endereco.setText("")
            self._token.setText("")
            self._botao_gerar.setText("Gerar código")
            return

        self._descricao.setText(texto_com)
        self._botao_gerar.setText("Gerar código novo")
        self._endereco.setText(url_do_servidor)
        self._token.setText(f"Código: {token}")
        pixmap = _pixmap_do_qr(url_de_pareamento(url_do_servidor, token, self._papel))
        if pixmap is None:
            # Sem o `qrcode`: o endereço acima continua na tela, e é por ele que
            # o pareamento é feito à mão.
            self._qr.setText("(não foi possível desenhar o código)")
        else:
            self._qr.setPixmap(pixmap)

    def showEvent(self, evento: QShowEvent) -> None:  # noqa: N802 — nome do Qt
        """Toda vez que a tela de Configurações aparece, o QR sai com o IP de agora."""
        super().showEvent(evento)
        if callable(self._url_do_servidor):
            self.atualizar()

    def _gerar(self) -> None:
        self._pareamento.gerar(self._papel)
        self.atualizar()

    def _revogar(self) -> None:
        self._pareamento.revogar(self._papel)
        self.atualizar()
