"""A varredura: o que terminou no caixa e ainda não tem linha na fila.

**Por que varredura, e não gancho no service.** A alternativa óbvia era chamar
`enfileirar()` dentro de `PagamentoService.registrar` e de `CaixaService.fechar`.
Foi recusada por três motivos, nesta ordem de peso:

1. **Acopla o caminho da venda à Fase 3.** Hoje o enfileiramento é barato e não
   falha; daqui a um ano alguém acrescenta uma validação ali e a venda passa a
   poder falhar por causa do espelho. A regra que não cai fica mais segura se o
   caminho do dinheiro simplesmente não souber que a nuvem existe.
2. **Um gancho só pega o futuro.** As vendas que o pai do Vitor já fechou antes
   desta fase existir nunca subiriam. A varredura as encontra na primeira
   passada, sem script de migração.
3. **Gancho que falhou, falhou.** Se a gravação da linha da fila desse errado
   por qualquer motivo, aquela venda ficaria fora do espelho para sempre. A
   varredura reencontra na passada seguinte — é autocorretiva por construção.

**A linha enfileirada guarda um retrato, e isso só é seguro porque
`FECHADA` e `CANCELADA` são terminais.** Nenhum service tira uma comanda desses
dois estados: `cancelar` e `registrar` pagamento exigem `ABERTA`. O mesmo vale para o caixa
`FECHADO`. Se algum dia isso mudar — um "cancelar venda já fechada", por
exemplo — o espelho passa a guardar para sempre o retrato de uma venda que não
existe mais, e o faturamento do dashboard fica **maior** que o do caixa, que é
a pior forma de erro possível aqui, porque parece certo. A premissa está presa
por `test_fechada_e_cancelada_sao_terminais`, que quebra no dia em que alguém
mexer nisso e aponta para cá.

O custo é uma consulta por tipo a cada ciclo, e ele é contido por desenho: a
varredura pergunta pelos **N mais recentes** de cada tipo, não pela tabela
inteira. Uma venda de 2019 que nunca subiu não é encontrada por uma varredura
que olha as 200 últimas — e não precisa ser: ou ela já tem linha na fila (e o
worker cuida dela até subir, sem teto de idade), ou ela é anterior à Fase 3 e o
`enfileirar_tudo` de uma vez só existe para esse caso.
"""

from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import select

from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import StatusCaixa, StatusComanda
from sistema_lanchonete.domain.fila_nuvem import ItemFilaNuvem, TipoDeEnvio
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.nuvem.documentos import (
    documento_da_venda,
    documento_do_movimento,
    documento_do_turno,
)
from sistema_lanchonete.repository.unit_of_work import UnitOfWork

# Quantos dos mais recentes de cada tipo a varredura de rotina olha. 200 cobre
# com folga um sábado inteiro de food truck, que é o pior caso de um ciclo de
# minutos — e mantém a consulta barata num Celeron.
JANELA_DA_VARREDURA = 200

# Os estados que contam como "terminado". `ABERTA` fica de fora de propósito:
# a conta pode receber pagamento parcial e o cliente ainda pode pedir mais uma
# cerveja, e o valor que subisse agora estaria errado daqui a dez minutos.
STATUS_CONCLUIDOS = (StatusComanda.FECHADA, StatusComanda.CANCELADA)


class ColetorDaNuvem:
    """Enfileira o que já terminou. Não envia nada — quem envia é o worker.

    A separação é deliberada: assim a varredura roda sobre a `Session` sem
    nenhuma chamada de rede no meio, e uma transação do SQLite nunca fica
    aberta esperando o Wi-Fi.
    """

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def varrer(self, janela: int = JANELA_DA_VARREDURA, agora: datetime | None = None) -> int:
        """Uma passada pelos três tipos. Devolve quantas linhas novas entraram."""
        agora = agora or datetime.now()
        novas = 0
        novas += self._varrer_vendas(janela, agora)
        novas += self._varrer_turnos(janela, agora)
        novas += self._varrer_movimentos(janela, agora)
        if novas:
            self._uow.commit()
        return novas

    def enfileirar_tudo(self, agora: datetime | None = None) -> int:
        """A varredura sem janela — o histórico inteiro, uma vez.

        É o que se roda ao ligar a nuvem pela primeira vez, para o dashboard do
        dono não nascer começando do zero. Fora daí, `varrer()`.
        """
        return self.varrer(janela=0, agora=agora)

    # -- os três tipos ---------------------------------------------------

    def _varrer_vendas(self, janela: int, agora: datetime) -> int:
        stmt = select(Comanda).where(Comanda.status.in_(STATUS_CONCLUIDOS))
        comandas = self._recentes(stmt, Comanda, janela)
        return self._enfileirar(
            TipoDeEnvio.VENDA, comandas, documento_da_venda, agora
        )

    def _varrer_turnos(self, janela: int, agora: datetime) -> int:
        stmt = select(Caixa).where(Caixa.status == StatusCaixa.FECHADO)
        caixas = self._recentes(stmt, Caixa, janela)
        return self._enfileirar(TipoDeEnvio.TURNO, caixas, documento_do_turno, agora)

    def _varrer_movimentos(self, janela: int, agora: datetime) -> int:
        """Movimento nasce concluído: sangria registrada é dinheiro que já saiu."""
        stmt = select(MovimentoCaixa)
        movimentos = self._recentes(stmt, MovimentoCaixa, janela)
        return self._enfileirar(
            TipoDeEnvio.MOVIMENTO, movimentos, documento_do_movimento, agora
        )

    # -- o comum ---------------------------------------------------------

    def _recentes(self, stmt, modelo, janela: int) -> list:
        stmt = stmt.order_by(modelo.id.desc())
        if janela > 0:
            stmt = stmt.limit(janela)
        return list(self._uow.session.scalars(stmt))

    def _enfileirar(self, tipo: str, entidades: list, montar, agora: datetime) -> int:
        if not entidades:
            return 0
        conhecidos = self._uow.fila_nuvem.ja_conhecidos(tipo, [e.id for e in entidades])
        novas = 0
        # Da mais antiga para a mais nova: quem esperou mais sobe primeiro, e é
        # a mesma ordem em que o worker vai ler a fila depois.
        for entidade in reversed(entidades):
            if entidade.id in conhecidos:
                continue
            self._uow.fila_nuvem.salvar(
                ItemFilaNuvem(
                    tipo=tipo,
                    entidade_id=entidade.id,
                    documento=json.dumps(montar(entidade), ensure_ascii=False),
                    criado_em=agora,
                )
            )
            novas += 1
        return novas
