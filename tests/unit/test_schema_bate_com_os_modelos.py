"""As migrações criam exatamente o schema que os modelos descrevem.

Um campo novo no modelo sem a revisão correspondente passa em toda a suíte (os
testes criam o banco pelos modelos) e quebra só na loja, no primeiro boot do
`.exe` novo, que cria o banco pelas migrações. Este teste fecha essa porta.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from sistema_lanchonete.domain import *  # noqa: F401,F403 — registra os mappers
from sistema_lanchonete.repository.base import Base

RAIZ = Path(__file__).resolve().parents[2]


def test_banco_migrado_ate_o_fim_nao_difere_dos_modelos(tmp_path):
    url = f"sqlite:///{tmp_path / 'migrado.db'}"
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["boot_do_app"] = True
    command.upgrade(config, "head")

    motor = create_engine(url)
    with motor.connect() as conexao:
        diferencas = compare_metadata(MigrationContext.configure(conexao), Base.metadata)
    motor.dispose()

    assert diferencas == []
