"""Os botões da conta, no pé da coluna da direita da comanda.

Só três, e todos com o mesmo significado de sempre:

1. **Gerar conta** — imprime a pré-conta e não muda nada na comanda. É um botão
   só e fica sempre o mesmo: se o cliente quiser a conta três vezes, são três
   cliques. A tela da mesa não tem mais o estado "mesa fechada" nem a troca para
   "gerar segunda via";
2. **Fechar mesa** — abre o recebimento (um modal pequeno, com o valor total e o
   que falta). Não tranca a mesa: ela só fecha quando o último centavo entra;
3. **Cancelar comanda** — isolado na base, depois de um divisor, em texto
   vermelho sem fundo: é destrutivo e exige PIN, e não pode estar a um
   escorregão do "Fechar mesa".

O painel NÃO conhece service nenhum: emite um sinal por botão, e quem decide o
que cada clique faz é a `MesaDetalheView`. As regras de quando cada botão liga
são lidas do `PainelDaComanda`.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QPushButton, QVBoxLayout, QWidget

from sistema_lanchonete.services.comanda_service import PainelDaComanda
from sistema_lanchonete.ui.widgets.cardapio_cartoes import (
    GLIFO_CIFRAO,
    GLIFO_DOCUMENTO_VISTO,
    BotaoComGlifo,
)

_TOKEN_DESLIGADO = "pilula_disabled_texto"


def _botao(texto: str, glifo: str, token: str, nome_objeto: str, dica: str) -> BotaoComGlifo:
    botao = BotaoComGlifo(texto, glifo, token, _TOKEN_DESLIGADO, centrado=True)
    botao.setObjectName(nome_objeto)
    botao.setToolTip(dica)
    botao.setCursor(Qt.CursorShape.PointingHandCursor)
    return botao


class PainelAcoesWidget(QFrame):
    """Os botões da mesa, na ordem do fluxo."""

    gerar_conta = Signal()
    fechar_mesa = Signal()
    cancelar_comanda = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetBloco")
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(7)

        self.botao_gerar_conta = _botao(
            "Gerar conta",
            GLIFO_DOCUMENTO_VISTO,
            "texto",
            "mesaDetBotaoNeutro",
            "Imprime a pré-conta na impressora do caixa. Pode ser impressa de novo quantas vezes precisar.",
        )
        self.botao_gerar_conta.clicked.connect(self.gerar_conta)
        coluna.addWidget(self.botao_gerar_conta)

        self.botao_fechar_mesa = _botao(
            "Fechar mesa",
            GLIFO_CIFRAO,
            "mesa_detalhe_receber_texto",
            "mesaDetBotaoReceber",
            "Abre o recebimento. A mesa só fecha quando a conta estiver quitada.",
        )
        self.botao_fechar_mesa.clicked.connect(self.fechar_mesa)
        coluna.addWidget(self.botao_fechar_mesa)

        self.botao_cancelar = QPushButton("Cancelar comanda")
        self.botao_cancelar.setObjectName("mesaDetBotaoCancelar")
        self.botao_cancelar.setToolTip("Cancela a comanda inteira. Exige PIN de gerente e motivo.")
        self.botao_cancelar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_cancelar.clicked.connect(self.cancelar_comanda)
        coluna.addWidget(self.botao_cancelar)

    def mostrar(self, painel: PainelDaComanda) -> None:
        """Liga cada botão pelo estado da conta.

        Gerar conta e Fechar mesa pedem uma conta aberta com algum item (sem item
        não há o que imprimir nem o que cobrar); cancelar só a aberta — o service
        recusa as outras.
        """
        pode_cobrar = painel.aberta and painel.tem_itens
        self.botao_gerar_conta.setEnabled(pode_cobrar)
        self.botao_fechar_mesa.setEnabled(pode_cobrar)
        self.botao_cancelar.setEnabled(painel.aberta)
