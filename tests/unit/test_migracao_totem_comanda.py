"""A migração `e9a1c3f5b208`: colunas `origem` e `numero_pedido` em `comandas`."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

import sistema_lanchonete

REVISAO_ANTERIOR = "d4f2a8b1c609"
REVISAO = "e9a1c3f5b208"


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

    arquivo = tmp_path / "totem_comanda.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)
    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO usuarios (id, nome, perfil, ativo) "
                "VALUES (99, 'Operador', 'GERENTE', 1)"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO caixas (id, status, aberto_em, valor_abertura, aberto_por_id) "
                "VALUES (1, 'ABERTO', '2026-11-19 10:00:00', 100.00, 99), "
                "       (2, 'ABERTO', '2026-11-20 10:00:00', 100.00, 99)"
            )
        )
    yield config, engine
    engine.dispose()


def test_upgrade_adiciona_colunas_e_unique_e_downgrade_remove(banco):
    from alembic import command

    config, engine = banco
    colunas_antes = {c["name"] for c in sa.inspect(engine).get_columns("comandas")}
    assert "origem" not in colunas_antes
    assert "numero_pedido" not in colunas_antes

    command.upgrade(config, REVISAO)

    inspetor = sa.inspect(engine)
    colunas = {c["name"]: c for c in inspetor.get_columns("comandas")}
    assert "origem" in colunas and colunas["origem"]["nullable"] is True
    assert "numero_pedido" in colunas and colunas["numero_pedido"]["nullable"] is True

    indices = inspetor.get_indexes("comandas")
    assert any(
        idx["unique"] and idx["column_names"] == ["caixa_id", "numero_pedido"]
        for idx in indices
    )

    # Múltiplos NULLs no mesmo caixa não colidem
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO comandas (status, aberta_em, valor_desconto, usuario_id, caixa_id) "
                "VALUES ('ABERTA', '2026-11-19 10:05:00', 0, 99, 1), "
                "       ('ABERTA', '2026-11-19 10:06:00', 0, 99, 1)"
            )
        )
        # Número 1 no caixa 1
        conn.execute(
            sa.text(
                "INSERT INTO comandas (status, aberta_em, valor_desconto, usuario_id, caixa_id, origem, numero_pedido) "
                "VALUES ('ABERTA', '2026-11-19 10:07:00', 0, 99, 1, 'TOTEM', 1)"
            )
        )
        # Mesmo número 1 no caixa 2 é aceito
        conn.execute(
            sa.text(
                "INSERT INTO comandas (status, aberta_em, valor_desconto, usuario_id, caixa_id, origem, numero_pedido) "
                "VALUES ('ABERTA', '2026-11-20 10:07:00', 0, 99, 2, 'TOTEM', 1)"
            )
        )

    # Número 1 repetido no caixa 1 é recusado pelo UNIQUE
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO comandas (status, aberta_em, valor_desconto, usuario_id, caixa_id, origem, numero_pedido) "
                    "VALUES ('ABERTA', '2026-11-19 10:08:00', 0, 99, 1, 'TOTEM', 1)"
                )
            )

    command.downgrade(config, REVISAO_ANTERIOR)
    colunas_depois = {c["name"] for c in sa.inspect(engine).get_columns("comandas")}
    assert "origem" not in colunas_depois
    assert "numero_pedido" not in colunas_depois


def test_upgrade_e_downgrade_nome_cliente_e_tipo_consumo(banco):
    """Migração f3c8d2a1b904 adiciona nome_cliente e tipo_consumo sem rebuild e reverte limpo."""
    from alembic import command

    config, engine = banco
    command.upgrade(config, "f3c8d2a1b904")
    colunas = {c["name"]: c for c in sa.inspect(engine).get_columns("comandas")}
    assert "nome_cliente" in colunas and colunas["nome_cliente"]["nullable"] is True
    assert "tipo_consumo" in colunas and colunas["tipo_consumo"]["nullable"] is True

    command.downgrade(config, REVISAO)
    colunas_depois = {c["name"] for c in sa.inspect(engine).get_columns("comandas")}
    assert "nome_cliente" not in colunas_depois
    assert "tipo_consumo" not in colunas_depois
