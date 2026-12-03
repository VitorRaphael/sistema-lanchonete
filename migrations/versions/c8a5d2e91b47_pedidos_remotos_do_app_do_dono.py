"""pedidos remotos do app do dono

Revision ID: c8a5d2e91b47
Revises: e7c3b5a90d14
Create Date: 2026-10-31 00:00:00.000000

V2 Fase 4, etapa 2 da quitação de consumo pelo celular. Cria `pedidos_remotos`,
o registro dos pedidos que o app do dono mandou e o PDV já tratou.

É a idempotência do fluxo: o id do documento na nuvem é a chave primária, então é
o banco que recusa tratar o mesmo pedido duas vezes (internet que cai entre
aplicar e responder, PDV que fecha no meio, dono que toca duas vezes). O resultado
fica guardado para a resposta poder ser reenviada igual, sem reavaliar um pedido
que já mudou o saldo. Ver a docstring de `domain/pedido_remoto.py`.

Só cria tabela nova: nenhum dado existente é tocado.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'c8a5d2e91b47'
down_revision: Union[str, Sequence[str], None] = 'e7c3b5a90d14'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pedidos_remotos",
        sa.Column("id", sa.String(length=80), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("motivo", sa.String(length=300), nullable=True),
        sa.Column("funcionario_id", sa.Integer(), nullable=True),
        sa.Column("valor", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("saldo_depois", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("quitacao_id", sa.Integer(), nullable=True),
        sa.Column("processado_em", sa.DateTime(), nullable=False),
        sa.Column("respondido_em", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_pedidos_remotos_respondido_em", "pedidos_remotos", ["respondido_em"])


def downgrade() -> None:
    op.drop_index("ix_pedidos_remotos_respondido_em", table_name="pedidos_remotos")
    op.drop_table("pedidos_remotos")
