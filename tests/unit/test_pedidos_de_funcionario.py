"""Cadastrar, editar e demitir funcionário pelo app do dono.

O que se prende: o pedido aplica e responde, recusa com motivo, e DEMITIR nunca
apaga — o histórico de vendas e consumo do funcionário continua no banco.
"""

from datetime import datetime

import pytest

from sistema_lanchonete.nuvem.cliente import PedidosEmMemoria
from sistema_lanchonete.nuvem.pedidos import ProcessadorDePedidos

COLECAO = "restaurantes/loja/pedidos"
AGORA = datetime(2026, 11, 1, 14, 0)


@pytest.fixture
def nuvem():
    return PedidosEmMemoria()


@pytest.fixture
def processador(uow, nuvem):
    return ProcessadorDePedidos(uow, nuvem, "loja")


def _pedir(nuvem, pid, tipo, **campos):
    nuvem.semear(COLECAO, pid, {"tipo": tipo, "status": "PENDENTE", "criado_por": "dono@loja.com", **campos})


def _doc(nuvem, pid):
    return nuvem.pedidos[(COLECAO, pid)]


def test_cadastra_um_funcionario_ativo(uow, nuvem, processador):
    _pedir(nuvem, "c1", "FUNCIONARIO_CRIAR", nome="  Marta Lopes ", cargo="Cozinha", telefone="11 99999-0000")
    r = processador.ciclo(AGORA)
    assert (r.aplicados, r.recusados) == (1, 0)
    novo = next(f for f in uow.funcionarios.listar_todos() if f.nome == "Marta Lopes")
    assert novo.ativo and novo.cargo == "Cozinha" and novo.telefone == "11 99999-0000"
    assert _doc(nuvem, "c1")["status"] == "APLICADO"


def test_recusa_nome_repetido_cargo_invalido_e_nome_vazio(nuvem, processador, funcionario):
    _pedir(nuvem, "a", "FUNCIONARIO_CRIAR", nome=funcionario.nome.upper())
    _pedir(nuvem, "b", "FUNCIONARIO_CRIAR", nome="Novo", cargo="Astronauta")
    _pedir(nuvem, "c", "FUNCIONARIO_CRIAR", nome="   ")
    processador.ciclo(AGORA)
    for pid in "abc":
        assert _doc(nuvem, pid)["status"] == "RECUSADO" and _doc(nuvem, pid)["motivo"]


def test_edita_o_cadastro(uow, nuvem, processador, funcionario):
    _pedir(nuvem, "e1", "FUNCIONARIO_EDITAR", funcionario_id=funcionario.id, nome="Nome Novo", cargo="Cozinha")
    processador.ciclo(AGORA)
    assert _doc(nuvem, "e1")["status"] == "APLICADO"
    assert uow.funcionarios.buscar_por_id(funcionario.id).nome == "Nome Novo"


def test_demitir_desliga_mas_nao_apaga(uow, nuvem, processador, funcionario):
    _pedir(nuvem, "d1", "FUNCIONARIO_DEMITIR", funcionario_id=funcionario.id)
    processador.ciclo(AGORA)
    assert _doc(nuvem, "d1")["status"] == "APLICADO"
    guardado = uow.funcionarios.buscar_por_id(funcionario.id)
    assert guardado is not None and guardado.ativo is False  # a linha (e o histórico) continua

    _pedir(nuvem, "d2", "FUNCIONARIO_DEMITIR", funcionario_id=funcionario.id)
    processador.ciclo(AGORA)
    assert _doc(nuvem, "d2")["status"] == "RECUSADO"  # já estava desligado

    _pedir(nuvem, "d3", "FUNCIONARIO_EDITAR", funcionario_id=funcionario.id, nome="Tentando")
    processador.ciclo(AGORA)
    assert _doc(nuvem, "d3")["status"] == "RECUSADO"  # desligado não se edita


def test_funcionario_inexistente_e_recusado(nuvem, processador):
    _pedir(nuvem, "x", "FUNCIONARIO_DEMITIR", funcionario_id=99999)
    processador.ciclo(AGORA)
    assert _doc(nuvem, "x")["status"] == "RECUSADO"
