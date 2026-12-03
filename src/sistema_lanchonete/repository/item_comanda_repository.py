from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.orm import selectinload

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import StatusComanda
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.repository.base import Repository


class ItemComandaRepository(Repository[ItemComanda]):
    modelo = ItemComanda

    def listar_cancelados_por_caixa(self, caixa_id: int) -> list[ItemComanda]:
        """Itens cancelados de qualquer comanda deste caixa, na ordem em que foram cancelados.

        Usado pela auditoria de cancelamentos do fechamento (§3.9.2): junta com
        `Comanda` porque `ItemComanda` não guarda `caixa_id` diretamente — quem
        pertence a um caixa é a comanda, o item só herda isso por tabela.

        Traz produto, comanda (com a mesa) e quem autorizou já carregados
        (§3.6): o único consumidor, `CaixaService.resumo_cancelamentos`, lê
        exatamente esses quatro campos de cada item para montar o relatório. Sem
        isto era 1 consulta por campo por item — num mês de Dashboard, centenas.
        """
        stmt = (
            select(ItemComanda)
            .join(Comanda, ItemComanda.comanda_id == Comanda.id)
            .where(Comanda.caixa_id == caixa_id, ItemComanda.cancelado.is_(True))
            .order_by(ItemComanda.cancelado_em)
            .options(
                selectinload(ItemComanda.produto),
                selectinload(ItemComanda.comanda).selectinload(Comanda.mesa),
                selectinload(ItemComanda.cancelado_por),
            )
        )
        return list(self.session.scalars(stmt))

    def listar_cancelados_por_caixas(self, caixa_ids: Iterable[int]) -> list[ItemComanda]:
        """Itens cancelados de VÁRIOS caixas de uma vez, sem carregar relação nenhuma.

        Serve o Dashboard Mensal, que dos cancelamentos só quer dois números do
        mês: quantos itens e quanto valor. Chamar `listar_cancelados_por_caixa`
        turno a turno para isso montava o relatório detalhado inteiro — com
        produto, comanda, mesa e autorizador de cada item — e jogava tudo fora
        (§3.6). Aqui é uma consulta para o período, e nada além das colunas do
        próprio item é lido.

        Período sem fechamento nenhum devolve lista vazia sem tocar no banco.
        """
        ids = list(caixa_ids)
        if not ids:
            return []
        stmt = (
            select(ItemComanda)
            .join(Comanda, ItemComanda.comanda_id == Comanda.id)
            .where(Comanda.caixa_id.in_(ids), ItemComanda.cancelado.is_(True))
            .order_by(ItemComanda.cancelado_em)
        )
        return list(self.session.scalars(stmt))

    def listar_vendidos_por_caixa(self, caixa_id: int) -> list[ItemComanda]:
        """Itens não cancelados de qualquer comanda deste caixa, na ordem de lançamento.

        Espelha `listar_cancelados_por_caixa`: mesmo join com `Comanda` porque
        `ItemComanda` não guarda `caixa_id` diretamente. Usado pela seção
        "ITENS VENDIDOS NO TURNO" do fechamento — só o que efetivamente vendeu,
        por isso o filtro oposto ao de cancelados.
        """
        stmt = (
            select(ItemComanda)
            .join(Comanda, ItemComanda.comanda_id == Comanda.id)
            .where(Comanda.caixa_id == caixa_id, ItemComanda.cancelado.is_(False))
            .order_by(ItemComanda.id)
        )
        return list(self.session.scalars(stmt))

    def listar_por_comanda(self, comanda_id: int) -> list[ItemComanda]:
        stmt = select(ItemComanda).where(ItemComanda.comanda_id == comanda_id).order_by(ItemComanda.id)
        return list(self.session.scalars(stmt))

    def listar_por_comandas(self, comanda_ids: Iterable[int]) -> list[ItemComanda]:
        """Os itens de VÁRIAS comandas numa consulta só, sem carregar relação nenhuma.

        Serve o painel do totem do app do atendente (B2.3), que soma a conta de
        cada pedido aguardando: `listar_por_comanda` pedido a pedido seria uma
        consulta por linha do painel. Lista de ids vazia não toca no banco.
        """
        ids = list(comanda_ids)
        if not ids:
            return []
        stmt = select(ItemComanda).where(ItemComanda.comanda_id.in_(ids)).order_by(ItemComanda.id)
        return list(self.session.scalars(stmt))

    def listar_ativos_com_produto(self, comanda_id: int) -> list[ItemComanda]:
        """Itens não cancelados da comanda, com o produto de cada um já carregado.

        Serve o `PainelDaComanda` (§9.27), que lê o nome do produto de todo item:
        sem o `selectinload` era uma consulta por item, a cada recarga da tela da
        mesa — e a tela recarrega a cada item lançado pelo modal "Adicionar
        item". `listar_por_comanda` continua sem ele porque quem o chama só soma
        preço e quantidade, e pagaria uma consulta a mais por nada.
        """
        stmt = (
            select(ItemComanda)
            .where(ItemComanda.comanda_id == comanda_id, ItemComanda.cancelado.is_(False))
            .order_by(ItemComanda.id)
            .options(selectinload(ItemComanda.produto))
        )
        return list(self.session.scalars(stmt))

    def listar_nao_impressos_por_comanda(self, comanda_id: int) -> list[ItemComanda]:
        """Itens que ainda não foram pra produção — a via de acréscimo (§3.12).

        A ordem é a de lançamento (id crescente) porque o cupom da cozinha
        precisa sair na mesma sequência em que o atendente digitou.
        """
        stmt = (
            select(ItemComanda)
            .where(
                ItemComanda.comanda_id == comanda_id,
                ItemComanda.cancelado.is_(False),
                ItemComanda.impresso_em.is_(None),
            )
            .order_by(ItemComanda.id)
        )
        return list(self.session.scalars(stmt))

    def existe_na_comanda(self, comanda_id: int) -> bool:
        return bool(self.session.scalar(select(exists().where(ItemComanda.comanda_id == comanda_id))))

    def existe_com_produto(self, produto_id: int) -> bool:
        return bool(self.session.scalar(select(exists().where(ItemComanda.produto_id == produto_id))))

    # ------------------------------------------------------------------
    # Histórico para a oferta do totem (2026-12-01)
    # ------------------------------------------------------------------

    def comandas_em_comum(
        self, base_ids: Iterable[int], candidatos: Iterable[int], desde: datetime
    ) -> dict[int, int]:
        """candidato → em quantas comandas FECHADAS desde `desde` ele saiu junto
        com algum produto de `base_ids` (itens cancelados não contam).

        Uma consulta só, agregada no SQLite: quem chama é o Finalizar do totem,
        e a máquina da loja é fraca.
        """
        base = list(set(base_ids))
        alvo = list(set(candidatos))
        if not base or not alvo:
            return {}
        com_a_base = (
            select(ItemComanda.comanda_id)
            .join(Comanda, ItemComanda.comanda_id == Comanda.id)
            .where(
                Comanda.status == StatusComanda.FECHADA,
                Comanda.fechada_em >= desde,
                ItemComanda.produto_id.in_(base),
                ItemComanda.cancelado.is_(False),
            )
        )
        linhas = self.session.execute(
            select(ItemComanda.produto_id, func.count(func.distinct(ItemComanda.comanda_id)))
            .where(
                ItemComanda.comanda_id.in_(com_a_base),
                ItemComanda.produto_id.in_(alvo),
                ItemComanda.cancelado.is_(False),
            )
            .group_by(ItemComanda.produto_id)
        ).all()
        return {produto_id: int(n) for produto_id, n in linhas}

    def comandas_com_produto(self, candidatos: Iterable[int], desde: datetime) -> dict[int, int]:
        """candidato → em quantas comandas FECHADAS desde `desde` ele foi vendido."""
        alvo = list(set(candidatos))
        if not alvo:
            return {}
        linhas = self.session.execute(
            select(ItemComanda.produto_id, func.count(func.distinct(ItemComanda.comanda_id)))
            .join(Comanda, ItemComanda.comanda_id == Comanda.id)
            .where(
                Comanda.status == StatusComanda.FECHADA,
                Comanda.fechada_em >= desde,
                ItemComanda.produto_id.in_(alvo),
                ItemComanda.cancelado.is_(False),
            )
            .group_by(ItemComanda.produto_id)
        ).all()
        return {produto_id: int(n) for produto_id, n in linhas}
