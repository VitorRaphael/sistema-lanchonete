from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sistema_lanchonete.domain.enums import SituacaoPreparo, StatusComanda
from sistema_lanchonete.repository.base import Base


class Comanda(Base):
    __tablename__ = "comandas"
    __table_args__ = (
        UniqueConstraint("caixa_id", "numero_pedido", name="uq_comandas_caixa_numero_pedido"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[StatusComanda] = mapped_column(Enum(StatusComanda), default=StatusComanda.ABERTA, nullable=False)
    aberta_em: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    fechada_em: Mapped[datetime | None] = mapped_column(DateTime)
    cancelada_em: Mapped[datetime | None] = mapped_column(DateTime)
    motivo_cancelamento: Mapped[str | None] = mapped_column(String(500))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False, index=True)
    cancelado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"), index=True)
    atendente_id: Mapped[int | None] = mapped_column(ForeignKey("funcionarios.id"), index=True)
    caixa_id: Mapped[int] = mapped_column(ForeignKey("caixas.id"), nullable=False, index=True)
    origem: Mapped[str | None] = mapped_column(String(10), nullable=True)
    numero_pedido: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nome_cliente: Mapped[str | None] = mapped_column(String(40), nullable=True)
    tipo_consumo: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # O eixo da entrega (ver `SituacaoPreparo`): `None` até o pagamento.
    preparo: Mapped[SituacaoPreparo | None] = mapped_column(Enum(SituacaoPreparo), nullable=True, index=True)
    entregue_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    @property
    def senha(self) -> str | None:
        """O número do pedido no turno com três dígitos (`"017"`): é também a senha (D02)."""
        if self.numero_pedido is None:
            return None
        return f"{self.numero_pedido:03d}"

    @property
    def numero_totem(self) -> str | None:
        """Formata `numero_pedido` como `"T-017"` quando a comanda é do totem."""
        if self.numero_pedido is None:
            return None
        return f"T-{self.numero_pedido:03d}"

    usuario: Mapped["Usuario"] = relationship(
        foreign_keys=[usuario_id], back_populates="comandas"
    )
    cancelado_por: Mapped["Usuario | None"] = relationship(
        foreign_keys=[cancelado_por_id], back_populates="comandas_canceladas"
    )
    atendente: Mapped["Funcionario | None"] = relationship(
        foreign_keys=[atendente_id], back_populates="comandas_atendidas"
    )
    caixa: Mapped["Caixa"] = relationship(back_populates="comandas")
    itens: Mapped[list["ItemComanda"]] = relationship(back_populates="comanda")
    pagamentos: Mapped[list["Pagamento"]] = relationship(back_populates="comanda")
