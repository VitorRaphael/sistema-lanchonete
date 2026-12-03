"""O recebimento da mesa: um modal pequeno sobre a comanda ("Fechar mesa").

Substitui a tela cheia `PagamentoView` (§9.25). "Fechar mesa" não tranca a mesa
nem leva a outra tela: abre este diálogo, que mostra o **valor total** da conta,
o que **já foi recebido** e o **valor restante**, e deixa registrar o pagamento
na forma escolhida. Se o cliente paga R$ 30,00 de uma conta de R$ 60,00, o
diálogo continua aberto e passa a mostrar "Valor restante R$ 30,00" — quem cobra
confere o que falta sem fazer conta de cabeça.

A mesa só fecha quando o restante chega a zero: aí `quitada` fica `True` e o
diálogo se aceita sozinho. Fechar o diálogo antes disso deixa a comanda aberta,
com os pagamentos parciais já gravados.

## A conta vem pronta do service

`PagamentoService.conta_para_pagamento` devolve um `ContaParaPagamento`
imutável (itens, totais, o que já foi pago). O diálogo só mostra e recalcula o
troco na tecla — nenhuma conta de dinheiro nasce aqui.

## Consumo interno

O card "Consumo" abre o fluxo restrito: a escolha do funcionário, que é quem
fica com o valor no saldo devedor, e a assinatura manuscrita dele. Quem exige as
duas coisas é o `PagamentoService`; o diálogo só coleta.

## Embutido (2026-12-01)

Com `embutido=True` o diálogo vira um painel comum dentro de outra janela: é
como o detalhe do pedido do totem (`PedidoTotemDialog`) mostra os itens e as
formas de pagamento AO MESMO TEMPO, para o caixa cobrar sem um segundo clique.
Mesma conta, mesmas travas; só somem o título e o "Voltar à mesa" (quem volta é
a janela de fora), o Esc passa para ela, e o Enter registra o pagamento.
Quitada a conta, o painel emite `accepted` e quem o embutiu fecha.

O recibo e a volta para Mesas ficam com quem abriu o diálogo (a `MesaDetalheView`
avisa o `MainWindow`): ele escreve o aviso de impressão no shell, que continua
visível depois de a tela voltar para Mesas.
"""

from __future__ import annotations

from decimal import Decimal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.core.resilience import nao_deixa_escapar
from sistema_lanchonete.domain.enums import FormaPagamento
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.pagamento_service import ContaParaPagamento, PagamentoService
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.widgets.campo_moeda import CampoMoeda
from sistema_lanchonete.ui.widgets.cardapio_cartoes import (
    GLIFO_CARTAO,
    GLIFO_CEDULA,
    GLIFO_CELULAR,
    GLIFO_PESSOA,
    GLIFO_VISTO,
    BotaoComGlifo,
    GlifoSolto,
)
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.modais import executar_modal
from sistema_lanchonete.ui.widgets.modal_assinatura_manuscrita import ModalAssinaturaManuscrita

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

LARGURA_MINIMA_PX = 480

# As cinco formas do mockup, na ordem em que aparecem. "Consumo" é o
# CONSUMO_INTERNO de sempre — o vale do funcionário —, renomeado na tela por
# pedido do Vitor: no balcão ninguém chama aquilo de "consumo interno".
FORMAS = (
    (FormaPagamento.DINHEIRO, "Dinheiro", GLIFO_CEDULA),
    (FormaPagamento.PIX, "Pix", GLIFO_CELULAR),
    (FormaPagamento.DEBITO, "Débito", GLIFO_CARTAO),
    (FormaPagamento.CREDITO, "Crédito", GLIFO_CARTAO),
    (FormaPagamento.CONSUMO_INTERNO, "Consumo", GLIFO_PESSOA),
)

# Em quantas pessoas a conta pode ser dividida na tela. Seis é o que cabe numa
# fileira de pílulas na largura do card, e é mesa grande de food truck.
PESSOAS_MAXIMO = 6

