"""A tela principal do caixa: a fila de pedidos do totem e do balcão, em cartões.

Duas seções, cada uma do mais antigo para o mais novo:

* **Aguardando pagamento** — tocar no cartão abre o recebimento
  (`PedidoTotemDialog`: itens, formas de pagamento e "Cancelar pedido" com
  motivo). Pedido aguardando nunca some sozinho (D03).
* **Em preparo** — pedidos pagos com item da chapa. O botão "Entregue" do
  cartão tira o pedido da fila; o "Desfazer" do cabeçalho, por alguns
  segundos, devolve. "Entregues recentes" reabre qualquer um dos últimos.

Ao receber, o pedido só com itens prontos não imprime nada e sai da fila (é
entregue na hora). Com item da chapa, imprime a comanda de preparo e a via do
cliente com a senha (`ImpressaoService.imprimir_ao_quitar`) e vai para "Em
preparo". O número no cartão é o número do pedido no turno, que é também a
senha chamada no balcão (D02).

Os valores vêm prontos de `ComandaService.fila()`: nenhuma conta de dinheiro
nasce aqui.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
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

from sistema_lanchonete.domain.enums import SituacaoPreparo
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.services.comanda_service import ORIGEM_TOTEM, ComandaService, PedidoNaFila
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
from sistema_lanchonete.ui.widgets.pedido_balcao_dialog import PedidoBalcaoDialog
from sistema_lanchonete.ui.widgets.pedido_totem_dialog import PedidoTotemDialog

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

COLUNAS_DA_GRADE = 5
ALTURA_CARTAO_PX = 170
_ESPACAMENTO = 16
LARGURA_MAXIMA_MENSAGEM_PX = 460
ALTURA_BOTAO_CABECALHO_PX = 52
# Quanto tempo o "Desfazer" fica no cabeçalho depois de um "Entregue".
JANELA_DO_DESFAZER_MS = 10_000
QUANTOS_ENTREGUES_RECENTES = 8


def rotulo_do_numero(numero: int | None, comanda_id: int) -> str:
    """O número do cartão com três dígitos (`017`): é também a senha."""
    return f"{numero:03d}" if numero is not None else f"#{comanda_id}"


class CartaoPedido(CartaoClicavel):
    """Um pedido na fila: número, origem, hora, nome do cliente, itens e valor.

    No cartão em preparo, o botão `botao_entregue` marca o pedido como entregue.
    """

    def __init__(self, pedido: PedidoNaFila, parent: QWidget | None = None) -> None:
        super().__init__(raio=16, parent=parent)
        self.pedido = pedido
        self.setObjectName("totemCartao")
        aplicar_propriedade(self, "situacao", "aguardando" if pedido.aguardando_pagamento else "preparo")
        self.setFixedHeight(ALTURA_CARTAO_PX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(18, 14, 18, 14)
        coluna.setSpacing(4)

        topo = QHBoxLayout()
        topo.setSpacing(8)
        self.numero = QLabel(rotulo_do_numero(pedido.numero, pedido.comanda_id))
        self.numero.setObjectName("totemCartaoNumero")
        topo.addWidget(self.numero)
        origem = QLabel("Totem" if pedido.origem == ORIGEM_TOTEM else "Balcão")
        origem.setObjectName("totemCartaoItens")
        topo.addWidget(origem, 0, Qt.AlignmentFlag.AlignVCenter)
        topo.addStretch()
        prefixo = "" if pedido.aguardando_pagamento else "pago "
        hora = QLabel(f"{prefixo}{pedido.desde:%H:%M}")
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
        self.botao_entregue: QPushButton | None = None
        if pedido.aguardando_pagamento:
            self.valor = QLabel(formatar_reais(pedido.total))
            self.valor.setObjectName("totemCartaoValor")
            rodape.addWidget(self.valor, 0, Qt.AlignmentFlag.AlignBottom)
            self.setToolTip("Abrir o pedido e registrar o pagamento")
        else:
            self.botao_entregue = QPushButton("✓ Entregue")
            self.botao_entregue.setProperty("variante", "sucesso")
            self.botao_entregue.setCursor(Qt.CursorShape.PointingHandCursor)
            self.botao_entregue.setToolTip("O cliente retirou o pedido: tira da fila.")
            rodape.addWidget(self.botao_entregue, 0, Qt.AlignmentFlag.AlignBottom)
        coluna.addLayout(rodape)


class EntreguesRecentesDialog(QDialog):
    """Os últimos pedidos entregues, cada um com "Voltar para a fila"."""

    def __init__(self, comanda_service: ComandaService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Entregues recentes")
        self.setModal(True)
        self.setMinimumWidth(460)
        self._comandas = comanda_service
        self.devolvidos: list[int] = []
        self.botoes_desfazer: dict[int, QPushButton] = {}

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(20, 20, 20, 20)
        coluna.setSpacing(8)
        recentes = comanda_service.entregues_recentes(QUANTOS_ENTREGUES_RECENTES)
        if not recentes:
            vazio = QLabel("Nenhum pedido entregue ainda neste turno.")
            vazio.setObjectName("totemVazio")
            coluna.addWidget(vazio)
        for comanda in recentes:
            linha = QHBoxLayout()
            texto = QLabel(
                f"{rotulo_do_numero(comanda.numero_pedido, comanda.id)}  ·  "
                f"{comanda.nome_cliente or 'Sem nome'}  ·  entregue {comanda.entregue_em:%H:%M}"
            )
            linha.addWidget(texto, 1)
            botao = QPushButton("Voltar para a fila")
            botao.setProperty("variante", "pilula-secundario")
            botao.setAutoDefault(False)
            botao.setProperty("comanda_id", comanda.id)
            botao.clicked.connect(self._ao_tocar_devolver)
            linha.addWidget(botao)
            self.botoes_desfazer[comanda.id] = botao
            coluna.addLayout(linha)
        self.label_erro = QLabel("")
        self.label_erro.setObjectName("labelErro")
        self.label_erro.setVisible(False)
        coluna.addWidget(self.label_erro)
        fechar = QPushButton("Fechar")
        fechar.setProperty("variante", "secundario")
        fechar.clicked.connect(self.accept)
        coluna.addWidget(fechar, 0, Qt.AlignmentFlag.AlignRight)

    def _ao_tocar_devolver(self) -> None:
        # Método ligado (referência fraca no PySide): `lambda` com `self` prenderia o modal.
        self.devolver(int(self.sender().property("comanda_id")))

    def devolver(self, comanda_id: int) -> None:
        try:
            self._comandas.desfazer_entrega(comanda_id)
        except _ERROS_SERVICE as erro:
            self.label_erro.setText(str(erro))
            self.label_erro.setVisible(True)
            return
        self.devolvidos.append(comanda_id)
        self.botoes_desfazer[comanda_id].setEnabled(False)
        self.botoes_desfazer[comanda_id].setText("Na fila")


class FilaView(QWidget):
    """A fila do caixa: aguardando pagamento e em preparo."""

    def __init__(
        self,
        comanda_service: ComandaService,
        pagamento_service: PagamentoService,
        impressao_service: ImpressaoService,
        produtos_a_venda: Callable[[], Sequence[Produto]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._comandas = comanda_service
        self._pagamentos = pagamento_service
        self._impressao = impressao_service
        self._produtos_a_venda = produtos_a_venda
        self._pedidos: list[PedidoNaFila] = []
        self.cartoes: list[CartaoPedido] = []
        self._ultimo_entregue: int | None = None
        self._relogio_desfazer = QTimer(self)
        self._relogio_desfazer.setSingleShot(True)
        self._relogio_desfazer.timeout.connect(self._esconder_desfazer)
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

    def _botao_do_cabecalho(self, texto: str, variante: str) -> QPushButton:
        botao = QPushButton(texto)
        botao.setProperty("variante", variante)
        botao.setCursor(Qt.CursorShape.PointingHandCursor)
        botao.setFixedHeight(ALTURA_BOTAO_CABECALHO_PX)
        return botao

    def _montar_cabecalho(self) -> QWidget:
        faixa = QFrame()
        faixa.setObjectName("mesaDetFaixa")
        cabecalho = QHBoxLayout(faixa)
        cabecalho.setContentsMargins(26, 18, 26, 18)
        cabecalho.setSpacing(14)

        esquerda = QVBoxLayout()
        esquerda.setSpacing(4)
        titulo = QLabel("Pedidos")
        titulo.setObjectName("mesaDetTitulo")
        esquerda.addWidget(titulo)
        self._label_contagem = QLabel("")
        self._label_contagem.setObjectName("totemContagem")
        esquerda.addWidget(self._label_contagem)
        cabecalho.addLayout(esquerda)

        self.botao_balcao = self._botao_do_cabecalho("+ Pedido Balcão", "primario")
        atalhos.atalho_no_botao(self.botao_balcao, atalhos.PEDIDO_BALCAO, "Monta um pedido para quem não usou o totem.")
        self.botao_balcao.clicked.connect(self.novo_pedido_balcao)
        cabecalho.addWidget(self.botao_balcao, 0, Qt.AlignmentFlag.AlignVCenter)

        self.botao_entregues = self._botao_do_cabecalho("Entregues recentes", "pilula-secundario")
        self.botao_entregues.setToolTip("Os últimos pedidos entregues, para devolver um à fila.")
        self.botao_entregues.clicked.connect(self.abrir_entregues_recentes)
        cabecalho.addWidget(self.botao_entregues, 0, Qt.AlignmentFlag.AlignVCenter)

        self.botao_desfazer = self._botao_do_cabecalho("Desfazer", "pilula-destaque")
        self.botao_desfazer.setToolTip("Devolve à fila o último pedido marcado como entregue.")
        self.botao_desfazer.clicked.connect(self.desfazer_ultima_entrega)
        self.botao_desfazer.setVisible(False)
        cabecalho.addWidget(self.botao_desfazer, 0, Qt.AlignmentFlag.AlignVCenter)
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

    def _nova_grade(self) -> QGridLayout:
        grade = QGridLayout()
        grade.setContentsMargins(0, 0, 0, 0)
        grade.setSpacing(_ESPACAMENTO)
        for indice in range(COLUNAS_DA_GRADE):
            grade.setColumnStretch(indice, 1)
        return grade

    def _montar_container_grade(self) -> QWidget:
        container = QFrame()
        container.setObjectName("mesasContainer")
        layout_container = QVBoxLayout(container)
        layout_container.setContentsMargins(22, 22, 22, 22)

        conteudo = QWidget()
        conteudo.setObjectName("mesasGradeConteudo")
        dentro = QVBoxLayout(conteudo)
        dentro.setContentsMargins(0, 0, 0, 0)
        dentro.setSpacing(12)

        self._titulo_aguardando = QLabel("AGUARDANDO PAGAMENTO")
        self._titulo_aguardando.setObjectName("filaSecao")
        dentro.addWidget(self._titulo_aguardando)
        self._grade_aguardando = self._nova_grade()
        dentro.addLayout(self._grade_aguardando)

        self._titulo_preparo = QLabel("EM PREPARO")
        self._titulo_preparo.setObjectName("filaSecao")
        dentro.addSpacing(10)
        dentro.addWidget(self._titulo_preparo)
        self._grade_preparo = self._nova_grade()
        dentro.addLayout(self._grade_preparo)

        self._label_vazio = QLabel("Nenhum pedido na fila. Os pedidos do totem aparecem aqui sozinhos.")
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
    def pedidos(self) -> list[PedidoNaFila]:
        return list(self._pedidos)

    def carregar(self) -> None:
        """Relê a fila do banco e remonta os cartões das duas seções."""
        self._pedidos = self._comandas.fila()
        limpar_layout(self._grade_aguardando)
        limpar_layout(self._grade_preparo)
        self.cartoes = []
        aguardando = [p for p in self._pedidos if p.aguardando_pagamento]
        em_preparo = [p for p in self._pedidos if not p.aguardando_pagamento]
        for grade, grupo in ((self._grade_aguardando, aguardando), (self._grade_preparo, em_preparo)):
            for indice, pedido in enumerate(grupo):
                cartao = CartaoPedido(pedido)
                if cartao.botao_entregue is not None:
                    cartao.botao_entregue.clicked.connect(
                        lambda _=False, cid=pedido.comanda_id: self.marcar_entregue(cid)
                    )
                else:
                    cartao.clicado.connect(lambda cid=pedido.comanda_id: self.abrir_pedido(cid))
                grade.addWidget(cartao, *divmod(indice, COLUNAS_DA_GRADE))
                self.cartoes.append(cartao)

        self._titulo_aguardando.setVisible(bool(aguardando))
        self._titulo_preparo.setVisible(bool(em_preparo))
        self._label_vazio.setVisible(not self._pedidos)
        partes = []
        if aguardando:
            partes.append(f"{len(aguardando)} aguardando pagamento")
        if em_preparo:
            partes.append(f"{len(em_preparo)} em preparo")
        self._label_contagem.setText(" · ".join(partes) if partes else "Fila vazia")

    def ao_entrar(self) -> None:
        """Chamado pela janela ao abrir a tela: avisos de outra visita não valem mais."""
        self._label_mensagem.setText("")
        self._aviso_impressao.limpar()
        self._esconder_desfazer()
        self.carregar()

    def _mostrar_mensagem(self, texto: str, *, sucesso: bool) -> None:
        aplicar_propriedade(self._label_mensagem, "tom", "sucesso" if sucesso else "erro")
        self._label_mensagem.setText(texto)

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def novo_pedido_balcao(self) -> None:
        """Monta o pedido de balcão e, criado, abre o recebimento dele."""
        self._label_mensagem.setText("")
        try:
            produtos = list(self._produtos_a_venda())
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            return
        if not produtos:
            self._mostrar_mensagem("Não há produto à venda. Cadastre o cardápio na Central de Loja.", sucesso=False)
            return
        modal = PedidoBalcaoDialog(produtos, self._comandas, self)
        executar_modal(modal)
        if modal.comanda_id is None:
            return
        self.carregar()
        self.abrir_pedido(modal.comanda_id)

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
            if self._comandas.buscar(comanda_id).preparo is SituacaoPreparo.EM_PREPARO:
                texto = f"Pedido {numero} pago. Comanda de preparo e senha impressas."
            else:
                texto = f"Pedido {numero} pago. Entregue no balcão."
            self._mostrar_mensagem(texto, sucesso=True)
        elif modal.cancelado:
            self._mostrar_mensagem(f"Pedido {numero} cancelado.", sucesso=True)
        self.carregar()

    def marcar_entregue(self, comanda_id: int) -> None:
        try:
            comanda = self._comandas.marcar_entregue(comanda_id)
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            self.carregar()
            return
        self._ultimo_entregue = comanda_id
        self.botao_desfazer.setText(f"Desfazer {rotulo_do_numero(comanda.numero_pedido, comanda.id)}")
        self.botao_desfazer.setVisible(True)
        self._relogio_desfazer.start(JANELA_DO_DESFAZER_MS)
        self._mostrar_mensagem(
            f"Pedido {rotulo_do_numero(comanda.numero_pedido, comanda.id)} entregue.", sucesso=True
        )
        self.carregar()

    def desfazer_ultima_entrega(self) -> None:
        comanda_id = self._ultimo_entregue
        self._esconder_desfazer()
        if comanda_id is None:
            return
        try:
            comanda = self._comandas.desfazer_entrega(comanda_id)
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
        else:
            self._mostrar_mensagem(
                f"Pedido {rotulo_do_numero(comanda.numero_pedido, comanda.id)} voltou para a fila.",
                sucesso=True,
            )
        self.carregar()

    def _esconder_desfazer(self) -> None:
        self._relogio_desfazer.stop()
        self._ultimo_entregue = None
        self.botao_desfazer.setVisible(False)

    def abrir_entregues_recentes(self) -> None:
        modal = EntreguesRecentesDialog(self._comandas, self)
        executar_modal(modal)
        if modal.devolvidos:
            self._esconder_desfazer()
            self.carregar()

    def _imprimir_ao_quitar(self, comanda_id: int) -> None:
        """Comanda de preparo e senha do pedido pago. O dinheiro já entrou: nada escapa daqui."""
        self._aviso_impressao.limpar()
        try:
            resultados = executar_impressao(lambda: self._impressao.imprimir_ao_quitar(comanda_id))
        except _ERROS_SERVICE as erro:
            self._aviso_impressao.mostrar_falha(f"Preparo e senha não impressos: {erro}")
            return
        self._aviso_impressao.mostrar(resultados)
