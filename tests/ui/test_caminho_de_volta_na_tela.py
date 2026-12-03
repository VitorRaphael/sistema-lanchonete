"""A janela reagindo ao pedido que chegou do celular — V2 Fase 2.

Aqui se fecha o circuito: a `PonteDoServidor` entrega o sinal, e a
`MainWindow` decide **o que** recarregar. A regra que estes testes trancam é a
da economia — só a página visível recarrega, e a tela de detalhe só quando o
pedido é da conta que ela está mostrando. Recarregar a mesa errada tiraria a
seleção e o rolamento de quem está trabalhando nela.
"""

from __future__ import annotations

import pytest

from sistema_lanchonete.ui.main_window import MainWindow
from sistema_lanchonete.ui.ponte_do_servidor import PonteDoServidor


@pytest.fixture
def ponte():
    return PonteDoServidor()


@pytest.fixture
def janela(
    qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios, ponte
):
    return MainWindow(
        auth,
        comandas,
        cardapio,
        caixas_service,
        pagamentos,
        impressao,
        funcionarios,
        ponte_do_servidor=ponte,
    )


@pytest.fixture
def recargas(janela, monkeypatch):
    """Conta as recargas de cada uma das duas telas que podem reagir."""
    contagem = {"mesas": 0, "detalhe": 0}
    monkeypatch.setattr(
        janela._mesas_view, "carregar_mesas", lambda: contagem.__setitem__("mesas", contagem["mesas"] + 1)
    )
    monkeypatch.setattr(
        janela._mesa_detalhe_view,
        "atualizar",
        lambda: contagem.__setitem__("detalhe", contagem["detalhe"] + 1),
    )
    return contagem


def test_pedido_do_celular_recarrega_a_grade_de_mesas(janela, ponte, recargas, qapp):
    janela._mostrar_pagina(janela._mesas_view)

    ponte.pedido_recebido.emit(41)
    qapp.processEvents()

    assert recargas["mesas"] == 1


def test_pagina_que_nao_esta_visivel_nao_recarrega(janela, ponte, recargas, qapp):
    """Navegar já recarrega a tela de destino: marcar pendência aqui seria uma
    segunda verdade sobre a mesma recarga."""
    janela._mostrar_pagina(janela._configuracoes_view)

    ponte.pedido_recebido.emit(41)
    qapp.processEvents()

    assert recargas == {"mesas": 0, "detalhe": 0}


def test_a_tela_da_mesa_atualiza_quando_o_pedido_e_dela(janela, ponte, recargas, qapp):
    janela._mesa_detalhe_view._comanda_id = 41
    janela._mostrar_pagina(janela._mesa_detalhe_view)

    ponte.pedido_recebido.emit(41)
    qapp.processEvents()

    assert recargas["detalhe"] == 1


def test_a_tela_da_mesa_ignora_pedido_de_outra_conta(janela, ponte, recargas, qapp):
    """O garçom do PDV está mexendo na mesa 3; o pedido que chegou é da 12."""
    janela._mesa_detalhe_view._comanda_id = 3
    janela._mostrar_pagina(janela._mesa_detalhe_view)

    ponte.pedido_recebido.emit(12)
    qapp.processEvents()

    assert recargas == {"mesas": 0, "detalhe": 0}


def test_sem_ponte_a_janela_monta_igual(
    qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios
):
    """O servidor pode não ter subido — e aí não há celular para avisar.
    A janela não pode depender disso para existir."""
    janela = MainWindow(
        auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios
    )

    assert janela._paginas.count() > 0


def test_gravacao_pendente_segura_a_recarga(janela, ponte, recargas, qapp, uow, mesa):
    """Com a Session no meio de um gesto, a tela fica como está — ver
    `UnitOfWork.renovar_leitura`. Recarregar leria dado velho e daria a
    impressão de que o pedido do celular sumiu.
    """
    janela._mostrar_pagina(janela._mesas_view)
    mesa.numero = 999  # sujeira pendente, sem commit

    ponte.pedido_recebido.emit(41)
    qapp.processEvents()

    assert recargas["mesas"] == 0
