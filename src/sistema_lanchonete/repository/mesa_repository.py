from sqlalchemy import select

from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.repository.base import Repository


class MesaRepository(Repository[Mesa]):
    modelo = Mesa

    def listar_todos(self) -> list[Mesa]:
        return list(self.session.scalars(select(Mesa).order_by(Mesa.numero)))
