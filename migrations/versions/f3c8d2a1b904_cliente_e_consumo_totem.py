"""nome_cliente e tipo_consumo na comanda para pedidos do totem

Revision ID: f3c8d2a1b904
Revises: e9a1c3f5b208
Create Date: 2026-11-20 00:00:00.000000

Adiciona `nome_cliente` (até 40 chars) e `tipo_consumo` (`"LOCAL"` | `"VIAGEM"` | NULL)
na tabela `comandas` com ADD COLUMN direto (sem rebuild de tabela) para impressão na
via do cliente, cozinha e recibo.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f3c8d2a1b904"
down_revision: Union[str, Sequence[str], None] = "e9a1c3f5b208"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("comandas", sa.Column("nome_cliente", sa.String(length=40), nullable=True))
    op.add_column("comandas", sa.Column("tipo_consumo", sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column("comandas", "tipo_consumo")
    op.drop_column("comandas", "nome_cliente")
