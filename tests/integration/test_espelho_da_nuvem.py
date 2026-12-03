"""O espelho de ponta a ponta: venda fechada → fila → Firestore (V2 Fase 3).

Sem rede e sem thread — o `EspelhoDaNuvem` existe separado do `WorkerDaNuvem`
exatamente para que tudo que decide alguma coisa seja exercitável sem `sleep` e
sem relógio de parede. A thread tem o teste dela no fim, e é curto de propósito:
o que ela acrescenta é só "não derruba o PDV e não segura o fechamento".
"""

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import FormaPagamento, StatusCaixa
from sistema_lanchonete.domain.fila_nuvem import TENTATIVAS_ATE_DESISTIR, TipoDeEnvio
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria, ClienteQueRecusa, ErroDaNuvem
from sistema_lanchonete.nuvem.worker import EspelhoDaNuvem, WorkerDaNuvem, subir
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.pagamento_service import PagamentoService

AGORA = datetime(2026, 9, 25, 21, 0)
RESTAURANTE = "food-truck-do-pai"


def _sem_agregados(registros):
    """Tira os documentos que o PDV calcula (`metricas`, `consumo`) e os avisos do dono
    (`avisos`, `test_avisos_do_dono.py`): têm testes próprios."""
    return [r for r in registros if not r[0].endswith(("/metricas", "/consumo", "/avisos"))]


def _so_vendas(registros):
    """Os envios que são venda. Os agregados do dia (`metricas`) sobem no mesmo
    ciclo e têm os testes próprios em `test_metricas_da_nuvem.py`."""
    return [r for r in registros if r[0].endswith("/vendas")]


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


@pytest.fixture
def nuvem():
    return ClienteDeMemoria()


@pytest.fixture
def espelho(uow, nuvem):
    return EspelhoDaNuvem(uow, nuvem, RESTAURANTE)


def _venda_fechada(comandas, pagamentos, mesa, produto):
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=1)
    pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal("10.00"))
    return comanda


def test_um_ciclo_leva_a_venda_fechada_ate_a_nuvem(
    espelho, nuvem, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)

    resultado = espelho.ciclo(agora=AGORA)

    assert resultado.enfileirados == 1
    assert resultado.enviados == 1
    assert resultado.falhas == 0
    assert _so_vendas(nuvem.envios) == [
        (f"restaurantes/{RESTAURANTE}/vendas", f"venda-{comanda.id}")
    ]
    assert nuvem.da_colecao(f"restaurantes/{RESTAURANTE}/vendas")[0]["valor_total"] == "10.00"
    assert uow.fila_nuvem.buscar(TipoDeEnvio.VENDA, comanda.id).enviado_em == AGORA


