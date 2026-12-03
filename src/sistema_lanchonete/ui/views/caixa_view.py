"""Caixa do dia: status, abertura/fechamento e movimentos da gaveta — dashboard
financeiro operacional do turno, no estilo "Dark Industrial / Concreto" do
resto do shell (`ui/theme/qss_app.py`).

Sangria/reforço/despesa e o próprio abrir/fechar exigem gerente logado —
quem barra isso é `CaixaService` (via `AuthService.exigir_gerente`), então
aqui só se mostra o erro que o service levantar.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
        QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.domain.enums import TipoMovimento
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.services.caixa_service import (
    CaixaService,
    ResumoCaixa,
    nome_do_turno,
)
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.theme.controller import ThemeController
from sistema_lanchonete.ui.widgets.abertura_caixa_dialog import AberturaCaixaDialog
from sistema_lanchonete.ui.widgets.aviso_impressao import AvisoDeImpressao, executar_impressao
from sistema_lanchonete.ui.widgets.fechamento_caixa_dialog import FechamentoCaixaDialog
from sistema_lanchonete.ui.widgets.molde_com_sombra import FOLGA_PX, MoldeComSombra
from sistema_lanchonete.ui.widgets.modais import executar_modal
from sistema_lanchonete.ui.widgets.movimentacao_caixa_dialog import (
    OPERACOES,
    MovimentacaoCaixaDialog,
    papel_do_movimento,
    rotulo_do_movimento,
)
from sistema_lanchonete.ui.widgets.secao_cancelamentos import SecaoCancelamentos
from sistema_lanchonete.ui.widgets.estilo import repolir
from sistema_lanchonete.ui.widgets.tabelas import definir_celula, limpar_tabela

_COLUNAS_MOVIMENTOS = ["Quando", "Tipo", "Descrição", "Valor"]
_COL_QUANDO, _COL_TIPO, _COL_DESCRICAO, _COL_VALOR = range(len(_COLUNAS_MOVIMENTOS))

# O badge é um widget dentro da célula, e `ResizeToContents` não o mede de
# forma confiável — a coluna encolhia até o texto do cabeçalho ("Tipo") e o
# "REFORÇO" saía com a borda cortada. Largura fixa com folga para o maior deles.
_LARGURA_COLUNA_TIPO = 120

_ZERO = Decimal("0")

# O rótulo do tipo ("Sangria") e a chave de estilo do badge ("sangria") moram
# em `movimentacao_caixa_dialog.OPERACOES`, junto do título, do subtítulo e das
# sugestões de descrição do modal que grava o movimento. Eram três dicionários
# paralelos aqui dentro, e "Reforço" precisava estar certo nos três ao mesmo
# tempo — mesmo remédio que o §9.5 aplicou em `CARGOS`.

# Largura do cartão de resumo (valor de abertura e ajustes do turno).
_LARGURA_RESUMO = 420

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

def _cor_texto() -> QColor:
    return QColor(ThemeController.instancia().tokens_atuais["texto"])


def _cor_perigo() -> QColor:
    return QColor(ThemeController.instancia().tokens_atuais["perigo"])


class CaixaView(QWidget):
    """Status do caixa, abertura/fechamento, movimentos da gaveta e conferência."""

    # Um turno abriu ou fechou por esta tela. O nome do turno aberto é o rótulo
    # dos cabeçalhos do shell, então quem os mantém (`IdentidadeDoTurno`, via
    # `MainWindow`) precisa saber na hora — e não na próxima navegação.
    turno_alterado = Signal()

    def __init__(
        self,
        caixa_service: CaixaService,
        impressao_service: ImpressaoService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._caixa_service = caixa_service
        self._impressao_service = impressao_service
        self._caixa_id: int | None = None
        # O turno cujo relatório o botão "Imprimir fechamento" (re)imprime. Com
        # o caixa fechado, vem do histórico do banco — e não da memória da
        # sessão —, para que a reimpressão sobreviva a reiniciar o app.
        self._ultimo_caixa_id: int | None = None

        self._montar_layout()
        self.atualizar()

    # ------------------------------------------------------------------
    # Montagem do layout
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        layout_externo = QVBoxLayout(self)
        layout_externo.setContentsMargins(0, 0, 0, 0)
        layout_externo.setSpacing(-6)  # as folgas das sombras já separam os cartões

        layout_externo.addWidget(MoldeComSombra(self._montar_cabecalho()))

        self._label_erro = QLabel("")
        self._label_erro.setObjectName("labelErro")
        self._label_erro.setVisible(False)
        layout_externo.addWidget(self._label_erro)

        self._aviso_impressao = AvisoDeImpressao()
        layout_externo.addWidget(self._aviso_impressao)

        # Uma tela só, sem rolagem da página: em cima o resumo do turno e os
        # movimentos, embaixo os cancelamentos na largura toda. Cada tabela
        # rola sozinha, numa barra à direita, quando passa do que cabe.
        corpo = QGridLayout()
        corpo.setSpacing(0)
        corpo.addWidget(MoldeComSombra(self._montar_card_resumo()), 0, 0)
        corpo.addWidget(MoldeComSombra(self._montar_card_movimentos()), 0, 1)
        corpo.addWidget(MoldeComSombra(self._montar_card_cancelamentos()), 1, 0, 1, 2)
        corpo.setColumnStretch(0, 0)
        corpo.setColumnStretch(1, 1)
        corpo.setRowStretch(0, 1)
        corpo.setRowStretch(1, 1)
        layout_externo.addLayout(corpo, 1)

    def _mostrar_erro(self, texto: str) -> None:
        # Escondido quando vazio: o rótulo vazio ainda ganhava espaçamento.
        self._label_erro.setText(texto)
        self._label_erro.setVisible(bool(texto))

    def _montar_cabecalho(self) -> QFrame:
        faixa = QFrame()
        faixa.setObjectName("caixaCabecalho")
        cabecalho = QHBoxLayout(faixa)
        cabecalho.setContentsMargins(28, 22, 28, 22)
        cabecalho.setSpacing(12)

        bloco_titulo = QVBoxLayout()
        bloco_titulo.setSpacing(2)
        self._label_eyebrow = QLabel("GERENTE")
        self._label_eyebrow.setObjectName("caixaEyebrow")
        bloco_titulo.addWidget(self._label_eyebrow)

        self._label_titulo = QLabel("Caixa")
        self._label_titulo.setObjectName("caixaTitulo")
        bloco_titulo.addWidget(self._label_titulo)

        self._label_subtitulo = QLabel("")
        self._label_subtitulo.setObjectName("caixaSubtitulo")
        bloco_titulo.addWidget(self._label_subtitulo)

        cabecalho.addLayout(bloco_titulo)
        cabecalho.addStretch()

        self._botao_abrir = QPushButton("Abrir caixa")
        self._botao_abrir.setProperty("variante", "primario")
        self._botao_abrir.clicked.connect(self._abrir_caixa)
        cabecalho.addWidget(self._botao_abrir, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._botao_imprimir = QPushButton("Imprimir fechamento")
        self._botao_imprimir.setProperty("variante", "pilula-vazia")
        self._botao_imprimir.setToolTip(
            "Relatório de conferência da gaveta. Só depois de o caixa ser fechado."
        )
        self._botao_imprimir.clicked.connect(self._imprimir_fechamento)
        cabecalho.addWidget(self._botao_imprimir, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._botao_fechar = QPushButton("Fechar caixa")
        self._botao_fechar.setProperty("variante", "pilula-perigo")
        self._botao_fechar.clicked.connect(self._fechar_caixa)
        cabecalho.addWidget(self._botao_fechar, alignment=Qt.AlignmentFlag.AlignVCenter)
        return faixa

    def _montar_card_resumo(self) -> QFrame:
        """O valor de abertura e os ajustes do turno, num cartão só."""
        card, layout = _criar_card()
        card.setFixedWidth(_LARGURA_RESUMO)

        layout.addWidget(_rotulo_card("VALOR DE ABERTURA DO CAIXA"))
        self._label_saldo = QLabel("R$ 0,00")
        self._label_saldo.setObjectName("caixaValorGrande")
        layout.addWidget(self._label_saldo)

        divisor = QFrame()
        divisor.setObjectName("caixaDivisor")
        divisor.setFixedHeight(1)
        layout.addSpacing(6)
        layout.addWidget(divisor)
        layout.addSpacing(6)

        layout.addWidget(_rotulo_card("AJUSTES DO TURNO"))
        self._labels_ajuste: dict[str, QLabel] = {}
        for chave, rotulo in (
            ("reforcos", "Reforços"),
            ("sangrias", "Sangrias"),
            ("despesas", "Despesas"),
            ("consumo_interno", "Consumo interno"),
        ):
            linha = QHBoxLayout()
            nome = QLabel(rotulo)
            nome.setObjectName("caixaAjusteRotulo")
            valor = QLabel("R$ 0,00")
            valor.setObjectName("caixaAjusteValor")
            linha.addWidget(nome)
            linha.addStretch()
            linha.addWidget(valor)
            layout.addLayout(linha)
            self._labels_ajuste[chave] = valor
        layout.addStretch()
        return card

    def _montar_card_movimentos(self) -> QFrame:
        card = QFrame()
        card.setObjectName("caixaMovimentosCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        topo = QHBoxLayout()
        bloco_titulo = QVBoxLayout()
        bloco_titulo.setSpacing(2)
        titulo = QLabel("Movimentos")
        titulo.setObjectName("caixaMovimentosTitulo")
        subtitulo = QLabel("Sangrias, reforços e despesas do turno atual.")
        subtitulo.setObjectName("caixaMovimentosSubtitulo")
        bloco_titulo.addWidget(titulo)
        bloco_titulo.addWidget(subtitulo)
        topo.addLayout(bloco_titulo)
        topo.addStretch()

        # A ordem e o conjunto dos botões saem de `OPERACOES`, e não de uma
        # tupla escrita aqui: movimentação manual nova entra num lugar só e
        # ganha botão, modal e badge de uma vez. Todos os três compartilham a
        # mesma variante laranja da marca para harmonizar o cabeçalho.
        self._botoes_movimento_por_tipo: dict[TipoMovimento, QPushButton] = {}
        for tipo, operacao in OPERACOES.items():
            botao = QPushButton(f"+ {operacao.titulo}")
            botao.setProperty("variante", "pilula-movimento")
            botao.setToolTip(operacao.dica)
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            botao.clicked.connect(lambda _checked=False, t=tipo: self._abrir_modal_movimento(t))
            self._botoes_movimento_por_tipo[tipo] = botao
            topo.addWidget(botao)
        layout.addLayout(topo)

        self._tabela = QTableWidget(0, len(_COLUNAS_MOVIMENTOS))
        self._tabela.setObjectName("caixaTabela")
        self._tabela.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tabela.setHorizontalHeaderLabels(_COLUNAS_MOVIMENTOS)
        self._tabela.verticalHeader().setVisible(False)
        self._tabela.verticalHeader().setDefaultSectionSize(52)
        self._tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._tabela.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        # Só a descrição estica: data, badge e valor têm largura conhecida, e
        # deixar o Qt dividir a sobra entre eles era o que truncava a data com
        # "..." e cortava a borda do badge.
        cabecalho = self._tabela.horizontalHeader()
        cabecalho.setSectionResizeMode(_COL_QUANDO, QHeaderView.ResizeMode.ResizeToContents)
        cabecalho.setSectionResizeMode(_COL_TIPO, QHeaderView.ResizeMode.Fixed)
        cabecalho.resizeSection(_COL_TIPO, _LARGURA_COLUNA_TIPO)
        cabecalho.setSectionResizeMode(_COL_DESCRICAO, QHeaderView.ResizeMode.Stretch)
        cabecalho.setSectionResizeMode(_COL_VALOR, QHeaderView.ResizeMode.ResizeToContents)
        self._tabela.horizontalHeaderItem(_COL_VALOR).setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(self._tabela)
        return card

    def _montar_card_cancelamentos(self) -> QFrame:
        card, layout = _criar_card()
        self._secao_cancelamentos = SecaoCancelamentos()
        layout.addWidget(self._secao_cancelamentos)
        return card

    # ------------------------------------------------------------------
    # Atualização de dados
    # ------------------------------------------------------------------

    def atualizar(self) -> None:
        self._mostrar_erro("")
        self._aviso_impressao.limpar()
        try:
            caixa = self._caixa_service.buscar_aberto()
        except RegraDeNegocioError:
            self._caixa_id = None
            self._label_titulo.setText("Caixa — fechado")
            self._label_subtitulo.setText("Nenhum caixa aberto. Abra o caixa para começar o dia.")
            self.limpar_dados_turno_fechado()
            self._ultimo_caixa_id = self._id_do_ultimo_fechamento()
            self._definir_acoes_disponiveis(caixa_aberto=False)
            return

        self._caixa_id = caixa.id
        self._ultimo_caixa_id = caixa.id
        self._label_titulo.setText(self._caixa_service.identificacao_turno(caixa))
        # Só a hora: o título já traz o nome do turno e de quem o abriu
        # ("Caixa Turno - Manhã"), e repeti-lo aqui era o mesmo texto duas vezes.
        self._label_subtitulo.setText(f"Aberto às {caixa.aberto_em:%H:%M}")
        self._definir_acoes_disponiveis(caixa_aberto=True)
        self._atualizar_resumo()
        self._atualizar_movimentos()
        self._atualizar_cancelamentos()

    def limpar_dados_turno_fechado(self) -> None:
        """Estado CAIXA_FECHADO: nada do turno encerrado fica na tela.

        Zera saldo e ajustes e esvazia movimentos e cancelados.
        Antes só a tabela de movimentos era limpa, e os cartões seguiam
        mostrando os números do turno que acabou de fechar — o gerente olhava
        o saldo do turno que acabou de fechar.         """
        self._label_saldo.setText(formatar_reais(_ZERO))
        for chave in self._labels_ajuste:
            self._definir_valor_ajuste(chave, _ZERO, negativo=False)
        limpar_tabela(self._tabela)
        self._secao_cancelamentos.limpar()

    def _definir_acoes_disponiveis(self, *, caixa_aberto: bool) -> None:
        self._botao_abrir.setVisible(not caixa_aberto)
        self._botao_fechar.setEnabled(caixa_aberto)
        # Fechamento cego: o relatório traz saldo esperado e diferenças, então
        # com o turno aberto ele entregaria ao operador o número que ele deveria
        # contar. Só depois do fechamento, para reimprimir o último turno.
        self._botao_imprimir.setEnabled(
            not caixa_aberto and self._ultimo_caixa_id is not None
        )
        for botao in self._botoes_movimento_por_tipo.values():
            botao.setEnabled(caixa_aberto)

    def _atualizar_resumo(self) -> None:
        if self._caixa_id is None:
            return
        resumo = self._caixa_service.resumo(self._caixa_id)
        self._preencher_card_saldo(resumo)
        self._preencher_card_ajustes(resumo)

    def _preencher_card_saldo(self, resumo: ResumoCaixa) -> None:
        # Só o fundo de troco — número que o próprio operador digitou na
        # abertura. Somar vendas e movimentos aqui seria entregar o esperado.
        self._label_saldo.setText(formatar_reais(resumo.valor_abertura))

    def _preencher_card_ajustes(self, resumo: ResumoCaixa) -> None:
        self._definir_valor_ajuste("reforcos", resumo.reforcos, negativo=False)
        self._definir_valor_ajuste("sangrias", resumo.sangrias, negativo=True)
        self._definir_valor_ajuste("despesas", resumo.despesas, negativo=True)
        self._definir_valor_ajuste("consumo_interno", resumo.total_consumo_interno, negativo=True)

    def _definir_valor_ajuste(self, chave: str, valor: Decimal, *, negativo: bool) -> None:
        label = self._labels_ajuste[chave]
        label.setObjectName("caixaAjusteValorNegativo" if negativo else "caixaAjusteValor")
        prefixo = "-" if negativo and valor != 0 else ""
        label.setText(f"{prefixo}{formatar_reais(valor)}")
        repolir(label)

    def _atualizar_movimentos(self) -> None:
        if self._caixa_id is None:
            return
        movimentos = self._caixa_service.listar_movimentos(self._caixa_id)
        limpar_tabela(self._tabela, linhas=len(movimentos))
        for linha, movimento in enumerate(movimentos):
            self._preencher_linha(linha, movimento)

    def _atualizar_cancelamentos(self) -> None:
        if self._caixa_id is None:
            return
        self._secao_cancelamentos.carregar(
            self._caixa_service.resumo_cancelamentos(self._caixa_id)
        )

    def _id_do_ultimo_fechamento(self) -> int | None:
        """O turno encerrado mais recente, para "Imprimir fechamento" (que
        sobrevive a reiniciar o app porque lê o histórico do banco)."""
        try:
            historico = self._caixa_service.listar_historico()
        except _ERROS_SERVICE:
            return None
        return historico[0].id if historico else None

    def _preencher_linha(self, linha: int, movimento: MovimentoCaixa) -> None:
        quando = movimento.registrado_em.strftime("%d/%m %H:%M")
        tipo_texto = rotulo_do_movimento(movimento.tipo)

        self._tabela.setItem(linha, 0, QTableWidgetItem(quando))
        definir_celula(
            self._tabela, linha, 1, _criar_badge_movimento(movimento.tipo, tipo_texto)
        )
        self._tabela.setItem(linha, 2, QTableWidgetItem(movimento.descricao or ""))

        sai_da_gaveta = movimento.tipo in (TipoMovimento.SANGRIA, TipoMovimento.DESPESA)
        prefixo = "- " if sai_da_gaveta else ""
        item_valor = QTableWidgetItem(f"{prefixo}{formatar_reais(movimento.valor)}")
        item_valor.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        item_valor.setForeground(_cor_perigo() if sai_da_gaveta else _cor_texto())
        self._tabela.setItem(linha, 3, item_valor)

    # ------------------------------------------------------------------
    # Ações
    # ------------------------------------------------------------------

    def _abrir_caixa(self) -> None:
        """Abre o cartão do fundo de troco e manda ao service o que ele devolver.

        Quem decide se PODE continua sendo o service: abertura exige gerente
        (§3.1), valor negativo é recusado lá e turno anterior esquecido levanta
        `TurnoAnteriorPendenteError` (§3.13) — todos aparecem na linha de erro
        da tela, como antes. O que sumiu deste caminho foi a checagem de "valor
        ilegível": o modal monta o valor em centavos pelo numpad, e não há mais
        texto para `safe_decimal` recusar.
        """
        modal = AberturaCaixaDialog(self._turno_a_abrir(), self._nome_do_operador(), self)
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return
        dados = modal.resultado()

        self._mostrar_erro("")
        try:
            self._caixa_service.abrir(dados.valor, observacao=dados.observacao)
        except _ERROS_SERVICE as erro:
            self._mostrar_erro(str(erro))
            return
        self.atualizar()
        self.turno_alterado.emit()

    def _turno_a_abrir(self) -> str:
        """O nome do turno que está prestes a começar.

        A mesma regra (`nome_do_turno`) que nomeia o turno depois de aberto, com
        quem está logado — que é quem o service vai gravar como `aberto_por`.
        Não dá para chamar `identificacao_turno` aqui porque ela recebe um
        `Caixa`, e neste ponto ele ainda não existe — é justamente o que o
        modal vai criar. Antes isto dizia "Turno da Tarde" pela hora, e o
        cabeçalho passava a dizer outra coisa no instante seguinte à abertura.
        """
        return nome_do_turno(self._caixa_service.auth.usuario_logado, datetime.now())

    def _fechar_caixa(self) -> None:
        """Abre o cartão de conferência e fecha o turno com o que ele devolver.

        Fechamento cego: o modal não recebe o `resumo`, então não tem esperado
        para mostrar nem diferença para prever. O operador informa o que contou
        e quem confronta com o apurado é o service, dentro de `fechar`.
        """
        if self._caixa_id is None:
            return
        modal = FechamentoCaixaDialog(self)
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return
        dados = modal.resultado()

        self._mostrar_erro("")
        try:
            self._caixa_service.fechar(
                self._caixa_id, dados.dinheiro, dados.maquininha, dados.observacao
            )
        except _ERROS_SERVICE as erro:
            self._mostrar_erro(str(erro))
            return
        self.atualizar()
        # Antes da impressão, que pode demorar: o cabeçalho deixa de nomear
        # um turno que já fechou no mesmo instante em que a tela de Caixa.
        self.turno_alterado.emit()
        # O relatório sai sozinho no fim do turno — é o momento em que o gerente
        # confere a gaveta, e esperar que ele lembre de clicar em Imprimir depois
        # de o caixa já estar fechado é pedir para o papel nunca sair. Vem DEPOIS
        # do `fechar` porque impressão não pode, em hipótese alguma, impedir o
        # fechamento: se falhar, vira aviso na tela e o caixa continua fechado.
        self._imprimir_fechamento()

    def _imprimir_fechamento(self) -> None:
        """Relatório de conferência da gaveta, na impressora padrão."""
        caixa_id = self._ultimo_caixa_id
        # Mesma regra do botão desabilitado, repetida aqui porque este método
        # também é chamado por código: nunca imprimir com o turno aberto.
        if caixa_id is None or self._caixa_id is not None:
            return

        try:
            resultado = executar_impressao(
                lambda: self._impressao_service.imprimir_fechamento_caixa(caixa_id)
            )
        except _ERROS_SERVICE as erro:
            # Impressora quebrada volta em `resultado`; aqui só chega caixa
            # inexistente ou sessão perdida.
            self._mostrar_erro(str(erro))
            return
        self._aviso_impressao.mostrar_um(resultado, contexto="Fechamento de caixa")

    def _abrir_modal_movimento(self, tipo: TipoMovimento) -> None:
        """Abre o cartão de sangria/reforço/despesa e grava o que ele devolver.

        Quem decide se PODE continua sendo o service: sangria e despesa exigem
        gerente (§3.1) e valor zero é recusado lá. O modal só não deixa o
        gerente chegar até aqui com R$ 0,00 — o botão nasce desligado —, e por
        isso a checagem de "valor ilegível" que o campo de texto antigo exigia
        não existe mais neste caminho.
        """
        modal = MovimentacaoCaixaDialog(tipo, self._nome_do_operador(), self)
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return
        dados = modal.resultado()

        self._mostrar_erro("")
        try:
            self._caixa_service.registrar_movimento(tipo, dados.valor, dados.descricao)
        except _ERROS_SERVICE as erro:
            self._mostrar_erro(str(erro))
            return
        self._atualizar_resumo()
        self._atualizar_movimentos()

    def _nome_do_operador(self) -> str | None:
        """Quem está logado, para o rodapé do modal — `None` quando ninguém está.

        Lê a sessão em memória (`AuthService.usuario_logado`), e não
        `usuario_atual()`, porque este é um rótulo de tela: sem sessão ele mostra
        um travessão, enquanto `usuario_atual()` levantaria `NaoAutorizadoError`
        e o modal nem abriria. Quem tem que barrar a ação sem login é o service,
        na hora de gravar.
        """
        usuario = self._caixa_service.auth.usuario_logado
        return usuario.nome if usuario is not None else None


def _criar_card() -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("caixaCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)
    return card, layout


def _rotulo_card(texto: str) -> QLabel:
    rotulo = QLabel(texto)
    rotulo.setObjectName("caixaCardRotulo")
    return rotulo


def _criar_badge_movimento(tipo: TipoMovimento, texto: str) -> QWidget:
    container = QWidget()
    container.setObjectName("badgeMovimentoContainer")
    layout = QHBoxLayout(container)
    layout.setContentsMargins(4, 0, 4, 0)

    badge = QLabel(texto.upper())
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setProperty("variante", "badgeMovimento")
    badge.setProperty("tipo", papel_do_movimento(tipo))
    layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
    layout.addStretch()
    return container
