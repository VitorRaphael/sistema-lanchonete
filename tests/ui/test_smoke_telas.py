"""Toda tela monta sem estourar, e volta a montar depois de um `atualizar()`.

É o teste mais barato que existe e mesmo assim pega o erro mais comum de
refatoração de UI: um import trocado de lugar, um atributo renomeado, uma
assinatura de service alterada — coisas que hoje só apareceriam quando o pai do
Vitor clicasse no botão no meio do movimento.

Não valida aparência. Valida que a tela existe, monta e sobrevive a um ciclo de
recarga com o banco vazio (que é o pior caso: nenhum pedido, nenhum produto,
nenhum caixa aberto).
"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from sistema_lanchonete.ui.views.caixa_view import CaixaView
from sistema_lanchonete.ui.views.cardapio_view import CardapioView
from sistema_lanchonete.ui.views.fila_view import FilaView

# A fixture `todas_as_telas` mora em `conftest.py`: o teste de vazamento das
# telas varre a mesma lista, e ter uma fonte só é o que garante que tela nova
# entra nas duas redes de uma vez.


def test_todas_as_telas_montam(todas_as_telas):
    for nome, tela in todas_as_telas.items():
        assert isinstance(tela, QWidget), f"{nome} não montou"
    # As telas que mexem em dinheiro não podem sumir da lista sem ninguém notar.
    assert {"Pedidos", "Caixa", "Histórico de Caixa", "Dashboard Mensal"} <= set(todas_as_telas)


def test_todas_as_telas_sobrevivem_a_um_atualizar(todas_as_telas):
    """`atualizar()` é o que a `MainWindow` chama a cada navegação.

    Com o banco vazio — sem pedido, sem produto, sem caixa aberto — nenhuma tela
    pode estourar. Telas sem `atualizar()` (Login, Central de Loja) são puladas de
    propósito: não têm dado pra recarregar.
    """
    for nome, tela in todas_as_telas.items():
        atualizar = getattr(tela, "atualizar", None)
        if atualizar is None:
            continue
        atualizar()  # não pode levantar
        assert tela.isEnabled(), f"{nome} não sobreviveu ao atualizar()"

    # Sem caixa aberto, a tela do Caixa não mostra dinheiro nenhum do turno.
    caixa = todas_as_telas["Caixa"]
    assert caixa._label_saldo.text() == "R$ 0,00"


def test_telas_com_dado_real_montam(
    qapp, comandas, cardapio, caixas_service, impressao, pagamentos, funcionarios, gerente, produto, caixa_aberto
):
    """O caminho oposto do teste acima: com caixa aberto e produto no
    banco, as telas que dependem desse estado precisam recarregar sem erro."""
    fila_view = FilaView(comandas, pagamentos, impressao, cardapio.listar_produtos_para_lancamento)
    fila_view.carregar()

    caixa_view = CaixaView(caixas_service, impressao)
    caixa_view.atualizar()

    cardapio_view = CardapioView(cardapio)
    cardapio_view.atualizar()

    assert fila_view is not None
