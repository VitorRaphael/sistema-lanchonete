from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import StatusComanda
from sistema_lanchonete.repository.base import Repository


class ComandaRepository(Repository[Comanda]):
    modelo = Comanda

    def buscar_aberta_por_mesa(self, mesa_id: int) -> Comanda | None:
        """A comanda "em uso" da mesa: a que ainda não foi paga nem cancelada."""
        stmt = select(Comanda).where(
            Comanda.mesa_id == mesa_id, Comanda.status == StatusComanda.ABERTA
        )
        return self.session.scalars(stmt).first()

    def listar_por_status(self, status: StatusComanda) -> list[Comanda]:
        stmt = select(Comanda).where(Comanda.status == status).order_by(Comanda.id)
        return list(self.session.scalars(stmt))

    def listar_balcao_abertas(self) -> list[Comanda]:
        stmt = (
            select(Comanda)
            .where(Comanda.mesa_id.is_(None), Comanda.status == StatusComanda.ABERTA)
            .order_by(Comanda.id)
        )
        return list(self.session.scalars(stmt))

    def listar_balcao_em_uso(self) -> list[Comanda]:
        """Comandas sem mesa ainda em aberto (inclui pedidos do totem)."""
        stmt = (
            select(Comanda)
            .where(Comanda.mesa_id.is_(None), Comanda.status == StatusComanda.ABERTA)
            .order_by(Comanda.id)
        )
        return list(self.session.scalars(stmt))

    def maior_numero_pedido_do_caixa(self, caixa_id: int) -> int:
        """Maior `numero_pedido` já emitido neste turno, ou 0 se nenhum."""
        stmt = select(func.max(Comanda.numero_pedido)).where(Comanda.caixa_id == caixa_id)
        return int(self.session.scalar(stmt) or 0)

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

    def listar_abertas_por_mesa(self) -> dict[int, Comanda]:
        """A comanda "em uso" de cada mesa ocupada, indexada por `mesa_id`.

        É o que a grade da tela principal precisa (`mesas_view`), numa consulta
        só. Antes, a tela lia `mesa.comandas` de cada mesa ocupada e procurava a
        aberta em Python — o que carrega **todo o histórico daquela mesa**, mês
        após mês, para achar uma linha. Era o custo que crescia sem teto com as
        semanas de operação, e na tela mais usada do PDV (§3.6).

        Mesmo critério de `buscar_aberta_por_mesa`: só ABERTA.
        Comandas de balcão (sem mesa) ficam de fora — a grade só mostra mesas.
        `atendente` e `usuario` vêm carregados porque a grade escreve o nome de
        quem atende em cada card.
        """
        stmt = (
            select(Comanda)
            .where(Comanda.mesa_id.is_not(None), Comanda.status == StatusComanda.ABERTA)
            .order_by(Comanda.id)
            .options(selectinload(Comanda.atendente), selectinload(Comanda.usuario))
        )
        # Se por algum motivo houver mais de uma comanda em uso na mesma mesa,
        # a de id menor (a mais antiga) vence — mesma escolha do `.first()` de
        # `buscar_aberta_por_mesa`, para as duas telas concordarem.
        abertas: dict[int, Comanda] = {}
        for comanda in self.session.scalars(stmt):
            abertas.setdefault(comanda.mesa_id, comanda)
        return abertas
