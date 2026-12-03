"""Os services que uma requisição HTTP usa, montados e desmontados com ela.

O PDV monta **um** `UnitOfWork` no boot e ele vive o processo inteiro: um
usuário, uma máquina, e a `Session` servindo de cache a cada clique (ver a
docstring de `UnitOfWork`). Para o servidor essa escolha se inverte, e por um
motivo que não é estilo: a `Session` do SQLAlchemy **não é thread-safe**, e a do
PDV pertence à thread do Qt. Reaproveitá-la aqui daria corrupção de estado do
mapper sob duas requisições simultâneas — o tipo de defeito que não aparece na
bancada e aparece no sábado à noite.

Então: uma `Session` por requisição, aberta no começo e fechada no fim, sempre.
O preço é abrir conexão a cada chamada; o SQLite paga isso em microssegundos, e
o WAL (§8) garante que ler pelo celular não trava a gravação da venda no PDV.

`AbridorDeContexto` é a costura de teste: a suíte injeta uma fábrica amarrada ao
banco em memória e exercita as rotas inteiras sem tocar em arquivo nenhum.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import ContextManager

from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.cardapio_service import CardapioService
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.funcionario_service import FuncionarioService
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.loja_config_service import LojaConfigService
from sistema_lanchonete.services.pagamento_service import PagamentoService
from sistema_lanchonete.services.pareamento_service import PareamentoService


@dataclass(frozen=True)
class ContextoDaRequisicao:
    """Tudo que uma rota pode precisar, sobre uma única `Session`."""

    uow: UnitOfWork
    auth: AuthService
    cardapio: CardapioService
    comandas: ComandaService
    funcionarios: FuncionarioService
    pagamentos: PagamentoService
    impressao: ImpressaoService
    loja: LojaConfigService
    pareamento: PareamentoService


# A fábrica que o app recebe. Devolve um context manager porque o fechamento da
# Session é obrigatório, inclusive quando a rota estoura no meio.
AbridorDeContexto = Callable[[], ContextManager[ContextoDaRequisicao]]


def montar(uow: UnitOfWork) -> ContextoDaRequisicao:
    """Monta os services sobre um `UnitOfWork` já existente.

    Sem `aguardar=` na impressão: o padrão do `ImpressaoService` é `join()`
    puro, e é o certo aqui. A espera que repinta a tela (`aguardar_repintando`)
    é do Qt e só faz sentido quando existe uma janela esperando; nesta thread
    não existe janela nenhuma para congelar.
    """
    auth = AuthService(uow)
    comandas = ComandaService(uow, auth)
    funcionarios = FuncionarioService(uow, auth)
    return ContextoDaRequisicao(
        uow=uow,
        auth=auth,
        cardapio=CardapioService(uow, auth),
        comandas=comandas,
        funcionarios=funcionarios,
        pagamentos=PagamentoService(uow, auth, comandas, funcionarios),
        impressao=ImpressaoService(uow, auth),
        loja=LojaConfigService(uow),
        pareamento=PareamentoService(uow),
    )


@contextmanager
def abrir_contexto_de_producao() -> Iterator[ContextoDaRequisicao]:
    """Uma `Session` nova por requisição, fechada ao fim — inclusive no erro.

    `UnitOfWork` como context manager (e não `uow = UnitOfWork()`): o `__exit__`
    dele faz `rollback` do que ficou pendente antes de fechar. Uma rota que
    estourou no meio de uma gravação não pode deixar a transação de pé
    segurando o banco — com `busy_timeout=5000`, isso viraria uma pausa de 5
    segundos na próxima venda do PDV.
    """
    with UnitOfWork() as uow:
        yield montar(uow)
