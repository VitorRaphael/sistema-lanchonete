from datetime import datetime

from sqlalchemy import select

from sistema_lanchonete.domain.fila_nuvem import (
    ENVIADOS_GUARDADOS,
    TENTATIVAS_ATE_DESISTIR,
    ItemFilaNuvem,
)
from sistema_lanchonete.repository.base import Repository


class FilaNuvemRepository(Repository[ItemFilaNuvem]):
    modelo = ItemFilaNuvem

    def listar_prontos(self, agora: datetime, limite: int = 50) -> list[ItemFilaNuvem]:
        """O que está pendente e já pode ser tentado agora, em ordem de chegada.

        Três filtros, e cada um evita um defeito diferente: `enviado_em` nulo
        (o que já subiu não sobe de novo), `proxima_tentativa_em` vencida (o
        recuo progressivo), e o teto de tentativas (a linha que o Firestore
        recusa por formato não pode virar uma linha de ERRO por ciclo no
        `sistema_lanchonete.log` para sempre).

        O `limite` existe porque a primeira conexão depois de uma semana
        offline encontraria centenas de linhas: mandar todas de uma vez seria
        um pico de rede e de CPU num Celeron que pode estar no meio do almoço.
        Elas sobem em lotes, ciclo a ciclo, e ninguém percebe.
        """
        stmt = (
            select(ItemFilaNuvem)
            .where(
                ItemFilaNuvem.enviado_em.is_(None),
                ItemFilaNuvem.tentativas < TENTATIVAS_ATE_DESISTIR,
                (ItemFilaNuvem.proxima_tentativa_em.is_(None))
                | (ItemFilaNuvem.proxima_tentativa_em <= agora),
            )
            .order_by(ItemFilaNuvem.criado_em, ItemFilaNuvem.id)
            .limit(limite)
        )
        return list(self.session.scalars(stmt))

    def ja_conhecidos(self, tipo: str, entidade_ids: list[int]) -> set[int]:
        """Dos ids passados, quais já têm linha nesta fila — enviados ou não.

        É a consulta que torna a varredura idempotente, e é feita em bloco de
        propósito: perguntar um id por vez daria uma consulta por venda fechada
        a cada ciclo, que é exatamente o tipo de custo que
        `tests/unit/test_custo_das_consultas.py` existe para impedir.
        """
        if not entidade_ids:
            return set()
        stmt = select(ItemFilaNuvem.entidade_id).where(
            ItemFilaNuvem.tipo == tipo,
            ItemFilaNuvem.entidade_id.in_(entidade_ids),
        )
        return set(self.session.scalars(stmt))

    def buscar(self, tipo: str, entidade_id: int) -> ItemFilaNuvem | None:
        stmt = select(ItemFilaNuvem).where(
            ItemFilaNuvem.tipo == tipo,
            ItemFilaNuvem.entidade_id == entidade_id,
        )
        return self.session.scalars(stmt).first()

    def contar_pendentes(self) -> int:
        stmt = select(ItemFilaNuvem.id).where(ItemFilaNuvem.enviado_em.is_(None))
        return len(list(self.session.scalars(stmt)))

    def contar_desistidas(self) -> int:
        stmt = select(ItemFilaNuvem.id).where(
            ItemFilaNuvem.enviado_em.is_(None),
            ItemFilaNuvem.tentativas >= TENTATIVAS_ATE_DESISTIR,
        )
        return len(list(self.session.scalars(stmt)))

    def reabilitar_desistidas(self) -> int:
        """Zera o contador das que bateram o teto, para tentarem de novo.

        Existe porque desistir aqui nunca é definitivo: a causa costuma ser
        externa (credencial trocada, regra do Firestore mais apertada) e some
        quando alguém a conserta. Apagar a linha seria a alternativa, e perderia
        a venda para sempre no espelho.
        """
        desistidas = list(
            self.session.scalars(
                select(ItemFilaNuvem).where(
                    ItemFilaNuvem.enviado_em.is_(None),
                    ItemFilaNuvem.tentativas >= TENTATIVAS_ATE_DESISTIR,
                )
            )
        )
        for item in desistidas:
            item.tentativas = 0
            item.proxima_tentativa_em = None
        if desistidas:
            self.session.flush()
        return len(desistidas)

    def podar_enviados(self, manter: int = ENVIADOS_GUARDADOS) -> int:
        """Descarta o rastro mais antigo do que JÁ subiu, devolvendo quantos saíram.

        Nunca toca em pendente, por mais velho que seja: pendente é dinheiro
        que o dono ainda não viu. Podar enviado é seguro porque o id do
        documento no Firestore é derivado do par (tipo, entidade_id) — se a
        varredura reencontrar a venda podada, o reenvio sobrescreve o mesmo
        documento em vez de criar um segundo.
        """
        enviados = list(
            self.session.scalars(
                select(ItemFilaNuvem)
                .where(ItemFilaNuvem.enviado_em.is_not(None))
                .order_by(ItemFilaNuvem.enviado_em, ItemFilaNuvem.id)
            )
        )
        excedentes = enviados[:-manter] if manter > 0 else enviados
        for item in excedentes:
            self.session.delete(item)
        if excedentes:
            self.session.flush()
        return len(excedentes)