def test_o_que_subiu_nao_sobe_no_ciclo_seguinte(
    espelho, nuvem, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _venda_fechada(comandas, pagamentos, mesa, produto)
    espelho.ciclo(agora=AGORA)

    resultado = espelho.ciclo(agora=AGORA + timedelta(minutes=2))

    assert resultado.enviados == 0
    assert len(_so_vendas(nuvem.envios)) == 1


def test_o_reenvio_sobrescreve_em_vez_de_duplicar(
    uow, nuvem, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    """Um envio que deu certo e cuja resposta se perdeu no Wi-Fi não pode virar
    faturamento dobrado no sábado do dono."""
    espelho = EspelhoDaNuvem(uow, nuvem, RESTAURANTE)
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)
    espelho.ciclo(agora=AGORA)

    linha = uow.fila_nuvem.buscar(TipoDeEnvio.VENDA, comanda.id)
    linha.enviado_em = None  # como se a resposta tivesse se perdido
    uow.commit()
    espelho.ciclo(agora=AGORA + timedelta(minutes=2))

    assert len(_so_vendas(nuvem.envios)) == 2
    assert len(nuvem.da_colecao(f"restaurantes/{RESTAURANTE}/vendas")) == 1


def test_internet_caida_nao_perde_a_venda_e_recua(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    """A regra que não cai, no caso concreto: a nuvem falha, a venda continua."""
    sem_rede = ClienteQueRecusa()
    espelho = EspelhoDaNuvem(uow, sem_rede, RESTAURANTE)
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)

    resultado = espelho.ciclo(agora=AGORA)

    assert resultado.falhas == 1
    linha = uow.fila_nuvem.buscar(TipoDeEnvio.VENDA, comanda.id)
    assert linha.pendente
    assert linha.tentativas == 1
    assert linha.ultimo_erro == "Sem conexão com a nuvem."
    # Recuou: o ciclo seguinte, um minuto depois, nem tenta.
    assert espelho.ciclo(agora=AGORA + timedelta(seconds=30)).falhas == 0
    assert len(_so_vendas(sem_rede.tentativas)) == 1


def test_o_recuo_cresce_e_para_no_teto(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    sem_rede = ClienteQueRecusa()
    espelho = EspelhoDaNuvem(uow, sem_rede, RESTAURANTE)
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)

    momento = AGORA
    for _ in range(6):
        espelho.ciclo(agora=momento)
        linha = uow.fila_nuvem.buscar(TipoDeEnvio.VENDA, comanda.id)
        momento = linha.proxima_tentativa_em

    # 1, 2, 4, 8, 16, 32 minutos — e nunca além de uma hora.
    assert linha.tentativas == 6
    assert momento - AGORA <= timedelta(hours=1) * 6


def test_falha_permanente_desiste_na_hora_mas_nao_apaga(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    """Documento que o Firestore recusa por formato não pode tentar para sempre —
    e também não pode sumir, porque é uma venda de verdade."""
    recusa = ClienteQueRecusa("Documento inválido.", permanente=True)
    espelho = EspelhoDaNuvem(uow, recusa, RESTAURANTE)
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)

    espelho.ciclo(agora=AGORA)

    linha = uow.fila_nuvem.buscar(TipoDeEnvio.VENDA, comanda.id)
    assert linha.tentativas == TENTATIVAS_ATE_DESISTIR
    assert linha.pendente
    assert uow.fila_nuvem.contar_desistidas() == 1
    # E volta quando alguém conserta a causa.
    uow.fila_nuvem.reabilitar_desistidas()
    assert uow.fila_nuvem.contar_desistidas() == 0


def test_um_documento_ruim_nao_impede_os_outros_de_subirem(
    uow, nuvem, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    """A fila é de lote: uma linha problemática não pode virar um espelho parado."""

    class RecusaSoAPrimeira:
        def __init__(self, alvo):
            self.alvo = alvo
            self.aceitos = []

        def enviar(self, colecao, documento_id, documento):
            if documento_id == self.alvo:
                raise ErroDaNuvem("Documento inválido.", permanente=True)
            self.aceitos.append(documento_id)

    primeira = _venda_fechada(comandas, pagamentos, mesa, produto)
    segunda = _venda_fechada(comandas, pagamentos, mesa, produto)
    cliente = RecusaSoAPrimeira(f"venda-{primeira.id}")
    espelho = EspelhoDaNuvem(uow, cliente, RESTAURANTE)

    resultado = espelho.ciclo(agora=AGORA)

    assert resultado.falhas == 1
    assert f"venda-{segunda.id}" in cliente.aceitos


def test_um_cliente_que_estoura_errado_nao_derruba_o_ciclo(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, escudo_isolado
):
    """Defeito do cliente vira falha temporária com rastro no log, e não exceção
    solta subindo para a thread."""

    class ClienteQuebrado:
        def enviar(self, colecao, documento_id, documento):
            raise RuntimeError("estourou fora do contrato")

    _venda_fechada(comandas, pagamentos, mesa, produto)
    espelho = EspelhoDaNuvem(uow, ClienteQuebrado(), RESTAURANTE)

    resultado = espelho.ciclo(agora=AGORA)

    assert resultado.falhas == 1
    assert uow.fila_nuvem.contar_pendentes() == 1


def test_o_turno_e_o_movimento_vao_para_colecoes_proprias(
    espelho, nuvem, uow, caixa_aberto, gerente
):
    caixa_aberto.status = StatusCaixa.FECHADO
    caixa_aberto.fechado_em = AGORA
    uow.commit()

    espelho.ciclo(agora=AGORA)

    assert _sem_agregados(nuvem.envios) == [
        (f"restaurantes/{RESTAURANTE}/turnos", f"turno-{caixa_aberto.id}")
    ]


def test_a_poda_nao_toca_no_que_ainda_nao_subiu(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    sem_rede = ClienteQueRecusa()
    espelho = EspelhoDaNuvem(uow, sem_rede, RESTAURANTE)
    _venda_fechada(comandas, pagamentos, mesa, produto)
    espelho.ciclo(agora=AGORA)

    assert espelho.podar() == 0
    assert uow.fila_nuvem.contar_pendentes() == 1


# ----------------------------------------------------------------------
# A thread
# ----------------------------------------------------------------------


def test_sem_configuracao_de_nuvem_o_espelho_simplesmente_nao_sobe():
    """O caso normal de hoje, e não um erro: o PDV abre igual."""
    assert subir(None, RESTAURANTE) is None
    assert subir(ClienteDeMemoria(), None) is None
    assert subir(ClienteDeMemoria(), "") is None


def test_a_thread_e_daemon_e_encerra_quando_pedem(nuvem, uow):
    """Um espelho no meio de um POST não pode virar um `.exe` que fica no
    Gerenciador de Tarefas depois de o pai clicar no X.

    A fábrica de `UnitOfWork` é injetada para a thread abrir o banco em
    memória da suíte, e não o arquivo de produção — mas ela continua abrindo
    dentro da thread, que é a decisão que o desenho protege.
    """
    worker = WorkerDaNuvem(nuvem, RESTAURANTE, intervalo=0.01, abrir_uow=lambda: uow)
    worker.iniciar()
    try:
        assert worker._thread.daemon
        assert worker.vivo
    finally:
        worker.encerrar()
    assert not worker.vivo
