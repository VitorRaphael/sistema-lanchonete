import pytest
from sqlalchemy import text

from sistema_lanchonete.services.exceptions import AcessoNegadoError, RegraDeNegocioError
from sistema_lanchonete.services.loja_config_service import (
    SENHA_LOGIN_PADRAO,
    SENHA_MASTER_PADRAO,
    SENHA_OPERACIONAL_PADRAO,
    LojaConfigService,
)


@pytest.fixture
def loja_config(uow):
    return LojaConfigService(uow)


def test_bootstrap_cria_singleton_com_senhas_padrao(loja_config):
    loja_config.validar_senha_master(SENHA_MASTER_PADRAO)
    loja_config.validar_senha_operacional(SENHA_OPERACIONAL_PADRAO)
    loja_config.validar_senha_login(SENHA_LOGIN_PADRAO)


def test_bootstrap_e_idempotente(uow, loja_config):
    loja_config.obter_ou_criar()
    loja_config.obter_ou_criar()
    assert len(uow.session.execute(text("SELECT id FROM loja_config")).all()) == 1


def test_senha_master_errada_nao_confere(loja_config):
    with pytest.raises(AcessoNegadoError):
        loja_config.validar_senha_master("000000")


def test_senha_operacional_errada_nao_confere(loja_config):
    with pytest.raises(AcessoNegadoError):
        loja_config.validar_senha_operacional("000000")


def test_alterar_senha_operacional_exige_senha_master(loja_config):
    with pytest.raises(AcessoNegadoError):
        loja_config.alterar_senha_operacional("senha-errada", "nova-senha-op")

    loja_config.alterar_senha_operacional(SENHA_MASTER_PADRAO, "nova-senha-op")
    loja_config.validar_senha_operacional("nova-senha-op")
    with pytest.raises(AcessoNegadoError):
        loja_config.validar_senha_operacional(SENHA_OPERACIONAL_PADRAO)


def test_alterar_senha_master_exige_cpf_do_dono(loja_config):
    with pytest.raises(RegraDeNegocioError):
        loja_config.alterar_senha_master("12345678901", "nova-senha-master")

    loja_config.definir_ou_alterar_cpf_dono(None, "123.456.789-01")
    loja_config.alterar_senha_master("12345678901", "nova-senha-master")
    loja_config.validar_senha_master("nova-senha-master")


def test_alterar_cpf_dono_exige_cpf_atual_depois_do_primeiro_cadastro(loja_config):
    loja_config.definir_ou_alterar_cpf_dono(None, "11122233344")

    with pytest.raises(RegraDeNegocioError):
        loja_config.definir_ou_alterar_cpf_dono(None, "55566677788")
    with pytest.raises(AcessoNegadoError):
        loja_config.definir_ou_alterar_cpf_dono("00000000000", "55566677788")

    loja_config.definir_ou_alterar_cpf_dono("11122233344", "55566677788")
    loja_config.validar_cpf_dono("55566677788")


def test_cpf_invalido_e_recusado(loja_config):
    with pytest.raises(RegraDeNegocioError):
        loja_config.definir_ou_alterar_cpf_dono(None, "123")


def test_senha_operacional_confere_nao_levanta_erro(loja_config):
    assert loja_config.senha_operacional_confere(SENHA_OPERACIONAL_PADRAO) is True
    assert loja_config.senha_operacional_confere("errada") is False


def test_senha_login_errada_nao_confere(loja_config):
    with pytest.raises(AcessoNegadoError):
        loja_config.validar_senha_login("000000")


def test_senha_login_confere_nao_levanta_erro(loja_config):
    assert loja_config.senha_login_confere(SENHA_LOGIN_PADRAO) is True
    assert loja_config.senha_login_confere("errada") is False


def test_alterar_senha_login_exige_operacional_ou_master(loja_config):
    with pytest.raises(AcessoNegadoError):
        loja_config.alterar_senha_login("senha-errada", "nova-senha-login")

    loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, "nova-senha-login")
    loja_config.validar_senha_login("nova-senha-login")
    with pytest.raises(AcessoNegadoError):
        loja_config.validar_senha_login(SENHA_LOGIN_PADRAO)


def test_alterar_senha_login_aceita_a_master_tambem(loja_config):
    loja_config.alterar_senha_login(SENHA_MASTER_PADRAO, "outra-nova-senha-login")
    loja_config.validar_senha_login("outra-nova-senha-login")


def test_mascarar_sempre_devolve_pontos():
    assert LojaConfigService.mascarar("qualquer-coisa") == "••••••••"
    assert LojaConfigService.mascarar() == "••••••••"


