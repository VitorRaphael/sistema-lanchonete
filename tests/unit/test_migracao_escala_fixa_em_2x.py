"""A migração `e5b1c9a37d42`: toda impressora volta ao 2x (2026-11-26).

O "Tamanho da fonte" saiu da tela de Impressoras; uma impressora gravada em 3x
ou 4x ficaria presa nesse tamanho sem ter onde mudar. A migração devolve todas
ao 2x de fábrica e não mexe em mais nada do cadastro.
"""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa

import sistema_lanchonete

REVISAO_ANTERIOR = "c7e2a9f4b613"
REVISAO = "e5b1c9a37d42"


def _config(arquivo: Path, monkeypatch):
    from alembic.config import Config

    raiz = Path(sistema_lanchonete.__file__).resolve().parents[2]
    monkeypatch.setenv("SISTEMA_LANCHONETE_DB", str(arquivo))
    config = Config(str(raiz / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{arquivo}")
    return config


def test_toda_impressora_volta_ao_2x_e_o_resto_fica(tmp_path, monkeypatch):
    from alembic import command

    arquivo = tmp_path / "escala.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)
    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conexao:
        conexao.execute(
            sa.text(
                "INSERT INTO impressoras (id, nome, colunas, bobina_mm, escala_fonte, ativa, padrao, tipo_conexao) "
                "VALUES (1, 'Caixa', 64, 80, 4, 1, 1, 'USB'), (2, 'Cozinha', 32, 58, 3, 1, 0, 'ARQUIVO'), "
                "(3, 'Bar', 48, 80, 2, 0, 0, 'REDE')"
            )
        )

    command.upgrade(config, REVISAO)

    with engine.connect() as conexao:
        linhas = conexao.execute(
            sa.text("SELECT id, colunas, bobina_mm, escala_fonte, ativa, tipo_conexao FROM impressoras ORDER BY id")
        ).all()
    engine.dispose()
    assert [tuple(linha) for linha in linhas] == [
        (1, 64, 80, 2, 1, "USB"),
        (2, 32, 58, 2, 1, "ARQUIVO"),
        (3, 48, 80, 2, 0, "REDE"),
    ]


def test_a_volta_nao_quebra(tmp_path, monkeypatch):
    from alembic import command

    config = _config(tmp_path / "volta.db", monkeypatch)
    command.upgrade(config, REVISAO)
    command.downgrade(config, REVISAO_ANTERIOR)
