"""O detalhe de um pedido do totem e a cobrança dele, lado a lado (2026-12-01).

Aberto pela tela do Totem (`TotemView`) ao tocar num cartão. Pedido do Vitor: os
itens e as formas de pagamento aparecem AO MESMO TEMPO, para o caixa conferir e
registrar o pagamento sem um segundo clique.

* **esquerda** — "Pedido T-017", o nome do cliente, se é para comer no local ou
  levar e a hora do pedido; os itens (quantidade, nome, observação, valor); o
  total; e "Cancelar pedido" (PIN de gerente e motivo) e "Voltar";
* **direita** — o recebimento: o MESMO `PagamentoDialog` do "Fechar mesa",
  embutido (`embutido=True`), já com o valor do pedido no campo. Enter registra.

O diálogo não imprime nada: quando a conta é quitada ele fecha com `quitada`
verdadeiro e quem o abriu manda a produção e o recibo (`imprimir_ao_quitar`).
Os valores vêm prontos do `PainelDaComanda` e do `ContaParaPagamento`: nenhuma
conta de dinheiro nasce aqui.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.services.comanda_service import ComandaService, LinhaDoPainel, PainelDaComanda
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.pagamento_service import PagamentoService
from sistema_lanchonete.services.via_cliente_formatter import rotulo_tipo_consumo
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.views.cancelamento_dialog import CancelamentoDialog
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.layout_utils import rolagem_vertical
from sistema_lanchonete.ui.widgets.modais import executar_modal
from sistema_lanchonete.ui.widgets.pagamento_dialog import PagamentoDialog

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

LARGURA_MINIMA_PX = 1040
ALTURA_MINIMA_ITENS_PX = 220

# O totem grava "LOCAL"/"VIAGEM"; o cupom diz em maiúsculas, a tela em frase.
_CONSUMO_NA_TELA = {"CONSUMIR NO LOCAL": "Comer no local", "PARA LEVAR": "Para levar"}


class PedidoTotemDialog(QDialog):
    """Itens, total e "Registrar pagamento" de um pedido (do totem ou do balcão)."""

    def __init__(
        self,
        comanda_service: ComandaService,
        pagamento_service: PagamentoService,
        comanda_id: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("pedidoTotemDialog")
        self.setModal(True)
        self.setMinimumWidth(LARGURA_MINIMA_PX)
        self._comandas = comanda_service
        self._pagamentos = pagamento_service
        self._comanda_id = comanda_id
        self._quitada = False
        self._cancelado = False

        comanda = comanda_service.buscar(comanda_id)
        self._numero = comanda.senha or f"#{comanda.id}"
        self._origem = "Totem" if comanda.origem == "TOTEM" else "Balcão"
        self._nome = comanda.nome_cliente or ""
        consumo = rotulo_tipo_consumo(comanda.tipo_consumo)
        self._consumo = _CONSUMO_NA_TELA.get(consumo or "", "")
        self.setWindowTitle(f"Pedido {self._numero}")

        self._montar_layout()
        self.atualizar()

    # ------------------------------------------------------------------
    # Estado lido por quem abriu
    # ------------------------------------------------------------------

    @property
    def comanda_id(self) -> int:
        return self._comanda_id

    @property
    def quitada(self) -> bool:
        """Se o pagamento registrado aqui fechou a conta."""
        return self._quitada

    @property
    def cancelado(self) -> bool:
        """Se o pedido foi cancelado aqui (com PIN de gerente)."""
        return self._cancelado

    # ------------------------------------------------------------------
    # Montagem
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        linha = QHBoxLayout(self)
        linha.setContentsMargins(26, 22, 26, 22)
        linha.setSpacing(24)

        esquerda = QVBoxLayout()
        esquerda.setSpacing(14)
        self._titulo = QLabel(f"Pedido {self._numero}")
        self._titulo.setObjectName("pedidoTotemTitulo")
        esquerda.addWidget(self._titulo)
        self._subtitulo = QLabel("")
        self._subtitulo.setObjectName("pedidoTotemSubtitulo")
        self._subtitulo.setWordWrap(True)
        esquerda.addWidget(self._subtitulo)

        conteudo = QWidget()
        conteudo.setObjectName("mesaDetColuna")
        self._lista = QVBoxLayout(conteudo)
        self._lista.setContentsMargins(0, 0, 0, 0)
        self._lista.setSpacing(0)
        rolagem = rolagem_vertical(conteudo, "mesaDetRolagem")
        rolagem.setMinimumHeight(ALTURA_MINIMA_ITENS_PX)
        quadro_itens = QFrame()
        quadro_itens.setObjectName("mesaDetEnvio")
        dentro_itens = QVBoxLayout(quadro_itens)
        dentro_itens.setContentsMargins(16, 8, 16, 8)
        dentro_itens.addWidget(rolagem)
        esquerda.addWidget(quadro_itens, 1)

        self._linha_total = self._linha_de_valor("Total do pedido", "pedidoTotemTotal")
        esquerda.addWidget(self._linha_total)

        self._label_erro = QLabel("")
        self._label_erro.setObjectName("labelErro")
        self._label_erro.setWordWrap(True)
        self._label_erro.setVisible(False)
        esquerda.addWidget(self._label_erro)

        botoes = QHBoxLayout()
        botoes.setSpacing(10)
        self.botao_cancelar = QPushButton("Cancelar pedido")
        self.botao_cancelar.setProperty("variante", "perigo")
        self.botao_cancelar.setToolTip("Cancela o pedido inteiro. Pede o PIN de um gerente e o motivo.")
        self.botao_cancelar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_cancelar.setAutoDefault(False)
        self.botao_cancelar.clicked.connect(self._cancelar_pedido)
        botoes.addWidget(self.botao_cancelar)
        botoes.addStretch()
        self.botao_voltar = QPushButton("Voltar")
        self.botao_voltar.setProperty("variante", "secundario")
        self.botao_voltar.setToolTip("Fecha sem cobrar. O pedido continua na fila.")
        self.botao_voltar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_voltar.setAutoDefault(False)
        self.botao_voltar.clicked.connect(self.reject)
        botoes.addWidget(self.botao_voltar)
        esquerda.addLayout(botoes)
        linha.addLayout(esquerda, 1)

        divisor = QFrame()
        divisor.setObjectName("mesaDetDivisorCartao")
        divisor.setFixedWidth(1)
        linha.addWidget(divisor)

        # O recebimento embutido: as formas de pagamento já na tela.
        self.pagamento = PagamentoDialog(self._pagamentos, self._comanda_id, self, embutido=True)
        self.pagamento.accepted.connect(self._ao_receber)
        linha.addWidget(self.pagamento, 1)
        # O cursor já no valor recebido: confere, Enter, pronto.
        self.pagamento._campo_valor.setFocus()

    @staticmethod
    def _linha_de_valor(rotulo: str, nome_valor: str) -> QFrame:
        quadro = QFrame()
        quadro.setObjectName("pedidoTotemLinhaValor")
        dentro = QHBoxLayout(quadro)
        dentro.setContentsMargins(4, 0, 4, 0)
        texto = QLabel(rotulo)
        texto.setObjectName("pedidoTotemRotulo")
        dentro.addWidget(texto, 1)
        valor = QLabel("")
        valor.setObjectName(nome_valor)
        valor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        dentro.addWidget(valor)
        quadro.valor = valor  # type: ignore[attr-defined]
        return quadro

    @staticmethod
    def _montar_item(linha: LinhaDoPainel, ultima: bool) -> QFrame:
        quadro = QFrame()
        quadro.setObjectName("mesaDetLinha")
        aplicar_propriedade(quadro, "ultima", "true" if ultima else "false")
        dentro = QHBoxLayout(quadro)
        dentro.setContentsMargins(0, 10, 0, 10)
        dentro.setSpacing(12)
        quantidade = QLabel(f"{linha.quantidade}x")
        quantidade.setObjectName("mesaDetItemQtd")
        quantidade.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        quantidade.setMinimumWidth(36)
        dentro.addWidget(quantidade)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        nome = QLabel(linha.nome)
        nome.setObjectName("mesaDetItemNome")
        nome.setWordWrap(True)
        textos.addWidget(nome)
        if linha.observacao:
            observacao = QLabel(linha.observacao)
            observacao.setObjectName("mesaDetItemObs")
            observacao.setWordWrap(True)
            textos.addWidget(observacao)
        dentro.addLayout(textos, 1)
        total = QLabel(formatar_reais(linha.total))
        total.setObjectName("mesaDetItemTotal")
        total.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        dentro.addWidget(total)
        return quadro

    # ------------------------------------------------------------------
    # Dados
    # ------------------------------------------------------------------

    def atualizar(self) -> None:
        painel = self._comandas.painel_da_comanda(self._comanda_id)
        self._pintar_cabecalho(painel)
        while self._lista.count():
            item = self._lista.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        linhas = (*painel.pendentes, *painel.enviados)
        for indice, linha in enumerate(linhas):
            self._lista.addWidget(self._montar_item(linha, indice == len(linhas) - 1))
        self._lista.addStretch()

        self._linha_total.valor.setText(formatar_reais(painel.total))  # type: ignore[attr-defined]
        self.botao_cancelar.setEnabled(painel.aberta)

    def _pintar_cabecalho(self, painel: PainelDaComanda) -> None:
        partes = [self._origem, self._nome or "Sem nome"]
        if self._consumo:
            partes.append(self._consumo)
        partes.append(f"feito às {painel.aberta_em:%H:%M}")
        self._subtitulo.setText(" · ".join(partes))

    def _mostrar_erro(self, texto: str) -> None:
        self._label_erro.setText(texto)
        self._label_erro.setVisible(bool(texto))

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def _ao_receber(self) -> None:
        """O painel de pagamento se aceita quando a conta fica quitada."""
        if self.pagamento.quitada:
            self._quitada = True
            self.accept()

    def _cancelar_pedido(self) -> None:
        self._mostrar_erro("")
        modal = CancelamentoDialog(f"Cancelar pedido {self._numero}", self)
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return
        motivo, pin_gerente = modal.resultado()
        try:
            self._comandas.cancelar(self._comanda_id, motivo, pin_gerente)
        except _ERROS_SERVICE as erro:
            self._mostrar_erro(str(erro))
            return
        self._cancelado = True
        self.accept()
