"""Chave de idempotência gravada no banco para evitar pedidos/pagamentos duplicados."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from sistema_lanchonete.repository.base import Base


class ChaveIdempotencia(Base):
    __tablename__ = "chaves_idempotencia"
    __table_args__ = (UniqueConstraint("chave", name="uq_chaves_idempotencia_chave"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave: Mapped[str] = mapped_column(String(36), nullable=False)
    escopo: Mapped[str] = mapped_column(String(20), nullable=False)
    comanda_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("comandas.id"), nullable=False, index=True
    )
    pagamento_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("pagamentos.id"), nullable=True, index=True
    )
    criada_em: Mapped[datetime] = mapped_column(DateTime, nullable=False)
