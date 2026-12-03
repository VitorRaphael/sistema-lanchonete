"""Central de Loja: hub administrativo com os módulos de configuração da
operação, organizados por área em cards.

Agrupa Cardápio, Impressoras, Funcionários, Relatórios e
Configurações atrás de um único ponto de entrada com PIN na sidebar (ver
`MainWindow._abrir_area_loja`). Não tem botão de saída próprio -- voltar ao
PDV é só clicar em "Mesas" na sidebar, como qualquer outra tela do shell.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from sistema_lanchonete.ui.theme.logo import carregar_logo_scooby
from sistema_lanchonete.ui.widgets.cartao_clicavel import CartaoClicavel
from sistema_lanchonete.ui.widgets.molde_com_sombra import MoldeComSombra

# Três cartões por fileira: é o que a seção de equipe tem, e a de catálogo
# usa as mesmas colunas, então os cartões ficam alinhados de uma para a outra.
COLUNAS_DO_HUB = 3

# (rótulo, subtítulo, glifo do ícone)
_SECAO_CATALOGO = (
    ("Cardápio", "Categorias, produtos, preços e combos", "C"),
    ("Impressoras", "Recibo, produção e impressora padrão", "⎙"),
)
_SECAO_EQUIPE = (
    ("Funcionários", "Cargos, status e consumo interno", "F"),
    ("Relatórios", "Histórico de turnos e faturamento", "▤"),
    ("Configurações", "Seleção de temas e preferências gerais", "⚙"),
)


class _CardModulo(CartaoClicavel):
    """Card clicável de um módulo administrativo -- QFrame em vez de
    QPushButton porque o layout interno (ícone + título + subtítulo) não
    cabe direito dentro do padding fixo de um botão comum."""

    def __init__(self, rotulo: str, subtitulo: str, glifo: str, parent: QWidget | None = None) -> None:
        super().__init__(raio=18, parent=parent)
        self.setProperty("variante", "loja-hub-card")
        self.setMinimumHeight(132)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(20)

        icone = QLabel(glifo)
        icone.setProperty("variante", "loja-hub-icone")
        icone.setFixedSize(76, 76)
        icone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icone)

        bloco_texto = QVBoxLayout()
        bloco_texto.setSpacing(4)
        titulo = QLabel(rotulo)
        titulo.setProperty("variante", "loja-hub-card-titulo")
        bloco_texto.addWidget(titulo)
        sub = QLabel(subtitulo)
        sub.setProperty("variante", "loja-hub-card-subtitulo")
        sub.setWordWrap(True)
        bloco_texto.addWidget(sub)
        layout.addLayout(bloco_texto, 1)


class LojaHubView(QWidget):
    destino_selecionado = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        cabecalho = QFrame()
        cabecalho.setObjectName("centralLojaCartao")
        layout_cabecalho = QHBoxLayout(cabecalho)
        layout_cabecalho.setContentsMargins(28, 22, 28, 22)
        layout_cabecalho.setSpacing(22)

        pixmap_logo = carregar_logo_scooby(84)
        if pixmap_logo is not None:
            logo_label = QLabel()
            logo_label.setObjectName("centralLojaLogo")
            logo_label.setPixmap(pixmap_logo)
            logo_label.setFixedSize(84, 84)
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout_cabecalho.addWidget(logo_label, 0, Qt.AlignmentFlag.AlignVCenter)

        bloco_titulo = QVBoxLayout()
        bloco_titulo.setContentsMargins(0, 0, 0, 0)
        bloco_titulo.setSpacing(4)

        self._breadcrumb = QLabel("GERENTE")
        self._breadcrumb.setObjectName("centralLojaBreadcrumb")
        bloco_titulo.addWidget(self._breadcrumb, 0, Qt.AlignmentFlag.AlignLeft)

        titulo = QLabel("Central de Loja")
        titulo.setObjectName("centralLojaTitulo")
        bloco_titulo.addWidget(titulo)

        subtitulo = QLabel("Tudo que configura a operação — organizado por área")
        subtitulo.setObjectName("centralLojaSubtitulo")
        bloco_titulo.addWidget(subtitulo)

        layout_cabecalho.addLayout(bloco_titulo, 1)
        layout.addWidget(MoldeComSombra(cabecalho))

        layout.addSpacing(10)
        layout.addWidget(self._montar_secao("CATÁLOGO E PRODUÇÃO", _SECAO_CATALOGO))
        layout.addSpacing(10)
        layout.addWidget(self._montar_secao("EQUIPE, RESULTADOS E SISTEMA", _SECAO_EQUIPE))

        layout.addStretch()

    def _montar_secao(self, titulo: str, destinos: tuple[tuple[str, str, str], ...]) -> QWidget:
        secao = QWidget()
        layout = QVBoxLayout(secao)
        layout.setContentsMargins(14, 0, 14, 0)
        layout.setSpacing(0)

        rotulo_secao = QLabel(titulo)
        rotulo_secao.setObjectName("centralLojaSecaoTitulo")
        layout.addWidget(rotulo_secao)

        grade = QWidget()
        colunas = QGridLayout(grade)
        colunas.setContentsMargins(0, 0, 0, 0)
        colunas.setSpacing(0)
        for coluna in range(COLUNAS_DO_HUB):
            colunas.setColumnStretch(coluna, 1)
        for posicao, (rotulo, subtitulo, glifo) in enumerate(destinos):
            card = _CardModulo(rotulo, subtitulo, glifo)
            card.clicado.connect(lambda r=rotulo: self.destino_selecionado.emit(r))
            linha, coluna = divmod(posicao, COLUNAS_DO_HUB)
            colunas.addWidget(MoldeComSombra(card), linha, coluna)
        layout.addWidget(grade)

        return secao

    def definir_usuario(self, nome_perfil: str) -> None:
        """`nome_perfil` já vem formatado (ex.: "GERENTE · VITOR"), igual ao
        breadcrumb do mockup -- ver `MainWindow._ao_logar`."""
        self._breadcrumb.setText(nome_perfil)
