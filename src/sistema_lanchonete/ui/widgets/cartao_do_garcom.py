"""O cartão de quem atendeu a mesa, no cabeçalho da comanda.

É só um aviso, e não mais um seletor: mostra se foi o garçom X ou Y que anotou o
pedido e, logo abaixo, a hora em que a mesa abriu. Quem atende é gravado quando o
pedido nasce (o app do atendente leva o `funcionario_id` junto), então o PDV não
precisa de combo para trocar.

Pedido lançado no próprio caixa não tem garçom, e o cartão diz **"Caixa"** — e
não "sem garçom": o caixa não é garçom, e "ninguém" faria parecer que faltou
preencher alguma coisa.

O widget não lê banco nem relógio: recebe os dados prontos (`PainelDaComanda`) e
o instante de agora, como as outras peças da tela da mesa.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from sistema_lanchonete.ui.widgets.cardapio_cartoes import GLIFO_PESSOA, badge_com_glifo

ROTULO_GARCOM = "GARÇOM"
ROTULO_CAIXA = "ATENDIDO POR"
NOME_DO_CAIXA = "Caixa"


def texto_do_horario(aberta_em: datetime, agora: datetime) -> str:
    """"Abriu às 15:37" — com a data quando a comanda é de outro dia.

    Recebe `agora` em vez de ler o relógio: quem mostra decide o instante, e o
    teste não depende da hora em que roda.
    """
    if aberta_em.date() == agora.date():
        return f"Abriu às {aberta_em:%H:%M}"
    return f"Abriu em {aberta_em:%d/%m} às {aberta_em:%H:%M}"


class CartaoDoGarcom(QFrame):
    """Avatar, quem atendeu e a hora em que a mesa abriu."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mesaDetGarcom")
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(12)
        linha.addWidget(
            badge_com_glifo(GLIFO_PESSOA, "mesaDetBadge", "mesa_detalhe_badge_glifo", lado=36, lado_glifo=16),
            0,
            Qt.AlignmentFlag.AlignVCenter,
        )
        textos = QVBoxLayout()
        textos.setSpacing(0)
        self._rotulo = QLabel(ROTULO_CAIXA)
        self._rotulo.setObjectName("mesaDetGarcomRotulo")
        textos.addWidget(self._rotulo)
        self._nome = QLabel(NOME_DO_CAIXA)
        self._nome.setObjectName("mesaDetGarcomNome")
        textos.addWidget(self._nome)
        self._horario = QLabel("")
        self._horario.setObjectName("mesaDetGarcomCargo")
        textos.addWidget(self._horario)
        linha.addLayout(textos)

    def mostrar(self, garcom: str | None, aberta_em: datetime, agora: datetime) -> None:
        """`garcom` é o nome de quem anotou, ou `None` se o pedido saiu do caixa."""
        self._rotulo.setText(ROTULO_GARCOM if garcom else ROTULO_CAIXA)
        self._nome.setText(garcom or NOME_DO_CAIXA)
        self._horario.setText(texto_do_horario(aberta_em, agora))

    @property
    def texto_nome(self) -> str:
        return self._nome.text()

    @property
    def texto_rotulo(self) -> str:
        return self._rotulo.text()

    @property
    def texto_horario(self) -> str:
        return self._horario.text()
