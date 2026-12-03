"""fila do espelho da nuvem

Revision ID: b3e9d5c17a42
Revises: a9c4e2f7b1d8
Create Date: 2026-09-25 00:00:00.000000

V2 Fase 3. Cria `fila_nuvem_pendente`, onde espera o que já terminou no caixa e
ainda não subiu para o Firestore.

A tabela existe porque o envio não pode acontecer no caminho da venda: um
`POST` dentro do pagamento faria o Wi-Fi ruim virar venda lenta e o Wi-Fi caído
virar venda que falha — o oposto da regra que não cai do Projeto Turing. A
venda grava no SQLite, que é a fonte da verdade, e uma linha aqui diz que ela
ainda precisa subir.

A chave única `(tipo, entidade_id)` é a idempotência do espelho: é o banco, e
não um `if` em Python, que recusa enfileirar a mesma venda duas vezes — mesmo
com duas varreduras correndo juntas. A linha não é apagada quando sobe, ganha
`enviado_em`; apagá-la faria a varredura seguinte reenfileirar a mesma venda,
para sempre. Ver a docstring de `domain/fila_nuvem.py`.

Sem `ForeignKey` para `comandas` ou `caixas`, de propósito: a limpeza de vendas
antigas apagaria a linha junto com a venda que ela ainda precisa subir, e o
documento guardado aqui já é autossuficiente.

Os índices são os três caminhos de leitura reais: `enviado_em` (o worker pede
os pendentes a cada ciclo), `criado_em` (ordem de chegada) e `tipo` (a
varredura pergunta por tipo).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'b3e9d5c17a42'
down_revision: Union[str, Sequence[str], None] = 'a9c4e2f7b1d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fila_nuvem_pendente",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("entidade_id", sa.Integer(), nullable=False),
        sa.Column("documento", sa.Text(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.Column("enviado_em", sa.DateTime(), nullable=True),
        sa.Column("tentativas", sa.Integer(), nullable=False),
        sa.Column("proxima_tentativa_em", sa.DateTime(), nullable=True),
        sa.Column("ultimo_erro", sa.String(length=400), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tipo", "entidade_id", name="uq_fila_nuvem_tipo_entidade"),
    )
    op.create_index("ix_fila_nuvem_pendente_tipo", "fila_nuvem_pendente", ["tipo"])
    op.create_index("ix_fila_nuvem_pendente_criado_em", "fila_nuvem_pendente", ["criado_em"])
    op.create_index("ix_fila_nuvem_pendente_enviado_em", "fila_nuvem_pendente", ["enviado_em"])


def downgrade() -> None:
    op.drop_index("ix_fila_nuvem_pendente_enviado_em", table_name="fila_nuvem_pendente")
    op.drop_index("ix_fila_nuvem_pendente_criado_em", table_name="fila_nuvem_pendente")
    op.drop_index("ix_fila_nuvem_pendente_tipo", table_name="fila_nuvem_pendente")
    op.drop_table("fila_nuvem_pendente")
