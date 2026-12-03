"""A tela principal do caixa: a fila de pedidos em cartões (P5).

Duas seções — aguardando pagamento e em preparo —, cada uma da esquerda para a
direita e de cima para baixo, o mais antigo primeiro. Tocar num cartão
aguardando abre o recebimento; o cartão em preparo tem "Entregue", com
"Desfazer" no cabeçalho e "Entregues recentes". O "+ Pedido Balcão" monta o
pedido e abre o recebimento dele.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QDialog, QLabel

from sistema_lanchonete.domain.enums import FormaPagamento, SituacaoPreparo, StatusComanda, TipoAtendimento
from sistema_lanchonete.services.comanda_service import ItemParaLancar
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.views.cancelamento_dialog import CancelamentoDialog
from sistema_lanchonete.ui.views.fila_view import COLUNAS_DA_GRADE, EntreguesRecentesDialog, FilaView
from sistema_lanchonete.ui.widgets.pedido_balcao_dialog import PedidoBalcaoDialog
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
def tela(qapp, comandas, pagamentos, impressao, cardapio, gerente, caixa_aberto):
    view = FilaView(comandas, pagamentos, impressao, cardapio.listar_produtos_para_lancamento)
    yield view
    view.deleteLater()


def _textos(widget) -> list[str]:
    return [rotulo.text() for rotulo in widget.findChildren(QLabel)]


def test_sem_pedido_a_tela_diz_que_nao_ha_nada(tela):
    tela.ao_entrar()

    assert tela.cartoes == []
    assert not tela._label_vazio.isHidden()
    assert tela._label_contagem.text() == "Fila vazia"


def test_cada_pedido_vira_um_cartao_com_numero_nome_e_valor(tela, comandas, produto):
    comanda = _pedido(comandas, produto, quantidade=2, nome="Ana")

    tela.ao_entrar()

    assert len(tela.cartoes) == 1
    cartao = tela.cartoes[0]
    assert cartao.numero.text() == comanda.senha == "001"
    assert "Totem" in _textos(cartao)
    assert cartao.nome.text() == "Ana"
    assert cartao.valor.text() == formatar_reais(comandas.calcular_total(comanda.id))
    assert "2 itens" in _textos(cartao)
    assert tela._label_vazio.isHidden()
    assert tela._label_contagem.text() == "1 aguardando pagamento"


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
        indice = tela._grade_aguardando.indexOf(cartao)
        linha, coluna, _, _ = tela._grade_aguardando.getItemPosition(indice)
        posicoes.append((linha, coluna))
    assert posicoes == [divmod(i, COLUNAS_DA_GRADE) for i in range(len(esperados))]


def test_o_detalhe_mostra_os_itens_o_total_e_o_consumo(qapp, comandas, pagamentos, produto, gerente, caixa_aberto):
    comanda = _pedido(comandas, produto, quantidade=3, nome="Bia", consumo="VIAGEM")

    dialogo = PedidoTotemDialog(comandas, pagamentos, comanda.id)
    try:
        textos = _textos(dialogo)
        assert f"Pedido {comanda.senha}" in textos
        assert any("Totem" in t and "Bia" in t and "Para levar" in t for t in textos)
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
        assert [c._rotulo.text() for c in painel._cartoes_forma.values()] == ["Dinheiro", "Pix", "Débito", "Crédito"]
        assert painel._campo_valor.valor() == comandas.calcular_total(comanda.id), "o campo já vem com o valor do pedido"
        assert painel._botao_registrar.isDefault(), "Enter registra"
        assert painel._botao_voltar.isHidden() and painel._titulo.isHidden()
    finally:
        dialogo.deleteLater()


def test_pedido_so_com_itens_prontos_pago_sai_da_fila_sem_imprimir(tela, comandas, produto, uow):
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
    assert "Entregue no balcão" in tela._label_mensagem.text()
    # Item pronto não vai para a chapa: nada foi impresso.
    assert all(item.impresso_em is None for item in uow.itens.listar_por_comanda(comanda.id))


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


# ---------------------------------------------------------------------------
# Em preparo, entregue e desfazer
# ---------------------------------------------------------------------------


@pytest.fixture
def misto(uow, categoria):
    from decimal import Decimal

    from sistema_lanchonete.domain.produto import Produto

    produto = uow.produtos.salvar(
        Produto(
            nome="Misto quente",
            preco=Decimal("9.00"),
            categoria_id=categoria.id,
            tipo_atendimento=TipoAtendimento.PREPARO_LOCAL,
        )
    )
    uow.commit()
    return produto


def _pagar_pela_tela(tela, comandas, comanda):
    total = str(comandas.calcular_total(comanda.id))
    with respondendo(PedidoTotemDialog, lambda d: _pagar(total, FormaPagamento.PIX)(d.pagamento)):
        tela.abrir_pedido(comanda.id)


def test_pedido_com_item_da_chapa_pago_vai_para_em_preparo(tela, comandas, misto, uow):
    comanda = _pedido(comandas, misto)
    tela.ao_entrar()

    _pagar_pela_tela(tela, comandas, comanda)

    [cartao] = tela.cartoes
    assert not cartao.pedido.aguardando_pagamento
    assert cartao.botao_entregue is not None
    assert tela._label_contagem.text() == "1 em preparo"
    assert "Comanda de preparo e senha" in tela._label_mensagem.text()
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(comanda.id))


def test_entregue_tira_da_fila_e_desfazer_devolve(tela, comandas, misto):
    comanda = _pedido(comandas, misto)
    tela.ao_entrar()
    _pagar_pela_tela(tela, comandas, comanda)

    tela.cartoes[0].botao_entregue.click()

    assert tela.cartoes == []
    assert comandas.buscar(comanda.id).preparo is SituacaoPreparo.ENTREGUE
    assert not tela.botao_desfazer.isHidden()
    assert tela.botao_desfazer.text() == f"Desfazer {comanda.senha}"

    tela.botao_desfazer.click()

    assert [c.pedido.comanda_id for c in tela.cartoes] == [comanda.id]
    assert comandas.buscar(comanda.id).preparo is SituacaoPreparo.EM_PREPARO
    assert comandas.buscar(comanda.id).status is StatusComanda.FECHADA
    assert tela.botao_desfazer.isHidden()


def test_entregues_recentes_devolve_um_pedido_a_fila(tela, comandas, misto):
    comanda = _pedido(comandas, misto)
    tela.ao_entrar()
    _pagar_pela_tela(tela, comandas, comanda)
    tela.cartoes[0].botao_entregue.click()

    with respondendo(EntreguesRecentesDialog, lambda d: (d.botoes_desfazer[comanda.id].click(), d.accept())):
        tela.botao_entregues.click()

    assert [c.pedido.comanda_id for c in tela.cartoes] == [comanda.id]


# ---------------------------------------------------------------------------
# Pedido de balcão
# ---------------------------------------------------------------------------


def test_pedido_balcao_monta_cria_e_abre_o_recebimento(tela, comandas, produto, misto):
    def montar(dialogo: PedidoBalcaoDialog) -> None:
        dialogo.botoes_de_produto[produto.id].click()
        dialogo.botoes_de_produto[produto.id].click()
        dialogo.botoes_de_produto[misto.id].click()
        dialogo.remover(produto.id)
        dialogo.campo_nome.setText("Caio")
        assert dialogo.carrinho == {produto.id: 1, misto.id: 1}
        dialogo.botao_criar.click()

    with respondendo(PedidoBalcaoDialog, montar), respondendo(PedidoTotemDialog, lambda d: d.reject()) as abertos:
        tela.botao_balcao.click()

    assert len(abertos) == 1, "criado o pedido, o recebimento abre sozinho"
    [cartao] = tela.cartoes
    assert cartao.pedido.origem == "BALCAO"
    assert cartao.nome.text() == "Caio"
    assert "Balcão" in _textos(cartao)


def test_pedido_balcao_vazio_nao_cria(qapp, comandas, cardapio, produto, gerente, caixa_aberto):
    dialogo = PedidoBalcaoDialog(cardapio.listar_produtos_para_lancamento(), comandas)
    try:
        assert not dialogo.botao_criar.isEnabled()
        dialogo.criar()
        assert dialogo.comanda_id is None
        assert comandas.fila() == []
    finally:
        dialogo.deleteLater()


def test_pedido_balcao_filtra_por_categoria(qapp, comandas, cardapio, uow, produto):
    from decimal import Decimal

    from sistema_lanchonete.domain.categoria import Categoria
    from sistema_lanchonete.domain.produto import Produto

    bebidas = uow.categorias.salvar(Categoria(nome="Bebidas"))
    suco = uow.produtos.salvar(Produto(nome="Suco", preco=Decimal("7.00"), categoria_id=bebidas.id))
    uow.commit()
    dialogo = PedidoBalcaoDialog(cardapio.listar_produtos_para_lancamento(), comandas)
    try:
        assert set(dialogo.botoes_de_produto) == {produto.id, suco.id}
        dialogo.botoes_de_categoria["Bebidas"].click()
        assert set(dialogo.botoes_de_produto) == {suco.id}
    finally:
        dialogo.deleteLater()


def test_motivo_pronto_preenche_o_campo(qapp):
    dialogo = CancelamentoDialog("Cancelar pedido 001")
    try:
        dialogo.botoes_de_motivo[0].click()
        motivo, _ = dialogo.resultado()
        assert motivo == "Cliente desistiu"
    finally:
        dialogo.deleteLater()
