"""vitrine do totem, adicionais por subcategoria e item pai na comanda

Revision ID: b3f8e1d6c2a7
Revises: a1d7f3c9e2b4
Create Date: 2026-11-26 16:00:00.000000

Reestruturação do cardápio do totem (plano em
`docs/app-totem/vitrine-do-totem.md`, contrato em
`docs/app-totem/contrato-da-api-totem.md` §Vitrine e adicionais).

Esquema:

* quatro tabelas novas da vitrine (ver `domain/vitrine.py`);
* `itens_comanda.item_pai_id`, o adicional pendurado no item.

Dados: a vitrine nasce **já montada** com o arranjo aprovado pelo Vitor em
2026-11-26, para que o `.exe` novo chegue na loja e o totem já abra arrumado,
sem ninguém configurar nada. Como toda migração de dados deste projeto, casa
por NOME e não por id (os ids da loja não precisam bater com os do notebook):
subcategoria ou produto que não existir com aquele nome é pulado, e seção que
ficar vazia não é criada. Se a vitrine já tiver alguma seção (alguém configurou
à mão), nada é semeado.

A semente roda DEPOIS da `a1d7f3c9e2b4`, então usa os nomes já corrigidos
("Batatas Malucas", "Adicional - Bacon"...).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b3f8e1d6c2a7"
down_revision: Union[str, Sequence[str], None] = "a1d7f3c9e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (nome da seção, [(categoria, subcategoria), ...]) na ordem de exibição.
SECOES: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Combos", (("Lanches", "Combos e Promoções"),)),
    (
        "Lanches",
        (
            ("Lanches", "Podrão"),
            ("Lanches", "Podrão Picanha"),
            ("Lanches", "Podrão Frango"),
            ("Lanches", "Artesanais"),
            ("Lanches", "Smashs"),
            ("Lanches", "Cachorro Quente"),
        ),
    ),
    ("Batatas e Porções", (("Lanches", "Porções"), ("Lanches", "Batatas Malucas"))),
    (
        "Churrasco",
        (
            ("Churrasco", "Jantinhas"),
            ("Churrasco", "Espetos"),
            ("Churrasco", "Tábuas na Brasa"),
            ("Churrasco", "Pratos Compartilhados"),
            ("Churrasco", "Acompanhamentos"),
            ("Churrasco", "Guarnições Extras"),
        ),
    ),
    (
        "Bebidas",
        (
            ("Bebidas", "Refrigerantes"),
            ("Bebidas", "Sucos e Vitaminas"),
            ("Bebidas", "Refrescos"),
            ("Bebidas", "Alcoólicos"),
            ("Bebidas", "Drinks"),
            ("Bebidas", "Doses"),
        ),
    ),
    ("Sobremesas", (("Sobremesas", "Açaí"), ("Sobremesas", "Milk-Shake"))),
    ("Doces", (("Caixa", "Doces"),)),
)

# Tabela aprovada pelo Vitor (2026-11-26). "Grá File" é a carne dos Podrões.
_PODRAO = ("Adicional - Grá File", "Adicional - Ovo Extra", "Adicional - Cheddar", "Adicional - Bacon")
_BATATA = (
    "Adicional - Bacon",
    "Adicional - Calabresa",
    "Adicional - Requeijão",
    "Adicional - Frango",
    "Adicional - Cheddar",
)
ADICIONAIS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "Lanches",
        "Artesanais",
        ("Adicional - Carne Artesanal", "Adicional - Ovo Extra", "Adicional - Cheddar Cremoso", "Adicional - Bacon"),
    ),
    (
        "Lanches",
        "Smashs",
        ("Adicional - Carne Smash", "Adicional - Ovo Extra", "Adicional - Cheddar Cremoso", "Adicional - Bacon"),
    ),
    ("Lanches", "Podrão", _PODRAO),
    ("Lanches", "Podrão Picanha", _PODRAO),
    ("Lanches", "Podrão Frango", _PODRAO),
    ("Lanches", "Cachorro Quente", _PODRAO),
    ("Lanches", "Porções", _BATATA),
    ("Lanches", "Batatas Malucas", _BATATA),
    (
        "Sobremesas",
        "Açaí",
        ("Adicional - Banana", "Adicional - Creme de Avelã", "Adicional - Manga", "Adicional - Morango"),
    ),
)

# A tela "Quer uma bebida?": aparece só se o pedido não tiver nada de Bebidas.
SUGESTOES: tuple[str, ...] = ("Coca Cola Lata", "Guaraná Lata", "Coca KS", "Guaracamp")


def upgrade() -> None:
    op.create_table(
        "vitrine_secoes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(40), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "vitrine_secao_subcategorias",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "secao_id",
            sa.Integer(),
            sa.ForeignKey("vitrine_secoes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subcategoria_id",
            sa.Integer(),
            sa.ForeignKey("subcategorias.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_vitrine_secao_subcategorias_secao_id", "vitrine_secao_subcategorias", ["secao_id"])
    op.create_table(
        "adicionais_da_subcategoria",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "subcategoria_id",
            sa.Integer(),
            sa.ForeignKey("subcategorias.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "produto_id",
            sa.Integer(),
            sa.ForeignKey("produtos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("subcategoria_id", "produto_id", name="uq_adicional_por_subcategoria"),
    )
    op.create_index(
        "ix_adicionais_da_subcategoria_subcategoria_id", "adicionais_da_subcategoria", ["subcategoria_id"]
    )
    op.create_index("ix_adicionais_da_subcategoria_produto_id", "adicionais_da_subcategoria", ["produto_id"])
    op.create_table(
        "vitrine_sugestoes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "produto_id",
            sa.Integer(),
            sa.ForeignKey("produtos.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
    )

    # Coluna simples, sem FK no banco: o SQLite não acrescenta restrição a uma
    # tabela existente sem recriá-la, e recriar `itens_comanda` esbarra nas FKs
    # (ver o cabeçalho de `f8d1a6c40b27`, que fez o mesmo com
    # `produtos.subcategoria_id`). Quem garante o vínculo é o service, que só
    # grava `item_pai_id` com o id do item que acabou de criar na mesma
    # transação.
    op.add_column("itens_comanda", sa.Column("item_pai_id", sa.Integer(), nullable=True))
    op.create_index("ix_itens_comanda_item_pai_id", "itens_comanda", ["item_pai_id"])

    _semear()


def _id_da_subcategoria(conexao, categoria: str, subcategoria: str) -> int | None:
    return conexao.execute(
        sa.text(
            "SELECT s.id FROM subcategorias s JOIN categorias c ON c.id = s.categoria_id "
            "WHERE c.nome = :c AND s.nome = :s AND c.arquivado = 0"
        ),
        {"c": categoria, "s": subcategoria},
    ).scalar()


def _id_do_produto(conexao, nome: str) -> int | None:
    # Só produto que não foi excluído: o cardápio tem homônimos arquivados
    # ("Coca KS" velho, guardado só por histórico de combo).
    return conexao.execute(
        sa.text("SELECT id FROM produtos WHERE nome = :n AND arquivado = 0 ORDER BY id LIMIT 1"),
        {"n": nome},
    ).scalar()


def _semear() -> None:
    conexao = op.get_bind()
    if conexao.execute(sa.text("SELECT COUNT(*) FROM vitrine_secoes")).scalar():
        return

    ordem_secao = 0
    for nome, subcategorias in SECOES:
        ids = [i for i in (_id_da_subcategoria(conexao, c, s) for c, s in subcategorias) if i is not None]
        if not ids:
            continue
        ordem_secao += 1
        secao_id = conexao.execute(
            sa.text("INSERT INTO vitrine_secoes (nome, ordem, ativo) VALUES (:n, :o, 1) RETURNING id"),
            {"n": nome, "o": ordem_secao},
        ).scalar()
        for ordem, subcategoria_id in enumerate(ids, start=1):
            conexao.execute(
                sa.text(
                    "INSERT INTO vitrine_secao_subcategorias (secao_id, subcategoria_id, ordem) "
                    "VALUES (:sec, :sub, :o)"
                ),
                {"sec": secao_id, "sub": subcategoria_id, "o": ordem},
            )

    for categoria, subcategoria, adicionais in ADICIONAIS:
        subcategoria_id = _id_da_subcategoria(conexao, categoria, subcategoria)
        if subcategoria_id is None:
            continue
        for ordem, nome in enumerate(adicionais, start=1):
            produto_id = _id_do_produto(conexao, nome)
            if produto_id is None:
                continue
            conexao.execute(
                sa.text(
                    "INSERT INTO adicionais_da_subcategoria (subcategoria_id, produto_id, ordem) "
                    "VALUES (:sub, :p, :o)"
                ),
                {"sub": subcategoria_id, "p": produto_id, "o": ordem},
            )

    for ordem, nome in enumerate(SUGESTOES, start=1):
        produto_id = _id_do_produto(conexao, nome)
        if produto_id is not None:
            conexao.execute(
                sa.text("INSERT INTO vitrine_sugestoes (produto_id, ordem) VALUES (:p, :o)"),
                {"p": produto_id, "o": ordem},
            )


def downgrade() -> None:
    op.drop_index("ix_itens_comanda_item_pai_id", table_name="itens_comanda")
    op.execute("ALTER TABLE itens_comanda DROP COLUMN item_pai_id")
    op.drop_table("vitrine_sugestoes")
    op.drop_index("ix_adicionais_da_subcategoria_produto_id", table_name="adicionais_da_subcategoria")
    op.drop_index("ix_adicionais_da_subcategoria_subcategoria_id", table_name="adicionais_da_subcategoria")
    op.drop_table("adicionais_da_subcategoria")
    op.drop_index("ix_vitrine_secao_subcategorias_secao_id", table_name="vitrine_secao_subcategorias")
    op.drop_table("vitrine_secao_subcategorias")
    op.drop_table("vitrine_secoes")
