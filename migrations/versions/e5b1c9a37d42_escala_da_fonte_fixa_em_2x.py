"""escala da fonte das impressoras volta para 2x e sai do cadastro

Revision ID: e5b1c9a37d42
Revises: c7e2a9f4b613
Create Date: 2026-11-26 07:00:00.000000

Decisão do Vitor (2026-11-26): o "Tamanho da fonte" (2x, 3x, 4x) saiu da tela
de Impressoras, porque nunca funcionou direito no papel — em 3x e 4x o corpo
inteiro do cupom subia junto, e as linhas quebravam. O que ganhou destaque no
lugar dele foi a tabela de itens, na fonte cheia (`BlocoTexto.fonte_cheia`).

Sem o seletor, uma impressora gravada em 3x ou 4x ficaria presa nesse tamanho
para sempre. Esta migração devolve todas ao 2x de fábrica. A coluna
`escala_fonte` continua no banco: o driver ainda a lê, e tirá-la mexeria no
cupom de diagnóstico de fonte e na fila de contingência sem ganho nenhum.

A volta não restaura o valor antigo (ele não foi guardado em lugar nenhum): o
downgrade não faz nada, e 2x é um valor válido na revisão anterior.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "e5b1c9a37d42"
down_revision: Union[str, Sequence[str], None] = "c7e2a9f4b613"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE impressoras SET escala_fonte = 2 WHERE escala_fonte IS NOT 2"))


def downgrade() -> None:
    pass
