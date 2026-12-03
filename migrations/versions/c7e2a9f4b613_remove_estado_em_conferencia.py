"""remove o estado EM_CONFERENCIA da comanda

Revision ID: c7e2a9f4b613
Revises: b8c4e1a92d05
Create Date: 2026-11-24 18:00:00.000000

Decisão do Vitor (redesenho das telas de Mesas e da Comanda): a mesa deixa de ter
o estado "fechando". "Gerar conta" só imprime a pré-conta e pode ser repetido;
"Fechar mesa" abre o recebimento e a comanda vai direto de `ABERTA` para
`FECHADA` quando o restante chega a zero.

Comanda que estiver em `EM_CONFERENCIA` no banco volta para `ABERTA` — os itens
e os pagamentos já recebidos ficam intactos, só some a marca de "pré-conta já
emitida". A coluna `em_conferencia_em` perde a razão de existir e sai, no mesmo
molde da remoção do desconto (`b8c4e1a92d05`).

O `DROP COLUMN` do SQLite (3.35+) é o mesmo caminho das migrações anteriores. O
valor `EM_CONFERENCIA` sai do enum Python; no banco o `status` é texto, então não
há tipo a recriar.
"""

from typing import Sequence, Union
import sqlite3

from alembic import context, op
import sqlalchemy as sa

revision: str = "c7e2a9f4b613"
down_revision: Union[str, Sequence[str], None] = "b8c4e1a92d05"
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
    op.execute("UPDATE comandas SET status = 'ABERTA' WHERE status = 'EM_CONFERENCIA'")
    if "em_conferencia_em" in _colunas_existentes("comandas"):
        op.execute("ALTER TABLE comandas DROP COLUMN em_conferencia_em")


def downgrade() -> None:
    # O estado não volta sozinho: as comandas que estavam em conferência já
    # foram para `ABERTA` e continuam lá. Só a coluna é devolvida, vazia.
    _abrir_transacao()
    if "em_conferencia_em" not in _colunas_existentes("comandas"):
        op.add_column("comandas", sa.Column("em_conferencia_em", sa.DateTime(), nullable=True))
