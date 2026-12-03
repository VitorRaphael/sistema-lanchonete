"""A configuração da nuvem (V2 Fase 3): ausência não é erro.

Todo caminho que não dá para usar termina igual — `None`, log, e o PDV abrindo.
O teste que mais importa é o último: nenhuma entrada quebrada levanta exceção,
porque isto roda no boot, antes de a janela existir.
"""

from __future__ import annotations

import json

import pytest

from sistema_lanchonete.nuvem.credenciais import (
    NOME_DA_CONFIGURACAO,
    NOME_PADRAO_DA_CREDENCIAL,
    carregar,
)


def montar(tmp_path, configuracao: dict | str, com_credencial: bool = True):
    pasta = tmp_path / "nuvem"
    pasta.mkdir()
    arquivo = pasta / NOME_DA_CONFIGURACAO
    texto = configuracao if isinstance(configuracao, str) else json.dumps(configuracao)
    arquivo.write_text(texto, encoding="utf-8")
    if com_credencial:
        (pasta / NOME_PADRAO_DA_CREDENCIAL).write_text("{}", encoding="utf-8")
    return arquivo


def test_configuracao_completa(tmp_path):
    arquivo = montar(tmp_path, {"projeto_id": "turing-prod", "restaurante_id": "foodtruck"})
    config = carregar(arquivo)
    assert config is not None
    assert (config.projeto_id, config.restaurante_id) == ("turing-prod", "foodtruck")
    assert config.arquivo_da_credencial == arquivo.parent / NOME_PADRAO_DA_CREDENCIAL


def test_sem_arquivo_e_o_caso_normal(tmp_path):
    """Toda máquina que não é a do dono cai aqui, e não pode reclamar."""
    assert carregar(tmp_path / "nao-existe.json") is None


def test_credencial_pode_ser_apontada_por_nome(tmp_path):
    arquivo = montar(
        tmp_path,
        {"projeto_id": "p", "restaurante_id": "r", "credencial": "chave-do-dono.json"},
    )
    (arquivo.parent / "chave-do-dono.json").write_text("{}", encoding="utf-8")
    config = carregar(arquivo)
    assert config is not None
    assert config.arquivo_da_credencial.name == "chave-do-dono.json"


def test_caminho_relativo_e_resolvido_ao_lado_da_configuracao(tmp_path):
    """Assim o par anda junto quando alguém copia a pasta inteira para outra máquina."""
    arquivo = montar(tmp_path, {"projeto_id": "p", "restaurante_id": "r"})
    config = carregar(arquivo)
    assert config is not None
    assert config.arquivo_da_credencial.parent == arquivo.parent


def test_credencial_ausente_desliga(tmp_path):
    """Configurado mas sem a chave no disco é um espelho que nunca enviaria nada."""
    arquivo = montar(
        tmp_path, {"projeto_id": "p", "restaurante_id": "r"}, com_credencial=False
    )
    assert carregar(arquivo) is None


@pytest.mark.parametrize(
    "configuracao",
    [
        {"restaurante_id": "r"},
        {"projeto_id": "p"},
        {"projeto_id": "", "restaurante_id": "r"},
        {"projeto_id": "p", "restaurante_id": "   "},
    ],
)
def test_id_faltando_desliga(tmp_path, configuracao):
    """Sem os dois ids não há caminho `restaurantes/{id}/vendas` para escrever."""
    assert carregar(montar(tmp_path, configuracao)) is None


@pytest.mark.parametrize("bruto", ["{quebrado", "[]", '"texto"', ""])
def test_arquivo_ilegivel_desliga_sem_levantar(tmp_path, bruto):
    """Isto roda no boot: uma exceção aqui seria o PDV não abrindo por causa da nuvem."""
    assert carregar(montar(tmp_path, bruto)) is None


# -- a chave da quitação pelo app (desligada por padrão) --------------------------------------


def _com(tmp_path, extra):
    base = {"projeto_id": "p", "restaurante_id": "r"}
    return carregar(montar(tmp_path, {**base, **extra}))


def test_a_quitacao_remota_vem_desligada(tmp_path):
    assert _com(tmp_path, {}).quitacao_remota is False


@pytest.mark.parametrize("valor", [False, "true", "sim", 1, None, "True"])
def test_so_o_booleano_true_liga_a_quitacao_remota(tmp_path, valor):
    assert _com(tmp_path, {"quitacao_remota": valor}).quitacao_remota is False


def test_true_liga_a_quitacao_remota(tmp_path):
    assert _com(tmp_path, {"quitacao_remota": True}).quitacao_remota is True
