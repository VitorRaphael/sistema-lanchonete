"""O cartão "Total da mesa", no alto da coluna da direita da comanda.

Mostra o que a mesa já consumiu **e foi para a cozinha** — a soma dos itens
enviados — e, em letra pequena, o que ainda está em "Aguardando envio". Depois do
primeiro pagamento parcial aparecem também "Já recebido" e "Falta receber", para
quem cobra conferir o que sobrou sem abrir o recebimento.

Nenhuma conta de dinheiro nasce aqui: todos os números são propriedades do
`PainelDaComanda`, e a tela só os formata.
"""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from sistema_lanchonete.services.comanda_service import PainelDaComanda
from sistema_lanchonete.ui.formatacao import formatar_reais


class TotalDaMesaWidget(QFrame):
    """Total, o que ainda não foi enviado e, se houve pagamento, o que falta."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetBloco")
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(4)

        rotulo = QLabel("TOTAL DA MESA")
        rotulo.setObjectName("mesaDetRotuloSecao")
        coluna.addWidget(rotulo)

        self._valor_total = QLabel(formatar_reais(0))
        self._valor_total.setObjectName("mesaDetTotalValor")
        coluna.addWidget(self._valor_total)

        self._nota_pendente = QLabel("")
        self._nota_pendente.setObjectName("mesaDetTotalNota")
        self._nota_pendente.setVisible(False)
        coluna.addWidget(self._nota_pendente)

        self._bloco_recebido = QWidget()
        self._bloco_recebido.setObjectName("mesaDetColuna")
        recebido = QVBoxLayout(self._bloco_recebido)
        recebido.setContentsMargins(0, 10, 0, 0)
        recebido.setSpacing(0)
        self._valor_recebido = self._linha(recebido, "Já recebido")
        self._valor_restante = self._linha(recebido, "Falta receber")
        self._bloco_recebido.setVisible(False)
        coluna.addWidget(self._bloco_recebido)

    @staticmethod
    def _linha(coluna: QVBoxLayout, rotulo: str) -> QLabel:
        linha = QFrame()
        linha.setObjectName("mesaDetResumoLinha")
        dentro = QHBoxLayout(linha)
        dentro.setContentsMargins(0, 7, 0, 7)
        nome = QLabel(rotulo)
        nome.setObjectName("mesaDetResumoRotulo")
        dentro.addWidget(nome)
        dentro.addStretch()
        valor = QLabel(formatar_reais(0))
        valor.setObjectName("mesaDetResumoValor")
        dentro.addWidget(valor)
        coluna.addWidget(linha)
        return valor

    def mostrar(self, painel: PainelDaComanda) -> None:
        self._valor_total.setText(formatar_reais(painel.total_enviado))
        pendente = painel.total_pendente > 0
        self._nota_pendente.setVisible(pendente)
        if pendente:
            self._nota_pendente.setText(f"+ {formatar_reais(painel.total_pendente)} ainda não enviado")
        # Só existe depois de um pagamento parcial: numa mesa comum a linha
        # "Já recebido R$ 0,00" seria ruído em toda conta.
        recebeu = painel.total_pago > 0
        self._bloco_recebido.setVisible(recebeu)
        self._valor_recebido.setText(formatar_reais(painel.total_pago))
        self._valor_restante.setText(formatar_reais(painel.restante))

    @property
    def texto_total(self) -> str:
        return self._valor_total.text()

    @property
    def texto_pendente(self) -> str:
        return self._nota_pendente.text() if self._nota_pendente.isVisibleTo(self) else ""

    @property
    def texto_restante(self) -> str:
        return self._valor_restante.text() if self._bloco_recebido.isVisibleTo(self) else ""