class _CartaoForma(QFrame):
    """Um card de forma de pagamento. O card inteiro é o alvo do clique."""

    clicado = Signal(object)

    ALTURA_PX = 44

    def __init__(self, forma: FormaPagamento, rotulo: str, glifo: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.forma = forma
        self.setObjectName("pagFormaCard")
        self.setProperty("ativa", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Piso de altura: numa página de 738px o layout espreme o que não cabe,
        # e o Qt para de desenhar o texto quando a caixa fica menor que ele — foi
        # o que a renderização pegou, com os cards virando faixas vazias.
        self.setMinimumHeight(self.ALTURA_PX)

        linha = QHBoxLayout(self)
        linha.setContentsMargins(14, 12, 12, 12)
        linha.setSpacing(10)
        self._glifo = GlifoSolto(glifo, 16, "pagamento_opcao_glifo")
        linha.addWidget(self._glifo, 0, Qt.AlignmentFlag.AlignVCenter)
        self._rotulo = QLabel(rotulo)
        self._rotulo.setObjectName("pagFormaRotulo")
        self._rotulo.setProperty("ativa", False)
        linha.addWidget(self._rotulo, 1)
        self._visto = GlifoSolto(GLIFO_VISTO, 14, "pagamento_opcao_ativa_glifo")
        self._visto.setVisible(False)
        linha.addWidget(self._visto, 0, Qt.AlignmentFlag.AlignVCenter)

    def definir_ativa(self, ativa: bool) -> None:
        if self.property("ativa") == ativa:
            return
        aplicar_propriedade(self, "ativa", ativa)
        aplicar_propriedade(self._rotulo, "ativa", ativa)
        self._glifo.trocar_token(
            "pagamento_opcao_ativa_glifo" if ativa else "pagamento_opcao_glifo"
        )
        self._visto.setVisible(ativa)

    @nao_deixa_escapar()
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (override Qt)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicado.emit(self.forma)
        super().mousePressEvent(event)


class PagamentoDialog(QDialog):
    """"Fechar mesa": total, restante e o registro do pagamento, num modal só."""

    def __init__(
        self,
        pagamento_service: PagamentoService,
        comanda_id: int,
        parent: QWidget | None = None,
        *,
        embutido: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("pagamentoDialog")
        self._embutido = embutido
        if embutido:
            # Um QDialog com a flag `Widget` é um widget comum: entra num
            # layout, não vira janela e não é modal.
            self.setWindowFlags(Qt.WindowType.Widget)
        else:
            self.setModal(True)
        self.setMinimumWidth(LARGURA_MINIMA_PX)
        self._pagamentos = pagamento_service
        self._comanda_id = comanda_id
        self._conta: ContaParaPagamento | None = None
        self._forma = FormaPagamento.DINHEIRO
        self._pessoas = 1
        self._quitada = False

        self._montar_layout()
        if embutido:
            self._titulo.setVisible(False)
            self._botao_voltar.setVisible(False)
            self._botao_registrar.setDefault(True)
        self._escolher_forma(FormaPagamento.DINHEIRO)
        self.atualizar()

    @nao_deixa_escapar()
    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (override Qt)
        # Embutido, o Esc é da janela de fora: aqui ele só esconderia o painel.
        if self._embutido and event.key() == Qt.Key.Key_Escape:
            event.ignore()
            return
        super().keyPressEvent(event)

    @property
    def embutido(self) -> bool:
        return self._embutido

    @property
    def quitada(self) -> bool:
        """Se o último pagamento fechou a conta (a mesa foi liberada)."""
        return self._quitada

    @property
    def comanda_id(self) -> int:
        return self._comanda_id

    # ------------------------------------------------------------------
    # Montagem
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(24, 20, 24, 20)
        coluna.setSpacing(12)

        self._titulo = QLabel("Fechar mesa")
        self._titulo.setObjectName("pagTitulo")
        coluna.addWidget(self._titulo)

        self._valor_total = self._linha_de_total(coluna, "Valor total")
        self._linha_recebido, self._valor_recebido = self._linha_de_total_com_linha(coluna, "Já recebido")
        self._linha_recebido.setVisible(False)

        restante = QFrame()
        restante.setObjectName("pagTotalCard")
        linha_restante = QHBoxLayout(restante)
        linha_restante.setContentsMargins(18, 12, 18, 12)
        rotulo_restante = QLabel("Valor restante")
        rotulo_restante.setObjectName("pagTotalRotulo")
        linha_restante.addWidget(rotulo_restante)
        linha_restante.addStretch()
        self._valor_restante = QLabel(formatar_reais(0))
        self._valor_restante.setObjectName("pagTotalValor")
        linha_restante.addWidget(self._valor_restante)
        coluna.addWidget(restante)

        self._mensagem = QLabel("")
        self._mensagem.setObjectName("labelErro")
        self._mensagem.setWordWrap(True)
        coluna.addWidget(self._mensagem)

        coluna.addWidget(self._rotulo_secao("FORMA DE PAGAMENTO"))
        grade = QGridLayout()
        grade.setSpacing(8)
        self._cartoes_forma: dict[FormaPagamento, _CartaoForma] = {}
        for posicao, (forma, rotulo, glifo) in enumerate(FORMAS):
            card = _CartaoForma(forma, rotulo, glifo)
            card.clicado.connect(self._escolher_forma)
            grade.addWidget(card, posicao // 2, posicao % 2)
            self._cartoes_forma[forma] = card
        coluna.addLayout(grade)

        # Só aparece no "Consumo": é quem fica com o valor no saldo devedor.
        self._combo_funcionario = QComboBox()
        self._combo_funcionario.setObjectName("pagFuncionario")
        self._combo_funcionario.setVisible(False)
        coluna.addWidget(self._combo_funcionario)

        coluna.addWidget(self._rotulo_secao("VALOR RECEBIDO"))
        self._campo_valor = CampoMoeda()
        self._campo_valor.setObjectName("pagValorRecebido")
        self._campo_valor.textChanged.connect(self._mostrar_troco)
        coluna.addWidget(self._campo_valor)

        troco = QFrame()
        troco.setObjectName("pagTrocoCard")
        linha_troco = QHBoxLayout(troco)
        linha_troco.setContentsMargins(18, 8, 18, 8)
        rotulo_troco = QLabel("TROCO")
        rotulo_troco.setObjectName("pagCartaoRotulo")
        linha_troco.addWidget(rotulo_troco)
        linha_troco.addStretch()
        self._valor_troco = QLabel(formatar_reais(0))
        self._valor_troco.setObjectName("pagTrocoValor")
        linha_troco.addWidget(self._valor_troco)
        coluna.addWidget(troco)

        coluna.addLayout(self._montar_divisao())

        self._botao_registrar = BotaoComGlifo(
            "Registrar pagamento", GLIFO_VISTO, "acento_texto", "pilula_disabled_texto"
        )
        self._botao_registrar.setObjectName("pagBotaoRegistrar")
        self._botao_registrar.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_registrar.setToolTip("Grava o pagamento. Se a conta ficar quitada, a mesa fecha.")
        self._botao_registrar.clicked.connect(self.processar_pagamento)
        coluna.addWidget(self._botao_registrar)

        self._botao_voltar = QPushButton("Voltar à mesa")
        self._botao_voltar.setProperty("variante", "secundario")
        self._botao_voltar.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_voltar.setToolTip("Fecha esta janela. A mesa continua aberta, com o que já foi recebido.")
        self._botao_voltar.clicked.connect(self.reject)
        coluna.addWidget(self._botao_voltar)

    def _montar_divisao(self) -> QHBoxLayout:
        divisao = QHBoxLayout()
        divisao.setSpacing(6)
        rotulo = QLabel("DIVIDIR POR")
        rotulo.setObjectName("pagCartaoRotulo")
        divisao.addWidget(rotulo)
        self._pilulas: list[QPushButton] = []
        for pessoas in range(1, PESSOAS_MAXIMO + 1):
            pilula = QPushButton(str(pessoas))
            pilula.setObjectName("pagPilulaPessoas")
            pilula.setProperty("ativa", pessoas == 1)
            pilula.setFixedSize(30, 30)
            pilula.setCursor(Qt.CursorShape.PointingHandCursor)
            pilula.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pilula.clicked.connect(lambda _marcado=False, n=pessoas: self._dividir_por(n))
            self._pilulas.append(pilula)
            divisao.addWidget(pilula)
        divisao.addStretch()
        self._valor_por_pessoa = QLabel(formatar_reais(0))
        self._valor_por_pessoa.setObjectName("pagResumoValor")
        divisao.addWidget(self._valor_por_pessoa)
        return divisao

    @staticmethod
    def _rotulo_secao(texto: str) -> QLabel:
        rotulo = QLabel(texto)
        rotulo.setObjectName("pagCartaoRotulo")
        return rotulo

    @staticmethod
    def _linha_de_total_com_linha(coluna: QVBoxLayout, rotulo: str) -> tuple[QWidget, QLabel]:
        linha = QWidget()
        linha.setObjectName("pagLinhaResumo")
        dentro = QHBoxLayout(linha)
        dentro.setContentsMargins(0, 0, 0, 0)
        nome = QLabel(rotulo)
        nome.setObjectName("pagResumoRotulo")
        dentro.addWidget(nome)
        dentro.addStretch()
        valor = QLabel(formatar_reais(0))
        valor.setObjectName("pagResumoValor")
        dentro.addWidget(valor)
        coluna.addWidget(linha)
        return linha, valor

    @classmethod
    def _linha_de_total(cls, coluna: QVBoxLayout, rotulo: str) -> QLabel:
        return cls._linha_de_total_com_linha(coluna, rotulo)[1]

    # ------------------------------------------------------------------
    # Carregamento
    # ------------------------------------------------------------------

    def atualizar(self) -> None:
        try:
            conta = self._pagamentos.conta_para_pagamento(self._comanda_id)
        except _ERROS_SERVICE as erro:
            self._mensagem.setText(str(erro))
            self._botao_registrar.setEnabled(False)
            return
        self._conta = conta
        self._popular_funcionarios()

        self._titulo.setText(f"Fechar {conta.origem}")
        self._valor_total.setText(formatar_reais(conta.total))
        # Só existe depois de um pagamento parcial: numa mesa comum a linha
        # "Já recebido R$ 0,00" seria ruído em toda conta.
        self._linha_recebido.setVisible(conta.total_pago > 0)
        self._valor_recebido.setText(formatar_reais(conta.total_pago))
        self._valor_restante.setText(formatar_reais(conta.restante))
        self._mostrar_divisao()

        # O campo já vem com o que falta receber: no caminho normal o operador
        # só confere e confirma, e o troco aparece quando ele digita mais.
        self._campo_valor.definir_valor(conta.restante)
        self._mostrar_troco()

    def _popular_funcionarios(self) -> None:
        atual = self._combo_funcionario.currentData()
        self._combo_funcionario.blockSignals(True)
        self._combo_funcionario.clear()
        for funcionario in self._pagamentos.funcionarios.listar_ativos():
            self._combo_funcionario.addItem(funcionario.nome, funcionario.id)
        indice = self._combo_funcionario.findData(atual)
        if indice >= 0:
            self._combo_funcionario.setCurrentIndex(indice)
        self._combo_funcionario.blockSignals(False)

    # ------------------------------------------------------------------
    # Interação
    # ------------------------------------------------------------------

    def _escolher_forma(self, forma: FormaPagamento) -> None:
        self._forma = forma
        for uma_forma, card in self._cartoes_forma.items():
            card.definir_ativa(uma_forma is forma)
        consumo = forma is FormaPagamento.CONSUMO_INTERNO
        self._combo_funcionario.setVisible(consumo)
        self._mostrar_troco()

    def _dividir_por(self, pessoas: int) -> None:
        self._pessoas = pessoas
        self._mostrar_divisao()

    def _mostrar_divisao(self) -> None:
        """Só mostra quanto dá por pessoa — decisão do Vitor (§9.25).

        O pagamento continua sendo lançado por valor recebido: dividir na tela
        é a conta que o garçom faria no papel antes de falar com a mesa.
        """
        for pilula in self._pilulas:
            ativa = pilula.text() == str(self._pessoas)
            if pilula.property("ativa") != ativa:
                aplicar_propriedade(pilula, "ativa", ativa)
        if self._conta is not None:
            self._valor_por_pessoa.setText(f"{formatar_reais(self._conta.por_pessoa(self._pessoas))} por pessoa")

    def _mostrar_troco(self) -> None:
        """O troco ao vivo — a conta que o operador fazia de cabeça.

        Só dinheiro gera troco (é a regra do `PagamentoService`): nas outras
        formas o excedente não é aceito, e mostrar um troco ali prometeria o
        que o registro vai recusar.
        """
        if self._conta is None:
            return
        recebido = self._campo_valor.valor()
        troco = Decimal("0")
        if recebido is not None and self._forma is FormaPagamento.DINHEIRO:
            troco = max(recebido - self._conta.restante, Decimal("0"))
        self._valor_troco.setText(formatar_reais(troco))

    # ------------------------------------------------------------------
    # Registro
    # ------------------------------------------------------------------

    def processar_pagamento(self) -> None:
        """Grava o pagamento; se quitou a conta, fecha o diálogo.

        Pagamento parcial deixa o diálogo aberto com o valor restante atualizado
        e sem papel: o comprovante é da conta fechada, e sai por quem abriu o
        diálogo.
        """
        if self._conta is None:
            return
        self._mensagem.setText("")
        aplicar_propriedade(self._mensagem, "tom", "erro")

        valor = self._campo_valor.valor()
        if valor is None:
            self._mensagem.setText("Informe o valor recebido.")
            return

        traco_assinatura = None
        funcionario_id = None
        if self._forma is FormaPagamento.CONSUMO_INTERNO:
            funcionario_id = self._combo_funcionario.currentData()
            if funcionario_id is None:
                self._mensagem.setText("Escolha o funcionário do consumo.")
                return
            traco_assinatura = self._pedir_assinatura(valor)
            if traco_assinatura is None:
                return

        try:
            resumo = self._pagamentos.registrar(
                self._comanda_id,
                self._forma,
                valor,
                funcionario_consumo_id=funcionario_id,
                traco_assinatura=traco_assinatura,
            )
        except _ERROS_SERVICE as erro:
            self._mensagem.setText(str(erro))
            return

        if resumo.comanda_fechada:
            self._quitada = True
            self.accept()
            return

        self.atualizar()
        aplicar_propriedade(self._mensagem, "tom", "sucesso")
        self._mensagem.setText(
            f"Recebido {formatar_reais(resumo.total_pago)}. Falta {formatar_reais(resumo.restante)}."
        )

    def _pedir_assinatura(self, valor: Decimal) -> str | None:
        """O traço do colaborador, em JSON, que autoriza o consumo interno.

        Substituiu o PIN do gerente: quem prova a retirada é quem pegou. A tela
        só coleta — o `PagamentoService` revalida o traço antes de gravar.
        """
        assert self._conta is not None
        modal = ModalAssinaturaManuscrita(
            self._combo_funcionario.currentText(),
            sum(item.quantidade for item in self._conta.itens),
            min(valor, self._conta.restante),
            self,
        )
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return None
        return modal.traco_json
