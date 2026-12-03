"""Os Avisos do app do dono: caixa, movimentações e cancelamentos por AÇÃO."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import TipoMovimento
from sistema_lanchonete.domain.fila_nuvem import TipoDeEnvio
from sistema_lanchonete.nuvem.avisos_do_dono import ESPERA_DA_ACAO, ColetorDeAvisos
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria
from sistema_lanchonete.nuvem.worker import EspelhoDaNuvem
from sistema_lanchonete.services.caixa_service import CaixaService
from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar


@pytest.fixture
def caixas(uow, auth, gerente):
    return CaixaService(uow, auth)


@pytest.fixture
def comandas(uow, auth, gerente):
    return ComandaService(uow, auth)


def _coletor(uow, caixas):
    return ColetorDeAvisos(uow, lambda caixa_id: caixas.resumo(caixa_id).diferenca_total)


def _depois():
    return datetime.now() + ESPERA_DA_ACAO + timedelta(seconds=1)


def _avisos(uow, tipo):
    linhas = [i for i in uow.fila_nuvem.listar_prontos(_depois(), limite=500) if i.tipo == tipo]
    return [json.loads(i.documento) for i in linhas]


def test_abertura_e_fechamento_certo(uow, caixas):
    caixa = caixas.abrir(Decimal("100.00"))
    caixas.fechar(caixa.id, Decimal("100.00"), Decimal("0.00"), ignorar_comandas_abertas=True)

    assert _coletor(uow, caixas).varrer(_depois()) == 2

    [abertura] = _avisos(uow, TipoDeEnvio.AVISO_ABERTURA)
    assert abertura["tipo"] == "ABERTURA"
    assert abertura["valor"] == "100.00"
    assert abertura["quem"] == "Gerente"
    assert abertura["id"] == f"aviso_abertura-{caixa.id}"
    [fechamento] = _avisos(uow, TipoDeEnvio.AVISO_FECHAMENTO)
    assert fechamento["situacao"] == "EXATO"
    assert fechamento["titulo"] == "Caixa fechado certo"


@pytest.mark.parametrize(
    "contado, situacao, titulo",
    [
        ("90.00", "FALTA", "Caixa fechado faltando R$ 10.00"),
        ("112.50", "SOBRA", "Caixa fechado sobrando R$ 12.50"),
    ],
)
def test_fechamento_com_sobra_ou_falta(uow, caixas, contado, situacao, titulo):
    caixa = caixas.abrir(Decimal("100.00"))
    caixas.fechar(caixa.id, Decimal(contado), Decimal("0.00"), ignorar_comandas_abertas=True)
    _coletor(uow, caixas).varrer(_depois())

    [fechamento] = _avisos(uow, TipoDeEnvio.AVISO_FECHAMENTO)
    assert (fechamento["situacao"], fechamento["titulo"]) == (situacao, titulo)


def test_sangria_reforco_e_despesa_viram_aviso(uow, caixas):
    caixas.abrir(Decimal("100.00"))
    caixas.registrar_movimento(TipoMovimento.SANGRIA, Decimal("50.00"), "Envio ao cofre")
    caixas.registrar_movimento(TipoMovimento.REFORCO, Decimal("20.00"))
    caixas.registrar_movimento(TipoMovimento.DESPESA, Decimal("8.00"), "Gelo")
    _coletor(uow, caixas).varrer(_depois())

    avisos = _avisos(uow, TipoDeEnvio.AVISO_MOVIMENTO)
    assert [(a["tipo"], a["titulo"], a["texto"]) for a in avisos] == [
        ("SANGRIA", "Sangria de R$ 50.00", "Envio ao cofre"),
        ("REFORCO", "Reforço de R$ 20.00", "Sem descrição"),
        ("DESPESA", "Despesa de R$ 8.00", "Gelo"),
    ]


def _comanda_com(comandas, mesa, produto, quantidade):
    comanda = comandas.abrir_por_mesa(mesa.id)
    itens = comandas.lancar_itens(comanda.id, [ItemParaLancar(produto_id=produto.id, quantidade=1)] * quantidade)
    return comanda, itens


def test_cancelar_tres_itens_de_uma_vez_e_um_aviso_so(uow, caixas, comandas, gerente, mesa, produto):
    caixas.abrir(Decimal("100.00"))
    _, itens = _comanda_com(comandas, mesa, produto, 4)
    for item in itens[:3]:
        comandas.cancelar_item_autorizado(item.id, "Cliente desistiu", gerente)

    _coletor(uow, caixas).varrer(_depois())

    [aviso] = _avisos(uow, TipoDeEnvio.AVISO_CANCELAMENTO)
    assert aviso["escopo"] == "ITENS"
    assert aviso["titulo"] == "Cancelamento · Mesa 01"
    assert aviso["texto"] == "3x X-Burger"
    assert aviso["valor"] == "30.00"
    assert aviso["motivo"] == "Cliente desistiu"
    assert aviso["quem"] == "Gerente"


def test_cancelar_a_conta_inteira_e_um_aviso_de_conta(uow, caixas, comandas, gerente, mesa, produto):
    caixas.abrir(Decimal("100.00"))
    comanda, _ = _comanda_com(comandas, mesa, produto, 2)
    comandas.cancelar_autorizado(comanda.id, "Mesa foi embora", gerente)

    _coletor(uow, caixas).varrer(_depois())

    [aviso] = _avisos(uow, TipoDeEnvio.AVISO_CANCELAMENTO)
    assert aviso["escopo"] == "CONTA"
    assert aviso["titulo"] == "Conta cancelada · Mesa 01"
    assert aviso["itens"] == [{"produto": "X-Burger", "quantidade": 2, "valor": "20.00"}]


def test_acao_que_acabou_de_acontecer_espera_para_nao_subir_pela_metade(
    uow, caixas, comandas, gerente, mesa, produto
):
    caixas.abrir(Decimal("100.00"))
    _, itens = _comanda_com(comandas, mesa, produto, 1)
    comandas.cancelar_item_autorizado(itens[0].id, "Erro", gerente)

    coletor = _coletor(uow, caixas)
    coletor.varrer(datetime.now())
    assert _avisos(uow, TipoDeEnvio.AVISO_CANCELAMENTO) == []
    coletor.varrer(_depois())
    assert len(_avisos(uow, TipoDeEnvio.AVISO_CANCELAMENTO)) == 1


def test_motivos_diferentes_sao_acoes_diferentes(uow, caixas, comandas, gerente, mesa, produto):
    caixas.abrir(Decimal("100.00"))
    _, itens = _comanda_com(comandas, mesa, produto, 2)
    comandas.cancelar_item_autorizado(itens[0].id, "Erro", gerente)
    comandas.cancelar_item_autorizado(itens[1].id, "Queimou", gerente)

    _coletor(uow, caixas).varrer(_depois())

    assert len(_avisos(uow, TipoDeEnvio.AVISO_CANCELAMENTO)) == 2


def test_varrer_de_novo_nao_duplica_e_historico_velho_nao_sobe(uow, caixas):
    caixas.abrir(Decimal("100.00"))
    coletor = _coletor(uow, caixas)

    assert coletor.varrer(_depois()) == 1
    assert coletor.varrer(_depois()) == 0
    # Dez dias depois, a mesma abertura já não é notícia.
    assert ColetorDeAvisos(uow, lambda _: None)._aberturas(datetime.now() + timedelta(days=1), _depois()) == 0


def test_o_espelho_sobe_os_avisos_na_colecao_avisos(uow, caixas):
    caixas.abrir(Decimal("100.00"))
    caixas.registrar_movimento(TipoMovimento.SANGRIA, Decimal("50.00"), "Cofre")
    cliente = ClienteDeMemoria()

    enviados = EspelhoDaNuvem(uow, cliente, "dev").ciclo_dos_avisos(_depois())

    assert enviados == 2
    ids = sorted(doc_id for col, doc_id in cliente.envios if col == "restaurantes/dev/avisos")
    assert ids[0].startswith("aviso_abertura-") and ids[1].startswith("aviso_movimento-")


def test_o_ciclo_curto_tambem_publica_a_chave_do_dono(uow):
    """IP trocado: o dono não pode esperar o ciclo de 2 minutos para achar o caixa."""
    cliente = ClienteDeMemoria()
    espelho = EspelhoDaNuvem(uow, cliente, "dev", lambda: "http://192.168.100.118:8000")

    espelho.ciclo_dos_avisos(_depois())

    assert cliente.documentos[("restaurantes/dev/rede", "local")]["url"] == "http://192.168.100.118:8000"
