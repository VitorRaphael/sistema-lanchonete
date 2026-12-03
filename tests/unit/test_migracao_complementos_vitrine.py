"""A migração `c4e9a2f7d1b3`: complementos da folha, fora da grade e nova ordem das seções."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa

import sistema_lanchonete

REVISAO_ANTERIOR = "b3f8e1d6c2a7"
REVISAO = "c4e9a2f7d1b3"


def _config(arquivo: Path, monkeypatch):
    from alembic.config import Config

    raiz = Path(sistema_lanchonete.__file__).resolve().parents[2]
    monkeypatch.setenv("SISTEMA_LANCHONETE_DB", str(arquivo))
    config = Config(str(raiz / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{arquivo}")
    return config


CATEGORIAS = ((1, "Lanches"), (2, "Bebidas"), (3, "Sobremesas"), (4, "Caixa"), (5, "Churrasco"))
SUBCATEGORIAS = (
    (10, "Podrão", 1),
    (11, "Combos e Promoções", 1),
    (12, "Adicionais", 1),
    (20, "Refrigerantes", 2),
    (21, "Refrescos", 2),
    (30, "Açaí", 3),
    (31, "Adicionais Açaí", 3),
    (40, "Doces", 4),
    (50, "Espetos", 5),
)
PRODUTOS = (
    (1, "X-Tudo", 10, 0),
    (2, "Combo Fritas + Coca KS", 11, 1),
    (3, "Adicional - Bacon", 12, 0),
    (4, "Coca Cola Lata", 20, 0),
    (5, "Guaracamp", 21, 0),
    (6, "Açaí 300ML", 30, 0),
    (7, "Adicional - Banana", 31, 0),
    (8, "Bala", 40, 0),
    (9, "Espeto de Carne", 50, 0),
)


@pytest.fixture
def banco(tmp_path, monkeypatch):
    from alembic import command

    arquivo = tmp_path / "complementos.db"
    config = _config(arquivo, monkeypatch)
    command.upgrade(config, "a1d7f3c9e2b4")
    engine = sa.create_engine(f"sqlite:///{arquivo}")
    with engine.begin() as conn:
        for cid, nome in CATEGORIAS:
            conn.execute(
                sa.text("INSERT INTO categorias (id, nome, ativo, arquivado) VALUES (:i, :n, 1, 0)"),
                {"i": cid, "n": nome},
            )
        for sid, nome, cat in SUBCATEGORIAS:
            conn.execute(
                sa.text("INSERT INTO subcategorias (id, nome, categoria_id, ativo) VALUES (:i, :n, :c, 1)"),
                {"i": sid, "n": nome, "c": cat},
            )
        categoria_da_sub = {sid: cat for sid, _, cat in SUBCATEGORIAS}
        for pid, nome, sub, is_combo in PRODUTOS:
            conn.execute(
                sa.text(
                    "INSERT INTO produtos (id, nome, preco, ativo, arquivado, is_combo, categoria_id, "
                    "subcategoria_id) VALUES (:id, :nome, 10, 1, 0, :combo, :cat, :sub)"
                ),
                {"id": pid, "nome": nome, "combo": is_combo, "cat": categoria_da_sub[sub], "sub": sub},
            )
    command.upgrade(config, REVISAO_ANTERIOR)
    yield config, engine
    engine.dispose()


def _secoes(conn):
    return conn.execute(sa.text("SELECT nome, ativo FROM vitrine_secoes ORDER BY ordem, id")).all()


def _adicionais_do_acai(conn):
    return conn.execute(
        sa.text("SELECT produto_id FROM adicionais_da_subcategoria WHERE subcategoria_id = 30")
    ).scalars().all()


def test_rearruma_a_vitrine_por_nome(banco):
    from alembic import command

    config, engine = banco
    with engine.connect() as conn:
        assert _adicionais_do_acai(conn) == [7]
    command.upgrade(config, REVISAO)

    with engine.connect() as conn:
        secoes = _secoes(conn)
        fora = conn.execute(
            sa.text(
                "SELECT v.subcategoria_id FROM vitrine_secao_subcategorias v JOIN vitrine_secoes s "
                "ON s.id = v.secao_id WHERE s.nome = 'Fora do totem' ORDER BY v.ordem"
            )
        ).scalars().all()
        fora_da_grade = conn.execute(sa.text("SELECT produto_id FROM vitrine_produtos_fora_da_grade")).scalars().all()
        complementos = conn.execute(
            sa.text(
                "SELECT c.titulo, GROUP_CONCAT(s.subcategoria_id) FROM vitrine_complementos c "
                "JOIN vitrine_complemento_subcategorias s ON s.complemento_id = c.id GROUP BY c.id ORDER BY c.id"
            )
        ).all()
        caixas = conn.execute(
            sa.text(
                "SELECT c.titulo, x.titulo, x.tipo, "
                "(SELECT GROUP_CONCAT(produto_id) FROM (SELECT produto_id FROM vitrine_complemento_produtos "
                " WHERE caixa_id = x.id ORDER BY ordem)) "
                "FROM vitrine_complemento_caixas x JOIN vitrine_complementos c ON c.id = x.complemento_id "
                "ORDER BY c.id, x.ordem"
            )
        ).all()
        acai = _adicionais_do_acai(conn)

    # Nova ordem; "Doces" fica desligada, e a seção que segura os adicionais também.
    assert secoes == [
        ("Lanches", 1),
        ("Churrasco", 1),
        ("Bebidas", 1),
        ("Combos", 1),
        ("Sobremesas", 1),
        ("Doces", 0),
        ("Fora do totem", 0),
    ]
    assert fora == [31, 12]
    assert acai == []
    assert fora_da_grade == [2]
    # Só os complementos com subcategoria existente; sem Jantinhas aqui.
    assert complementos == [("Turbine seu Lanche", "10"), ("Turbine seu Espeto", "50")]
    # Caixa de produtos sem nenhum produto achado é pulada ("Porções").
    assert caixas == [
        ("Turbine seu Lanche", "Combos", "PRODUTOS", "2"),
        ("Turbine seu Lanche", "Bebidas", "PRODUTOS", "4,5"),
        ("Turbine seu Lanche", "Adicionais", "ADICIONAIS", None),
        ("Turbine seu Espeto", "Bebidas", "PRODUTOS", "4,5"),
    ]


def test_downgrade_volta_a_vitrine_da_primeira_rodada(banco):
    from alembic import command

    config, engine = banco
    with engine.connect() as conn:
        antes = _secoes(conn)
    command.upgrade(config, REVISAO)
    command.downgrade(config, REVISAO_ANTERIOR)

    with engine.connect() as conn:
        assert _secoes(conn) == antes
        assert _adicionais_do_acai(conn) == [7]
    tabelas = sa.inspect(engine).get_table_names()
    assert "vitrine_complementos" not in tabelas
    assert "vitrine_produtos_fora_da_grade" not in tabelas
