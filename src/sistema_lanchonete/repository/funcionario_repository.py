from sqlalchemy import or_, select

from sistema_lanchonete.domain.enums import CARGO_DONO
from sistema_lanchonete.domain.funcionario import Funcionario
from sistema_lanchonete.repository.base import Repository

# `cargo` é anulável (cadastro antigo sem cargo): `!= "Dono"` sozinho deixaria
# esses de fora também, porque `NULL != 'Dono'` é desconhecido em SQL.
_NAO_EH_O_DONO = or_(Funcionario.cargo.is_(None), Funcionario.cargo != CARGO_DONO)


class FuncionarioRepository(Repository[Funcionario]):
    """As listas escondem o dono (cargo `Dono`); `buscar_por_id` o encontra.

    Toda tela, todo seletor e todo documento da nuvem que lista funcionários
    passa por aqui, então esconder num lugar só esconde em todos. Quem precisa
    do dono pede por ele (`buscar_do_dono`).
    """

    modelo = Funcionario

    def listar_ativos(self) -> list[Funcionario]:
        stmt = (
            select(Funcionario)
            .where(Funcionario.ativo.is_(True), _NAO_EH_O_DONO)
            .order_by(Funcionario.nome)
        )
        return list(self.session.scalars(stmt))

    def listar_todos(self) -> list[Funcionario]:
        stmt = select(Funcionario).where(_NAO_EH_O_DONO).order_by(Funcionario.id)
        return list(self.session.scalars(stmt))

    def buscar_do_dono(self) -> Funcionario | None:
        stmt = select(Funcionario).where(Funcionario.cargo == CARGO_DONO).order_by(Funcionario.id)
        return self.session.scalars(stmt).first()
