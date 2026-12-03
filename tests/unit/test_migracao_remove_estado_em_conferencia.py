"""A migration que tira o estado `EM_CONFERENCIA` e a coluna `em_conferencia_em`.

Roda a cadeia de migrations de verdade, num banco em arquivo temporário, parando
na revisão anterior para plantar uma comanda em conferência (o que a máquina do
pai pode ter no dia da atualização) e subindo uma revisão para conferir o efeito.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config

import sistema_lanchonete

REVISAO_ANTERIOR = "b8c4e1a92d05"
REVISAO = "c7e2a9f4b613"

COMANDAS = [(1, "ABERTA"), (2, "EM_CONFERENCIA"), (3, "FECHADA"), (4, "CANCELADA")]


def _config(arquivo, monkeypatch) -> Config:
    raiz = Path(sistema_lanchonete.__file__).resolve().parents[2]
    monkeypatch.setenv("SISTEMA_LANCHONETE_DB", str(arquivo))
    config = Config(str(raiz / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{arquivo}")
    return config


@pytest.fixture
def banco(tmp_path, monkeypatch):
    from alembic import command

    arquivo = tmp_path / "conferencia.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)

    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conexao:
        conexao.execute(
            sa.text(
                "INSERT INTO caixas (id, status, valor_abertura, aberto_em) "
                "VALUES (1, 'ABERTO', 100, '2026-11-24 17:00:00')"
            )
        )
        for comanda_id, status in COMANDAS:
            conexao.execute(
                sa.text(
                    "INSERT INTO comandas (id, status, aberta_em, em_conferencia_em, usuario_id, caixa_id) "
                    "VALUES (:id, :status, '2026-11-24 17:10:00', :conferencia, 1, 1)"
                ),
                {
                    "id": comanda_id,
                    "status": status,
                    "conferencia": "2026-11-24 17:30:00" if status == "EM_CONFERENCIA" else None,
                },
            )
    yield config, engine
    engine.dispose()


def _status(engine) -> dict[int, str]:
    with engine.connect() as conexao:
        return {i: s for i, s in conexao.execute(sa.text("SELECT id, status FROM comandas"))}


def test_a_comanda_em_conferencia_volta_para_aberta_e_o_resto_fica_como_estava(banco):
    from alembic import command

    config, engine = banco

    command.upgrade(config, REVISAO)

    assert _status(engine) == {1: "ABERTA", 2: "ABERTA", 3: "FECHADA", 4: "CANCELADA"}


def test_a_coluna_em_conferencia_em_sai(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)

    colunas = {c["name"] for c in sa.inspect(engine).get_columns("comandas")}
    assert "em_conferencia_em" not in colunas


def test_o_downgrade_devolve_a_coluna_vazia_e_nao_mexe_nos_status(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)

    command.downgrade(config, REVISAO_ANTERIOR)

    colunas = {c["name"] for c in sa.inspect(engine).get_columns("comandas")}
    assert "em_conferencia_em" in colunas
    assert _status(engine)[2] == "ABERTA"
