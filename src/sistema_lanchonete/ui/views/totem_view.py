"""A tela do Totem: os pedidos do totem aguardando pagamento, em cartões (2026-12-01).

Pedido do Vitor: o botão "Totem N" das Mesas deixa de abrir uma listinha e passa
a abrir uma tela inteira, como a da mesa (sem o menu da esquerda, com o
"← Mesas"). Os pedidos ficam em FILA, da esquerda para a direita e de cima para
baixo, o mais antigo primeiro, cada um num cartão com o número (T-017), o nome
do cliente e o valor, e a hora do pedido no canto.

Tocar num cartão abre o `PedidoTotemDialog`: os itens e as formas de pagamento
lado a lado, para cobrar na hora. Quando a conta é quitada, esta tela imprime a produção e o recibo
pelo mesmo caminho do "Fechar mesa" (`ImpressaoService.imprimir_ao_quitar`: no
totem, a cozinha só vê o pedido depois de pago) e mostra o aviso da impressão
no cabeçalho. A tela continua aberta: o caixa costuma cobrar vários em seguida.

Os valores vêm prontos de `ComandaService.pedidos_do_totem_aguardando_pagamento`
(a mesma lista que o app do atendente usa): nenhuma conta de dinheiro nasce aqui.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.services.comanda_service import ComandaService, PedidoDoTotemAguardando
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.pagamento_service import PagamentoService
from sistema_lanchonete.ui import atalhos
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.widgets.aviso_impressao import AvisoDeImpressao, executar_impressao
from sistema_lanchonete.ui.widgets.aviso_temporario import AvisoTemporario
from sistema_lanchonete.ui.widgets.cartao_clicavel import CartaoClicavel
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.layout_utils import limpar_layout
from sistema_lanchonete.ui.widgets.modais import executar_modal
from sistema_lanchonete.ui.widgets.molde_com_sombra import MoldeComSombra
from sistema_lanchonete.ui.widgets.pedido_totem_dialog import PedidoTotemDialog

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

# Cinco por fileira: o cartão tem nome e valor, precisa de mais largura que a
# mesa (que vai em dez). Passando de três fileiras, o quadro rola.
COLUNAS_DA_GRADE = 5
ALTURA_CARTAO_PX = 150
_ESPACAMENTO = 16
LARGURA_MAXIMA_MENSAGEM_PX = 460
ALTURA_BOTAO_CABECALHO_PX = 52


class CartaoPedidoTotem(CartaoClicavel):
    """Um pedido do totem na fila: número, hora, nome do cliente e valor."""

    def __init__(self, pedido: PedidoDoTotemAguardando, parent: QWidget | None = None) -> None:
        super().__init__(raio=16, parent=parent)
        self.pedido = pedido
        self.setObjectName("totemCartao")
        self.setFixedHeight(ALTURA_CARTAO_PX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(18, 14, 18, 14)
        coluna.setSpacing(4)

        topo = QHBoxLayout()
        topo.setSpacing(8)
        self.numero = QLabel(pedido.numero or f"T-{pedido.comanda_id:03d}")
        self.numero.setObjectName("totemCartaoNumero")
        topo.addWidget(self.numero)
        topo.addStretch()
        hora = QLabel(f"{pedido.aberta_em:%H:%M}")
        hora.setObjectName("totemCartaoHora")
        topo.addWidget(hora, 0, Qt.AlignmentFlag.AlignTop)
        coluna.addLayout(topo)

        self.nome = QLabel(pedido.nome_cliente or "Sem nome")
        self.nome.setObjectName("totemCartaoNome")
        aplicar_propriedade(self.nome, "vazio", "false" if pedido.nome_cliente else "true")
        coluna.addWidget(self.nome)
        coluna.addStretch()

        rodape = QHBoxLayout()
        unidades = pedido.quantidade_itens
        itens = QLabel(f"{unidades} {'item' if unidades == 1 else 'itens'}")
        itens.setObjectName("totemCartaoItens")
        rodape.addWidget(itens, 0, Qt.AlignmentFlag.AlignBottom)
        rodape.addStretch()
        self.valor = QLabel(formatar_reais(pedido.total))
        self.valor.setObjectName("totemCartaoValor")
        rodape.addWidget(self.valor, 0, Qt.AlignmentFlag.AlignBottom)
        coluna.addLayout(rodape)

        self.setToolTip("Abrir o pedido e registrar o pagamento")


class TotemView(QWidget):
    """A fila dos pedidos do totem aguardando pagamento. Emite `voltar`."""

    voltar = Signal()

    def __init__(
        self,
        comanda_service: ComandaService,
        pagamento_service: PagamentoService,
        impressao_service: ImpressaoService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._comandas = comanda_service
        self._pagamentos = pagamento_service
        self._impressao = impressao_service
        self._pedidos: list[PedidoDoTotemAguardando] = []
        self.cartoes: list[CartaoPedidoTotem] = []
        self._montar_layout()

    # ------------------------------------------------------------------
    # Montagem
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(-6)  # as folgas das sombras já separam os cartões
        coluna.addWidget(MoldeComSombra(self._montar_cabecalho()))
        coluna.addWidget(MoldeComSombra(self._montar_container_grade()), 1)

    def _montar_cabecalho(self) -> QWidget:
        faixa = QFrame()
        faixa.setObjectName("mesaDetFaixa")
        cabecalho = QHBoxLayout(faixa)
        cabecalho.setContentsMargins(26, 18, 26, 18)
        cabecalho.setSpacing(14)

        esquerda = QVBoxLayout()
        esquerda.setSpacing(6)
        titulo = QLabel("Totem")
        titulo.setObjectName("mesaDetTitulo")
        esquerda.addWidget(titulo)
        self.botao_voltar = QPushButton("← Mesas")
        self.botao_voltar.setProperty("variante", "pilula-voltar")
        self.botao_voltar.setToolTip(atalhos.dica("Voltar para a grade de mesas.", atalhos.VOLTAR))
        self.botao_voltar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_voltar.setFixedHeight(ALTURA_BOTAO_CABECALHO_PX)
        self.botao_voltar.clicked.connect(self.voltar.emit)
        esquerda.addWidget(self.botao_voltar, 0, Qt.AlignmentFlag.AlignLeft)
        cabecalho.addLayout(esquerda)

        cabecalho.addStretch()
        self._label_contagem = QLabel("")
        self._label_contagem.setObjectName("totemContagem")
        cabecalho.addWidget(self._label_contagem, 0, Qt.AlignmentFlag.AlignVCenter)
        cabecalho.addStretch()

        mensagens = QVBoxLayout()
        mensagens.setSpacing(2)
        self._label_mensagem = AvisoTemporario("")
        self._label_mensagem.setObjectName("labelErro")
        self._label_mensagem.setWordWrap(True)
        self._label_mensagem.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._label_mensagem.setMaximumWidth(LARGURA_MAXIMA_MENSAGEM_PX)
        mensagens.addWidget(self._label_mensagem, 0, Qt.AlignmentFlag.AlignRight)
        self._aviso_impressao = AvisoDeImpressao()
        self._aviso_impressao.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._aviso_impressao.setMaximumWidth(LARGURA_MAXIMA_MENSAGEM_PX)
        mensagens.addWidget(self._aviso_impressao, 0, Qt.AlignmentFlag.AlignRight)
        cabecalho.addLayout(mensagens)
        return faixa

    def _montar_container_grade(self) -> QWidget:
        container = QFrame()
        container.setObjectName("mesasContainer")
        layout_container = QVBoxLayout(container)
        layout_container.setContentsMargins(22, 22, 22, 22)

        conteudo = QWidget()
        conteudo.setObjectName("mesasGradeConteudo")
        dentro = QVBoxLayout(conteudo)
        dentro.setContentsMargins(0, 0, 0, 0)
        self._grade = QGridLayout()
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(_ESPACAMENTO)
        for indice in range(COLUNAS_DA_GRADE):
            self._grade.setColumnStretch(indice, 1)
        dentro.addLayout(self._grade)
        self._label_vazio = QLabel("Nenhum pedido do totem aguardando pagamento.")
        self._label_vazio.setObjectName("totemVazio")
        self._label_vazio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dentro.addWidget(self._label_vazio)
        dentro.addStretch()

        scroll = QScrollArea()
        scroll.setObjectName("mesasGradeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(conteudo)
        layout_container.addWidget(scroll)
        return container

    # ------------------------------------------------------------------
    # Dados
    # ------------------------------------------------------------------

    @property
    def pedidos(self) -> list[PedidoDoTotemAguardando]:
        return list(self._pedidos)

    def carregar(self) -> None:
        """Relê a fila do banco e remonta os cartões (o mais antigo primeiro)."""
        self._pedidos = self._comandas.pedidos_do_totem_aguardando_pagamento()
        limpar_layout(self._grade)
        self.cartoes = []
        for indice, pedido in enumerate(self._pedidos):
            cartao = CartaoPedidoTotem(pedido)
            cartao.clicado.connect(lambda cid=pedido.comanda_id: self.abrir_pedido(cid))
            linha, coluna = divmod(indice, COLUNAS_DA_GRADE)
            self._grade.addWidget(cartao, linha, coluna)
            self.cartoes.append(cartao)
        quantos = len(self._pedidos)
        self._label_vazio.setVisible(quantos == 0)
        self._label_contagem.setText(
            "Nenhum pedido aguardando pagamento"
            if quantos == 0
            else f"{quantos} {'pedido aguardando' if quantos == 1 else 'pedidos aguardando'} pagamento"
        )

    def ao_entrar(self) -> None:
        """Chamado pela janela ao abrir a tela: avisos de outra visita não valem mais."""
        self._label_mensagem.setText("")
        self._aviso_impressao.limpar()
        self.carregar()

    def _mostrar_mensagem(self, texto: str, *, sucesso: bool) -> None:
        aplicar_propriedade(self._label_mensagem, "tom", "sucesso" if sucesso else "erro")
        self._label_mensagem.setText(texto)

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def abrir_pedido(self, comanda_id: int) -> None:
        self._label_mensagem.setText("")
        try:
            modal = PedidoTotemDialog(self._comandas, self._pagamentos, comanda_id, self)
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            self.carregar()
            return
        numero = modal.windowTitle().removeprefix("Pedido ")
        executar_modal(modal)
        if modal.quitada:
            self._imprimir_ao_quitar(comanda_id)
            self._mostrar_mensagem(f"Pedido {numero} pago. Enviado para a cozinha.", sucesso=True)
        elif modal.cancelado:
            self._mostrar_mensagem(f"Pedido {numero} cancelado.", sucesso=True)
        self.carregar()

    def _imprimir_ao_quitar(self, comanda_id: int) -> None:
        """Produção e recibo do pedido pago. O dinheiro já entrou: nada escapa daqui."""
        self._aviso_impressao.limpar()
        try:
            resultados = executar_impressao(lambda: self._impressao.imprimir_ao_quitar(comanda_id))
        except _ERROS_SERVICE as erro:
            self._aviso_impressao.mostrar_falha(f"Cozinha e recibo não impressos: {erro}")
            return
        self._aviso_impressao.mostrar(resultados)

