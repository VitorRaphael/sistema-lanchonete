"""A varredura que enfileira o que terminou (V2 Fase 3).

A promessa é dupla e as duas metades estão aqui: **nada que terminou fica de
fora** (nem o que terminou antes desta fase existir) e **nada entra duas vezes**.
"""

import json
from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import FormaPagamento, StatusCaixa, TipoMovimento
from sistema_lanchonete.domain.fila_nuvem import TipoDeEnvio
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.nuvem.coletor import ColetorDaNuvem
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.exceptions import RegraDeNegocioError
from sistema_lanchonete.services.pagamento_service import PagamentoService
from tests.conftest import PIN_GERENTE


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


@pytest.fixture
def coletor(uow):
    return ColetorDaNuvem(uow)


def _venda_fechada(comandas, pagamentos, mesa, produto):
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=1)
    pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal("10.00"))
    return comanda


def test_a_comanda_aberta_nao_sobe(coletor, comandas, mesa, produto, gerente, caixa_aberto, uow):
    """Estado vivo na nuvem criaria duas verdades sobre o mesmo dinheiro."""
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=2)

    assert coletor.varrer() == 0
    assert uow.fila_nuvem.contar_pendentes() == 0


def test_a_comanda_com_pagamento_parcial_nao_sobe(
    coletor, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    """Pagou uma parte, mas o cliente ainda pode pedir mais uma cerveja."""
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=2)
    pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal("10.00"))

    assert coletor.varrer() == 0


def test_a_venda_fechada_entra_na_fila_com_o_documento_montado(
    coletor, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)

    assert coletor.varrer() == 1

    linha = uow.fila_nuvem.buscar(TipoDeEnvio.VENDA, comanda.id)
    documento = json.loads(linha.documento)
    assert documento["valor_total"] == "10.00"
    assert documento["itens"][0]["produto"] == "X-Burger"


def test_varrer_duas_vezes_nao_duplica(
    coletor, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    """A autocorreção da varredura não pode custar uma venda dobrada no dashboard."""
    _venda_fechada(comandas, pagamentos, mesa, produto)

    assert coletor.varrer() == 1
    assert coletor.varrer() == 0
    assert uow.fila_nuvem.contar_pendentes() == 1


def test_a_venda_anterior_a_fase_3_e_encontrada(
    coletor, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    """É o motivo de ser varredura, e não gancho no service: gancho só pega o futuro."""
    _venda_fechada(comandas, pagamentos, mesa, produto)
    # A fila está vazia — como estaria na máquina do pai no dia em que a nuvem
    # for ligada pela primeira vez, com meses de venda já fechada no banco.
    assert uow.fila_nuvem.contar_pendentes() == 0

    assert coletor.enfileirar_tudo() == 1


def test_fechada_e_cancelada_sao_terminais(
    coletor, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    """A premissa que deixa a fila guardar um retrato em vez de reler a venda.

    Se um dia o domínio passar a permitir cancelar (ou reabrir) uma venda já
    fechada, este teste quebra — e é aqui que a próxima sessão descobre que o
    espelho precisa reenfileirar a linha, em vez de o dashboard do dono passar
    a mostrar faturamento maior que o do caixa em silêncio.
    """
    comanda = _venda_fechada(comandas, pagamentos, mesa, produto)
    coletor.varrer()

    with pytest.raises(RegraDeNegocioError):
        comandas.cancelar(comanda.id, "Erro de lançamento", PIN_GERENTE)
    with pytest.raises(RegraDeNegocioError):
        pagamentos.registrar(comanda.id, FormaPagamento.PIX, Decimal("1.00"))


def test_o_turno_so_sobe_depois_de_encerrado(coletor, uow, caixa_aberto, gerente):
    assert coletor.varrer() == 0

    caixa_aberto.status = StatusCaixa.FECHADO
    caixa_aberto.fechado_em = datetime(2026, 9, 25, 23, 0)
    uow.commit()

    assert coletor.varrer() == 1
    assert uow.fila_nuvem.buscar(TipoDeEnvio.TURNO, caixa_aberto.id) is not None


def test_o_movimento_nasce_concluido(coletor, uow, caixa_aberto, gerente):
    """Sangria registrada é dinheiro que já saiu da gaveta."""
    uow.movimentos.salvar(
        MovimentoCaixa(
            tipo=TipoMovimento.SANGRIA,
            valor=Decimal("50.00"),
            registrado_em=datetime(2026, 9, 25, 12, 0),
            caixa_id=caixa_aberto.id,
            usuario_id=gerente.id,
        )
    )
    uow.commit()

    assert coletor.varrer() == 1


def test_a_ordem_na_fila_e_a_de_chegada(
    coletor, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, uow
):
    """Quem esperou mais sobe primeiro — a mesma ordem que o worker vai ler."""
    primeira = _venda_fechada(comandas, pagamentos, mesa, produto)
    segunda = _venda_fechada(comandas, pagamentos, mesa, produto)
    coletor.varrer()

    prontos = uow.fila_nuvem.listar_prontos(datetime(2026, 9, 26))
    vendas = [i.entidade_id for i in prontos if i.tipo == TipoDeEnvio.VENDA]
    assert vendas == [primeira.id, segunda.id]
