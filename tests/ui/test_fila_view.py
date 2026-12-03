"""A tela do Totem (2026-12-01): os pedidos em cartões e a cobrança de cada um.

Pedido do Vitor: o "Totem N" das Mesas abre uma tela inteira (como a mesa), com
os pedidos em fila — esquerda para a direita, de cima para baixo, o mais antigo
primeiro — num cartão com número, nome e valor. Tocar no cartão abre o detalhe
do pedido com o "Registrar pagamento".
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QDialog, QLabel

from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda
from sistema_lanchonete.services.comanda_service import ItemParaLancar
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.views.cancelamento_dialog import CancelamentoDialog
from sistema_lanchonete.ui.views.fila_view import COLUNAS_DA_GRADE, FilaView
from sistema_lanchonete.ui.widgets.pedido_totem_dialog import PedidoTotemDialog
from tests.ui.ajudantes_de_modal import autorizar as _autorizar, pagar as _pagar, respondendo


def _pedido(comandas, produto, quantidade=1, nome="Ana", consumo="LOCAL"):
    return comandas.criar_pedido_totem(
        [ItemParaLancar(produto.id, quantidade)],
        str(uuid.uuid4()),
        nome_cliente=nome,
        tipo_consumo=consumo,
    ).comanda


@pytest.fixture
def tela(qapp, comandas, pagamentos, impressao, gerente, caixa_aberto):
    view = FilaView(comandas, pagamentos, impressao)
    yield view
    view.deleteLater()


def _textos(widget) -> list[str]:
    return [rotulo.text() for rotulo in widget.findChildren(QLabel)]


def test_sem_pedido_a_tela_diz_que_nao_ha_nada(tela):
    tela.ao_entrar()

    assert tela.cartoes == []
    assert not tela._label_vazio.isHidden()
    assert "Nenhum pedido aguardando pagamento" in tela._label_contagem.text()


def test_cada_pedido_vira_um_cartao_com_numero_nome_e_valor(tela, comandas, produto):
    comanda = _pedido(comandas, produto, quantidade=2, nome="Ana")

    tela.ao_entrar()

    assert len(tela.cartoes) == 1
    cartao = tela.cartoes[0]
    assert cartao.numero.text() == comanda.numero_totem
    assert cartao.nome.text() == "Ana"
    assert cartao.valor.text() == formatar_reais(comandas.calcular_total(comanda.id))
    assert "2 itens" in _textos(cartao)
    assert tela._label_vazio.isHidden()
    assert tela._label_contagem.text() == "1 pedido aguardando pagamento"


def test_pedido_sem_nome_diz_sem_nome(tela, comandas, produto):
    _pedido(comandas, produto, nome=None)

    tela.ao_entrar()

    assert tela.cartoes[0].nome.text() == "Sem nome"


def test_os_cartoes_ficam_em_fila_da_esquerda_para_a_direita_e_de_cima_para_baixo(tela, comandas, produto, uow):
    criadas = [_pedido(comandas, produto, nome=f"Cliente {i}") for i in range(COLUNAS_DA_GRADE + 2)]
    # O mais antigo primeiro: a hora do pedido manda, não o id.
    base = datetime.now() - timedelta(hours=1)
    for minutos, comanda in enumerate(reversed(criadas)):
        comanda.aberta_em = base + timedelta(minutes=minutos)
    uow.commit()

    tela.ao_entrar()

    esperados = list(reversed(criadas))
    assert [c.pedido.comanda_id for c in tela.cartoes] == [c.id for c in esperados]
    posicoes = []
    for cartao in tela.cartoes:
        indice = tela._grade.indexOf(cartao)
        linha, coluna, _, _ = tela._grade.getItemPosition(indice)
        posicoes.append((linha, coluna))
    assert posicoes == [divmod(i, COLUNAS_DA_GRADE) for i in range(len(esperados))]


def test_o_detalhe_mostra_os_itens_o_total_e_o_consumo(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    comanda = _pedido(comandas, produto, quantidade=3, nome="Bia", consumo="VIAGEM")

    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        textos = _textos(dialogo)
        assert f"Pedido {comanda.numero_totem}" in textos
        assert any("Bia" in t and "Para levar" in t for t in textos)
        assert "3x" in textos and produto.nome in textos
        assert dialogo._linha_total.valor.text() == formatar_reais(comandas.calcular_total(comanda.id))
    finally:
        dialogo.deleteLater()


def test_as_formas_de_pagamento_ja_aparecem_junto_com_os_itens(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    comanda = _pedido(comandas, produto, quantidade=2)

    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        painel = dialogo.pagamento
        assert painel.embutido and not painel.isWindow(), "o recebimento mora dentro da janela do pedido"
        assert [c._rotulo.text() for c in painel._cartoes_forma.values()] == ["Dinheiro", "Pix", "Débito", "Crédito", "Consumo"]
        assert painel._campo_valor.valor() == comandas.calcular_total(comanda.id), "o campo já vem com o valor do pedido"
        assert painel._botao_registrar.isDefault(), "Enter registra"
        assert painel._botao_voltar.isHidden() and painel._titulo.isHidden()
    finally:
        dialogo.deleteLater()


def test_tocar_no_cartao_e_pagar_quita_imprime_e_tira_da_fila(tela, comandas, produto, uow):
    comanda = _pedido(comandas, produto, quantidade=1)
    tela.ao_entrar()
    total = str(comandas.calcular_total(comanda.id))

    def pagar(dialogo: PedidoTotemDialog) -> None:
        _pagar(total, FormaPagamento.PIX)(dialogo.pagamento)

    with respondendo(PedidoTotemDialog, pagar) as abertos:
        tela.cartoes[0].clicado.emit()

    assert len(abertos) == 1 and abertos[0].quitada
    assert comandas.buscar(comanda.id).status is StatusComanda.FECHADA
    assert tela.cartoes == [], "pedido pago sai da fila"
    assert "pago" in tela._label_mensagem.text()
    # A cozinha só vê o pedido do totem depois de pago: os itens saem impressos.
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(comanda.id))


def test_pagamento_parcial_mantem_o_pedido_e_mostra_o_que_falta(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    comanda = _pedido(comandas, produto, quantidade=2)
    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        _pagar("1.00", FormaPagamento.DINHEIRO)(dialogo.pagamento)

        assert not dialogo.quitada
        assert not dialogo.pagamento.isHidden(), "parcial: o recebimento continua na tela"
        assert dialogo.pagamento._valor_recebido.text() == formatar_reais(1)
        assert comandas.buscar(comanda.id).status is StatusComanda.ABERTA
    finally:
        dialogo.deleteLater()


def test_voltar_no_detalhe_nao_muda_nada(tela, comandas, produto):
    comanda = _pedido(comandas, produto)
    tela.ao_entrar()

    with respondendo(PedidoTotemDialog, lambda d: d.botao_voltar.click()):
        tela.cartoes[0].clicado.emit()

    assert comandas.buscar(comanda.id).status is StatusComanda.ABERTA
    assert len(tela.cartoes) == 1


def test_cancelar_pedido_pede_o_pin_e_tira_da_fila(tela, comandas, produto):
    comanda = _pedido(comandas, produto)
    tela.ao_entrar()

    def cancelar(dialogo: PedidoTotemDialog) -> None:
        with respondendo(CancelamentoDialog, _autorizar("cliente foi embora")):
            dialogo.botao_cancelar.click()

    with respondendo(PedidoTotemDialog, cancelar) as abertos:
        tela.cartoes[0].clicado.emit()

    assert abertos[0].cancelado
    assert comandas.buscar(comanda.id).status is StatusComanda.CANCELADA
    assert tela.cartoes == []
    assert "cancelado" in tela._label_mensagem.text()


def test_cancelar_com_pin_errado_nao_cancela(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    comanda = _pedido(comandas, produto)
    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        with respondendo(CancelamentoDialog, _autorizar(pin="0000000")):
            dialogo.botao_cancelar.click()

        assert not dialogo.cancelado
        assert dialogo._label_erro.text()
        assert comandas.buscar(comanda.id).status is StatusComanda.ABERTA
    finally:
        dialogo.deleteLater()


def test_o_voltar_emite_o_sinal(tela):
    recebidos = []
    tela.voltar.connect(lambda: recebidos.append(True))

    tela.botao_voltar.click()

    assert recebidos == [True]


def test_nenhum_dialogo_fica_aberto(qapp):
    assert not isinstance(qapp.activeModalWidget(), QDialog)


def test_enter_no_valor_registra_e_quita(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    comanda = _pedido(comandas, produto)
    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        dialogo.show()
        qapp.processEvents()
        QTest.keyClick(dialogo.pagamento._campo_valor, Qt.Key.Key_Return)

        assert dialogo.quitada
        assert comandas.buscar(comanda.id).status is StatusComanda.FECHADA
    finally:
        dialogo.deleteLater()


def test_esc_nao_esconde_so_o_painel_de_pagamento(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    comanda = _pedido(comandas, produto)
    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        dialogo.show()
        qapp.processEvents()
        QTest.keyClick(dialogo.pagamento._campo_valor, Qt.Key.Key_Escape)

        assert not dialogo.pagamento.isHidden(), "o Esc é da janela do pedido, não do painel"
        assert not dialogo.quitada
        assert comandas.buscar(comanda.id).status is StatusComanda.ABERTA
    finally:
        dialogo.deleteLater()
