from sqlalchemy import select

from sistema_lanchonete.domain.pedido_remoto import PedidoRemoto
from sistema_lanchonete.repository.base import Repository


class PedidoRemotoRepository(Repository[PedidoRemoto]):
    modelo = PedidoRemoto

    def buscar(self, pedido_id: str) -> PedidoRemoto | None:
        return self.session.get(PedidoRemoto, pedido_id)

    def listar_sem_resposta(self, limite: int = 50) -> list[PedidoRemoto]:
        """Os já tratados cuja resposta ainda não chegou à nuvem, do mais antigo.

        É a fila de reenvio: a resposta é idempotente (mesmo resultado, mesmo
        documento), então reenviar nunca altera o que foi decidido."""
        stmt = (
            select(PedidoRemoto)
            .where(PedidoRemoto.respondido_em.is_(None))
            .order_by(PedidoRemoto.processado_em, PedidoRemoto.id)
            .limit(limite)
        )
        return list(self.session.scalars(stmt))
