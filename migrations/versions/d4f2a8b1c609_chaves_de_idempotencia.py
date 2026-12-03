"""chaves de idempotência das rotas locais

Revision ID: d4f2a8b1c609
Revises: c8a5d2e91b47
Create Date: 2026-11-19 00:00:00.000000

Cria a tabela `chaves_idempotencia` para impedir pedidos e pagamentos
duplicados quando o app reenvia uma requisição em Wi-Fi instável. A unicidade
fica garantida no banco pela restrição UNIQUE em `chave`.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4f2a8b1c609"
down_revision: Union[str, Sequence[str], None] = "c8a5d2e91b47"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "chaves_idempotencia",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chave", sa.String(length=36), nullable=False),
        sa.Column("escopo", sa.String(length=20), nullable=False),
        sa.Column("comanda_id", sa.Integer(), nullable=False),
        sa.Column("pagamento_id", sa.Integer(), nullable=True),
        sa.Column("criada_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["comanda_id"], ["comandas.id"]),
        sa.ForeignKeyConstraint(["pagamento_id"], ["pagamentos.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chave", name="uq_chaves_idempotencia_chave"),
    )
    op.create_index(
        "ix_chaves_idempotencia_comanda_id", "chaves_idempotencia", ["comanda_id"]
    )
    op.create_index(
        "ix_chaves_idempotencia_pagamento_id", "chaves_idempotencia", ["pagamento_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_chaves_idempotencia_pagamento_id", table_name="chaves_idempotencia")
    op.drop_index("ix_chaves_idempotencia_comanda_id", table_name="chaves_idempotencia")
    op.drop_table("chaves_idempotencia")
