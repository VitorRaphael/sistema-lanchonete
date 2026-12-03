"""Os dois cartões de itens da tela da mesa, no desenho do mockup do Vitor.

**"1. Aguardando envio"** (`CartaoDePendentes`) — o que a cozinha ainda não viu.
Cada linha é "[− 1 +]  nome ...... R$ 24,00  R$ 24,00": o stepper muda a quantidade e, no
1, o "−" tira o item (rascunho, sem PIN e sem confirmação). O botão "Enviar para
cozinha · R$ x" mora no pé do cartão, e o cartão inteiro é temporário: a tela
só o mostra enquanto há o que enviar.

**"2. Itens enviados"** (`CartaoDeEnviados`) — o que já foi para a cozinha, numa
lista só (sem separar por horário de envio), no quadro bege do mockup, com
linhas "1× nome ..... R$".
O mockup não mostra como cancelar um item já enviado, mas a regra do sistema
continua de pé (PIN de gerente e motivo, §3.6): cada linha tem um "Cancelar"
discreto.

## Linhas recicladas (pendentes)

A tela recarrega a cada item lançado pelo modal "Adicionar item". As linhas de
pendentes NÃO são recriadas a cada recarga: `mostrar()` troca o texto das que já
existem, cria só as que faltam e destrói na hora as que sobram — trocar de uma
mesa de dez itens para uma de dois solta oito linhas NAQUELE instante:

* os botões de cada linha são ligados UMA vez, quando a linha nasce, a métodos
  dela mesma — nada de `lambda` capturando o item a cada recarga;
* a linha guarda o instantâneo imutável (`LinhaDoPainel`), e não o
  `ItemComanda`: o clique devolve os ids que estavam na tela;
* a linha que sai é desligada pelo nome, sai do layout, perde o pai e recebe
  `deleteLater()`.

As linhas de enviados (e os divisores entre elas) mudam só quando algo foi enviado ou cancelado, então são
refeitas inteiras, com o mesmo descarte.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sistema_lanchonete.services.comanda_service import LinhaDoPainel
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.widgets.cardapio_cartoes import RotuloComReticencias
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.layout_utils import limpar_layout


# As colunas da tabela (o mockup do Vitor: Qtd | Item | Valor Unit. | Valor
# Total | ação). A mesma largura vale para o cabeçalho e para cada linha, é o
# que mantém os números alinhados debaixo do título.
LARGURA_QTD_ENVIADO_PX = 64
LARGURA_QTD_PENDENTE_PX = 108
LARGURA_UNITARIO_PX = 104
LARGURA_TOTAL_PX = 116
LARGURA_ACAO_PX = 84


def _rotulo(nome_objeto: str, largura: int | None = None, direita: bool = False) -> QLabel:
    rotulo = QLabel("")
    rotulo.setObjectName(nome_objeto)
    if largura is not None:
        rotulo.setFixedWidth(largura)
    if direita:
        rotulo.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return rotulo


class _CabecalhoDeCartao(QWidget):
    """Título, subtítulo e, opcionalmente, o contador laranja da ponta direita."""

    def __init__(self, titulo: str, subtitulo: str, com_contador: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(12)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("mesaDetCartaoTitulo")
        textos.addWidget(self.titulo)
        legenda = QLabel(subtitulo)
        legenda.setObjectName("mesaDetCartaoSubtitulo")
        textos.addWidget(legenda)
        linha.addLayout(textos, 1)
        self.contador: QLabel | None = None
        if com_contador:
            self.contador = QLabel("0")
            self.contador.setObjectName("mesaDetContador")
            self.contador.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.contador.setFixedSize(32, 32)
            linha.addWidget(self.contador, 0, Qt.AlignmentFlag.AlignTop)


class _CabecalhoDaTabela(QFrame):
    """A linha de títulos da tabela: "Qtd  Item  Valor Unit.  Valor Total"."""

    def __init__(self, largura_qtd: int, com_acao: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetTabelaCab")
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(10)

        def titulo(texto: str, largura: int | None = None, direita: bool = False) -> QLabel:
            rotulo = _rotulo("mesaDetTabelaTitulo", largura, direita)
            rotulo.setText(texto)
            return rotulo

        linha.addWidget(titulo("Qtd", largura_qtd))
        linha.addWidget(titulo("Item"), 1)
        linha.addWidget(titulo("Valor Unit.", LARGURA_UNITARIO_PX, direita=True))
        linha.addWidget(titulo("Valor Total", LARGURA_TOTAL_PX, direita=True))
        if com_acao:
            linha.addSpacing(LARGURA_ACAO_PX)


class _Divisor(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("mesaDetDivisorCartao")
        self.setFixedHeight(1)


# ---------------------------------------------------------------------------
# 1. Aguardando envio
# ---------------------------------------------------------------------------


class LinhaPendente(QFrame):
    """"[− 1 +]  nome ...... R$ 24,00  R$ 24,00": um item que a cozinha ainda não viu."""

    quantidade_pedida = Signal(object, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetLinha")
        self._linha: LinhaDoPainel | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(10)

        stepper = QFrame()
        stepper.setObjectName("mesaDetStepper")
        dentro = QHBoxLayout(stepper)
        dentro.setContentsMargins(2, 0, 2, 0)
        dentro.setSpacing(0)
        self._menos = self._botao_do_stepper("−", "Tirar uma unidade (no 1, remove o item).")
        self._menos.clicked.connect(self._diminuir)
        dentro.addWidget(self._menos)
        self._quantidade = _rotulo("mesaDetStepperValor", 32)
        self._quantidade.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dentro.addWidget(self._quantidade)
        self._mais = self._botao_do_stepper("+", "Mais uma unidade.")
        self._mais.clicked.connect(self._aumentar)
        dentro.addWidget(self._mais)
        stepper.setFixedWidth(LARGURA_QTD_PENDENTE_PX)
        layout.addWidget(stepper, 0, Qt.AlignmentFlag.AlignVCenter)

        textos = QVBoxLayout()
        textos.setSpacing(1)
        self._nome = RotuloComReticencias()
        self._nome.setObjectName("mesaDetItemNome")
        textos.addWidget(self._nome)
        self._observacao = RotuloComReticencias()
        self._observacao.setObjectName("mesaDetItemObs")
        self._observacao.setVisible(False)
        textos.addWidget(self._observacao)
        layout.addLayout(textos, 1)

        self._unitario = _rotulo("mesaDetItemValor", LARGURA_UNITARIO_PX, direita=True)
        layout.addWidget(self._unitario)
        self._total = _rotulo("mesaDetItemTotal", LARGURA_TOTAL_PX, direita=True)
        layout.addWidget(self._total)

    @staticmethod
    def _botao_do_stepper(texto: str, dica: str) -> QPushButton:
        botao = QPushButton(texto)
        botao.setObjectName("mesaDetStepperBotao")
        botao.setFixedSize(32, 36)
        botao.setToolTip(dica)
        botao.setCursor(Qt.CursorShape.PointingHandCursor)
        botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return botao

    @property
    def linha(self) -> LinhaDoPainel | None:
        return self._linha

    @property
    def botao_menos(self) -> QPushButton:
        return self._menos

    @property
    def botao_mais(self) -> QPushButton:
        return self._mais

    def preencher(self, linha: LinhaDoPainel, *, acao_ligada: bool) -> None:
        """Troca o conteúdo da linha. Não cria nem liga nada."""
        self._menos.setEnabled(acao_ligada)
        self._mais.setEnabled(acao_ligada)
        if linha == self._linha:
            return
        self._linha = linha
        self._nome.setText(linha.nome)
        self._observacao.setText(linha.observacao or "")
        self._observacao.setVisible(bool(linha.observacao))
        self._quantidade.setText(str(linha.quantidade))
        self._unitario.setText(formatar_reais(linha.preco_unit))
        self._total.setText(formatar_reais(linha.total))

    def soltar(self) -> None:
        """Desliga os botões pelo nome — a primeira coisa antes de destruir a linha."""
        self._menos.clicked.disconnect(self._diminuir)
        self._mais.clicked.disconnect(self._aumentar)

    def _diminuir(self) -> None:
        if self._linha is not None:
            self.quantidade_pedida.emit(self._linha, self._linha.quantidade - 1)

    def _aumentar(self) -> None:
        if self._linha is not None:
            self.quantidade_pedida.emit(self._linha, self._linha.quantidade + 1)


class CartaoDePendentes(QFrame):
    """O cartão "1. Aguardando envio", com o botão de envio no pé."""

    # (linha, nova quantidade): 0 significa remover o item.
    quantidade_pedida = Signal(object, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetCartao")
        # A moldura laranja só acende com linha dentro: "Aguardando envio" vazio
        # diria que há o que mandar para a cozinha.
        self.setProperty("destaque", False)
        self._linhas: list[LinhaPendente] = []

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(20, 18, 20, 16)
        coluna.setSpacing(0)
        self._cabecalho = _CabecalhoDeCartao(
            "1. Aguardando envio", "Confira antes de mandar para a cozinha", com_contador=True
        )
        coluna.addWidget(self._cabecalho)
        coluna.addSpacing(14)

        self._quadro = QFrame()
        self._quadro.setObjectName("mesaDetEnvio")
        dentro = QVBoxLayout(self._quadro)
        dentro.setContentsMargins(16, 14, 16, 8)
        dentro.setSpacing(0)
        dentro.addWidget(_CabecalhoDaTabela(LARGURA_QTD_PENDENTE_PX, com_acao=False))
        dentro.addSpacing(10)
        dentro.addWidget(_Divisor())
        self._corpo = QVBoxLayout()
        self._corpo.setSpacing(0)
        dentro.addLayout(self._corpo)
        coluna.addWidget(self._quadro)

        self._vazio = QLabel("Nenhum item esperando envio.")
        self._vazio.setObjectName("mesaDetVazio")
        coluna.addWidget(self._vazio)
        # O que sobra de altura fica entre as linhas e o rodapé: o botão de envio
        # mora sempre no pé do cartão, e não colado na última linha.
        coluna.addStretch(1)

    def adicionar_ao_rodape(self, widget: QWidget) -> None:
        """Põe um widget no pé do cartão, abaixo das linhas: o botão de envio."""
        self.layout().addSpacing(10)
        self.layout().addWidget(_Divisor())
        self.layout().addSpacing(12)
        self.layout().addWidget(widget)

    def definir_titulo(self, titulo: str) -> None:
        self._cabecalho.titulo.setText(f"1. {titulo}")

    @property
    def linhas(self) -> list[LinhaPendente]:
        """As linhas vivas, na ordem da tela. Cópia: quem lê não mexe no pool."""
        return list(self._linhas)

    @property
    def destacado(self) -> bool:
        return bool(self.property("destaque"))

    @property
    def texto_contador(self) -> str:
        return self._cabecalho.contador.text() if self._cabecalho.contador else ""

    def mostrar(self, linhas: Sequence[LinhaDoPainel], *, acao_ligada: bool) -> None:
        """Mostra `linhas`, reaproveitando as linhas-widget que já existem."""
        while len(self._linhas) < len(linhas):
            linha = LinhaPendente()
            linha.quantidade_pedida.connect(self._repassar)
            self._corpo.addWidget(linha)
            self._linhas.append(linha)
        while len(self._linhas) > len(linhas):
            self._descartar(self._linhas.pop())

        for widget, linha in zip(self._linhas, linhas, strict=True):
            widget.preencher(linha, acao_ligada=acao_ligada)
        # A última linha não tem a borda de baixo: quem fecha o cartão é a
        # própria moldura, e a borda sobrando parecia uma linha vazia.
        for posicao, widget in enumerate(self._linhas):
            ultima = posicao == len(self._linhas) - 1
            if widget.property("ultima") != ultima:
                aplicar_propriedade(widget, "ultima", ultima)

        vazio = not linhas
        self._quadro.setVisible(not vazio)
        self._vazio.setVisible(vazio)
        if self._cabecalho.contador is not None:
            self._cabecalho.contador.setText(str(len(linhas)))
        if self.property("destaque") != (not vazio):
            aplicar_propriedade(self, "destaque", not vazio)

    def _repassar(self, linha: LinhaDoPainel, quantidade: int) -> None:
        self.quantidade_pedida.emit(linha, quantidade)

    def _descartar(self, linha: LinhaPendente) -> None:
        """Destrói a linha AGORA — ver "Linhas recicladas" no cabeçalho."""
        linha.quantidade_pedida.disconnect(self._repassar)
        linha.soltar()
        self._corpo.removeWidget(linha)
        linha.hide()
        linha.setParent(None)
        linha.deleteLater()


# ---------------------------------------------------------------------------
# 2. Itens enviados
# ---------------------------------------------------------------------------


class LinhaEnviada(QFrame):
    """"1x  X-Tudo ...... R$ 32,00  R$ 32,00  Cancelar": um produto de um lote enviado."""

    cancelamento_pedido = Signal(object)

    def __init__(self, linha: LinhaDoPainel, *, acao_ligada: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetEnvioLinha")
        self._linha = linha
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(10)

        quantidade = _rotulo("mesaDetItemQtd", LARGURA_QTD_ENVIADO_PX)
        quantidade.setText(f"{linha.quantidade}x")
        layout.addWidget(quantidade)

        textos = QVBoxLayout()
        textos.setSpacing(0)
        nome = RotuloComReticencias()
        nome.setObjectName("mesaDetItemNome")
        nome.setText(linha.nome)
        textos.addWidget(nome)
        if linha.observacao:
            observacao = RotuloComReticencias()
            observacao.setObjectName("mesaDetItemObs")
            observacao.setText(linha.observacao)
            textos.addWidget(observacao)
        layout.addLayout(textos, 1)

        unitario = _rotulo("mesaDetItemValor", LARGURA_UNITARIO_PX, direita=True)
        unitario.setText(formatar_reais(linha.preco_unit))
        layout.addWidget(unitario)
        total = _rotulo("mesaDetItemTotal", LARGURA_TOTAL_PX, direita=True)
        total.setText(formatar_reais(linha.total))
        layout.addWidget(total)

        self._botao = QPushButton("Cancelar")
        self._botao.setObjectName("mesaDetCancelarItem")
        self._botao.setToolTip("Solicitar cancelamento. Já foi enviado à produção — exige senha do gerente.")
        self._botao.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao.setEnabled(acao_ligada)
        self._botao.setFixedWidth(LARGURA_ACAO_PX)
        self._botao.clicked.connect(self._pedir)
        layout.addWidget(self._botao)

    @property
    def linha(self) -> LinhaDoPainel:
        return self._linha

    @property
    def botao(self) -> QPushButton:
        return self._botao

    def _pedir(self) -> None:
        self.cancelamento_pedido.emit(self._linha)


class CartaoDeEnviados(QFrame):
    """O cartão "2. Itens enviados": uma lista só, no quadro bege."""

    cancelamento_pedido = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetCartao")
        self._linhas: list[LinhaEnviada] = []
        self._assinatura: tuple | None = None
        self._ligada: bool | None = None

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(20, 18, 20, 16)
        coluna.setSpacing(0)
        coluna.addWidget(_CabecalhoDeCartao("2. Itens enviados", "Já registrados na comanda", com_contador=False))
        coluna.addSpacing(14)

        self._quadro = QFrame()
        self._quadro.setObjectName("mesaDetEnvio")
        dentro = QVBoxLayout(self._quadro)
        dentro.setContentsMargins(16, 14, 16, 8)
        dentro.setSpacing(0)
        dentro.addWidget(_CabecalhoDaTabela(LARGURA_QTD_ENVIADO_PX, com_acao=True))
        dentro.addSpacing(10)
        dentro.addWidget(_Divisor())
        self._corpo = QVBoxLayout()
        self._corpo.setSpacing(0)
        dentro.addLayout(self._corpo)
        coluna.addWidget(self._quadro)

        self._vazio = QLabel("Nada foi enviado para a cozinha ainda.")
        self._vazio.setObjectName("mesaDetVazio")
        coluna.addWidget(self._vazio)
        coluna.addStretch(1)

    @property
    def linhas(self) -> list[LinhaEnviada]:
        """As linhas vivas, na ordem da tela."""
        return list(self._linhas)

    def mostrar(self, linhas: Sequence[LinhaDoPainel], *, acao_ligada: bool) -> None:
        """Refaz a lista, e só quando algo foi enviado ou cancelado."""
        assinatura = tuple(linhas)
        if assinatura == self._assinatura and acao_ligada == self._ligada:
            return
        self._assinatura = assinatura
        self._ligada = acao_ligada
        self._linhas.clear()
        limpar_layout(self._corpo)
        for posicao, linha in enumerate(linhas):
            if posicao:
                self._corpo.addWidget(_Divisor())
            widget = LinhaEnviada(linha, acao_ligada=acao_ligada)
            widget.cancelamento_pedido.connect(self.cancelamento_pedido)
            self._corpo.addWidget(widget)
            self._linhas.append(widget)
        self._quadro.setVisible(bool(linhas))
        self._vazio.setVisible(not linhas)
