from decimal import Decimal

from sqlalchemy import Boolean, Enum, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sistema_lanchonete.domain.enums import TipoAtendimento
from sistema_lanchonete.repository.base import Base


class Produto(Base):
    __tablename__ = "produtos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    preco: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # NULL = custo não informado, e não "custo zero" — a distinção que a
    # migração `e7c3b5a90d14` criou. Era `NOT NULL DEFAULT 0`, e com isso os 193
    # produtos do cardápio real (nenhum com custo preenchido) davam margem de
    # 100% em `margem_percentual`. Quem não tem custo não tem margem; quem tem
    # custo zero digitou o zero.
    custo: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    descricao: Mapped[str | None] = mapped_column(String(500))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Excluído de verdade, mas com a linha de pé (§9.13). NÃO é o mesmo que
    # `ativo=False`, e a diferença é o que faz os dois existirem:
    #
    # * `ativo=False` é "acabou o pão de hambúrguer" — some do balcão, CONTINUA
    #   no Cardápio com o selo DESATIVADO, e o gerente o reativa amanhã;
    # * `arquivado=True` é "este produto não existe mais" — some do Cardápio
    #   também, e nenhuma tela chega mais nele.
    #
    # Existe por causa da exclusão em cascata da subcategoria: quem nunca foi
    # vendido é apagado de verdade (`excluir_produto`), mas quem já aparece numa
    # comanda não pode sair do banco sem arrancar a linha do relatório e do
    # cupom junto. Marcar é o único jeito de atender "exclua tudo" sem reescrever
    # o passado. Reaproveitar `ativo` para isso faria um produto meramente
    # desativado sumir do Cardápio — e aí não haveria como reativá-lo.
    arquivado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_combo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Pronto (sai na hora) ou da chapa (comanda de preparo + senha). Ver `TipoAtendimento`.
    tipo_atendimento: Mapped[TipoAtendimento] = mapped_column(
        Enum(TipoAtendimento), default=TipoAtendimento.PRONTO, nullable=False
    )
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categorias.id"), nullable=False, index=True)
    imagem_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # A subdivisão do produto dentro da categoria (§9.9). `NULL` é o estado
    # normal e legítimo: produto ainda não classificado aparece no grupo "Sem
    # subcategoria" do Cardápio, que é a fila de trabalho de quem organiza.
    #
    # `ondelete="SET NULL"`: apagar a subcategoria devolve os produtos ao estado
    # de não classificados, em vez de levar item de cardápio junto. Excluir uma
    # ETIQUETA nunca pode apagar o que ela etiquetava — e essa é justamente a
    # diferença para `categoria_id`, que é `NOT NULL` porque produto sem
    # categoria não tem impressora e não sairia em cupom nenhum.
    #
    # NUNCA entra no roteamento de impressão: quem decide a impressora é
    # `produto.categoria.impressora`, e só (ver `impressao_service`
    # `_destino_do_item`). A regra está trancada por
    # `tests/unit/test_impressao_service.py`.
    subcategoria_id: Mapped[int | None] = mapped_column(
        ForeignKey("subcategorias.id", ondelete="SET NULL"), nullable=True, index=True
    )

    categoria: Mapped["Categoria"] = relationship(back_populates="produtos")
    subcategoria: Mapped["Subcategoria | None"] = relationship(back_populates="produtos")
    itens_comanda: Mapped[list["ItemComanda"]] = relationship(back_populates="produto")
    componentes: Mapped[list["ComboItem"]] = relationship(
        foreign_keys="ComboItem.combo_id", back_populates="combo"
    )
