from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sistema_lanchonete.repository.base import Base


class ItemComanda(Base):
    __tablename__ = "itens_comanda"

    id: Mapped[int] = mapped_column(primary_key=True)
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False)
    preco_unit_congelado: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # O custo congelado no MESMO instante que o preço acima (`e7c3b5a90d14`).
    # Sem ele, lucro de venda passada era calculado com `produtos.custo` de hoje,
    # e mudar o custo de um produto reescrevia a margem de todo o histórico dele.
    #
    # NULL não é zero: é "nesta venda não sabíamos o custo". Vale para todo item
    # lançado antes daquela migração (não há backfill, de propósito: preencher
    # com o custo atual é o defeito de novo, e depois indistinguível da verdade)
    # e para item cujo produto está sem custo informado. Quem soma lucro tem que
    # dizer sobre quantas vendas conseguiu somar.
    custo_unit_congelado: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    observacao: Mapped[str | None] = mapped_column(String(500))
    cancelado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cancelado_em: Mapped[datetime | None] = mapped_column(DateTime)
    motivo_cancelamento: Mapped[str | None] = mapped_column(String(500))
    # NULL = a cozinha ainda não recebeu este item. É o que separa a via de
    # acréscimo (§3.12), que imprime só o que é novo, da 2ª via, que repete
    # a comanda inteira e não mexe nesta coluna.
    impresso_em: Mapped[datetime | None] = mapped_column(DateTime)
    # Quando o operador lançou o item. O item já tinha hora de cancelamento e de
    # impressão, e não a de entrada — então "a que hora este produto sai mais" e
    # "quanto tempo entre o pedido e a cozinha receber" não tinham dado.
    # NULL nos itens anteriores a `e7c3b5a90d14`: `comanda.aberta_em` é da conta
    # inteira, e repeti-la item a item inventaria um horário.
    lancado_em: Mapped[datetime | None] = mapped_column(DateTime)
    comanda_id: Mapped[int] = mapped_column(ForeignKey("comandas.id"), nullable=False, index=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), nullable=False, index=True)
    cancelado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), index=True)
    # O item a que este adicional pertence ("+ Bacon" do X-Tudo), 2026-11-26.
    # NULL é o item comum, e é tudo o que existia antes. O adicional continua
    # sendo um item completo (preço e custo congelados, conta no total, no caixa,
    # no relatório e no espelho): esta coluna só diz ONDE ele se imprime e que
    # cancelar o pai cancela ele junto. No banco migrado a coluna não tem FK (o
    # SQLite não acrescenta restrição sem recriar a tabela; ver a migração
    # `b3f8e1d6c2a7`), igual a `produtos.subcategoria_id`. Nos bancos criados
    # pelo `create_all` dos testes ela tem, com `CASCADE` para a limpeza de
    # vendas em lote não travar num filho.
    item_pai_id: Mapped[int | None] = mapped_column(
        ForeignKey("itens_comanda.id", ondelete="CASCADE"), index=True
    )

    comanda: Mapped["Comanda"] = relationship(back_populates="itens")
    produto: Mapped["Produto"] = relationship(back_populates="itens_comanda")
    cancelado_por: Mapped["Usuario | None"] = relationship(
        foreign_keys=[cancelado_por_id], back_populates="itens_cancelados"
    )
