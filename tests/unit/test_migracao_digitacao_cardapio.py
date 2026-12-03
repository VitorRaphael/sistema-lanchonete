"""A migração `a1d7f3c9e2b4`: corrige erros de digitação no cardápio da loja.

O que se prova aqui é o que torna seguro rodá-la no banco da loja, que não
vemos: casa só o texto antigo exato, não cria nome repetido, não desfaz
edição manual e volta exatamente ao que era.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa

import sistema_lanchonete

REVISAO_ANTERIOR = "e5b1c9a37d42"
REVISAO = "a1d7f3c9e2b4"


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

    arquivo = tmp_path / "digitacao.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, REVISAO_ANTERIOR)
    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO categorias (id, nome, ativo, arquivado) VALUES "
                "(1, 'Sobremessas', 1, 0), (2, 'Lanches', 1, 0), (3, 'Bebidas', 1, 0)"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO subcategorias (id, nome, categoria_id, ativo) VALUES "
                "(1, 'Batata Malucas', 2, 1), (2, 'Alcoolicos', 3, 1)"
            )
        )
        produtos = [
            # (id, nome, descricao, categoria)
            (1, "X-MIssão Impossível", "Pão, 4 Ha,=mburgueres, 2 Ovos, 2 Queijos e Bacon", 2),
            (2, "Adiconal Cheddar", None, 2),
            # O nome novo já existe: o antigo tem que ficar como está.
            (3, "Schweeps Lata", None, 3),
            (4, "Schweppes Lata", None, 3),
            # Já editado à mão no PDV com outro texto: não casa, não muda.
            (5, "Suco de Acerola 300ML", None, 3),
            # Descrição já corrigida à mão: não muda.
            (6, "Smash Ervas", "Pão Brioche, 2 Blends e Salada", 2),
            (7, "X-Burguer", "Pão, Hamburguer e Queijo", 2),
        ]
        for pid, nome, descricao, categoria in produtos:
            conn.execute(
                sa.text(
                    "INSERT INTO produtos (id, nome, preco, descricao, ativo, arquivado, "
                    "is_combo, categoria_id) VALUES (:id, :nome, 10, :descricao, 1, 0, 0, :cat)"
                ),
                {"id": pid, "nome": nome, "descricao": descricao, "cat": categoria},
            )
    yield config, engine
    engine.dispose()


def _retrato(engine):
    with engine.connect() as conn:
        return (
            conn.execute(sa.text("SELECT id, nome, descricao FROM produtos ORDER BY id")).all(),
            conn.execute(sa.text("SELECT id, nome FROM categorias ORDER BY id")).all(),
            conn.execute(sa.text("SELECT id, nome FROM subcategorias ORDER BY id")).all(),
        )


def test_corrige_so_o_texto_antigo_exato(banco):
    from alembic import command

    config, engine = banco
    command.upgrade(config, REVISAO)
    produtos, categorias, subcategorias = _retrato(engine)
    por_id = {pid: (nome, descricao) for pid, nome, descricao in produtos}

    assert por_id[1] == ("X-Missão Impossível", "Pão, 4 Hamburgueres, 2 Ovos, 2 Queijos e Bacon")
    assert por_id[2][0] == "Adicional - Cheddar"
    assert por_id[3][0] == "Schweeps Lata", "não pode criar dois produtos com o mesmo nome"
    assert por_id[4][0] == "Schweppes Lata"
    assert por_id[5][0] == "Suco de Acerola 300ML"
    assert por_id[6][1] == "Pão Brioche, 2 Blends e Salada"
    assert por_id[7] == ("X-Burguer", "Pão, Hamburguer e Queijo")
    assert dict(categorias)[1] == "Sobremesas"
    assert dict(categorias)[2] == "Lanches"
    assert dict(subcategorias) == {1: "Batatas Malucas", 2: "Alcoólicos"}


def test_downgrade_volta_exatamente_ao_que_era(banco):
    from alembic import command

    config, engine = banco
    antes = _retrato(engine)
    command.upgrade(config, REVISAO)
    assert _retrato(engine) != antes
    command.downgrade(config, REVISAO_ANTERIOR)
    assert _retrato(engine) == antes
