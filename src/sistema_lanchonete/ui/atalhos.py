"""Os atalhos de teclado do PDV, num lugar só (pedido do Vitor, 2026-11-26).

Cada botão principal tem uma tecla, e passar o mouse em cima mostra qual
(`dica`). A tabela abaixo é a única fonte: a tecla do botão, o texto da dica e
o teste (`tests/ui/test_atalhos_de_teclado.py`) leem daqui, então mudar uma
tecla é mudar uma linha.

| Tecla        | Onde               | O quê                          |
|--------------|--------------------|--------------------------------|
| F1           | menu da esquerda   | Mesas                          |
| F2           | Mesas              | + Pedido Balcão                |
| F3           | menu da esquerda   | Caixa                          |
| F4           | menu da esquerda   | Central de Loja                |
| F5           | comanda            | Enviar para cozinha            |
| F6           | comanda            | Adicionar item                 |
| F7           | comanda            | Gerar conta                    |
| F8           | comanda            | Fechar mesa                    |
| F9           | Mesas              | Pedidos do totem               |
| Esc          | qualquer tela      | Voltar                         |
| nº + Enter   | Mesas              | Abre a mesa digitada (1 a 60)  |

"Cancelar comanda" fica SEM tecla de propósito: é destrutivo, e um F-alguma
coisa apertado sem querer não pode nem chegar ao pedido de PIN.

## Por que o atalho mora no botão

`atalho_no_botao` cria o `QShortcut` com o PRÓPRIO botão como pai. O Qt só
dispara um atalho cujo pai está visível, então a tecla vale exatamente onde o
botão aparece — o F7 da comanda não faz nada na grade de mesas, e o F2 do
Pedido Balcão não briga com o F2 (Editar) do Cardápio, que mora noutra página.
E o atalho CLICA o botão (`click()`), em vez de chamar a ação por fora: botão
desligado (Gerar conta numa comanda vazia) continua desligado pelo teclado, e
qualquer trava que o clique tenha (itens pendentes, PIN) vale igual.

Diálogos são outra janela: com um modal aberto, nenhum destes atalhos dispara
(o Esc do modal é o do próprio diálogo, que já fechava antes disto).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractButton, QWidget


@dataclass(frozen=True, slots=True)
class Atalho:
    """Uma tecla: `sequencia` para o Qt, `rotulo` para a dica na tela."""

    sequencia: str
    rotulo: str


MESAS = Atalho("F1", "F1")
PEDIDO_BALCAO = Atalho("F2", "F2")
CAIXA = Atalho("F3", "F3")
CENTRAL_DE_LOJA = Atalho("F4", "F4")
ENVIAR_PARA_COZINHA = Atalho("F5", "F5")
ADICIONAR_ITEM = Atalho("F6", "F6")
GERAR_CONTA = Atalho("F7", "F7")
FECHAR_MESA = Atalho("F8", "F8")
TOTEM = Atalho("F9", "F9")
VOLTAR = Atalho("Esc", "Esc")

# A busca de mesa da grade: os dígitos e as duas teclas de confirmar (o Enter
# do teclado principal é `Return`; o do teclado numérico, `Enter`). Os dígitos
# do teclado numérico chegam com `KeypadModifier`, e o Qt, sem achar atalho
# para a tecla com esse modificador, tenta de novo sem ele — por isso NÃO se
# registra a variante do numérico: dois atalhos para a mesma tecla viram
# ambiguidade, e aí o Qt não dispara nenhum dos dois.
DIGITOS = tuple(str(numero) for numero in range(10))
CONFIRMAR = (Atalho("Return", "Enter"), Atalho("Enter", "Enter"))
APAGAR = Atalho("Backspace", "Backspace")


def dica(texto: str, atalho: Atalho) -> str:
    """A legenda do botão: a tecla na frente, como o operador vai procurar.

    'F7 · Imprime a pré-conta…'. Uma linha só, curta o bastante para o balão
    do tooltip não virar parágrafo.
    """
    return f"{atalho.rotulo} · {texto}"


def ligar(pai: QWidget, atalho: Atalho, acao: Callable[[], object]) -> QShortcut:
    """Um `QShortcut` de janela, vivo enquanto `pai` existir e visível.

    Quem mantém o atalho vivo é o parent, não uma referência Python: o lado C++
    pertence ao widget e morre com ele (§3.13).
    """
    atalho_qt = QShortcut(QKeySequence(atalho.sequencia), pai)
    atalho_qt.setContext(Qt.ShortcutContext.WindowShortcut)
    atalho_qt.activated.connect(acao)
    return atalho_qt


def atalho_no_botao(botao: QAbstractButton, atalho: Atalho, texto: str) -> QShortcut:
    """Põe a tecla no botão: a dica no mouse e o atalho que clica o botão."""
    botao.setToolTip(dica(texto, atalho))

    def clicar() -> None:
        if botao.isEnabled() and botao.isVisible():
            botao.click()

    return ligar(botao, atalho, clicar)
