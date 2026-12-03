"""complementos da folha do totem, produtos fora da grade e nova ordem das seções

Revision ID: c4e9a2f7d1b3
Revises: b3f8e1d6c2a7
Create Date: 2026-11-26 21:00:00.000000

Segunda rodada da vitrine, pedida pelo Vitor em 2026-11-26 (plano em
`docs/app-totem/vitrine-do-totem.md` §Segunda rodada):

* a folha do lanche vira "Turbine seu Lanche" com quatro caixas (Combos,
  Porções, Bebidas, Adicionais); jantinha, espeto, prato compartilhado e tábua
  ganham a sua (tabelas `vitrine_complemento*`);
* "Combo Fritas + Coca KS" e "Combo Fritas + Guaracamp" saem da grade de
  Combos e ficam só dentro da caixa do lanche (`vitrine_produtos_fora_da_grade`);
* seções na ordem Lanches, Churrasco, Bebidas, Combos, Sobremesas (e Batatas e
  Porções, que o Vitor não citou, por último);
* "Doces" sai do totem (`ativo = 0`), e as subcategorias de adicional ganham
  uma seção desligada, para não caírem em "Mais opções";
* o Açaí perde os adicionais: sobremesa entra direto na sacola, sem folha.

Como toda migração de dados deste projeto, casa por NOME: o que não existir
com aquele nome é pulado em silêncio.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c4e9a2f7d1b3"
down_revision: Union[str, Sequence[str], None] = "b3f8e1d6c2a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ORDEM_DAS_SECOES: tuple[str, ...] = (
    "Lanches",
    "Churrasco",
    "Bebidas",
    "Combos",
    "Sobremesas",
    "Batatas e Porções",
)
# A ordem da `b3f8e1d6c2a7`, para o downgrade.
ORDEM_ANTIGA: tuple[str, ...] = (
    "Combos",
    "Lanches",
    "Batatas e Porções",
    "Churrasco",
    "Bebidas",
    "Sobremesas",
    "Doces",
)
SECOES_DESLIGADAS: tuple[str, ...] = ("Doces",)

# Seção desligada que só segura subcategorias fora do totem.
SECAO_FORA_DO_TOTEM = "Fora do totem"
SUBCATEGORIAS_FORA_DO_TOTEM: tuple[tuple[str, str], ...] = (
    ("Sobremesas", "Adicionais Açaí"),
    ("Lanches", "Adicionais"),
)

ADICIONAIS_DO_ACAI: tuple[str, ...] = (
    "Adicional - Banana",
    "Adicional - Creme de Avelã",
    "Adicional - Manga",
    "Adicional - Morango",
)

FORA_DA_GRADE: tuple[str, ...] = ("Combo Fritas + Coca KS", "Combo Fritas + Guaracamp")

ADICIONAIS = "ADICIONAIS"
PRODUTOS = "PRODUTOS"

# "Todos os refrigerantes lata, Guaracamp, Água, Água com gás e H2O".
BEBIDAS_DO_LANCHE: tuple[str, ...] = (
    "Coca Cola Lata",
    "Coca Cola Lata Zero",
    "Guaraná Lata",
    "Guaraná Lata Zero",
    "Fanta Laranja Lata",
    "Fanta Uva",
    "Sprite Lata",
    "Schweppes Lata",
    "Guaracamp",
    "H2O",
    "Água Sem Gás",
    "Água Com Gás",
)
# Do acompanhamento que completa o prato ao avulso.
PORCOES_DO_ESPETO: tuple[str, ...] = (
    "Combo Simples",
    "Combo Especial",
    "Combo Executivo",
    "Batata Frita Simples",
    "Arroz",
    "Feijão",
    "Farofa",
    "Vinagrete",
)
_CAIXAS_DO_CHURRASCO = (
    ("Bebidas", PRODUTOS, ("Coca Cola 2,0L", "Coca Cola 2,0L Zero") + BEBIDAS_DO_LANCHE),
    (
        "Porções",
        PRODUTOS,
        ("Fritas Simples Grande", "Fritas Com Cheddar e Bacon", "Aipim", "Batata de 50,00", "Batata de 60,00")
        + PORCOES_DO_ESPETO,
    ),
)

# (título da folha, [(categoria, subcategoria)], [(caixa, tipo, [produtos])])
COMPLEMENTOS: tuple = (
    (
        "Turbine seu Lanche",
        (
            ("Lanches", "Podrão"),
            ("Lanches", "Podrão Picanha"),
            ("Lanches", "Podrão Frango"),
            ("Lanches", "Artesanais"),
            ("Lanches", "Smashs"),
            ("Lanches", "Cachorro Quente"),
        ),
        (
            ("Combos", PRODUTOS, FORA_DA_GRADE),
            ("Porções", PRODUTOS, ("Fritas Simples Pequena", "Fritas Simples Grande", "Fritas Com Cheddar e Bacon")),
            ("Bebidas", PRODUTOS, BEBIDAS_DO_LANCHE),
            ("Adicionais", ADICIONAIS, ()),
        ),
    ),
    ("Escolha sua bebida", (("Churrasco", "Jantinhas"),), (("Bebidas", PRODUTOS, BEBIDAS_DO_LANCHE),)),
    (
        "Turbine seu Espeto",
        (("Churrasco", "Espetos"),),
        (("Bebidas", PRODUTOS, BEBIDAS_DO_LANCHE), ("Porções", PRODUTOS, PORCOES_DO_ESPETO)),
    ),
    (
        "Turbine seu Churrasco",
        (("Churrasco", "Pratos Compartilhados"), ("Churrasco", "Tábuas na Brasa")),
        _CAIXAS_DO_CHURRASCO,
    ),
)


def upgrade() -> None:
    op.create_table(
        "vitrine_complementos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("titulo", sa.String(40), nullable=False),
    )
    op.create_table(
        "vitrine_complemento_subcategorias",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "complemento_id",
            sa.Integer(),
            sa.ForeignKey("vitrine_complementos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subcategoria_id",
            sa.Integer(),
            sa.ForeignKey("subcategorias.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
    )
    op.create_index(
        "ix_vitrine_complemento_subcategorias_complemento_id",
        "vitrine_complemento_subcategorias",
        ["complemento_id"],
    )
    op.create_table(
        "vitrine_complemento_caixas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "complemento_id",
            sa.Integer(),
            sa.ForeignKey("vitrine_complementos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("titulo", sa.String(40), nullable=False),
        sa.Column("tipo", sa.String(12), nullable=False, server_default=PRODUTOS),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_vitrine_complemento_caixas_complemento_id", "vitrine_complemento_caixas", ["complemento_id"]
    )
    op.create_table(
        "vitrine_complemento_produtos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "caixa_id",
            sa.Integer(),
            sa.ForeignKey("vitrine_complemento_caixas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "produto_id",
            sa.Integer(),
            sa.ForeignKey("produtos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ordem", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("caixa_id", "produto_id", name="uq_produto_por_caixa"),
    )
    op.create_index("ix_vitrine_complemento_produtos_caixa_id", "vitrine_complemento_produtos", ["caixa_id"])
    op.create_index(
        "ix_vitrine_complemento_produtos_produto_id", "vitrine_complemento_produtos", ["produto_id"]
    )
    op.create_table(
        "vitrine_produtos_fora_da_grade",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "produto_id",
            sa.Integer(),
            sa.ForeignKey("produtos.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
    )

    _rearrumar()


def _id_da_subcategoria(conexao, categoria: str, subcategoria: str) -> int | None:
    return conexao.execute(
        sa.text(
            "SELECT s.id FROM subcategorias s JOIN categorias c ON c.id = s.categoria_id "
            "WHERE c.nome = :c AND s.nome = :s AND c.arquivado = 0"
        ),
        {"c": categoria, "s": subcategoria},
    ).scalar()


def _id_do_produto(conexao, nome: str) -> int | None:
    return conexao.execute(
        sa.text("SELECT id FROM produtos WHERE nome = :n AND arquivado = 0 ORDER BY id LIMIT 1"),
        {"n": nome},
    ).scalar()


def _ordenar(conexao, ordem: Sequence[str]) -> None:
    for posicao, nome in enumerate(ordem, start=1):
        conexao.execute(
            sa.text("UPDATE vitrine_secoes SET ordem = :o WHERE nome = :n"), {"o": posicao, "n": nome}
        )


def _rearrumar() -> None:
    conexao = op.get_bind()

    _ordenar(conexao, ORDEM_DAS_SECOES)
    for nome in SECOES_DESLIGADAS:
        conexao.execute(sa.text("UPDATE vitrine_secoes SET ativo = 0 WHERE nome = :n"), {"n": nome})

    soltas = [
        i
        for i in (_id_da_subcategoria(conexao, c, s) for c, s in SUBCATEGORIAS_FORA_DO_TOTEM)
        if i is not None
        and not conexao.execute(
            sa.text("SELECT 1 FROM vitrine_secao_subcategorias WHERE subcategoria_id = :s"), {"s": i}
        ).scalar()
    ]
    if soltas:
        secao_id = conexao.execute(
            sa.text("INSERT INTO vitrine_secoes (nome, ordem, ativo) VALUES (:n, 99, 0) RETURNING id"),
            {"n": SECAO_FORA_DO_TOTEM},
        ).scalar()
        for ordem, subcategoria_id in enumerate(soltas, start=1):
            conexao.execute(
                sa.text(
                    "INSERT INTO vitrine_secao_subcategorias (secao_id, subcategoria_id, ordem) "
                    "VALUES (:sec, :sub, :o)"
                ),
                {"sec": secao_id, "sub": subcategoria_id, "o": ordem},
            )

    acai = _id_da_subcategoria(conexao, "Sobremesas", "Açaí")
    if acai is not None:
        conexao.execute(
            sa.text("DELETE FROM adicionais_da_subcategoria WHERE subcategoria_id = :s"), {"s": acai}
        )

    for nome in FORA_DA_GRADE:
        produto_id = _id_do_produto(conexao, nome)
        if produto_id is not None:
            conexao.execute(
                sa.text("INSERT OR IGNORE INTO vitrine_produtos_fora_da_grade (produto_id) VALUES (:p)"),
                {"p": produto_id},
            )

    for titulo, subcategorias, caixas in COMPLEMENTOS:
        ids_sub = [i for i in (_id_da_subcategoria(conexao, c, s) for c, s in subcategorias) if i is not None]
        if not ids_sub:
            continue
        complemento_id = conexao.execute(
            sa.text("INSERT INTO vitrine_complementos (titulo) VALUES (:t) RETURNING id"), {"t": titulo}
        ).scalar()
        for subcategoria_id in ids_sub:
            conexao.execute(
                sa.text(
                    "INSERT INTO vitrine_complemento_subcategorias (complemento_id, subcategoria_id) "
                    "VALUES (:c, :s)"
                ),
                {"c": complemento_id, "s": subcategoria_id},
            )
        ordem_caixa = 0
        for titulo_caixa, tipo, nomes in caixas:
            ids = [i for i in (_id_do_produto(conexao, n) for n in nomes) if i is not None]
            if tipo == PRODUTOS and not ids:
                continue
            ordem_caixa += 1
            caixa_id = conexao.execute(
                sa.text(
                    "INSERT INTO vitrine_complemento_caixas (complemento_id, titulo, tipo, ordem) "
                    "VALUES (:c, :t, :tipo, :o) RETURNING id"
                ),
                {"c": complemento_id, "t": titulo_caixa, "tipo": tipo, "o": ordem_caixa},
            ).scalar()
            for ordem, produto_id in enumerate(dict.fromkeys(ids), start=1):
                conexao.execute(
                    sa.text(
                        "INSERT INTO vitrine_complemento_produtos (caixa_id, produto_id, ordem) "
                        "VALUES (:c, :p, :o)"
                    ),
                    {"c": caixa_id, "p": produto_id, "o": ordem},
                )


def downgrade() -> None:
    conexao = op.get_bind()

    acai = _id_da_subcategoria(conexao, "Sobremesas", "Açaí")
    if acai is not None:
        for ordem, nome in enumerate(ADICIONAIS_DO_ACAI, start=1):
            produto_id = _id_do_produto(conexao, nome)
            if produto_id is not None:
                conexao.execute(
                    sa.text(
                        "INSERT OR IGNORE INTO adicionais_da_subcategoria (subcategoria_id, produto_id, ordem) "
                        "VALUES (:s, :p, :o)"
                    ),
                    {"s": acai, "p": produto_id, "o": ordem},
                )

    fora = conexao.execute(
        sa.text("SELECT id FROM vitrine_secoes WHERE nome = :n"), {"n": SECAO_FORA_DO_TOTEM}
    ).scalars().all()
    for secao_id in fora:
        conexao.execute(sa.text("DELETE FROM vitrine_secao_subcategorias WHERE secao_id = :s"), {"s": secao_id})
        conexao.execute(sa.text("DELETE FROM vitrine_secoes WHERE id = :s"), {"s": secao_id})
    for nome in SECOES_DESLIGADAS:
        conexao.execute(sa.text("UPDATE vitrine_secoes SET ativo = 1 WHERE nome = :n"), {"n": nome})
    _ordenar(conexao, ORDEM_ANTIGA)

    op.drop_table("vitrine_produtos_fora_da_grade")
    op.drop_index("ix_vitrine_complemento_produtos_produto_id", table_name="vitrine_complemento_produtos")
    op.drop_index("ix_vitrine_complemento_produtos_caixa_id", table_name="vitrine_complemento_produtos")
    op.drop_table("vitrine_complemento_produtos")
    op.drop_index("ix_vitrine_complemento_caixas_complemento_id", table_name="vitrine_complemento_caixas")
    op.drop_table("vitrine_complemento_caixas")
    op.drop_index(
        "ix_vitrine_complemento_subcategorias_complemento_id", table_name="vitrine_complemento_subcategorias"
    )
    op.drop_table("vitrine_complemento_subcategorias")
    op.drop_table("vitrine_complementos")
