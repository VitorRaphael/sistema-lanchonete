"""O ranking de produtos do app do dono: o que o app não ordena nem compara.

Posição, barra, margem e classe são decididas no PDV, em `Decimal`. O que se
prende aqui é o que faria o ranking mentir: margem calculada sobre venda sem
custo, classe dada a produto que ninguém mediu, e média sem amostra.
"""

from decimal import Decimal

from sistema_lanchonete.nuvem.produtos import montar_categorias, montar_ranking

D = Decimal


def _l(produto, categoria, qtd, fat, lucro, fcc=None, sem_custo=0):
    """`fcc` (faturamento com custo conhecido) vale o faturamento todo se omitido."""
    return {
        "produto": produto, "categoria": categoria, "quantidade": qtd,
        "faturamento": D(fat), "lucro": D(lucro),
        "fat_com_custo": D(fat) if fcc is None else D(fcc),
        "itens_sem_custo": sem_custo,
    }


# A: vende e rende · B: vende, rende pouco · C: vende pouco, rende bem
# D: vende pouco e rende pouco · E: ninguém mediu o custo
CINCO = [
    _l("A", "Lanches", 100, "1000", "600"),
    _l("B", "Lanches", 90, "900", "90"),
    _l("C", "Bebidas", 10, "500", "300"),
    _l("D", "Bebidas", 5, "50", "5"),
    _l("E", "Porções", 20, "200", "0", fcc="0", sem_custo=20),
]


def _por_nome(ranking):
    return {p["produto"]: p for p in ranking}


def test_as_quatro_classes_e_o_produto_sem_custo():
    r = _por_nome(montar_ranking(CINCO))
    assert r["A"]["classe"] == "ESTRELA"
    assert r["B"]["classe"] == "PUXA_VENDA"
    assert r["C"]["classe"] == "OPORTUNIDADE"
    assert r["D"]["classe"] == "REVER"
    assert r["E"]["classe"] == "SEM_CUSTO"


def test_produto_sem_custo_nao_ganha_margem_nem_lucro_nem_posicao_de_lucro():
    e = _por_nome(montar_ranking(CINCO))["E"]
    assert (e["lucro"], e["margem_pct"], e["pos_lucro"], e["barra_lucro"]) == (None, None, None, 0)
    assert e["itens_sem_custo"] == 20


def test_posicao_em_cada_ranking_e_independente():
    r = _por_nome(montar_ranking(CINCO))
    assert [r[n]["pos_faturamento"] for n in "ABCDE"] == [1, 2, 3, 5, 4]
    assert [r[n]["pos_quantidade"] for n in "ABCDE"] == [1, 2, 4, 5, 3]
    assert [r[n]["pos_lucro"] for n in "ABCD"] == [1, 3, 2, 4]


def test_a_lista_sobe_na_ordem_do_faturamento():
    assert [p["produto"] for p in montar_ranking(CINCO)] == ["A", "B", "C", "E", "D"]


def test_barras_sao_relativas_ao_lider_de_cada_ranking():
    a, b = montar_ranking(CINCO)[0], montar_ranking(CINCO)[1]
    assert (a["barra_faturamento"], a["barra_quantidade"], a["barra_lucro"]) == (100, 100, 100)
    assert (b["barra_faturamento"], b["barra_quantidade"], b["barra_lucro"]) == (90, 90, 15)


def test_margem_e_participacao_em_uma_casa_decimal_como_texto():
    r = _por_nome(montar_ranking(CINCO))
    assert r["A"]["margem_pct"] == "60.0"
    assert r["B"]["margem_pct"] == "10.0"
    assert r["A"]["participacao_pct"] == "37.7"  # 1000 de 2650
    assert isinstance(r["A"]["margem_pct"], str)


def test_margem_usa_so_a_venda_com_custo_conhecido():
    """Metade do faturamento sem custo não pode diluir a margem do que se mediu."""
    ln = _l("X", "Lanches", 10, "200", "50", fcc="100", sem_custo=5)
    x = _por_nome(montar_ranking([ln] + CINCO[:3]))["X"]
    assert x["margem_pct"] == "50.0"  # 50 de 100 com custo — e não 50 de 200
    assert x["lucro"] == "50.00"


def test_com_poucos_produtos_nao_ha_classe():
    r = montar_ranking(CINCO[:3])
    assert all(p["classe"] is None for p in r)


def test_lista_vazia_nao_quebra():
    assert montar_ranking([]) == []
    assert montar_categorias([]) == []


def test_todo_dinheiro_sai_como_texto_de_duas_casas():
    for p in montar_ranking([_l("A", "x", 1, "0.1", "0.05"), _l("B", "x", 1, "0.2", "0.1")] + CINCO[:2]):
        assert p["faturamento"].count(".") == 1
        assert isinstance(p["faturamento"], str)
    soma = _por_nome(montar_ranking([_l("A", "x", 1, "0.1", "0.05")]))["A"]["faturamento"]
    assert soma == "0.10"


def test_categorias_agrupam_e_ordenam_por_faturamento():
    c = montar_categorias(CINCO)
    assert [g["categoria"] for g in c] == ["Lanches", "Bebidas", "Porções"]
    lanches = c[0]
    assert (lanches["produtos"], lanches["quantidade"], lanches["faturamento"]) == (2, 190, "1900.00")
    assert lanches["margem_pct"] == "36.3"  # 690 de 1900
    assert lanches["barra"] == 100
    assert c[1]["barra"] == 29  # 550 de 1900


def test_categoria_sem_nome_vira_sem_categoria_e_sem_custo_nao_tem_margem():
    c = montar_categorias([_l("A", None, 1, "10", "0", fcc="0", sem_custo=1)])
    assert c[0]["categoria"] == "(sem categoria)"
    assert (c[0]["lucro"], c[0]["margem_pct"]) == (None, None)
