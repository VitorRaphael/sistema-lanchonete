"""A migração `d4f2a8b1c609`: tabela `chaves_idempotencia`."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa

import sistema_lanchonete

REVISAO_ANTERIOR = "c8a5d2e91b47"
REVISAO = "d4f2a8b1c609"


def _config(arquivo: Path, monkeypatch):
    from alembic.config import Config

    raiz = Path(sistema_lanchonete.__file__).resolve().parents[2]
    monkeypatch.setenv("SISTEMA_LANCHONETE_DB", str(arquivo))
    config = Config(str(raiz / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{arquivo}")
    return config


@pytest.fixture
def banco(tmp_path, monkeypatch):
    from alembic import command

    arquivo = tmp_path / "idempotencia.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)
    engine = sa.create_engine(f"sqlite:///{arquivo}")
    yield config, engine
    engine.dispose()


def test_upgrade_cria_chaves_idempotencia_e_downgrade_remove(banco):
    from alembic import command

    config, engine = banco
    assert "chaves_idempotencia" not in sa.inspect(engine).get_table_names()

    command.upgrade(config, REVISAO)

    inspetor = sa.inspect(engine)
    assert "chaves_idempotencia" in inspetor.get_table_names()
    colunas = {c["name"]: c for c in inspetor.get_columns("chaves_idempotencia")}
    assert set(colunas) == {
        "id",
        "chave",
        "escopo",
        "comanda_id",
        "pagamento_id",
        "criada_em",
    }
    assert colunas["chave"]["nullable"] is False
    assert colunas["escopo"]["nullable"] is False
    assert colunas["comanda_id"]["nullable"] is False
    assert colunas["pagamento_id"]["nullable"] is True
    assert colunas["criada_em"]["nullable"] is False

    unicas = inspetor.get_unique_constraints("chaves_idempotencia")
    assert any(u["column_names"] == ["chave"] for u in unicas)

    command.downgrade(config, REVISAO_ANTERIOR)
    assert "chaves_idempotencia" not in sa.inspect(engine).get_table_names()
