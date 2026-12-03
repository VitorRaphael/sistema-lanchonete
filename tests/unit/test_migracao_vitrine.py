"""A migração `b3f8e1d6c2a7`: tabelas da vitrine, `item_pai_id` e a vitrine-padrão."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa

import sistema_lanchonete

REVISAO_ANTERIOR = "a1d7f3c9e2b4"
REVISAO = "b3f8e1d6c2a7"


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

    arquivo = tmp_path / "vitrine.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)
    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO categorias (id, nome, ativo, arquivado) VALUES "
                "(1, 'Lanches', 1, 0), (2, 'Bebidas', 1, 0)"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO subcategorias (id, nome, categoria_id, ativo) VALUES "
                "(10, 'Podrão', 1, 1), (11, 'Smashs', 1, 1), (12, 'Adicionais', 1, 1), "
                "(20, 'Refrigerantes', 2, 1)"
            )
        )
        for pid, nome, sub, arquivado in (
            (1, "X-Tudo", 10, 0),
            (2, "Smash Bacon", 11, 0),
            (3, "Adicional - Bacon", 12, 0),
            (4, "Adicional - Grá File", 12, 0),
            (5, "Coca KS", 20, 1),  # homônimo arquivado: não pode ser o escolhido
            (6, "Coca KS", 20, 0),
            (7, "Coca Cola Lata", 20, 0),
        ):
            conn.execute(
                sa.text(
                    "INSERT INTO produtos (id, nome, preco, ativo, arquivado, is_combo, categoria_id, "
                    "subcategoria_id) VALUES (:id, :nome, 10, 1, :arq, 0, :cat, :sub)"
                ),
                {"id": pid, "nome": nome, "arq": arquivado, "cat": 1 if sub < 20 else 2, "sub": sub},
            )
    yield config, engine
    engine.dispose()


def test_semeia_por_nome_e_pula_o_que_nao_existe(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)
    with engine.connect() as conn:
        secoes = conn.execute(
            sa.text(
                "SELECT s.nome, GROUP_CONCAT(v.subcategoria_id) FROM vitrine_secoes s "
                "JOIN vitrine_secao_subcategorias v ON v.secao_id = s.id GROUP BY s.id ORDER BY s.ordem"
            )
        ).all()
        adicionais = conn.execute(
            sa.text(
                "SELECT subcategoria_id, produto_id FROM adicionais_da_subcategoria "
                "ORDER BY subcategoria_id, ordem"
            )
        ).all()
        sugestoes = conn.execute(sa.text("SELECT produto_id FROM vitrine_sugestoes ORDER BY ordem")).scalars().all()
        colunas = {c["name"] for c in sa.inspect(engine).get_columns("itens_comanda")}

    # Só as seções que acharam subcategoria; "Combos", "Churrasco"... não existem aqui.
    assert secoes == [("Lanches", "10,11"), ("Bebidas", "20")]
    assert adicionais == [(10, 4), (10, 3), (11, 3)]
    assert sugestoes == [7, 6]
    assert "item_pai_id" in colunas


def test_nao_semeia_por_cima_de_vitrine_ja_configurada(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)
    command.downgrade(config, REVISAO_ANTERIOR)
    command.upgrade(config, REVISAO)
    with engine.begin() as conn:
        conn.execute(sa.text("DELETE FROM vitrine_secao_subcategorias"))
        conn.execute(sa.text("DELETE FROM vitrine_secoes"))
        conn.execute(sa.text("INSERT INTO vitrine_secoes (nome, ordem, ativo) VALUES ('Minha', 1, 1)"))
    # Rodar de novo a semente (o que um upgrade repetido faria) não mexe.
    from importlib import import_module

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    modulo = import_module("migrations.versions.b3f8e1d6c2a7_vitrine_do_totem_e_adicionais")
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            modulo._semear()
        nomes = conn.execute(sa.text("SELECT nome FROM vitrine_secoes")).scalars().all()
    assert nomes == ["Minha"]


def test_downgrade_tira_tudo(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)
    command.downgrade(config, REVISAO_ANTERIOR)
    inspetor = sa.inspect(engine)
    assert "vitrine_secoes" not in inspetor.get_table_names()
    assert "adicionais_da_subcategoria" not in inspetor.get_table_names()
    assert "item_pai_id" not in {c["name"] for c in inspetor.get_columns("itens_comanda")}
