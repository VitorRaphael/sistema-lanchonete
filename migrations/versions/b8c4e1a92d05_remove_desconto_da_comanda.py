"""remove valor_desconto da comanda

Revision ID: b8c4e1a92d05
Revises: f3c8d2a1b904
Create Date: 2026-11-22 16:00:00.000000

Decisão do Vitor (Fase B / B3): o desconto da comanda sai do sistema e do banco,
seguindo o precedente da remoção da taxa de serviço (`c5d9e17a24b8`).
"""

from typing import Sequence, Union
import sqlite3

from alembic import context, op
import sqlalchemy as sa

revision: str = "b8c4e1a92d05"
down_revision: Union[str, Sequence[str], None] = "f3c8d2a1b904"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _colunas_existentes(tabela: str) -> set[str]:
    inspetor = sa.inspect(op.get_bind())
    return {coluna["name"] for coluna in inspetor.get_columns(tabela)}


def _abrir_transacao() -> None:
    if context.is_offline_mode():  # pragma: no cover
        return
    conexao = op.get_bind()
    dbapi = conexao.connection.dbapi_connection
    if isinstance(dbapi, sqlite3.Connection) and not dbapi.in_transaction:
        conexao.exec_driver_sql("BEGIN")


def upgrade() -> None:
    _abrir_transacao()
    if "valor_desconto" in _colunas_existentes("comandas"):
        op.execute("ALTER TABLE comandas DROP COLUMN valor_desconto")


def downgrade() -> None:
    _abrir_transacao()
    if "valor_desconto" not in _colunas_existentes("comandas"):
        op.add_column(
            "comandas",
            sa.Column(
                "valor_desconto",
                sa.Numeric(10, 2),
                nullable=False,
                server_default=sa.text("0"),
            ),
        )
