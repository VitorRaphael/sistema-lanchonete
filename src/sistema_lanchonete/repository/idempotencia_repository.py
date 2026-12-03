from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from sistema_lanchonete.domain.chave_idempotencia import ChaveIdempotencia
from sistema_lanchonete.repository.base import Repository


class IdempotenciaRepository(Repository[ChaveIdempotencia]):
    model = ChaveIdempotencia

    def __init__(self, session: Session) -> None:
        super().__init__(session)

    def buscar_por_chave(self, chave: str) -> ChaveIdempotencia | None:
        return self.session.scalars(
            select(ChaveIdempotencia).where(ChaveIdempotencia.chave == chave)
        ).first()
