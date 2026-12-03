"""O worker com os pedidos do app ligados, de ponta a ponta (V2 Fase 4, etapa 2).

O dono pede a quitação na nuvem; a thread do espelho lê, aplica no SQLite,
responde no pedido e republica o consumo — sem esperar o ciclo normal de dois
minutos. Sem o leitor (o padrão), nada disso existe.
"""

import time
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from sistema_lanchonete.repository.base import Base
from sistema_lanchonete.repository.unit_of_work import UnitOfWork

from sistema_lanchonete.domain.enums import FormaPagamento
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria, PedidosEmMemoria
from sistema_lanchonete.nuvem.worker import WorkerDaNuvem
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.pagamento_service import PagamentoService

D = Decimal
COLECAO = "restaurantes/loja/pedidos"
ASSINATURA = '{"v":1,"w":400,"h":150,"tracos":[[[10,90],[50,60],[90,110],[130,70]]]}'


@pytest.fixture
def banco(tmp_path):
    """Um banco em ARQUIVO: o de memória da suíte só vale na thread que o criou, e a
    produção é justamente uma thread abrindo a própria sessão."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'worker.db'}", connect_args={"check_same_thread": False, "timeout": 10}
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture
def session(banco):  # sobrescreve o da suíte: tudo (uow, auth, funcionario...) usa o arquivo
    with banco() as sessao:
        yield sessao


@pytest.fixture
def devendo(uow, auth, funcionarios, produto, funcionario, gerente, caixa_aberto):
    comandas = ComandaService(uow, auth)
    pagamentos = PagamentoService(uow, auth, comandas, funcionarios)
    comanda = comandas.abrir_balcao()
    comandas.lancar_item(comanda.id, produto.id, 2)
    pagamentos.registrar(
        comanda.id, FormaPagamento.CONSUMO_INTERNO, D(produto.preco) * 2,
        traco_assinatura=ASSINATURA, funcionario_consumo_id=funcionario.id,
    )
    return pagamentos.calcular_saldo_devedor(funcionario.id)


def _esperar(condicao, segundos=8.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.02)
    return False


def test_o_pedido_do_app_e_aplicado_respondido_e_o_consumo_republicado_na_hora(
    uow, banco, funcionario, devendo
):
    nuvem = ClienteDeMemoria()
    pedidos = PedidosEmMemoria()
    pedidos.semear(COLECAO, "p1", {
        "tipo": "QUITACAO_CONSUMO", "status": "PENDENTE", "funcionario_id": funcionario.id,
        "modo": "TOTAL", "valor": None,
    })
    # O ciclo do espelho (60 s) e a espera entre pedidos (30 s, a de produção) são
    # longos de propósito: só a republicação IMEDIATA, na mesma volta em que a
    # quitação é aplicada, atualiza o consumo dentro do tempo do teste. Com a
    # republicação deixada para a volta seguinte, este teste esperaria 30 s e falharia.
    worker = WorkerDaNuvem(
        nuvem, "loja", intervalo=60.0, abrir_uow=lambda: UnitOfWork(session=banco()),
        leitor_de_pedidos=pedidos, intervalo_dos_pedidos=30.0,
    )
    worker.iniciar()
    try:
        assert _esperar(lambda: pedidos.pedidos[(COLECAO, "p1")]["status"] == "APLICADO")
        consumo = lambda: nuvem.documentos.get(("restaurantes/loja/consumo", "em_aberto"))  # noqa: E731
        assert _esperar(lambda: consumo() is not None and consumo()["funcionarios"] == [])
    finally:
        worker.encerrar()

    resposta = pedidos.pedidos[(COLECAO, "p1")]
    assert resposta["valor_aplicado"] == f"{devendo:.2f}" and resposta["saldo_depois"] == "0.00"
    assert resposta["modo"] == "TOTAL"  # o que o dono mandou ficou
    uow.session.expire_all()  # a thread gravou por outra conexão
    assert len(uow.quitacoes.listar_por_funcionario(funcionario.id)) == 1
    assert uow.pedidos_remotos.buscar("p1").respondido_em is not None


def test_sem_o_leitor_o_pedido_na_nuvem_nao_e_lido_nem_aplicado(uow, banco, funcionario, devendo):
    """O padrão: com a chave desligada o PDV não lê nada da nuvem."""
    nuvem = ClienteDeMemoria()
    pedidos = PedidosEmMemoria()
    pedidos.semear(COLECAO, "p1", {
        "tipo": "QUITACAO_CONSUMO", "status": "PENDENTE", "funcionario_id": funcionario.id, "modo": "TOTAL",
    })
    worker = WorkerDaNuvem(nuvem, "loja", intervalo=0.02, abrir_uow=lambda: UnitOfWork(session=banco()))
    worker.iniciar()
    try:
        assert _esperar(lambda: ("restaurantes/loja/consumo", "em_aberto") in nuvem.documentos)
        time.sleep(0.2)  # vários ciclos
    finally:
        worker.encerrar()
    assert pedidos.pedidos[(COLECAO, "p1")]["status"] == "PENDENTE"
    consumo = nuvem.documentos[("restaurantes/loja/consumo", "em_aberto")]
    assert consumo["funcionarios"][0]["saldo"] == f"{devendo:.2f}"
