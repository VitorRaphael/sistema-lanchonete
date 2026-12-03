"""A6-03: desativar um funcionário também desativa o login de mesmo nome.

`excluir` e o pedido FUNCIONARIO_DEMITIR do app já faziam isso; `desativar`
(botão "Desativar" da tela de Funcionários) deixava o `Usuario` homônimo
ativo, e ele continuava entrando no PDV.
"""

from __future__ import annotations

import pytest

from sistema_lanchonete.domain.enums import PerfilUsuario
from sistema_lanchonete.services.exceptions import NaoAutorizadoError, RegraDeNegocioError
from tests.conftest import PIN_GERENTE


@pytest.fixture
def par(auth, funcionarios, gerente):
    """O funcionário e o login com o mesmo nome, como o seed os cria."""
    login = auth.criar_usuario("Caixa Turno - Noite", PerfilUsuario.OPERADOR_CAIXA)
    pessoa = funcionarios.criar("Caixa Turno - Noite", "Caixa", None, "T2 · Noite · 17h–01h")
    return pessoa, login


def test_funcionario_desativado_nao_consegue_logar(auth, funcionarios, par):
    pessoa, login = par

    funcionarios.desativar(pessoa.id)

    with pytest.raises(NaoAutorizadoError):
        auth.login_como(login.id, PIN_GERENTE)
    assert login.id not in [u.id for u in auth.listar_ativos()]


def test_ativar_o_funcionario_devolve_o_login(auth, funcionarios, par):
    pessoa, login = par
    funcionarios.desativar(pessoa.id)

    funcionarios.ativar(pessoa.id)

    assert auth.login_como(login.id, PIN_GERENTE).id == login.id


def test_desativar_o_ultimo_gerente_e_recusado_sem_mudar_nada(uow, auth, funcionarios, gerente):
    """A mesma trava do `excluir`: sem gerente ativo o sistema trava de vez."""
    pessoa = funcionarios.criar("Gerente", "Gerente")

    with pytest.raises(RegraDeNegocioError, match="último gerente"):
        funcionarios.desativar(pessoa.id)

    uow.session.rollback()
    assert funcionarios.buscar(pessoa.id).ativo is True
    assert auth.buscar_usuario(gerente.id).ativo is True


def test_funcionario_sem_login_so_desativa_o_cadastro(funcionarios, funcionario):
    funcionarios.desativar(funcionario.id)

    assert funcionarios.buscar(funcionario.id).ativo is False
