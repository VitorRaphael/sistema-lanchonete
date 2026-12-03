"""Venda sem mesa tem uma porta só: "+ Pedido Balcão".

Até 2026-09-22 o cabeçalho de Mesas tinha dois botões ("Balcão" e
"+ Nova comanda") ligados ao mesmo `_abrir_balcao`. Dois nomes para uma ação
só fazem o operador parar e pensar qual é o certo — e no balcão não há tempo
para isso.
"""

from __future__ import annotations

from PySide6.QtWidgets import QPushButton

from sistema_lanchonete.ui.views.mesas_view import MesasView


def test_cabecalho_tem_so_o_botao_pedido_balcao(qapp, comandas):
    view = MesasView(comandas)
    textos = [b.text() for b in view.findChildren(QPushButton)]

    assert "+  Pedido Balcão" in textos
    assert "Balcão" not in textos
    assert "+  Nova comanda" not in textos
    assert view._botao_pedido_balcao.property("variante") == "primario"


def test_pedido_balcao_abre_comanda_sem_mesa(qapp, comandas, gerente, caixa_aberto):
    view = MesasView(comandas)
    abertas = []
    view.comanda_aberta.connect(abertas.append)

    view._botao_pedido_balcao.click()

    assert len(abertas) == 1
    assert abertas[0].mesa_id is None


def test_mesa_detalhe_totem_nao_pago_desliga_envio_e_sai_sem_pergunta(
    qapp, uow, comandas, cardapio, impressao, pagamentos, gerente, caixa_aberto
):
    """F2a: comanda TOTEM não paga mostra 'Aguardando pagamento', desliga envio/atalhos e sai sem pergunta."""
    import uuid
    from decimal import Decimal

    from sistema_lanchonete.domain.categoria import Categoria
    from sistema_lanchonete.domain.produto import Produto
    from sistema_lanchonete.services.comanda_service import ItemParaLancar
    from sistema_lanchonete.ui.views.mesa_detalhe_view import MesaDetalheView

    cat = uow.categorias.salvar(Categoria(nome="Lanches", ativo=True))
    prod = uow.produtos.salvar(
        Produto(nome="X-Burger", preco=Decimal("20.00"), categoria_id=cat.id, ativo=True)
    )
    uow.commit()

    criado = comandas.criar_pedido_totem([ItemParaLancar(prod.id, 1)], str(uuid.uuid4()))

    tela = MesaDetalheView(comandas, cardapio, impressao, pagamentos)
    tela.carregar_comanda(criado.comanda)

    assert tela._cartao_pendentes._cabecalho.titulo.text() == "1. Aguardando pagamento"
    assert not tela._botao_enviar.isEnabled()
    assert not tela._atalho_enviar_f5.isEnabled()
    assert not tela._atalho_enviar_ctrl_enter.isEnabled()
    assert tela.possui_itens_pendentes() is False
    saiu: list[bool] = []
    tela.tentar_sair(lambda: saiu.append(True))
    assert saiu == [True]
