"""O "+ Pedido Balcão": o caixa monta o pedido de quem não usou o totem.

Do lado esquerdo, o cardápio vendável em botões (com filtro por categoria); do
lado direito, o carrinho com − e +, o total e o nome do cliente (opcional).
"Criar e receber" grava o pedido de uma vez (`ComandaService.criar_pedido_balcao`),
com o próximo número do turno, que é também a senha. Quem abriu este modal
abre o recebimento logo em seguida.

Sem adicionais e sem observação na V1: o balcão vende o cardápio como está. O
total mostrado aqui é só uma prévia (preço × quantidade); o valor cobrado é o
do serviço, lido de novo no recebimento.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.layout_utils import limpar_layout

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

TODAS = "Todas"
COLUNAS_DE_PRODUTOS = 3
ALTURA_BOTAO_PRODUTO_PX = 78
LARGURA_CARRINHO_PX = 360
LARGURA_MINIMA_PX = 980
ALTURA_MINIMA_PX = 620
LADO_DO_BOTAO_DE_QUANTIDADE_PX = 40


class PedidoBalcaoDialog(QDialog):
    """Monta um pedido de balcão; depois de aceito, `comanda_id` é o pedido criado."""

    def __init__(
        self,
        produtos: Sequence[Produto],
        comanda_service: ComandaService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("pedidoBalcaoDialog")
        self.setWindowTitle("Novo pedido no balcão")
        self.setModal(True)
        self.setMinimumSize(LARGURA_MINIMA_PX, ALTURA_MINIMA_PX)
        self._comandas = comanda_service
        self._produtos = list(produtos)
        self._por_id = {produto.id: produto for produto in self._produtos}
        # produto_id -> quantidade, na ordem em que entrou no carrinho.
        self._carrinho: dict[int, int] = {}
        self._categoria = TODAS
        self.comanda_id: int | None = None
        self.botoes_de_produto: dict[int, QPushButton] = {}
        self.botoes_de_categoria: dict[str, QPushButton] = {}

        self._montar_layout()
        self._mostrar_produtos()
        self._atualizar_carrinho()

    # ------------------------------------------------------------------
    # Montagem
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        linha = QHBoxLayout(self)
        linha.setContentsMargins(20, 20, 20, 20)
        linha.setSpacing(18)

        esquerda = QVBoxLayout()
        esquerda.setSpacing(12)
        categorias = QHBoxLayout()
        categorias.setSpacing(6)
        nomes = [TODAS] + sorted({p.categoria.nome for p in self._produtos if p.categoria is not None})
        for nome in nomes:
            botao = QPushButton(nome)
            botao.setProperty("variante", "filtro-pill")
            aplicar_propriedade(botao, "ativo", "true" if nome == TODAS else "false")
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            botao.setAutoDefault(False)
            botao.setProperty("categoria", nome)
            botao.clicked.connect(self._ao_tocar_na_categoria)
            categorias.addWidget(botao)
            self.botoes_de_categoria[nome] = botao
        categorias.addStretch()
        esquerda.addLayout(categorias)

        conteudo = QWidget()
        pilha = QVBoxLayout(conteudo)
        pilha.setContentsMargins(0, 0, 0, 0)
        self._grade = QGridLayout()
        pilha.addLayout(self._grade)
        pilha.addStretch()  # os botões ficam no topo, sem se espalhar pela altura
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(10)
        for indice in range(COLUNAS_DE_PRODUTOS):
            self._grade.setColumnStretch(indice, 1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.Shape.NoFrame)
        rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rolagem.setWidget(conteudo)
        esquerda.addWidget(rolagem, 1)
        linha.addLayout(esquerda, 1)

        direita = QFrame()
        direita.setObjectName("pedidoBalcaoCarrinho")
        direita.setFixedWidth(LARGURA_CARRINHO_PX)
        coluna = QVBoxLayout(direita)
        coluna.setContentsMargins(16, 16, 16, 16)
        coluna.setSpacing(10)
        titulo = QLabel("Pedido")
        titulo.setObjectName("pedidoTotemTitulo")
        coluna.addWidget(titulo)

        lista = QWidget()
        self._lista = QVBoxLayout(lista)
        self._lista.setContentsMargins(0, 0, 0, 0)
        self._lista.setSpacing(6)
        rolagem_lista = QScrollArea()
        rolagem_lista.setWidgetResizable(True)
        rolagem_lista.setFrameShape(QFrame.Shape.NoFrame)
        rolagem_lista.setWidget(lista)
        coluna.addWidget(rolagem_lista, 1)

        self.label_total = QLabel("")
        self.label_total.setObjectName("pedidoTotemTotal")
        self.label_total.setAlignment(Qt.AlignmentFlag.AlignRight)
        coluna.addWidget(self.label_total)

        self.campo_nome = QLineEdit()
        self.campo_nome.setPlaceholderText("Nome do cliente (opcional)")
        self.campo_nome.setMaxLength(40)
        coluna.addWidget(self.campo_nome)

        self.label_erro = QLabel("")
        self.label_erro.setObjectName("labelErro")
        self.label_erro.setWordWrap(True)
        self.label_erro.setVisible(False)
        coluna.addWidget(self.label_erro)

        botoes = QHBoxLayout()
        voltar = QPushButton("Voltar")
        voltar.setProperty("variante", "secundario")
        voltar.setAutoDefault(False)
        voltar.clicked.connect(self.reject)
        botoes.addWidget(voltar)
        self.botao_criar = QPushButton("Criar e receber")
        self.botao_criar.setProperty("variante", "primario")
        self.botao_criar.setAutoDefault(False)
        self.botao_criar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_criar.clicked.connect(self.criar)
        botoes.addWidget(self.botao_criar, 1)
        coluna.addLayout(botoes)
        linha.addWidget(direita)

    def _mostrar_produtos(self) -> None:
        limpar_layout(self._grade)
        self.botoes_de_produto = {}
        visiveis = [
            p
            for p in self._produtos
            if self._categoria == TODAS or (p.categoria is not None and p.categoria.nome == self._categoria)
        ]
        for indice, produto in enumerate(visiveis):
            botao = QPushButton(f"{produto.nome}\n{formatar_reais(produto.preco)}")
            botao.setProperty("variante", "neutro")
            botao.setMinimumHeight(ALTURA_BOTAO_PRODUTO_PX)
            botao.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            botao.setAutoDefault(False)
            botao.setProperty("produto_id", produto.id)
            botao.clicked.connect(self._ao_tocar_mais)
            self._grade.addWidget(botao, *divmod(indice, COLUNAS_DE_PRODUTOS))
            self.botoes_de_produto[produto.id] = botao

    def _linha_do_carrinho(self, produto: Produto, quantidade: int) -> QWidget:
        linha = QFrame()
        linha.setObjectName("pedidoBalcaoLinha")
        caixa = QHBoxLayout(linha)
        caixa.setContentsMargins(0, 0, 0, 0)
        caixa.setSpacing(6)
        menos = QPushButton("−")
        menos.setObjectName("pedidoBalcaoMenos")
        menos.setProperty("variante", "neutro")
        menos.setFixedSize(LADO_DO_BOTAO_DE_QUANTIDADE_PX, LADO_DO_BOTAO_DE_QUANTIDADE_PX)
        menos.setAutoDefault(False)
        menos.setProperty("produto_id", produto.id)
        menos.clicked.connect(self._ao_tocar_menos)
        caixa.addWidget(menos)
        texto = QLabel(f"{quantidade}x {produto.nome}")
        texto.setWordWrap(True)
        caixa.addWidget(texto, 1)
        caixa.addWidget(QLabel(formatar_reais(produto.preco * quantidade)))
        mais = QPushButton("+")
        mais.setObjectName("pedidoBalcaoMais")
        mais.setProperty("variante", "neutro")
        mais.setFixedSize(LADO_DO_BOTAO_DE_QUANTIDADE_PX, LADO_DO_BOTAO_DE_QUANTIDADE_PX)
        mais.setAutoDefault(False)
        mais.setProperty("produto_id", produto.id)
        mais.clicked.connect(self._ao_tocar_mais)
        caixa.addWidget(mais)
        return linha

    # ------------------------------------------------------------------
    # Estado
    # ------------------------------------------------------------------

    @property
    def carrinho(self) -> dict[int, int]:
        return dict(self._carrinho)

    @property
    def total_previsto(self) -> Decimal:
        return sum(
            (self._por_id[pid].preco * quantidade for pid, quantidade in self._carrinho.items()),
            Decimal("0"),
        )

    # Os botões ligam em métodos (o PySide guarda referência fraca) e levam o
    # dado numa propriedade: `lambda` com `self` prenderia o modal na memória.
    def _ao_tocar_na_categoria(self) -> None:
        self.filtrar(str(self.sender().property("categoria")))

    def _ao_tocar_mais(self) -> None:
        self.adicionar(int(self.sender().property("produto_id")))

    def _ao_tocar_menos(self) -> None:
        self.remover(int(self.sender().property("produto_id")))

    def filtrar(self, categoria: str) -> None:
        self._categoria = categoria
        for nome, botao in self.botoes_de_categoria.items():
            aplicar_propriedade(botao, "ativo", "true" if nome == categoria else "false")
        self._mostrar_produtos()

    def adicionar(self, produto_id: int) -> None:
        self._carrinho[produto_id] = self._carrinho.get(produto_id, 0) + 1
        self._atualizar_carrinho()

    def remover(self, produto_id: int) -> None:
        quantidade = self._carrinho.get(produto_id, 0) - 1
        if quantidade > 0:
            self._carrinho[produto_id] = quantidade
        else:
            self._carrinho.pop(produto_id, None)
        self._atualizar_carrinho()

    def _atualizar_carrinho(self) -> None:
        limpar_layout(self._lista)
        for produto_id, quantidade in self._carrinho.items():
            self._lista.addWidget(self._linha_do_carrinho(self._por_id[produto_id], quantidade))
        if not self._carrinho:
            vazio = QLabel("Toque nos produtos para montar o pedido.")
            vazio.setObjectName("totemVazio")
            vazio.setWordWrap(True)
            self._lista.addWidget(vazio)
        self._lista.addStretch()
        self.label_total.setText(f"Total {formatar_reais(self.total_previsto)}")
        self.botao_criar.setEnabled(bool(self._carrinho))
        self._mostrar_erro("")

    def _mostrar_erro(self, texto: str) -> None:
        self.label_erro.setText(texto)
        self.label_erro.setVisible(bool(texto))

    # ------------------------------------------------------------------
    # Ação
    # ------------------------------------------------------------------

    def criar(self) -> None:
        if not self._carrinho:
            return
        itens = [ItemParaLancar(produto_id, quantidade) for produto_id, quantidade in self._carrinho.items()]
        try:
            comanda = self._comandas.criar_pedido_balcao(itens, nome_cliente=self.campo_nome.text())
        except _ERROS_SERVICE as erro:
            self._mostrar_erro(str(erro))
            return
        self.comanda_id = comanda.id
        self.accept()
