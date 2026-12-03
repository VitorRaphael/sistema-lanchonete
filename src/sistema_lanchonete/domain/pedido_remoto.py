"""O registro de um pedido que o app do dono mandou e o PDV já tratou.

Esta tabela é a **idempotência** da quitação pelo celular. O pedido nasce na
nuvem (`restaurantes/{id}/pedidos/{id}`), o PDV o lê, aplica e responde no
próprio documento — e qualquer um desses passos pode ser interrompido: a internet
cai entre aplicar e responder, o PDV fecha no meio do ciclo, o dono toca duas
vezes. Sem um registro local, o mesmo pedido seria lido de novo e a dívida
quitada duas vezes. Aqui o id do documento é a chave primária: o **banco** recusa
tratar o mesmo pedido duas vezes, e não um `if` em Python.

Guarda também o resultado (APLICADO ou RECUSADO, o motivo, o saldo que ficou), e
não só "visto": se a resposta na nuvem falhar, o ciclo seguinte reenvia o MESMO
resultado, em vez de reavaliar um pedido que já mudou o saldo — reavaliar daria
"recusado: passa do saldo" para uma quitação que foi aplicada.

Sem `ForeignKey` para funcionários ou quitações, de propósito: a limpeza de
dados antigos não pode apagar o rastro de um pedido que ainda precisa ser
respondido, e o registro é autossuficiente.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from sistema_lanchonete.repository.base import Base

APLICADO = "APLICADO"
RECUSADO = "RECUSADO"


class PedidoRemoto(Base):
    __tablename__ = "pedidos_remotos"

    # O id do documento na nuvem (o app gera um id único por pedido).
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    # Por que foi recusado (texto para o dono ler); nulo quando aplicado.
    motivo: Mapped[str | None] = mapped_column(String(300))
    funcionario_id: Mapped[int | None] = mapped_column(Integer)
    # O valor que o PDV de fato quitou (no TOTAL, o saldo da hora de aplicar).
    valor: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    saldo_depois: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    quitacao_id: Mapped[int | None] = mapped_column(Integer)

    processado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    # Nulo enquanto a resposta não chegou ao documento do pedido na nuvem.
    respondido_em: Mapped[datetime | None] = mapped_column(DateTime, index=True)
