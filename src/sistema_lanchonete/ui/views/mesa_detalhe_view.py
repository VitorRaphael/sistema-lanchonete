"""A tela da mesa: o que foi pedido, o total e as ações da conta (§9.27).

Desenho atual (2026-11), do mockup do Vitor:

* **cabeçalho** — "Mesa 5" com o "← Mesas" embaixo, o cartão de quem atendeu (o
  garçom, ou "Caixa" quando o pedido saiu do caixa) com a hora em que a mesa
  abriu, e "+ Adicionar item". O garçom é só um aviso: não se escolhe aqui;
* **"Aguardando envio"** — o que a cozinha ainda não viu, com o "Enviar para
  cozinha" no pé. É uma tela TEMPORÁRIA: só existe enquanto há item para
  mandar. Quando o último vai para a cozinha ela some, e "Itens enviados"
  ocupa o espaço dela; volta quando o operador anota outro pedido;
* **"Itens enviados"** — o que já foi, agrupado por produto e preço;
* **coluna da direita** — o "Total da mesa" e os botões "Gerar conta", "Fechar
  mesa" e "Cancelar comanda".

A comanda não tem estado de "mesa fechada". "Gerar conta" só imprime a
pré-conta, quantas vezes pedirem. "Fechar mesa" abre o `PagamentoDialog` (valor
total, o que já foi recebido e o restante) e a mesa só fecha quando a conta é
quitada — até lá ela segue aberta e aceitando itens.

Regra de negócio nenhuma mudou além disso: cada botão chama o MESMO método de
service que chamava na tela antiga, com as mesmas travas (PIN de gerente para
cancelar item enviado e cancelar a comanda; aviso de pendências ao sair, ao
gerar a conta e ao fechar a mesa).

## Uma leitura do banco por recarga

`atualizar()` pede ao service um `PainelDaComanda` — instantâneo imutável com
itens, totais e garçom — e todas as peças pintam a partir dele. A tela antiga
lia a `Comanda` do SQLAlchemy, uma consulta por item para o nome do produto e a
lista inteira de funcionários, a cada item lançado.

## Ciclo de vida (o RNF do Celeron)

A tela é montada uma vez, no boot, como as outras (§3.2): trocar de mesa é
`carregar_comanda()`, que troca os dados. As linhas de item são recicladas pelo
`CartaoDeItens`, e as que sobram numa troca de mesa são destruídas na hora
(`deleteLater()` depois de desligadas pelo nome). Os sinais dos botões são
ligados uma vez, na montagem — nenhum `lambda` por recarga capturando item. Não
há relógio: o horário de abertura é fixo e não precisa de timer.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.services.cardapio_service import CardapioService
from sistema_lanchonete.services.comanda_service import ComandaService, LinhaDoPainel, PainelDaComanda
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
from sistema_lanchonete.ui.views.cancelamento_dialog import CancelamentoDialog
from sistema_lanchonete.ui.widgets.adicionar_item_dialog import AdicionarItemDialog
from sistema_lanchonete.ui.widgets.aviso_impressao import AvisoDeImpressao, executar_impressao
from sistema_lanchonete.ui.widgets.aviso_temporario import AvisoTemporario
from sistema_lanchonete.ui.widgets.cardapio_cartoes import (
    GLIFO_ENVIAR,
    BotaoComGlifo,
)
from sistema_lanchonete.ui.widgets.cartao_do_garcom import CartaoDoGarcom
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.itens_da_comanda import CartaoDeEnviados, CartaoDePendentes
from sistema_lanchonete.ui.widgets.layout_utils import rolagem_vertical
from sistema_lanchonete.ui.widgets.modais import executar_modal
from sistema_lanchonete.ui.widgets.pagamento_dialog import PagamentoDialog
from sistema_lanchonete.ui.widgets.molde_com_sombra import MoldeComSombra
from sistema_lanchonete.ui.widgets.painel_acoes import PainelAcoesWidget
from sistema_lanchonete.ui.widgets.total_da_mesa import TotalDaMesaWidget

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)

_NADA_NOVO_PARA_IMPRIMIR = (
    "Nada novo para a produção: todos os itens desta comanda já foram enviados."
)

# A coluna do total e das ações tem largura fixa: são botões e um número, e
# esticá-los num monitor largo só afastaria o rótulo do valor. Quem absorve a
# largura da janela são os cartões de itens, onde o nome do produto precisa dela.
LARGURA_COLUNA_DIREITA_PX = 340

# A linha de mensagem quebra em vez de empurrar os botões do cabeçalho.
LARGURA_MAXIMA_MENSAGEM_PX = 460

# O dobro do raio das duas pílulas do cabeçalho (26px) — ver `_montar_cabecalho`.
ALTURA_BOTAO_CABECALHO_PX = 52


class MesaDetalheView(QWidget):
    """A comanda de uma mesa (ou do balcão): itens, total e as ações da conta."""

    voltar = Signal()
    # A conta foi quitada no recebimento: quem ouve imprime o recibo e volta às Mesas.
    pagamento_concluido = Signal(int)
    comanda_cancelada = Signal(int)

    def __init__(
        self,
        comanda_service: ComandaService,
        cardapio_service: CardapioService,
        impressao_service: ImpressaoService,
        pagamento_service: PagamentoService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._comanda_service = comanda_service
        self._cardapio_service = cardapio_service
        self._impressao_service = impressao_service
        self._pagamento_service = pagamento_service
        self._comanda_id: int | None = None
        self._painel: PainelDaComanda | None = None

        self._montar_layout()

    # ------------------------------------------------------------------
    # Montagem
    # ------------------------------------------------------------------

    def _montar_layout(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(-6)  # as folgas das sombras já separam os cartões
        layout.addWidget(MoldeComSombra(self._montar_cabecalho()))

        corpo = QHBoxLayout()
        corpo.setSpacing(0)
        # Os dois cartões de itens lado a lado, cada um na sua rolagem, e a
        # coluna fixa do total na direita. O de "Aguardando envio" é escondido
        # quando não há o que enviar; o de "Itens enviados" ocupa o vão.
        self._rolagem_pendentes = rolagem_vertical(self._montar_coluna_pendentes(), "mesaDetRolagem")
        corpo.addWidget(self._rolagem_pendentes, 5)
        # Um pouco mais larga: é onde mora a tabela com o botão Cancelar.
        corpo.addWidget(rolagem_vertical(self._montar_coluna_enviados(), "mesaDetRolagem"), 6)
        direita = rolagem_vertical(self._montar_coluna_total(), "mesaDetRolagem")
        direita.setFixedWidth(LARGURA_COLUNA_DIREITA_PX)
        corpo.addWidget(direita)
        layout.addLayout(corpo, 1)

        # Atalhos do envio em lote. Quem os mantém vivos é o parent (`self`),
        # não o atributo: o lado C++ pertence à tela e morre com ela (§3.13).
        self._atalho_enviar_ctrl_enter = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._atalho_enviar_ctrl_enter.activated.connect(self._imprimir_producao)
        self._atalho_enviar_f5 = QShortcut(
            QKeySequence(atalhos.ENVIAR_PARA_COZINHA.sequencia), self
        )
        self._atalho_enviar_f5.activated.connect(self._imprimir_producao)

        # As teclas dos outros botões principais (`ui/atalhos.py`). O Esc
        # ("← Mesas") é da janela: ele volta de qualquer tela, não só desta.
        atalhos.atalho_no_botao(
            self._botao_add_item, atalhos.ADICIONAR_ITEM, "Busca no cardápio e lança na comanda."
        )
        atalhos.atalho_no_botao(
            self._acoes.botao_gerar_conta,
            atalhos.GERAR_CONTA,
            "Imprime a pré-conta. Pode imprimir de novo quantas vezes precisar.",
        )
        atalhos.atalho_no_botao(
            self._acoes.botao_fechar_mesa,
            atalhos.FECHAR_MESA,
            "Abre o recebimento. A mesa só fecha quando a conta estiver quitada.",
        )

    def _montar_cabecalho(self) -> QWidget:
        faixa = QFrame()
        faixa.setObjectName("mesaDetFaixa")
        cabecalho = QHBoxLayout(faixa)
        cabecalho.setContentsMargins(26, 18, 26, 18)
        cabecalho.setSpacing(14)

        esquerda = QVBoxLayout()
        esquerda.setSpacing(6)
        self._titulo = QLabel("")
        self._titulo.setObjectName("mesaDetTitulo")
        esquerda.addWidget(self._titulo)
        self._botao_voltar = QPushButton("← Mesas")
        self._botao_voltar.setProperty("variante", "pilula-voltar")
        self._botao_voltar.setToolTip(atalhos.dica("Voltar para a grade de mesas.", atalhos.VOLTAR))
        self._botao_voltar.setCursor(Qt.CursorShape.PointingHandCursor)
        # A pílula tem raio de 18px e, na altura natural (~31px), o Qt IGNORA
        # raio maior que meia altura e desenha o botão quadrado (a armadilha do
        # §9.15, vista de novo na renderização). 36px é o dobro do raio, e a
        # mesma altura do "Adicionar item" do outro lado.
        self._botao_voltar.setFixedHeight(ALTURA_BOTAO_CABECALHO_PX)
        self._botao_voltar.clicked.connect(self._voltar_clicado)
        esquerda.addWidget(self._botao_voltar, 0, Qt.AlignmentFlag.AlignLeft)
        cabecalho.addLayout(esquerda)

        cabecalho.addStretch()
        self._cartao_garcom = CartaoDoGarcom()
        cabecalho.addWidget(self._cartao_garcom, 0, Qt.AlignmentFlag.AlignVCenter)
        cabecalho.addStretch()

        # A linha de mensagem e o aviso de impressão moram no cabeçalho, no vão
        # entre o cartão do garçom e o botão. Numa linha própria entre o
        # cabeçalho e as colunas, os dois rótulos VAZIOS ocupavam ~70px de
        # altura o tempo todo — e a 1366x738 era essa altura que faltava.
        mensagens = QVBoxLayout()
        mensagens.setSpacing(2)
        self._label_erro = AvisoTemporario("")
        self._label_erro.setObjectName("labelErro")
        self._label_erro.setWordWrap(True)
        self._label_erro.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._label_erro.setMaximumWidth(LARGURA_MAXIMA_MENSAGEM_PX)
        mensagens.addWidget(self._label_erro, 0, Qt.AlignmentFlag.AlignRight)
        self._aviso_impressao = AvisoDeImpressao()
        self._aviso_impressao.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._aviso_impressao.setMaximumWidth(LARGURA_MAXIMA_MENSAGEM_PX)
        mensagens.addWidget(self._aviso_impressao, 0, Qt.AlignmentFlag.AlignRight)
        cabecalho.addLayout(mensagens)

        self._botao_add_item = QPushButton("Adicionar item")
        self._botao_add_item.setObjectName("mesaDetBotaoAdicionar")
        self._botao_add_item.setFixedHeight(ALTURA_BOTAO_CABECALHO_PX)
        self._botao_add_item.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_add_item.clicked.connect(self._abrir_modal_adicionar_item)
        cabecalho.addWidget(self._botao_add_item, 0, Qt.AlignmentFlag.AlignTop)
        return faixa

    def _montar_coluna_pendentes(self) -> QWidget:
        coluna = QWidget()
        coluna.setObjectName("mesaDetColuna")
        dentro = QVBoxLayout(coluna)
        dentro.setContentsMargins(0, 0, 0, 0)
        dentro.setSpacing(0)

        self._cartao_pendentes = CartaoDePendentes()
        self._botao_enviar = BotaoComGlifo(
            "Enviar para cozinha",
            GLIFO_ENVIAR,
            "mesa_detalhe_enviar_texto",
            "pilula_disabled_texto",
            centrado=True,
        )
        self._botao_enviar.setObjectName("mesaDetBotaoEnviar")
        self._botao_enviar.setToolTip(
            atalhos.dica(
                "Manda para a produção todos os itens pendentes (ou Ctrl+Enter).",
                atalhos.ENVIAR_PARA_COZINHA,
            )
        )
        self._botao_enviar.setCursor(Qt.CursorShape.PointingHandCursor)
        self._botao_enviar.clicked.connect(self._imprimir_producao)
        self._cartao_pendentes.adicionar_ao_rodape(self._botao_enviar)
        self._cartao_pendentes.quantidade_pedida.connect(self._alterar_quantidade)
        dentro.addWidget(MoldeComSombra(self._cartao_pendentes), 1)
        return coluna

    def _montar_coluna_enviados(self) -> QWidget:
        coluna = QWidget()
        coluna.setObjectName("mesaDetColuna")
        dentro = QVBoxLayout(coluna)
        dentro.setContentsMargins(0, 0, 0, 0)
        dentro.setSpacing(0)

        self._cartao_enviados = CartaoDeEnviados()
        self._cartao_enviados.cancelamento_pedido.connect(self._cancelar_linha)
        dentro.addWidget(MoldeComSombra(self._cartao_enviados), 1)
        return coluna

    def _montar_coluna_total(self) -> QWidget:
        # Um cartão só: o total no alto e os botões no pé.
        cartao = QFrame()
        cartao.setObjectName("mesaDetCartao")
        dentro = QVBoxLayout(cartao)
        dentro.setContentsMargins(20, 18, 20, 16)
        dentro.setSpacing(14)
        self._total = TotalDaMesaWidget()
        dentro.addWidget(self._total)
        # O vão entre o total e os botões: as ações moram no pé da coluna.
        dentro.addStretch(1)
        self._acoes = PainelAcoesWidget()
        self._acoes.gerar_conta.connect(self._gerar_conta)
        self._acoes.fechar_mesa.connect(self._fechar_mesa)
        self._acoes.cancelar_comanda.connect(self._cancelar_comanda)
        dentro.addWidget(self._acoes)
        # O cartão vai dentro de um contêiner liso: a regra da rolagem deixa
        # transparente o widget que ela segura, e o cartão tem fundo próprio.
        coluna = QWidget()
        coluna.setObjectName("mesaDetColuna")
        envoltorio = QVBoxLayout(coluna)
        envoltorio.setContentsMargins(0, 0, 0, 0)
        envoltorio.addWidget(MoldeComSombra(cartao))
        return coluna

    # ------------------------------------------------------------------
    # Carregamento
    # ------------------------------------------------------------------

    def carregar_comanda(self, comanda: Comanda) -> None:
        """Abre a tela para uma comanda — o ponto de entrada da grade de mesas."""
        self._comanda_id = comanda.id
        self.atualizar()

    @property
    def comanda_id(self) -> int | None:
        """Qual conta está aberta nesta tela, ou `None` se nenhuma.

        Lido de fora pelo caminho de volta do app do atendente: o pedido que
        chega do celular só faz esta tela se atualizar quando é a conta dela.
        """
        return self._comanda_id

    @property
    def painel(self) -> PainelDaComanda | None:
        """O instantâneo que está na tela agora."""
        return self._painel

    def atualizar(self) -> None:
        if self._comanda_id is None:
            return
        self._label_erro.setText("")
        # Qualquer mudança na comanda — outra mesa, item novo, item cancelado —
        # envelhece o aviso do último cupom. Mantê-lo faria o operador achar
        # que a cozinha já viu o item que ele acabou de lançar.
        self._aviso_impressao.limpar()
        painel = self._comanda_service.painel_da_comanda(self._comanda_id)
        self._painel = painel

        self._titulo.setText(painel.origem)
        self._cartao_garcom.mostrar(painel.atendente_nome, painel.aberta_em, datetime.now())

        totem_pendente = painel.totem_aguardando_pagamento
        self._cartao_pendentes.definir_titulo(
            "Aguardando pagamento" if totem_pendente else "Aguardando envio"
        )
        self._cartao_pendentes.mostrar(painel.pendentes, acao_ligada=painel.aberta)
        self._cartao_enviados.mostrar(painel.enviados, acao_ligada=painel.aberta)
        # A tela de "Aguardando envio" é temporária: só aparece enquanto há item
        # para mandar. Escondê-la devolve a largura dela a "Itens enviados".
        self._rolagem_pendentes.setVisible(bool(painel.pendentes))
        self._botao_enviar.setText(f"Enviar para cozinha · {formatar_reais(painel.total_pendente)}")
        self._total.mostrar(painel)
        self._acoes.mostrar(painel)

        self._botao_add_item.setEnabled(painel.aberta)
        # Envio só com algo pendente na comanda aberta — e comanda TOTEM não paga
        # só vai para a cozinha ao quitar.
        pode_enviar = painel.aberta and bool(painel.pendentes) and not totem_pendente
        self._botao_enviar.setEnabled(pode_enviar)
        self._atalho_enviar_ctrl_enter.setEnabled(pode_enviar)
        self._atalho_enviar_f5.setEnabled(pode_enviar)

    # ------------------------------------------------------------------
    # Itens
    # ------------------------------------------------------------------

    def _mostrar_mensagem(self, texto: str, *, sucesso: bool) -> None:
        """A mesma linha serve para confirmar e para reclamar.

        Verde ou vermelho vem do QSS global (`QLabel#labelErro[tom="sucesso"]`),
        não de um `setStyleSheet` daqui: assim a linha acompanha a troca de tema
        como o resto da tela (§3.15).
        """
        aplicar_propriedade(self._label_erro, "tom", "sucesso" if sucesso else "erro")
        self._label_erro.setText(texto)

    def _alterar_quantidade(self, linha: LinhaDoPainel, quantidade: int) -> None:
        """O `− 1 +` de um item pendente. No 1, o "−" remove o item.

        Item que a cozinha ainda não viu é rascunho, sem rastro a preservar: muda
        e sai direto, sem PIN e sem confirmação.
        """
        try:
            if quantidade <= 0:
                for item_id in linha.item_ids:
                    self._comanda_service.remover_item(item_id)
            else:
                self._comanda_service.alterar_quantidade(linha.item_ids[0], quantidade)
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            return
        self.atualizar()
        if quantidade <= 0:
            self._mostrar_mensagem(f"{linha.nome} removido com sucesso.", sucesso=True)

    def _cancelar_linha(self, linha: LinhaDoPainel) -> None:
        """Cancela uma linha já enviada: PIN de gerente e motivo, item por item.

        A linha agrupa lançamentos do mesmo produto e preço, mas o cancelamento
        continua sendo gravado em cada `ItemComanda` por baixo — é registro de
        auditoria (§3.6).
        """
        quantos = len(linha.item_ids)
        titulo = f"Cancelar item — {linha.nome}" if quantos == 1 else f"Cancelar {quantos}x {linha.nome}"
        modal = CancelamentoDialog(titulo, self)
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return
        motivo, pin_gerente = modal.resultado()

        gerente_nome = "gerente"
        try:
            for item_id in linha.item_ids:
                item_cancelado = self._comanda_service.cancelar_item(item_id, motivo, pin_gerente)
                if item_cancelado.cancelado_por:
                    gerente_nome = item_cancelado.cancelado_por.nome
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            return
        self.atualizar()
        self._mostrar_mensagem(f"Cancelamento de {linha.nome} autorizado por {gerente_nome}.", sucesso=True)

    def _abrir_modal_adicionar_item(self) -> None:
        if self._painel is None:
            return
        # `listar_produtos_para_lancamento` traz categoria e subcategoria já
        # carregadas: o modal monta o instantâneo delas na abertura e depois
        # não toca mais no SQLAlchemy (§9.4).
        produtos = self._cardapio_service.listar_produtos_para_lancamento()
        if not produtos:
            self._mostrar_mensagem("Não há produtos ativos no cardápio.", sucesso=False)
            return
        modal = AdicionarItemDialog(produtos, self._painel.origem, self._lancar_item_do_modal, self)
        executar_modal(modal)
        # O modal já lança cada item na hora (fluxo rápido de PDV); ao fechar,
        # só falta a tela conferir o que ficou nela.
        self.atualizar()

    def _lancar_item_do_modal(self, produto_id: int, quantidade: int, observacao: str | None) -> None:
        """Lança um item vindo do modal e atualiza a tela atrás dele.

        Repassa erro de regra de negócio para o modal exibir (ex.: comanda
        fechada entre um lançamento e outro) — quem decide fechar a tela
        continua sendo o operador.
        """
        assert self._comanda_id is not None
        self._comanda_service.lancar_item(self._comanda_id, produto_id, quantidade, observacao)
        self.atualizar()

    # ------------------------------------------------------------------
    # Impressão
    # ------------------------------------------------------------------

    def _imprimir_producao(self) -> bool:
        """Via de acréscimo: manda para a cozinha só o que ela ainda não viu.

        Devolve se o pedido foi registrado — é o que o "Enviar e Sair" pergunta
        antes de deixar o operador sair da mesa.
        """
        if self._comanda_id is None:
            return False
        comanda_id = self._comanda_id
        self._label_erro.setText("")
        try:
            resultados = executar_impressao(lambda: self._impressao_service.imprimir_comanda(comanda_id))
        except _ERROS_SERVICE as erro:
            # Impressora com defeito não passa por aqui: volta dentro de
            # `resultados` com sucesso=False. Aqui só chega comanda inexistente
            # ou sessão perdida, que são erro de verdade.
            self._mostrar_mensagem(str(erro), sucesso=False)
            return False
        # A impressão marca `impresso_em`: a recarga passa os itens de
        # "Aguardando envio" para "Itens em produção". Ela limpa a linha de
        # mensagem, então a confirmação só pode ser escrita depois.
        self.atualizar()
        if resultados:
            # O pedido já está confirmado (o service marca `impresso_em` do lote
            # inteiro, com ou sem impressora): a mensagem é sempre positiva, e
            # falta de papel é só o aviso âmbar logo abaixo.
            houve_falha = any(not resultado.sucesso for resultado in resultados)
            texto = (
                "Pedido registrado com sucesso! (Aviso: alguns itens não possuem "
                "impressora configurada — veja o detalhe abaixo.)"
                if houve_falha
                else "Pedido enviado para a produção com sucesso!"
            )
            self._mostrar_mensagem(texto, sucesso=True)
        self._aviso_impressao.mostrar(resultados, vazio=_NADA_NOVO_PARA_IMPRIMIR)
        return True

    # ------------------------------------------------------------------
    # Conta
    # ------------------------------------------------------------------

    def _gerar_conta(self) -> None:
        """"Gerar conta": imprime a pré-conta. Não muda nada na comanda.

        O botão é sempre o mesmo e pode ser tocado quantas vezes o cliente pedir
        a conta. Item ainda não enviado passa antes pelo aviso de pendências: a
        pré-conta lista a comanda inteira, e o total da tela só conta o que a
        cozinha já viu.
        """
        if self._comanda_id is None:
            return
        self._resolver_pendencias("Gerar conta", self._imprimir_pre_conta)

    def _imprimir_pre_conta(self) -> None:
        assert self._comanda_id is not None
        comanda_id = self._comanda_id
        self._label_erro.setText("")
        try:
            resultado = executar_impressao(lambda: self._impressao_service.imprimir_pre_conta(comanda_id))
        except _ERROS_SERVICE as erro:
            self.atualizar()
            self._mostrar_mensagem(str(erro), sucesso=False)
            return

        self.atualizar()
        self._aviso_impressao.mostrar([resultado])
        if resultado.sucesso:
            self._mostrar_mensagem("Conta gerada. Pré-conta impressa — leve até a mesa.", sucesso=True)

    def _fechar_mesa(self) -> None:
        """"Fechar mesa": abre o recebimento. A mesa só fecha quando a conta é quitada.

        Não tranca nada: o diálogo mostra o valor total e o restante, aceita
        pagamento parcial e, se o operador o fechar antes de quitar, a comanda
        continua aberta com o que já foi recebido.
        """
        if self._comanda_id is None or self._painel is None:
            return
        self._resolver_pendencias("Fechar mesa", self._abrir_recebimento)

    def _abrir_recebimento(self) -> None:
        assert self._comanda_id is not None
        comanda_id = self._comanda_id
        self._label_erro.setText("")
        try:
            modal = PagamentoDialog(self._pagamento_service, comanda_id, self)
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            return
        executar_modal(modal)
        if modal.quitada:
            self.pagamento_concluido.emit(comanda_id)
            return
        # Fechou sem quitar: pode ter entrado um pagamento parcial, e a tela
        # precisa mostrar "Já recebido" e o que falta.
        self.atualizar()

    def _cancelar_comanda(self) -> None:
        if self._comanda_id is None:
            return
        comanda_id = self._comanda_id
        modal = CancelamentoDialog(f"Cancelar comanda {comanda_id}", self)
        if executar_modal(modal) != QDialog.DialogCode.Accepted:
            return
        motivo, pin_gerente = modal.resultado()

        self._label_erro.setText("")
        try:
            self._comanda_service.cancelar(comanda_id, motivo, pin_gerente)
        except _ERROS_SERVICE as erro:
            self._mostrar_mensagem(str(erro), sucesso=False)
            return
        self.atualizar()
        self.comanda_cancelada.emit(comanda_id)

    # ------------------------------------------------------------------
    # Saída
    # ------------------------------------------------------------------

    def _voltar_clicado(self) -> None:
        self.tentar_sair(self.voltar.emit)

    def voltar_pelo_teclado(self) -> None:
        """O Esc da janela: o mesmo caminho do "← Mesas", com o mesmo aviso."""
        self._voltar_clicado()

    def possui_itens_pendentes(self) -> bool:
        return (
            self._painel is not None
            and bool(self._painel.pendentes)
            and not self._painel.totem_aguardando_pagamento
        )

    def tentar_sair(self, ao_sair: Callable[[], None]) -> None:
        """Ponto único de saída da comanda (§ requisito 4).

        `ao_sair` só é chamado se não houver pendência, ou se o operador
        resolveu a pendência explicitamente (enviar ou descartar) — nunca
        silenciosamente. Usado tanto pelo botão "← Mesas" quanto por qualquer
        navegação externa (`MainWindow`, sidebar, logout) que tente tirar o
        operador desta tela.
        """
        self._resolver_pendencias("Sair", ao_sair)

    def _resolver_pendencias(self, acao: str, ao_resolver: Callable[[], None]) -> None:
        """Faz `ao_resolver` só depois de o operador decidir o que fazer com o pendente.

        `acao` é o nome do que ele estava fazendo ("Sair", "Gerar conta", "Fechar
        mesa") e entra nos botões: "Enviar e Sair", "Enviar e Gerar conta".
        """
        if not self.possui_itens_pendentes():
            ao_resolver()
            return
        self._abrir_modal_pendencias(acao, ao_resolver)

    def _abrir_modal_pendencias(self, acao: str, ao_resolver: Callable[[], None]) -> None:
        caixa = QMessageBox(self)
        caixa.setWindowTitle("Itens pendentes")
        caixa.setText("Existem itens pendentes que não foram enviados. O que deseja fazer?")
        caixa.setIcon(QMessageBox.Icon.Warning)

        botao_enviar = caixa.addButton(f"Enviar e {acao}", QMessageBox.ButtonRole.AcceptRole)
        botao_descartar = caixa.addButton(f"Descartar Pendências e {acao}", QMessageBox.ButtonRole.DestructiveRole)
        botao_continuar = caixa.addButton("Continuar Editando", QMessageBox.ButtonRole.RejectRole)
        caixa.setDefaultButton(botao_enviar)
        caixa.setEscapeButton(botao_continuar)
        botao_enviar.setProperty("variante", "sucesso")
        botao_descartar.setProperty("variante", "perigo")
        botao_continuar.setProperty("variante", "secundario")

        executar_modal(caixa)
        clicado = caixa.clickedButton()

        if clicado is botao_enviar:
            # Segue só se o pedido foi registrado. A tela antiga decidia pela
            # linha de mensagem VAZIA — e o envio que dá certo escreve "Pedido
            # enviado… com sucesso!" nela, então o operador nunca saía (§9.27).
            if self._imprimir_producao():
                ao_resolver()
        elif clicado is botao_descartar:
            self._descartar_pendencias(ao_resolver)
        # botao_continuar (ou fechar a caixa): permanece na mesa atual.

    def _descartar_pendencias(self, ao_continuar: Callable[[], None]) -> None:
        assert self._comanda_id is not None
        # Relê do banco em vez de confiar no instantâneo da tela: o que se
        # apaga tem que ser o pendente de AGORA.
        for linha in self._comanda_service.painel_da_comanda(self._comanda_id).pendentes:
            for item_id in linha.item_ids:
                self._comanda_service.remover_item(item_id)
        ao_continuar()
