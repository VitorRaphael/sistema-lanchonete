"""A travessia de thread: do servidor HTTP para a janela do PDV.

Este é o lado de lá da cerca — o único lugar do projeto que conhece as duas
coisas, o `Callable` cru que `api/avisos.py` define e o sinal do Qt que as
telas escutam. `api/` continua sem importar Qt, e `ui/` continua sem saber que
existe FastAPI.

**O que uma sonda mediu antes deste módulo existir** (e que é o oposto do que
se costuma dizer por aí): `emit()` chamado da thread do servidor, com o slot
num `QObject` da thread da janela, **já** entrega na thread certa. A
`AutoConnection` do Qt não decide pela afinidade do emissor — ela compara a
thread que está emitindo com a do **receptor**, e enfileira quando diferem. O
mesmo vale para um `lambda`, que o PySide6 amarra ao contexto do emissor.
Nenhum widget seria tocado de fora da thread do Qt por um `emit` cru.

**Então por que a ponte existe.** Por uma razão medida e duas de desenho:

1. **Ela junta rajada.** Quatro garçons mandando pedido na mesma mesa viram UMA
   recarga da grade, não quatro. Recarregar o salão custa dezenas de
   milissegundos de consulta e repintura numa máquina fraca, e numa noite cheia
   esse é o ganho que se sente.
2. **A travessia fica num lugar só, dito em voz alta.** A garantia "o slot roda
   na thread da janela" deixa de depender de ninguém nunca conectar com
   `Qt.DirectConnection` lá na frente: aqui ela é explícita, e há teste medindo.
3. **`notificar` é um `Callable` comum.** É o que o servidor guarda, sem
   precisar de nada do Qt para ser chamado nem para ser testado.

`QMetaObject.invokeMethod` com `QueuedConnection` não chama nada — posta um
evento na fila da thread DONA do objeto, e o `emit` acontece lá. O
`comanda_id` não viaja pelo `invokeMethod` (que pediria tipo declarado e
conversão do PySide6): ele fica num `set` sob `Lock`, que é justamente o que
faz a rajada virar uma entrega só.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QMetaObject, QObject, Qt, Signal, Slot


class PonteDoServidor(QObject):
    """Recebe aviso de qualquer thread e o entrega como sinal na thread do Qt.

    Uso: `ponte.notificar` é o que vai para `api/servidor.subir`, e
    `ponte.pedido_recebido` é o que a `MainWindow` conecta.
    """

    # O `comanda_id` que mudou. Emitido SEMPRE na thread da janela.
    pedido_recebido = Signal(int)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pendentes: set[int] = set()
        self._tranca = threading.Lock()

    def notificar(self, comanda_id: int) -> None:
        """Chamável de **qualquer** thread. Não toca em widget e não bloqueia.

        Ver o cabeçalho: o que acontece aqui é enfileirar e postar um recado.
        Quem emite o sinal é `_entregar`, já do outro lado.
        """
        with self._tranca:
            self._pendentes.add(comanda_id)
        QMetaObject.invokeMethod(self, "_entregar", Qt.ConnectionType.QueuedConnection)

    @Slot()
    def _entregar(self) -> None:
        """Roda na thread do Qt. Esvazia a fila e emite um sinal por comanda.

        A fila é esvaziada sob a tranca e emitida fora dela: um slot que
        demore (recarregar o salão inteiro) não pode segurar a thread do
        servidor no `notificar` da requisição seguinte.
        """
        with self._tranca:
            comandas = sorted(self._pendentes)
            self._pendentes.clear()
        for comanda_id in comandas:
            self.pedido_recebido.emit(comanda_id)
