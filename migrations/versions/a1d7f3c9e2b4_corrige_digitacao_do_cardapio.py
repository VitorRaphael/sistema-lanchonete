"""corrige erros de digitação no cardápio da loja

Revision ID: a1d7f3c9e2b4
Revises: e5b1c9a37d42
Create Date: 2026-11-26 15:00:00.000000

Decisão do Vitor (2026-11-26), na reestruturação do cardápio do totem: os
nomes com erro de digitação ("Sobremessas", "Adiconal", "X-MIssão
Impossível"...) passam a aparecer para o cliente na tela do totem, então são
corrigidos de uma vez. A lista revisada, com o que ficou de fora e o porquê,
está em `docs/app-totem/correcoes-do-cardapio.md`.

Esta é uma migração de **dados**, e foi escrita para rodar em qualquer banco
(a máquina do pai, o PVD teste, o banco da semente) sem estragar nada:

- casa pelo **texto antigo exato**, nunca pelo id: os ids da loja não têm por
  que bater com os do notebook;
- se o texto já foi mudado à mão (pelo cadastro do PDV), a linha não casa e
  fica como está;
- um produto só é renomeado se o nome novo ainda não existir, para nunca
  criar dois produtos com o mesmo nome;
- a descrição só é trocada se o produto ainda tiver exatamente a descrição
  errada.

Os itens das comandas guardam o `produto_id`, não o nome, então o histórico
passa a mostrar o nome corrigido — que é o que se quer.

A volta (`downgrade`) desfaz pelo mesmo critério: só devolve o texto antigo
onde ainda está o texto novo que esta migração escreveu.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "a1d7f3c9e2b4"
down_revision: Union[str, Sequence[str], None] = "e5b1c9a37d42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CATEGORIAS: tuple[tuple[str, str], ...] = (
    ("Sobremessas", "Sobremesas"),
)

SUBCATEGORIAS: tuple[tuple[str, str], ...] = (
    ("Alcoolicos", "Alcoólicos"),
    ("Batata Malucas", "Batatas Malucas"),
    ("Pratos Compartilhado", "Pratos Compartilhados"),
    ("Tábuas Na Brasa", "Tábuas na Brasa"),
)

PRODUTOS: tuple[tuple[str, str], ...] = (
    # Bebidas
    ("Schweeps Lata", "Schweppes Lata"),
    ("Guarana Lata", "Guaraná Lata"),
    ("Guarana Lata Zero", "Guaraná Lata Zero"),
    ("Guarana 1,5L", "Guaraná 1,5L"),
    ("Antartica 600ML", "Antarctica 600ML"),
    ("Antartica Latão 473ML", "Antarctica Latão 473ML"),
    ("Limonada Suiça", "Limonada Suíça"),
    ("SucoAcerola", "Suco de Acerola"),
    ("Suco De Laranja 300ML", "Suco de Laranja 300ML"),
    ("Suco De Laranja Jarra 1L", "Suco de Laranja Jarra 1L"),
    ("Suco De Maracuja", "Suco de Maracujá"),
    ("Suco De Morango", "Suco de Morango"),
    ("Vitamina De Banana", "Vitamina de Banana"),
    ("Vitamina De Morango", "Vitamina de Morango"),
    ("Caipirinha Maracuja 500ML", "Caipirinha Maracujá 500ML"),
    ("Caipivodka Maracuja 500ML", "Caipivodka Maracujá 500ML"),
    # Lanches
    ("X-MIssão Impossível", "X-Missão Impossível"),
    ("Artesanal De Picles", "Artesanal de Picles"),
    # Adicionais: todos no mesmo formato "Adicional - X"
    ("Adiconal - Morango", "Adicional - Morango"),
    ("Adiconal Cheddar", "Adicional - Cheddar"),
    ("Adicional -Cheddar Cremoso", "Adicional - Cheddar Cremoso"),
    ("Adicional Bacon", "Adicional - Bacon"),
    ("Adicional Calabresa", "Adicional - Calabresa"),
    ("Adicional Requeijão", "Adicional - Requeijão"),
    ("Adicional de Frango", "Adicional - Frango"),
    # Combos e porções
    ("ArtesanalFritaCocaKS", "Artesanal Bacon + Fritas + Coca KS"),
    ("2 X-Tudo + 2 Fritas + 2 Cocas KS", "2 X-Tudo + 2 Fritas + 2 Coca KS"),
    ("Combo Frita + Guaracamp", "Combo Fritas + Guaracamp"),
    ("Mega - Isca de Frango c Frita", "Mega - Isca de Frango c Fritas"),
    # Churrasco
    ("Espeto de Carne + linguiça", "Espeto de Carne + Linguiça"),
    ("Frango a PAssarinho C/Fritas ou Aipim", "Frango a Passarinho C/ Fritas ou Aipim"),
    ("Carne de Sol Acebolada C/Fritas ou Aipim", "Carne de Sol Acebolada C/ Fritas ou Aipim"),
)

# (nome do produto JÁ corrigido, descrição antiga exata, descrição nova)
DESCRICOES: tuple[tuple[str, str, str], ...] = (
    (
        "X-Missão Impossível",
        "Pão, 4 Ha,=mburgueres, 2 Ovos, 2 Queijos e Bacon",
        "Pão, 4 Hamburgueres, 2 Ovos, 2 Queijos e Bacon",
    ),
    (
        "X-Tudo Picanha",
        "Pão, 1 HamBurguer de Picanha 120g, Bacon, Ovo e Queijo",
        "Pão, 1 Hamburguer de Picanha 120g, Bacon, Ovo e Queijo",
    ),
    (
        "Smash Cheddar Bacon Australiano",
        "Pão Austrealiano, 2 Blends, Cheddar, Bacon e Molho Cheddar",
        "Pão Australiano, 2 Blends, Cheddar, Bacon e Molho Cheddar",
    ),
    (
        "Smash Ervas",
        "Pão Brioche, 2 Blends, Cheddar Fatia, Salda e Maionese de Ervas",
        "Pão Brioche, 2 Blends, Cheddar Fatia, Salada e Maionese de Ervas",
    ),
    (
        "Artesanal Egg Bacon",
        "Pão Brioche, Blend 160g, Queijo, Ovo, Bacon  e Cebola Caramelizada",
        "Pão Brioche, Blend 160g, Queijo, Ovo, Bacon e Cebola Caramelizada",
    ),
    (
        "Adicional - Frango",
        "6 Pedações de frango",
        "6 Pedaços de Frango",
    ),
)


def _renomear(tabela: str, pares: tuple[tuple[str, str], ...]) -> None:
    """Troca `nome` de `antigo` para `novo` só onde o texto antigo ainda está.

    Em `produtos` e `categorias` o nome não pode repetir: se `novo` já existir,
    a linha fica como está. Em `subcategorias` o nome só é único dentro da
    categoria, e a mesma regra vale categoria a categoria.
    """
    conexao = op.get_bind()
    for antigo, novo in pares:
        if tabela == "subcategorias":
            conexao.execute(
                sa.text(
                    "UPDATE subcategorias SET nome = :novo WHERE nome = :antigo "
                    "AND NOT EXISTS (SELECT 1 FROM subcategorias s2 "
                    "WHERE s2.categoria_id = subcategorias.categoria_id AND s2.nome = :novo)"
                ),
                {"antigo": antigo, "novo": novo},
            )
        else:
            conexao.execute(
                sa.text(
                    f"UPDATE {tabela} SET nome = :novo WHERE nome = :antigo "
                    f"AND NOT EXISTS (SELECT 1 FROM {tabela} t2 WHERE t2.nome = :novo)"
                ),
                {"antigo": antigo, "novo": novo},
            )


def _trocar_descricoes(trios: tuple[tuple[str, str, str], ...]) -> None:
    conexao = op.get_bind()
    for nome, antiga, nova in trios:
        conexao.execute(
            sa.text("UPDATE produtos SET descricao = :nova WHERE nome = :nome AND descricao = :antiga"),
            {"nome": nome, "antiga": antiga, "nova": nova},
        )


def _invertidos(pares: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    return tuple((novo, antigo) for antigo, novo in pares)


def upgrade() -> None:
    _renomear("categorias", CATEGORIAS)
    _renomear("subcategorias", SUBCATEGORIAS)
    _renomear("produtos", PRODUTOS)
    _trocar_descricoes(DESCRICOES)


def downgrade() -> None:
    # Primeiro as descrições, que casam pelo nome JÁ corrigido do produto.
    _trocar_descricoes(tuple((nome, nova, antiga) for nome, antiga, nova in DESCRICOES))
    _renomear("produtos", _invertidos(PRODUTOS))
    _renomear("subcategorias", _invertidos(SUBCATEGORIAS))
    _renomear("categorias", _invertidos(CATEGORIAS))
