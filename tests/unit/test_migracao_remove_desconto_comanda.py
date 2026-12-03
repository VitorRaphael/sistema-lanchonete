"""A migração `b8c4e1a92d05`: `comandas.valor_desconto` sai do banco (Fase B / B3)."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa

import sistema_lanchonete

REVISAO_ANTERIOR = "f3c8d2a1b904"
REVISAO = "b8c4e1a92d05"

COMANDAS = [
    (1, "FECHADA", "5.00"),
    (2, "EM_CONFERENCIA", "0.00"),
    (3, "ABERTA", "0.00"),
]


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

    arquivo = tmp_path / "desconto.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)

    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conexao:
        conexao.execute(
            sa.text(
                "INSERT INTO caixas (id, status, valor_abertura, aberto_em) "
                "VALUES (1, 'ABERTO', 100, '2026-11-22 17:00:00')"
            )
        )
        for comanda_id, status, desconto in COMANDAS:
            conexao.execute(
                sa.text(
                    "INSERT INTO comandas (id, status, aberta_em, caixa_id, usuario_id, valor_desconto) "
                    "VALUES (:id, :status, '2026-11-22 18:00:00', 1, 1, :desconto)"
                ),
                {"id": comanda_id, "status": status, "desconto": desconto},
            )
        conexao.execute(
            sa.text(
                "INSERT INTO pagamentos (id, forma, valor, valor_quitado, registrado_em, comanda_id) "
                "VALUES (1, 'DINHEIRO', 35.00, 0, '2026-11-22 19:00:00', 1)"
            )
        )
    yield config, engine
    engine.dispose()


def _colunas(engine, tabela: str) -> set[str]:
    return {coluna["name"] for coluna in sa.inspect(engine).get_columns(tabela)}


def _linhas(engine, sql: str) -> list[tuple]:
    with engine.begin() as conexao:
        return [tuple(linha) for linha in conexao.execute(sa.text(sql))]


def _versao(engine) -> str:
    return _linhas(engine, "SELECT version_num FROM alembic_version")[0][0]


def test_a_coluna_valor_desconto_some_e_preserva_comandas_e_pagamentos(banco):
    from alembic import command

    config, engine = banco
    antes_pagamentos = _linhas(engine, "SELECT id, forma, valor FROM pagamentos ORDER BY id")

    command.upgrade(config, REVISAO)

    assert "valor_desconto" not in _colunas(engine, "comandas")
    assert _versao(engine) == REVISAO
    assert _linhas(engine, "SELECT id, status FROM comandas ORDER BY id") == [
        (cid, status) for cid, status, _ in COMANDAS
    ]
    assert _linhas(engine, "SELECT id, forma, valor FROM pagamentos ORDER BY id") == antes_pagamentos


def test_upgrade_em_banco_que_ja_perdeu_a_coluna_nao_quebra(banco):
    from alembic import command

    config, engine = banco
    with engine.begin() as conexao:
        conexao.execute(sa.text("ALTER TABLE comandas DROP COLUMN valor_desconto"))

    command.upgrade(config, REVISAO)

    assert "valor_desconto" not in _colunas(engine, "comandas")
    assert _versao(engine) == REVISAO


def test_ida_volta_e_ida_de_novo(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)
    assert "valor_desconto" not in _colunas(engine, "comandas")

    command.downgrade(config, REVISAO_ANTERIOR)
    assert "valor_desconto" in _colunas(engine, "comandas")
    assert _linhas(engine, "SELECT valor_desconto FROM comandas ORDER BY id") == [
        (0,) for _ in COMANDAS
    ]

    command.upgrade(config, REVISAO)
    assert "valor_desconto" not in _colunas(engine, "comandas")


def test_o_schema_da_migracao_bate_com_o_do_create_all(tmp_path, monkeypatch):
    from alembic import command
    from sistema_lanchonete.repository.base import Base

    arquivo = tmp_path / "migrado.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, "head")

    engine = sa.create_engine(f"sqlite:///{arquivo}")
    try:
        migrado = _colunas(engine, "comandas")
    finally:
        engine.dispose()

    do_orm = {coluna.name for coluna in Base.metadata.tables["comandas"].columns}
    assert migrado == do_orm
