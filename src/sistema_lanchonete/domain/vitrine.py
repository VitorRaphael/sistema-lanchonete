"""A vitrine do totem: como o cardápio é ARRUMADO para o cliente (2026-11-26).

O cardápio do PDV (categoria → subcategoria → produto) é organizado para quem
opera: a categoria decide a impressora, e "Lanches" guarda de podrão a megas e
adicionais. O cliente no totem precisa de outra arrumação — poucas seções, na
ordem em que se monta uma refeição — sem que isso mexa em impressora, relatório
ou balcão. Por isso a vitrine é uma camada **por cima** do cardápio, e não uma
reorganização dele: ela só aponta para subcategorias e produtos que já existem.
Nenhum produto nasce aqui.

As quatro tabelas:

* `vitrine_secoes`: as seções do totem, em ordem ("Combos", "Lanches"...);
* `vitrine_secao_subcategorias`: que subcategorias formam cada seção, em ordem
  (uma subcategoria fica em no máximo uma seção);
* `adicionais_da_subcategoria`: que adicionais os produtos de uma subcategoria
  aceitam ("Smashs" aceita Carne Smash, Ovo Extra...). A regra é por
  subcategoria, e não por produto, porque é assim que a cozinha pensa ("todo
  smash aceita carne extra") e porque são 6 grupos a configurar, não 60 lanches;
* `vitrine_sugestoes`: os produtos da tela única de sugestão no fim do pedido.

Desde a segunda rodada (2026-11-26, `c4e9a2f7d1b3`), mais quatro:

* `vitrine_complementos`: o que a folha do produto oferece junto, com o título
  da folha ("Turbine seu Lanche", "Escolha sua bebida");
* `vitrine_complemento_subcategorias`: que subcategorias usam cada complemento
  (os seis grupos de lanche usam o mesmo);
* `vitrine_complemento_caixas`: as caixas do complemento, em ordem ("Combos",
  "Porções", "Bebidas", "Adicionais"). A caixa `ADICIONAIS` não lista produto:
  mostra os adicionais do próprio item (tabela acima), que viram filhos dele;
  a caixa `PRODUTOS` lista itens que entram no pedido como linha própria;
* `vitrine_complemento_produtos`: os produtos de cada caixa `PRODUTOS`;
* `vitrine_produtos_fora_da_grade`: produto que só aparece dentro de uma caixa,
  nunca na grade ("Combo Fritas + Coca KS" só faz sentido junto do lanche).

E `vitrine_secoes.ativo = False` tira a seção E as subcategorias dela do totem
(os "Doces" do caixa), sem que elas caiam em "Mais opções".

Todas com `ON DELETE CASCADE`: excluir a subcategoria ou o produto no Cardápio
leva junto só a configuração da vitrine, e nunca é recusado por causa dela.
"""

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from sistema_lanchonete.repository.base import Base


class VitrineSecao(Base):
    __tablename__ = "vitrine_secoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(40), nullable=False)
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class VitrineSecaoSubcategoria(Base):
    __tablename__ = "vitrine_secao_subcategorias"

    id: Mapped[int] = mapped_column(primary_key=True)
    secao_id: Mapped[int] = mapped_column(
        ForeignKey("vitrine_secoes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subcategoria_id: Mapped[int] = mapped_column(
        ForeignKey("subcategorias.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AdicionalDaSubcategoria(Base):
    __tablename__ = "adicionais_da_subcategoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    subcategoria_id: Mapped[int] = mapped_column(
        ForeignKey("subcategorias.id", ondelete="CASCADE"), nullable=False, index=True
    )
    produto_id: Mapped[int] = mapped_column(
        ForeignKey("produtos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("subcategoria_id", "produto_id", name="uq_adicional_por_subcategoria"),
    )


class VitrineSugestao(Base):
    __tablename__ = "vitrine_sugestoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    produto_id: Mapped[int] = mapped_column(
        ForeignKey("produtos.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


TIPO_CAIXA_ADICIONAIS = "ADICIONAIS"
TIPO_CAIXA_PRODUTOS = "PRODUTOS"


class VitrineComplemento(Base):
    __tablename__ = "vitrine_complementos"

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(40), nullable=False)


class VitrineComplementoSubcategoria(Base):
    __tablename__ = "vitrine_complemento_subcategorias"

    id: Mapped[int] = mapped_column(primary_key=True)
    complemento_id: Mapped[int] = mapped_column(
        ForeignKey("vitrine_complementos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subcategoria_id: Mapped[int] = mapped_column(
        ForeignKey("subcategorias.id", ondelete="CASCADE"), nullable=False, unique=True
    )


class VitrineComplementoCaixa(Base):
    __tablename__ = "vitrine_complemento_caixas"

    id: Mapped[int] = mapped_column(primary_key=True)
    complemento_id: Mapped[int] = mapped_column(
        ForeignKey("vitrine_complementos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    titulo: Mapped[str] = mapped_column(String(40), nullable=False)
    tipo: Mapped[str] = mapped_column(String(12), nullable=False, default=TIPO_CAIXA_PRODUTOS)
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class VitrineComplementoProduto(Base):
    __tablename__ = "vitrine_complemento_produtos"

    id: Mapped[int] = mapped_column(primary_key=True)
    caixa_id: Mapped[int] = mapped_column(
        ForeignKey("vitrine_complemento_caixas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    produto_id: Mapped[int] = mapped_column(
        ForeignKey("produtos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (UniqueConstraint("caixa_id", "produto_id", name="uq_produto_por_caixa"),)


class VitrineProdutoForaDaGrade(Base):
    __tablename__ = "vitrine_produtos_fora_da_grade"

    id: Mapped[int] = mapped_column(primary_key=True)
    produto_id: Mapped[int] = mapped_column(
        ForeignKey("produtos.id", ondelete="CASCADE"), nullable=False, unique=True
    )
