from sqlalchemy import func, select


from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import SituacaoPreparo, StatusComanda
from sistema_lanchonete.repository.base import Repository


class ComandaRepository(Repository[Comanda]):
    modelo = Comanda


    def listar_por_status(self, status: StatusComanda) -> list[Comanda]:
        stmt = select(Comanda).where(Comanda.status == status).order_by(Comanda.id)
        return list(self.session.scalars(stmt))

    def listar_balcao_abertas(self) -> list[Comanda]:
        stmt = (
            select(Comanda)
            .where(Comanda.status == StatusComanda.ABERTA)
            .order_by(Comanda.id)
        )
        return list(self.session.scalars(stmt))

    def listar_balcao_em_uso(self) -> list[Comanda]:
        """Comandas sem mesa ainda em aberto (inclui pedidos do totem)."""
        stmt = (
            select(Comanda)
            .where(Comanda.status == StatusComanda.ABERTA)
            .order_by(Comanda.id)
        )
        return list(self.session.scalars(stmt))

    def maior_numero_pedido_do_caixa(self, caixa_id: int) -> int:
        """Maior `numero_pedido` já emitido neste turno, ou 0 se nenhum."""
        stmt = select(func.max(Comanda.numero_pedido)).where(Comanda.caixa_id == caixa_id)
        return int(self.session.scalar(stmt) or 0)

    def listar_em_preparo(self) -> list[Comanda]:
        """Pedidos pagos esperando a entrega, do pago há mais tempo para o mais novo."""
        stmt = (
            select(Comanda)
            .where(Comanda.status == StatusComanda.FECHADA, Comanda.preparo == SituacaoPreparo.EM_PREPARO)
            .order_by(Comanda.fechada_em, Comanda.id)
        )
        return list(self.session.scalars(stmt))

    def listar_entregues_recentes(self, limite: int) -> list[Comanda]:
        """Os últimos pedidos marcados como entregues, o mais recente primeiro."""
        stmt = (
            select(Comanda)
            .where(Comanda.preparo == SituacaoPreparo.ENTREGUE)
            .order_by(Comanda.entregue_em.desc(), Comanda.id.desc())
            .limit(limite)
        )
        return list(self.session.scalars(stmt))

    def listar_por_caixa(self, caixa_id: int) -> list[Comanda]:
        stmt = select(Comanda).where(Comanda.caixa_id == caixa_id).order_by(Comanda.id)
        return list(self.session.scalars(stmt))

    def fechadas_do_caixa(self, caixa_id: int) -> int:
        """Quantas comandas o turno fechou.

        Uma consulta de agregação, sem trazer comanda nenhuma: os resumos
        financeiros só querem o número. Carregar as centenas de comandas do
        caixa como objetos ORM só para chamar `len()` gastava memória e tempo à
        toa numa máquina fraca — e no Dashboard Mensal isso acontece uma vez por
        turno do mês (§3.6).

        Entre o §9.23 e o §9.26 esta consulta devolvia também a soma da taxa de
        serviço do turno. A taxa foi removida do sistema, e com ela a segunda
        coluna do retorno.

        Só FECHADA: é a venda concluída. O fechamento do caixa já recusa turno
        com conta em aberto.
        """
        stmt = select(func.count()).where(
            Comanda.caixa_id == caixa_id, Comanda.status == StatusComanda.FECHADA
        )
        return int(self.session.scalar(stmt) or 0)

