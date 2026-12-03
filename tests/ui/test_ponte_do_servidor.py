"""A travessia de thread do caminho de volta — V2 Fase 2.

O que estes testes trancam é a garantia que a `PonteDoServidor` dá: aviso vindo
de qualquer thread vira sinal **na thread da janela**, e rajada na mesma
comanda vira **uma** entrega.

Um registro para quem vier depois: `test_o_sinal_chega_na_thread_do_qt` e
`test_nada_chega_antes_de_o_laco_de_eventos_rodar` continuam passando se a
ponte for trocada por um `emit()` cru — uma sonda mediu que a `AutoConnection`
do Qt já enfileira nesse caso, porque ela compara a thread emissora com a do
**receptor** (ver o cabeçalho de `ui/ponte_do_servidor.py`). Eles estão aqui
como garantia declarada, não como cerca contra regressão.

Quem bota a ponte à prova de verdade é
`test_avisos_repetidos_da_mesma_comanda_viram_uma_entrega`: esse reprova o
`emit` cru, e é a razão medida de o módulo existir.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QThread

from sistema_lanchonete.ui.ponte_do_servidor import PonteDoServidor


def _avisar_de_outra_thread(ponte: PonteDoServidor, *comandas: int) -> None:
    """Chama `notificar` de uma thread que não é a do Qt, e espera ela acabar."""
    thread = threading.Thread(target=lambda: [ponte.notificar(c) for c in comandas])
    thread.start()
    thread.join()


def test_o_sinal_chega_na_thread_do_qt(qapp):
    """A razão de ser do módulo."""
    ponte = PonteDoServidor()
    threads_de_chegada = []
    ponte.pedido_recebido.connect(lambda _id: threads_de_chegada.append(QThread.currentThread()))

    _avisar_de_outra_thread(ponte, 7)
    qapp.processEvents()

    assert threads_de_chegada == [QThread.currentThread()]


def test_entrega_o_id_da_comanda(qapp):
    ponte = PonteDoServidor()
    recebidos = []
    ponte.pedido_recebido.connect(recebidos.append)

    _avisar_de_outra_thread(ponte, 41)
    qapp.processEvents()

    assert recebidos == [41]


def test_nada_chega_antes_de_o_laco_de_eventos_rodar(qapp):
    """`notificar` não pode executar slot nenhum na thread de quem chamou."""
    ponte = PonteDoServidor()
    recebidos = []
    ponte.pedido_recebido.connect(recebidos.append)

    _avisar_de_outra_thread(ponte, 41)

    assert recebidos == []


def test_avisos_repetidos_da_mesma_comanda_viram_uma_entrega(qapp):
    """Quatro garçons mandando pedido na mesma mesa são UMA recarga de tela.

    É o ganho que a fila própria dá de graça (e que um `Q_ARG` não daria):
    numa noite cheia, a tela não repinta uma vez por requisição.
    """
    ponte = PonteDoServidor()
    recebidos = []
    ponte.pedido_recebido.connect(recebidos.append)

    _avisar_de_outra_thread(ponte, 41, 41, 41, 41)
    qapp.processEvents()

    assert recebidos == [41]


def test_comandas_diferentes_chegam_todas(qapp):
    """Coalescer é por comanda, não por rajada: duas mesas são duas mudanças."""
    ponte = PonteDoServidor()
    recebidos = []
    ponte.pedido_recebido.connect(recebidos.append)

    _avisar_de_outra_thread(ponte, 12, 41)
    qapp.processEvents()

    assert sorted(recebidos) == [12, 41]


def test_a_fila_esvazia_entre_uma_entrega_e_a_seguinte(qapp):
    """Sem isto a mesma comanda seria reentregue para sempre."""
    ponte = PonteDoServidor()
    recebidos = []
    ponte.pedido_recebido.connect(recebidos.append)

    _avisar_de_outra_thread(ponte, 41)
    qapp.processEvents()
    qapp.processEvents()

    assert recebidos == [41]


def test_slot_demorado_nao_segura_a_thread_do_servidor(qapp):
    """A tranca é solta ANTES de emitir: recarregar o salão é lento, e a
    requisição seguinte do celular não pode esperar por uma repintura."""
    ponte = PonteDoServidor()
    conseguiu_notificar = threading.Event()

    def slot_demorado(_comanda_id):
        # De dentro do slot, com o sinal em curso, outra thread precisa
        # conseguir enfileirar o próximo aviso.
        _avisar_de_outra_thread(ponte, 99)
        conseguiu_notificar.set()

    ponte.pedido_recebido.connect(slot_demorado)
    _avisar_de_outra_thread(ponte, 41)
    qapp.processEvents()

    assert conseguiu_notificar.is_set()
