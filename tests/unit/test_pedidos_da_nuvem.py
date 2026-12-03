"""Os pedidos de quitação que o app do dono manda (V2 Fase 4, etapa 2).

É a primeira vez que algo vindo de fora altera dinheiro no PDV, então o que se
prende aqui é o que não pode falhar: nunca aplicar duas vezes, nunca recusar um
pedido que já foi aplicado, nunca deixar uma baixa pela metade, e a nuvem fora do
ar nunca virar erro.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import FormaPagamento
from sistema_lanchonete.nuvem.cliente import ErroDaNuvem, PedidosEmMemoria, PedidosQueRecusam
from sistema_lanchonete.nuvem.pedidos import (
    TENTATIVAS_ATE_RECUSAR,
    USUARIO_DO_APP,
    ProcessadorDePedidos,
)
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.exceptions import NaoAutorizadoError, RegraDeNegocioError
from sistema_lanchonete.services.pagamento_service import PagamentoService
from tests.conftest import PIN_GERENTE

D = Decimal
COLECAO = "restaurantes/loja/pedidos"
ASSINATURA = '{"v":1,"w":400,"h":150,"tracos":[[[10,90],[50,60],[90,110],[130,70]]]}'
AGORA = datetime(2026, 10, 31, 14, 0)


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


@pytest.fixture
def nuvem():
    return PedidosEmMemoria()


@pytest.fixture
def processador(uow, nuvem):
    return ProcessadorDePedidos(uow, nuvem, "loja")


@pytest.fixture
def devendo(uow, comandas, pagamentos, produto, funcionario, gerente, caixa_aberto):
    """O funcionário com duas retiradas em aberto; devolve o saldo."""
    for quantidade in (2, 1):
        comanda = comandas.abrir_balcao()
        comandas.lancar_item(comanda.id, produto.id, quantidade)
        pagamentos.registrar(
            comanda.id, FormaPagamento.CONSUMO_INTERNO, D(produto.preco) * quantidade,
            traco_assinatura=ASSINATURA, funcionario_consumo_id=funcionario.id,
        )
    return pagamentos.calcular_saldo_devedor(funcionario.id)


def _pedido(nuvem, pid, funcionario_id, modo="TOTAL", valor=None, **extra):
    dados = {
        "tipo": "QUITACAO_CONSUMO", "status": "PENDENTE", "funcionario_id": funcionario_id,
        "modo": modo, "valor": valor, "criado_por": "dono@loja.com", **extra,
    }
    nuvem.semear(COLECAO, pid, dados)


def _doc(nuvem, pid):
    return nuvem.pedidos[(COLECAO, pid)]


# -- aplicar ---------------------------------------------------------------------------


def test_quitar_o_total_zera_a_divida_registra_e_responde(
    uow, nuvem, processador, pagamentos, funcionario, devendo
):
    _pedido(nuvem, "p1", funcionario.id)
    r = processador.ciclo(AGORA)

    assert (r.lidos, r.aplicados, r.recusados, r.respondidos) == (1, 1, 0, 1)
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == D("0.00")
    doc = _doc(nuvem, "p1")
    assert doc["status"] == "APLICADO" and doc["motivo"] is None
    assert doc["valor_aplicado"] == f"{devendo:.2f}" and doc["saldo_depois"] == "0.00"
    # o que o dono mandou continua lá: a resposta só acrescenta
    assert (doc["modo"], doc["criado_por"], doc["funcionario_id"]) == ("TOTAL", "dono@loja.com", funcionario.id)
    registro = uow.pedidos_remotos.buscar("p1")
    assert registro.status == "APLICADO" and registro.respondido_em == AGORA and registro.quitacao_id


def test_quitar_parcial_abate_so_o_valor_e_deixa_o_resto(
    nuvem, processador, pagamentos, funcionario, devendo
):
    _pedido(nuvem, "p1", funcionario.id, "PARCIAL", "1.00")
    processador.ciclo(AGORA)
    assert _doc(nuvem, "p1")["status"] == "APLICADO"
    assert _doc(nuvem, "p1")["valor_aplicado"] == "1.00"
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo - D("1.00")
    assert _doc(nuvem, "p1")["saldo_depois"] == f"{devendo - D('1.00'):.2f}"


def test_a_quitacao_consta_como_autorizada_pelo_usuario_do_app_que_nao_loga(
    uow, auth, nuvem, processador, funcionario, devendo
):
    _pedido(nuvem, "p1", funcionario.id)
    processador.ciclo(AGORA)
    usuario = uow.usuarios.buscar_por_nome(USUARIO_DO_APP)
    assert usuario.ativo is False
    (quitacao,) = uow.quitacoes.listar_por_funcionario(funcionario.id)
    assert quitacao.autorizado_por_id == usuario.id
    assert usuario.id not in [u.id for u in uow.usuarios.listar_ativos()]
    with pytest.raises((NaoAutorizadoError, RegraDeNegocioError)):
        auth.login_como(usuario.id, PIN_GERENTE)


def test_os_dois_pedidos_do_mesmo_ciclo_se_enxergam_o_segundo_ve_o_saldo_do_primeiro(
    nuvem, processador, funcionario, devendo
):
    _pedido(nuvem, "p1", funcionario.id)
    _pedido(nuvem, "p2", funcionario.id)
    r = processador.ciclo(AGORA)
    assert (r.aplicados, r.recusados) == (1, 1)
    assert _doc(nuvem, "p2")["status"] == "RECUSADO"
    assert "não tem consumo em aberto" in _doc(nuvem, "p2")["motivo"]


# -- recusar ----------------------------------------------------------------------------


def test_valor_maior_que_o_saldo_e_recusado_com_o_motivo_e_nada_muda(
    uow, nuvem, processador, pagamentos, funcionario, devendo
):
    _pedido(nuvem, "p1", funcionario.id, "PARCIAL", f"{devendo + D('0.01'):.2f}")
    r = processador.ciclo(AGORA)
    assert (r.aplicados, r.recusados) == (0, 1)
    assert _doc(nuvem, "p1")["status"] == "RECUSADO"
    assert "passa do consumo em aberto" in _doc(nuvem, "p1")["motivo"]
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo
    assert uow.quitacoes.listar_por_funcionario(funcionario.id) == []
    assert uow.usuarios.buscar_por_nome(USUARIO_DO_APP) is None  # nem o usuário nasce à toa


def test_funcionario_que_nao_deve_nada_ou_nao_existe(nuvem, processador, funcionario, gerente):
    _pedido(nuvem, "sem-divida", funcionario.id)
    _pedido(nuvem, "fantasma", 99999)
    processador.ciclo(AGORA)
    assert _doc(nuvem, "sem-divida")["status"] == "RECUSADO"
    assert _doc(nuvem, "fantasma")["status"] == "RECUSADO"


@pytest.mark.parametrize(
    ("campos", "trecho"),
    [
        ({"tipo": "OUTRA_COISA"}, "tipo de pedido"),
        ({"tipo": None}, "tipo de pedido"),
        ({"funcionario_id": "7"}, "qual funcionário"),
        ({"funcionario_id": True}, "qual funcionário"),
        ({"funcionario_id": None}, "qual funcionário"),
        ({"modo": "QUASE"}, "total ou parcial"),
        ({"modo": None}, "total ou parcial"),
        ({"modo": "PARCIAL", "valor": None}, "não foi informado"),
        ({"modo": "PARCIAL", "valor": 10.5}, "não foi informado"),  # float nunca vira dinheiro
        ({"modo": "PARCIAL", "valor": "abc"}, "inválido"),
        ({"modo": "PARCIAL", "valor": "0"}, "inválido"),
        ({"modo": "PARCIAL", "valor": "-5.00"}, "inválido"),
        ({"modo": "PARCIAL", "valor": "1.005"}, "inválido"),  # fração de centavo
        ({"modo": "PARCIAL", "valor": "NaN"}, "inválido"),
        ({"modo": "PARCIAL", "valor": "Infinity"}, "inválido"),
    ],
)
def test_pedido_torto_e_recusado_e_nunca_derruba_nem_altera_nada(
    nuvem, processador, pagamentos, funcionario, devendo, campos, trecho
):
    base = {"tipo": "QUITACAO_CONSUMO", "status": "PENDENTE", "funcionario_id": funcionario.id,
            "modo": "TOTAL", "valor": None}
    nuvem.semear(COLECAO, "p1", {**base, **campos})
    processador.ciclo(AGORA)
    assert _doc(nuvem, "p1")["status"] == "RECUSADO"
    assert trecho in _doc(nuvem, "p1")["motivo"]
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo


# -- idempotência -------------------------------------------------------------------------


class _RespostaQueFalhaUmaVez(PedidosEmMemoria):
    def __init__(self):
        super().__init__()
        self.falhar = True

    def responder(self, colecao, pedido_id, campos):
        if self.falhar:
            raise ErroDaNuvem("caiu na hora de responder")
        super().responder(colecao, pedido_id, campos)


def test_resposta_que_falha_nao_reaplica_e_reenvia_o_mesmo_resultado(
    uow, pagamentos, funcionario, devendo
):
    """Aplicou, a internet caiu, o pedido segue PENDENTE na nuvem: o ciclo seguinte
    NÃO pode aplicar de novo — nem reavaliar e responder 'recusado: passa do saldo'."""
    nuvem = _RespostaQueFalhaUmaVez()
    processador = ProcessadorDePedidos(uow, nuvem, "loja")
    _pedido(nuvem, "p1", funcionario.id)

    r1 = processador.ciclo(AGORA)
    assert (r1.aplicados, r1.respondidos) == (1, 0)
    assert _doc(nuvem, "p1")["status"] == "PENDENTE"  # a nuvem ainda não soube
    assert uow.pedidos_remotos.buscar("p1").respondido_em is None

    nuvem.falhar = False
    r2 = processador.ciclo(AGORA)
    assert (r2.aplicados, r2.recusados, r2.respondidos) == (0, 0, 1)
    assert _doc(nuvem, "p1")["status"] == "APLICADO"
    assert _doc(nuvem, "p1")["valor_aplicado"] == f"{devendo:.2f}"
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == D("0.00")
    assert len(uow.quitacoes.listar_por_funcionario(funcionario.id)) == 1  # uma só


def test_o_mesmo_pedido_visto_de_novo_nao_e_aplicado_de_novo(
    uow, nuvem, processador, pagamentos, funcionario, devendo
):
    _pedido(nuvem, "p1", funcionario.id, "PARCIAL", "1.00")
    processador.ciclo(AGORA)
    nuvem.pedidos[(COLECAO, "p1")]["status"] = "PENDENTE"  # como se a nuvem o devolvesse
    processador.ciclo(AGORA)
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo - D("1.00")
    assert len(uow.quitacoes.listar_por_funcionario(funcionario.id)) == 1
    # Pulado de propósito e SEM erro: a chave primária do registro é a segunda
    # barreira (o banco recusaria), mas ela só pode ser o cinto — o suspensório é
    # a checagem explícita. Sem ela, o pedido cairia aqui como falha inesperada.
    assert processador._falhas == {}


def test_o_registro_sobrevive_a_um_processador_novo(
    uow, nuvem, pagamentos, funcionario, devendo
):
    """O PDV fechou e abriu no meio: a memória some, o banco não."""
    _pedido(nuvem, "p1", funcionario.id, "PARCIAL", "1.00")
    ProcessadorDePedidos(uow, nuvem, "loja").ciclo(AGORA)
    nuvem.pedidos[(COLECAO, "p1")]["status"] = "PENDENTE"
    ProcessadorDePedidos(uow, nuvem, "loja").ciclo(AGORA)
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo - D("1.00")


# -- falhas -----------------------------------------------------------------------------------


def test_nuvem_fora_do_ar_nao_levanta_e_nao_altera_nada(uow, pagamentos, funcionario, devendo):
    r = ProcessadorDePedidos(uow, PedidosQueRecusam(), "loja").ciclo(AGORA)
    assert (r.lidos, r.aplicados, r.respondidos) == (0, 0, 0)
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo


def test_falha_ao_registrar_desfaz_a_baixa_inteira(
    uow, nuvem, pagamentos, funcionario, devendo, monkeypatch
):
    """A baixa e o registro são UMA transação: se o registro não entra, a baixa não fica."""
    processador = ProcessadorDePedidos(uow, nuvem, "loja")
    original = uow.pedidos_remotos.salvar

    def quebra_o_registro_aplicado(registro):
        if registro.status == "APLICADO":
            raise RuntimeError("banco travou")
        return original(registro)

    monkeypatch.setattr(uow.pedidos_remotos, "salvar", quebra_o_registro_aplicado)
    _pedido(nuvem, "p1", funcionario.id)
    r = processador.ciclo(AGORA)

    assert (r.aplicados, r.recusados) == (0, 0)
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo  # nada ficou pela metade
    assert uow.quitacoes.listar_por_funcionario(funcionario.id) == []
    assert _doc(nuvem, "p1")["status"] == "PENDENTE"  # fica para tentar de novo


def test_pedido_que_sempre_quebra_e_recusado_depois_de_algumas_tentativas(
    uow, nuvem, pagamentos, funcionario, devendo, monkeypatch
):
    processador = ProcessadorDePedidos(uow, nuvem, "loja")
    original = uow.pedidos_remotos.salvar

    def quebra_o_registro_aplicado(registro):
        if registro.status == "APLICADO":
            raise RuntimeError("quebra sempre")
        return original(registro)

    monkeypatch.setattr(uow.pedidos_remotos, "salvar", quebra_o_registro_aplicado)
    _pedido(nuvem, "p1", funcionario.id)
    for _ in range(TENTATIVAS_ATE_RECUSAR - 1):
        processador.ciclo(AGORA)
        assert _doc(nuvem, "p1")["status"] == "PENDENTE"
    processador.ciclo(AGORA)

    assert _doc(nuvem, "p1")["status"] == "RECUSADO"
    assert "Nada foi alterado" in _doc(nuvem, "p1")["motivo"]
    assert pagamentos.calcular_saldo_devedor(funcionario.id) == devendo


def test_so_olha_pedidos_pendentes(nuvem, processador, funcionario, devendo):
    nuvem.semear(COLECAO, "velho", {"status": "APLICADO", "tipo": "QUITACAO_CONSUMO", "funcionario_id": funcionario.id, "modo": "TOTAL"})
    r = processador.ciclo(AGORA)
    assert r.lidos == 0
