"""Tela inicial do PDV: a grade de mesas, no desenho do mockup do Vitor.

Só o que importa para escolher uma mesa:

* **cabeçalho** (um cartão branco) — "Mesas" e o nome do turno ao centro, os
  filtros TODAS / LIVRES / OCUPADAS logo abaixo, um divisor e o botão "Totem N"
  (e "Balcão N", quando há comanda de balcão em andamento), e o "+ Pedido Balcão"
  no canto direito;
* **a grade** — cada mesa é um cartão com o número e se está livre ou ocupada.
  Nada de valor: o dinheiro mora na comanda, não na grade.

O painel da direita ("Em aberto no salão" e "Comandas ativas") saiu. As comandas
sem mesa continuam a um toque, pelos botões do cabeçalho: "Balcão N" abre
`ComandasSemMesaDialog`, e "Totem N" emite `totem_aberto` para a janela abrir a
tela do Totem (`TotemView`, 2026-12-01: os pedidos em cartões, como uma mesa). A
mesa deixou de ter o estado "fechando": ou está livre, ou está ocupada.

## Busca pelo teclado (2026-11-26)

Digitar o número de uma mesa e apertar Enter abre a mesa, sem mouse. Enquanto
se digita, a pílula "Mesa 17" aparece no cabeçalho e o cartão da mesa ganha a
borda laranja; Backspace apaga um dígito, Esc limpa (`limpar_busca`, chamado
pelo Esc da janela), e a busca some sozinha depois de alguns segundos parada.
A busca olha TODAS as mesas, não só as do filtro: o 17 abre a 17 mesmo com
"LIVRES" marcado e a 17 ocupada. As teclas estão em `ui/atalhos.py`.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QEnterEvent, QMouseEvent, QPainter, QPaintEvent, QPen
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

from sistema_lanchonete.core.resilience import nao_deixa_escapar
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import StatusMesa
from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.exceptions import (
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.ui import atalhos
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.widgets.cartao_clicavel import CartaoClicavel
from sistema_lanchonete.ui.widgets.comandas_sem_mesa_dialog import ComandasSemMesaDialog, LinhaSemMesa
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.layout_utils import limpar_layout
from sistema_lanchonete.ui.widgets.molde_com_sombra import MoldeComSombra
from sistema_lanchonete.ui.widgets.modais import executar_modal

_ESPACAMENTO = 14
COLUNAS_DA_GRADE = 10

_FILTROS = ("todas", "livres", "ocupadas")
_ROTULOS_FILTRO = {"todas": "TODAS", "livres": "LIVRES", "ocupadas": "OCUPADAS"}
_ROTULOS_TAG = {"livre": "LIVRE", "ocupada": "OCUPADA"}

# A busca de mesa pelo teclado: até três dígitos (o salão tem 60 mesas, e
# três dígitos deixam folga), e some depois deste tempo sem tecla nenhuma —
# um número esquecido pela metade não pode abrir a mesa errada horas depois.
DIGITOS_DA_BUSCA = 3
BUSCA_EXPIRA_MS = 5000


@dataclass
class _ResumoMesa:
    """Snapshot de uma mesa pronto pra UI: status (`livre`/`ocupada`).

    Sem valor e sem nome: a grade só diz quem está livre e quem está ocupada."""

    mesa: Mesa
    status: str


class _CartaoMesa(CartaoClicavel):
    """Card clicável de uma mesa. É um `QFrame` (não `QPushButton`, como antes)
    porque uma mesa ocupada tem linhas com tamanhos/pesos/cores diferentes
    (número grande, tag de status colorida): um único texto de `QPushButton`
    não estiliza isso via QSS."""

    LARGURA_MINIMA_PX = 64
    # A altura é a do card MAIS CHEIO — mesa ocupada mostra três linhas
    # (número, tag e atendente) contra as duas da mesa livre. Com a política
    # `Fixed` o cartão vale o piso, e se o piso for menor que o `sizeHint` a
    # última linha é cortada ao meio pela borda (o defeito do §9.1).
    #
    # O número é medido, não chutado, e `test_mesas_ocupadas_em_vermelho.py`
    # cobra o invariável (nenhum card menor que o próprio `sizeHint`): se uma
    # fonte ou um tamanho do QSS mudar, quem avisa é a suíte, e não o balcão.
    ALTURA_PX = 72

    def __init__(self, resumo: _ResumoMesa, parent: QWidget | None = None) -> None:
        super().__init__(raio=12, parent=parent)
        self.setProperty("variante", "mesa")
        self.setProperty("ocupada", "true" if resumo.status != "livre" else "false")
        self.setMinimumSize(self.LARGURA_MINIMA_PX, self.ALTURA_PX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)
        layout.addStretch()

        numero = QLabel(str(resumo.mesa.numero))
        numero.setObjectName("mesaCartaoNumero")
        numero.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(numero)

        tag = QLabel(_ROTULOS_TAG[resumo.status])
        tag.setObjectName("mesaCartaoTag")
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tag)

        layout.addStretch()
        self.setToolTip(f"Mesa {resumo.mesa.numero} · digite {resumo.mesa.numero} e Enter para abrir")


class MesasView(QWidget):
    """O cabeçalho (título, filtros, Totem/Balcão, Pedido Balcão) e a grade de mesas.

    Emite `comanda_aberta` ao abrir uma comanda e `totem_aberto` no "Totem N"."""

    comanda_aberta = Signal(object)
    totem_aberto = Signal()

    def __init__(self, comanda_service: ComandaService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._comanda_service = comanda_service
        self._resumos: list[_ResumoMesa] = []
        self._filtro_atual = "todas"
        self._identidade = ""
        # Busca pelo teclado: os dígitos digitados e os cartões por número,
        # para acender a borda do cartão buscado sem varrer o layout.
        self._busca = ""
        self._cartoes_por_numero: dict[int, _CartaoMesa] = {}
        # O número do cartão com a borda acesa: a cada tecla só ele e o novo
        # são repintados, e não os 60 (repolir custa no Celeron).
        self._numero_aceso: int | None = None
        self._expirar_busca = QTimer(self)
        self._expirar_busca.setSingleShot(True)
        self._expirar_busca.setInterval(BUSCA_EXPIRA_MS)
        self._expirar_busca.timeout.connect(self.limpar_busca)

        self._montar_layout()
        self._ligar_teclado()
        self.carregar_mesas()

    # ------------------------------------------------------------------
    # Montagem
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(-8)  # as folgas das sombras já separam os cartões
        coluna.addWidget(MoldeComSombra(self._montar_cabecalho()))

        self._label_erro = QLabel("")
        self._label_erro.setObjectName("labelErro")
        self._label_erro.setVisible(False)
        coluna.addWidget(self._label_erro)

        coluna.addWidget(MoldeComSombra(self._montar_container_grade()), 1)

    def _mostrar_erro(self, texto: str) -> None:
        # Escondido quando vazio: um rótulo vazio ainda ganha o espaçamento
        # do layout e abria um vão entre o cabeçalho e a grade.
        self._label_erro.setText(texto)
        self._label_erro.setVisible(bool(texto))

    def _montar_cabecalho(self) -> QWidget:
        cartao = QFrame()
        cartao.setObjectName("mesasCabecalho")
        coluna = QVBoxLayout(cartao)
        coluna.setContentsMargins(28, 30, 28, 30)
        coluna.setSpacing(16)

        # Três colunas: as duas laterais esticam igual, e o título fica no meio
        # da faixa, com o botão "+ Pedido Balcão" no canto direito.
        topo = QGridLayout()
        topo.setContentsMargins(0, 0, 0, 0)
        topo.setColumnStretch(0, 1)
        topo.setColumnStretch(2, 1)
        bloco = QVBoxLayout()
        bloco.setSpacing(2)
        titulo = QLabel("Mesas")
        titulo.setObjectName("mesasTitulo")
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bloco.addWidget(titulo)
        self._label_legenda = QLabel("")
        self._label_legenda.setObjectName("mesasSubtitulo")
        self._label_legenda.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bloco.addWidget(self._label_legenda)
        topo.addLayout(bloco, 0, 1)

        # Único ponto de entrada da venda sem mesa (ver
        # `ComandaService.abrir_balcao`, que reaproveita a comanda de balcão
        # ainda vazia em vez de empilhar outra).
        self._botao_pedido_balcao = QPushButton("+  Pedido Balcão")
        self._botao_pedido_balcao.setObjectName("btn-pedido-balcao")
        self._botao_pedido_balcao.setProperty("variante", "primario")
        self._botao_pedido_balcao.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_pedido_balcao.clicked.connect(self._abrir_balcao)
        atalhos.atalho_no_botao(
            self._botao_pedido_balcao, atalhos.PEDIDO_BALCAO, "Abre um pedido de balcão, sem mesa."
        )
        topo.addWidget(self._botao_pedido_balcao, 0, 2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)

        # A pílula da busca pelo teclado, no canto esquerdo (espelho do botão).
        self._label_busca = QLabel("")
        self._label_busca.setObjectName("mesasBusca")
        self._label_busca.setVisible(False)
        topo.addWidget(self._label_busca, 0, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        coluna.addLayout(topo)

        coluna.addLayout(self._montar_filtros())
        return cartao

    def _montar_filtros(self) -> QHBoxLayout:
        linha = QHBoxLayout()
        linha.setSpacing(8)
        linha.addStretch()
        self._botoes_filtro: dict[str, QPushButton] = {}
        for chave in _FILTROS:
            botao = QPushButton(_ROTULOS_FILTRO[chave])
            botao.setProperty("variante", "filtro-pill")
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            botao.clicked.connect(lambda _checked=False, f=chave: self._selecionar_filtro(f))
            linha.addWidget(botao)
            self._botoes_filtro[chave] = botao

        divisor = QFrame()
        divisor.setObjectName("mesasDivisorFiltros")
        divisor.setFixedSize(1, 22)
        linha.addSpacing(6)
        linha.addWidget(divisor)
        linha.addSpacing(6)

        self._botao_totem = QPushButton("Totem  0")
        self._botao_totem.setObjectName("btn-totem-aguardando")
        self._botao_totem.setProperty("variante", "filtro-pill")
        self._botao_totem.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_totem.clicked.connect(self._abrir_totem)
        atalhos.atalho_no_botao(self._botao_totem, atalhos.TOTEM, "Pedidos do totem aguardando pagamento")
        linha.addWidget(self._botao_totem)

        # Só aparece quando há comanda de balcão em andamento: sem ela o botão
        # seria uma lista vazia ocupando lugar no cabeçalho.
        self._botao_balcao = QPushButton("Balcão  0")
        self._botao_balcao.setObjectName("btn-balcao-em-andamento")
        self._botao_balcao.setProperty("variante", "filtro-pill")
        self._botao_balcao.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_balcao.setToolTip("Comandas de balcão em andamento")
        self._botao_balcao.clicked.connect(self._abrir_balcoes)
        self._botao_balcao.setVisible(False)
        linha.addWidget(self._botao_balcao)
        linha.addStretch()
        return linha

    def _montar_container_grade(self) -> QWidget:
        container = QFrame()
        container.setObjectName("mesasContainer")
        layout_container = QVBoxLayout(container)
        layout_container.setContentsMargins(22, 22, 22, 22)

        # Seis fileiras de dez (as sessenta mesas do salão): dez colunas FIXAS,
        # e as fileiras dividem a altura entre si, então os cartões preenchem
        # o quadro. Passando de sessenta mesas, o quadro rola na vertical.
        conteudo_scroll = QWidget()
        conteudo_scroll.setObjectName("mesasGradeConteudo")
        self._grade = QGridLayout(conteudo_scroll)
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(_ESPACAMENTO)

        scroll = QScrollArea()
        scroll.setObjectName("mesasGradeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(conteudo_scroll)
        layout_container.addWidget(scroll)
        return container

    # ------------------------------------------------------------------
    # Dados
    # ------------------------------------------------------------------

    def definir_identidade(self, rotulo: str) -> None:
        """O nome do turno ("Caixa Turno - Manhã"), que vai embaixo de "Mesas"."""
        self._identidade = rotulo
        self._atualizar_legenda()

    def carregar_mesas(self) -> None:
        self._resumos = [self._montar_resumo(mesa) for mesa in self._comanda_service.listar_mesas()]
        self._atualizar_legenda()
        self._atualizar_filtros()
        self._atualizar_botoes_sem_mesa()
        self._reorganizar_grade()

    @staticmethod
    def _montar_resumo(mesa: Mesa) -> _ResumoMesa:
        return _ResumoMesa(mesa=mesa, status="ocupada" if mesa.status is StatusMesa.OCUPADA else "livre")

    def _atualizar_legenda(self) -> None:
        if self._identidade:
            self._label_legenda.setText(self._identidade)
            return
        ocupadas = sum(1 for r in self._resumos if r.status != "livre")
        self._label_legenda.setText(f"{len(self._resumos)} mesas · {ocupadas} em atendimento")

    def _atualizar_filtros(self) -> None:
        contagens = {
            "todas": len(self._resumos),
            "livres": sum(1 for r in self._resumos if r.status == "livre"),
            "ocupadas": sum(1 for r in self._resumos if r.status == "ocupada"),
        }
        for chave, botao in self._botoes_filtro.items():
            botao.setText(f"{_ROTULOS_FILTRO[chave]}  {contagens[chave]}")
            aplicar_propriedade(botao, "ativo", "true" if chave == self._filtro_atual else "false")

    def _comandas_sem_mesa(self) -> tuple[list[Comanda], list[Comanda]]:
        """(pedidos do totem, comandas de balcão) em andamento, com itens."""
        todas = self._comanda_service.listar_comandas_balcao_ativas()
        return (
            [c for c in todas if c.origem == "TOTEM"],
            [c for c in todas if c.origem != "TOTEM"],
        )

    def _atualizar_botoes_sem_mesa(self) -> None:
        do_totem, do_balcao = self._comandas_sem_mesa()
        self._botao_totem.setText(f"Totem  {len(do_totem)}")
        self._botao_balcao.setText(f"Balcão  {len(do_balcao)}")
        self._botao_balcao.setVisible(bool(do_balcao))

    # ------------------------------------------------------------------
    # Filtro + grade
    # ------------------------------------------------------------------

    def _selecionar_filtro(self, filtro: str) -> None:
        self._filtro_atual = filtro
        self._atualizar_filtros()
        self._reorganizar_grade()

    def _resumos_filtrados(self) -> list[_ResumoMesa]:
        if self._filtro_atual == "livres":
            return [r for r in self._resumos if r.status == "livre"]
        if self._filtro_atual == "ocupadas":
            return [r for r in self._resumos if r.status == "ocupada"]
        return self._resumos

    def _reorganizar_grade(self) -> None:
        limpar_layout(self._grade)
        self._cartoes_por_numero = {}
        self._numero_aceso = None
        for linha in range(self._grade.rowCount()):
            self._grade.setRowStretch(linha, 0)
        for indice, resumo in enumerate(self._resumos_filtrados()):
            cartao = _CartaoMesa(resumo)
            cartao.clicado.connect(lambda m=resumo.mesa: self._abrir_mesa(m))
            self._cartoes_por_numero[resumo.mesa.numero] = cartao
            linha, coluna = divmod(indice, COLUNAS_DA_GRADE)
            self._grade.addWidget(cartao, linha, coluna)
        self._mostrar_busca()
        for coluna in range(COLUNAS_DA_GRADE):
            self._grade.setColumnStretch(coluna, 1)
        for linha in range(-(-len(self._resumos_filtrados()) // COLUNAS_DA_GRADE)):
            self._grade.setRowStretch(linha, 1)

    # ------------------------------------------------------------------
    # Busca pelo teclado
    # ------------------------------------------------------------------

    def _ligar_teclado(self) -> None:
        """Dígitos, Backspace e Enter. Pais = esta tela: só valem com ela visível."""
        for digito in atalhos.DIGITOS:
            atalhos.ligar(self, atalhos.Atalho(digito, digito), lambda d=digito: self.digitar_busca(d))
        atalhos.ligar(self, atalhos.APAGAR, self.apagar_busca)
        for confirmar in atalhos.CONFIRMAR:
            atalhos.ligar(self, confirmar, self.confirmar_busca)

    @property
    def busca(self) -> str:
        return self._busca

    def digitar_busca(self, digito: str) -> None:
        if not digito.isdigit() or len(self._busca) >= DIGITOS_DA_BUSCA:
            return
        # Zero à esquerda não é mesa: "0" sozinho não começa busca nenhuma.
        if not self._busca and digito == "0":
            return
        self._busca += digito
        self._mostrar_erro("")
        self._expirar_busca.start()
        self._mostrar_busca()

    def apagar_busca(self) -> None:
        if not self._busca:
            return
        self._busca = self._busca[:-1]
        self._expirar_busca.start()
        self._mostrar_busca()

    def limpar_busca(self) -> bool:
        """Limpa a busca. Devolve se havia algo para limpar (o Esc da janela
        só volta de tela quando a busca já estava vazia)."""
        self._expirar_busca.stop()
        if not self._busca:
            return False
        self._busca = ""
        self._mostrar_busca()
        return True

    def confirmar_busca(self) -> None:
        """Enter: abre a mesa digitada, ou avisa que ela não existe."""
        if not self._busca:
            return
        numero = int(self._busca)
        self.limpar_busca()
        resumo = self._resumo_da_mesa(numero)
        if resumo is None:
            self._mostrar_erro(f"Não existe a mesa {numero}.")
            return
        self._abrir_mesa(resumo.mesa)

    def _resumo_da_mesa(self, numero: int) -> _ResumoMesa | None:
        return next((r for r in self._resumos if r.mesa.numero == numero), None)

    def _mostrar_busca(self) -> None:
        """A pílula do cabeçalho e a borda do cartão buscado, a partir de `_busca`."""
        numero = int(self._busca) if self._busca else None
        if numero != self._numero_aceso:
            for anterior_ou_novo, valor in ((self._numero_aceso, "false"), (numero, "true")):
                cartao = self._cartoes_por_numero.get(anterior_ou_novo) if anterior_ou_novo else None
                if cartao is not None:
                    aplicar_propriedade(cartao, "buscada", valor)
            self._numero_aceso = numero
        if numero is None:
            self._label_busca.setVisible(False)
            return
        achou = self._resumo_da_mesa(numero) is not None
        texto = (
            f"Mesa {numero} · Enter abre · Esc limpa"
            if achou
            else f"Mesa {numero} não existe · Esc limpa"
        )
        self._label_busca.setText(texto)
        aplicar_propriedade(self._label_busca, "achou", "true" if achou else "false")
        self._label_busca.setVisible(True)

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def _abrir_mesa(self, mesa: Mesa) -> None:
        self._mostrar_erro("")
        try:
            comanda = self._comanda_service.abrir_por_mesa(mesa.id)
        except (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError) as erro:
            self._mostrar_erro(str(erro))
            return
        self.carregar_mesas()
        self.comanda_aberta.emit(comanda)

    def _abrir_balcao(self) -> None:
        self._mostrar_erro("")
        try:
            comanda = self._comanda_service.abrir_balcao()
        except (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError) as erro:
            self._mostrar_erro(str(erro))
            return
        self.comanda_aberta.emit(comanda)

    def _abrir_totem(self) -> None:
        self._mostrar_erro("")
        self.totem_aberto.emit()

    def _abrir_balcoes(self) -> None:
        _, do_balcao = self._comandas_sem_mesa()
        linhas = [
            LinhaSemMesa(
                comanda=c,
                rotulo=f"Balcão #{c.id}",
                total=formatar_reais(self._comanda_service.calcular_total(c.id)),
            )
            for c in do_balcao
        ]
        self._listar_sem_mesa("Comandas do balcão", linhas)

    def _listar_sem_mesa(self, titulo: str, linhas: list[LinhaSemMesa]) -> None:
        modal = ComandasSemMesaDialog(titulo, linhas, self)
        if executar_modal(modal) == QDialog.DialogCode.Accepted and modal.escolhida is not None:
            self.comanda_aberta.emit(modal.escolhida)