def test_detecta_senhas_padrao_pendentes_sem_coluna_nova(loja_config):
    from sistema_lanchonete.services.loja_config_service import (
        CAMPO_SENHA_LOGIN,
        CAMPO_SENHA_MASTER,
        CAMPO_SENHA_OPERACIONAL,
    )

    assert loja_config.tem_senha_padrao() is True
    assert set(loja_config.senhas_padrao_pendentes()) == {
        CAMPO_SENHA_LOGIN,
        CAMPO_SENHA_OPERACIONAL,
        CAMPO_SENHA_MASTER,
    }

    loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, "11223344")
    assert CAMPO_SENHA_LOGIN not in loja_config.senhas_padrao_pendentes()
    assert loja_config.tem_senha_padrao() is True

    loja_config.alterar_senha_operacional(SENHA_MASTER_PADRAO, "55667788")
    assert CAMPO_SENHA_OPERACIONAL not in loja_config.senhas_padrao_pendentes()
    assert loja_config.tem_senha_padrao() is True

    loja_config.definir_ou_alterar_cpf_dono(None, "12345678901")
    loja_config.alterar_senha_master("12345678901", "998877")
    assert loja_config.senhas_padrao_pendentes() == []
    assert loja_config.tem_senha_padrao() is False


def test_recusa_nova_senha_igual_a_padrao_em_qualquer_nivel(loja_config):
    loja_config.definir_ou_alterar_cpf_dono(None, "12345678901")

    with pytest.raises(RegraDeNegocioError, match="padrão"):
        loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, SENHA_LOGIN_PADRAO)

    with pytest.raises(RegraDeNegocioError, match="padrão"):
        loja_config.alterar_senha_operacional(SENHA_MASTER_PADRAO, SENHA_OPERACIONAL_PADRAO)

    with pytest.raises(RegraDeNegocioError, match="padrão"):
        loja_config.alterar_senha_master("12345678901", SENHA_MASTER_PADRAO)


# ---------------------------------------------------------------------------
# PVD teste: as senhas de fábrica valem (pedido do Vitor, 2026-11-23)
# ---------------------------------------------------------------------------


def _no_pvd_teste(monkeypatch, sim: bool = True) -> None:
    from sistema_lanchonete.services import loja_config_service as modulo

    monkeypatch.setattr(modulo, "pasta_de_teste", lambda: sim)


def test_no_pvd_teste_as_senhas_podem_voltar_para_as_de_fabrica(loja_config, monkeypatch):
    """No PVD teste (pasta de dados terminada em `_teste`) as senhas de fábrica
    servem para demonstrar e testar: trocar e voltar para elas tem que funcionar."""
    _no_pvd_teste(monkeypatch)
    loja_config.definir_ou_alterar_cpf_dono(None, "12345678901")
    loja_config.alterar_senha_master("12345678901", "11112222")
    loja_config.alterar_senha_master("12345678901", SENHA_MASTER_PADRAO)
    loja_config.alterar_senha_operacional(SENHA_MASTER_PADRAO, "33334444")
    loja_config.alterar_senha_operacional(SENHA_MASTER_PADRAO, SENHA_OPERACIONAL_PADRAO)
    loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, "55556666")
    loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, SENHA_LOGIN_PADRAO)

    assert loja_config.senha_master_confere(SENHA_MASTER_PADRAO)
    assert loja_config.senha_operacional_confere(SENHA_OPERACIONAL_PADRAO)
    assert loja_config.senha_login_confere(SENHA_LOGIN_PADRAO)


def test_no_pvd_teste_a_senha_de_fabrica_nao_obriga_troca_no_login(loja_config, monkeypatch):
    """Sem isto, voltar para a de fábrica no PVD teste prenderia todo login no
    diálogo obrigatório de troca (que é como a loja detecta "nunca trocou")."""
    _no_pvd_teste(monkeypatch)

    assert loja_config.tem_senha_padrao() is True
    assert loja_config.exige_troca_de_senha_de_fabrica() is False


def test_na_loja_a_senha_de_fabrica_continua_recusada_e_obrigatoria(loja_config, monkeypatch):
    _no_pvd_teste(monkeypatch, sim=False)

    assert loja_config.exige_troca_de_senha_de_fabrica() is True
    with pytest.raises(RegraDeNegocioError, match="padrão de fábrica"):
        loja_config.alterar_senha_login(SENHA_OPERACIONAL_PADRAO, SENHA_LOGIN_PADRAO)
