"""O consultor e o painel (V2 Fase 4): a comparação que o app NÃO faz.

O que se prende aqui é o que faria o consultor mentir: comparar o dia em curso
com um dia inteiro, decretar piora por ruído, e dividir por zero.
"""

from datetime import date, datetime
from decimal import Decimal

from sistema_lanchonete.nuvem.consultor import (
    EM_ANDAMENTO,
    IGUAL,
    MELHOROU,
    PIOROU,
    SEM_BASE,
    comparar,
    montar_painel,
    situacao_da_metrica,
    variacao_percentual,
)

D = Decimal


def _doc(fat="100.00", vendas=10, canc=0, ticket="10.00", lucro="40.00", faltas="0.00", sem_custo=0, itens=20):
    return {
        "inicio": "2026-10-24", "fim": "2026-10-24",
        "faturamento": fat, "vendas_fechadas": vendas, "vendas_canceladas": canc,
        "ticket_medio": ticket, "lucro_itens": lucro, "itens_sem_custo": sem_custo,
        "itens_vendidos": itens, "caixa": {"faltas": faltas},
    }


def _por_id(resultado):
    return {m["id"]: m for m in resultado["consultor"]["metricas"]}


# -- situação de uma métrica ---------------------------------------------------


def test_mais_e_melhor_e_menos_e_melhor():
    assert situacao_da_metrica(D(200), D(100), "MAIOR", False, False) == MELHOROU
    assert situacao_da_metrica(D(50), D(100), "MAIOR", False, False) == PIOROU
    assert situacao_da_metrica(D(2), D(5), "MENOR", False, False) == MELHOROU
    assert situacao_da_metrica(D(9), D(5), "MENOR", False, False) == PIOROU


def test_diferenca_dentro_da_tolerancia_e_igual():
    assert situacao_da_metrica(D("104.00"), D("100.00"), "MAIOR", False, False) == IGUAL
    assert situacao_da_metrica(D("96.00"), D("100.00"), "MAIOR", False, False) == IGUAL
    assert situacao_da_metrica(D("94.00"), D("100.00"), "MAIOR", False, False) == PIOROU


def test_sem_base_nao_decreta_nada():
    assert situacao_da_metrica(None, D(5), "MAIOR", False, False) == SEM_BASE
    assert situacao_da_metrica(D(5), None, "MAIOR", False, False) == SEM_BASE


def test_do_zero_para_algo_depende_do_sentido():
    assert situacao_da_metrica(D(30), D(0), "MAIOR", False, False) == MELHOROU
    assert situacao_da_metrica(D(30), D(0), "MENOR", False, False) == PIOROU  # surgiu falta de caixa
    assert situacao_da_metrica(D(0), D(0), "MENOR", False, False) == IGUAL


def test_volume_de_periodo_em_andamento_nao_e_comparado():
    assert situacao_da_metrica(D(10), D(100), "MAIOR", True, True) == EM_ANDAMENTO
    # razão sobrevive a um dia pela metade
    assert situacao_da_metrica(D(10), D(100), "MAIOR", False, True) == PIOROU


def test_variacao_em_porcentagem_com_sinal_e_sem_dividir_por_zero():
    assert variacao_percentual(D(150), D(100)) == "+50.0"
    assert variacao_percentual(D(75), D(100)) == "-25.0"
    assert variacao_percentual(D(5), D(0)) is None
    assert variacao_percentual(None, D(1)) is None


# -- o bloco do documento ----------------------------------------------------------


def test_dia_fechado_melhor_que_o_anterior_e_veredito_bem():
    r = comparar(_doc(fat="200.00", vendas=20, ticket="10.00", lucro="90.00"), _doc(), em_andamento=False)
    assert _por_id(r)["faturamento"]["situacao"] == MELHOROU
    assert _por_id(r)["faturamento"]["variacao_pct"] == "+100.0"
    assert r["consultor"]["veredito"] == "BEM"
    assert r["consultor"]["pioraram"] == 0


def test_uma_piora_basta_para_o_veredito_pedir_atencao():
    r = comparar(_doc(fat="50.00", vendas=5), _doc(), em_andamento=False)
    assert _por_id(r)["faturamento"]["situacao"] == PIOROU
    assert r["consultor"]["veredito"] == "ATENCAO"
    assert r["consultor"]["pioraram"] >= 1


def test_dia_em_andamento_nao_acusa_queda_de_volume():
    r = comparar(_doc(fat="10.00", vendas=1, lucro="4.00"), _doc(), em_andamento=True)
    m = _por_id(r)
    assert m["faturamento"]["situacao"] == EM_ANDAMENTO
    assert m["vendas"]["situacao"] == EM_ANDAMENTO
    assert m["lucro"]["situacao"] == EM_ANDAMENTO
    assert r["consultor"]["pioraram"] == 0


def test_taxa_de_cancelamento_sobe_e_o_consultor_acusa():
    atual = _doc(vendas=9, canc=3)  # 25%
    anterior = _doc(vendas=11, canc=1)  # ~8,33%
    m = _por_id(comparar(atual, anterior, em_andamento=False))["cancelamentos"]
    assert (m["atual"], m["anterior"]) == ("25.00", "8.33")
    assert m["situacao"] == PIOROU


def test_sem_vendas_nao_ha_taxa_nem_ticket():
    r = comparar(_doc(fat="0.00", vendas=0, ticket=None, lucro="0.00"), _doc(), em_andamento=False)
    assert _por_id(r)["ticket_medio"]["situacao"] == SEM_BASE
    assert _por_id(r)["cancelamentos"]["situacao"] == SEM_BASE


def test_sem_periodo_anterior_nao_ha_veredito():
    r = comparar(_doc(), None, em_andamento=False)
    assert r["anterior"] is None
    assert r["consultor"]["veredito"] == "SEM_BASE"
    assert all(m["situacao"] == SEM_BASE for m in r["consultor"]["metricas"])


def test_o_anterior_carrega_so_o_essencial():
    r = comparar(_doc(), _doc(fat="80.00"), em_andamento=False)
    assert r["anterior"]["faturamento"] == "80.00"
    assert "caixa" not in r["anterior"]


def test_todo_dinheiro_do_consultor_sai_como_texto():
    for m in comparar(_doc(), _doc(), em_andamento=False)["consultor"]["metricas"]:
        if m["unidade"] in ("REAIS", "PCT") and m["atual"] is not None:
            assert isinstance(m["atual"], str)


# -- o painel --------------------------------------------------------------------------


def test_painel_escala_as_duas_janelas_pelo_mesmo_maximo():
    hoje = date(2026, 10, 31)
    docs = {
        hoje: _doc(fat="100.00"),
        date(2026, 10, 24): _doc(fat="400.00"),  # a mesma posição, semana anterior
    }
    p = montar_painel(docs, hoje, datetime(2026, 10, 31, 12, 0))
    s = p["series"]["faturamento"]
    assert s["maximo"] == "400.00"
    assert s["pontos"][-1] == {"dia": "2026-10-31", "valor": "100.00", "altura": 25}
    assert s["anteriores"][-1] == {"dia": "2026-10-24", "valor": "400.00", "altura": 100}
    assert len(s["pontos"]) == len(s["anteriores"]) == 7


def test_dia_sem_documento_e_ausencia_e_nao_zero():
    hoje = date(2026, 10, 31)
    p = montar_painel({hoje: _doc(fat="10.00")}, hoje, datetime(2026, 10, 31, 12, 0))
    ontem = p["series"]["faturamento"]["pontos"][-2]
    assert ontem["valor"] is None and ontem["altura"] == 0


def test_painel_vazio_nao_divide_por_zero():
    p = montar_painel({}, date(2026, 10, 31), datetime(2026, 10, 31, 12, 0))
    assert p["series"]["faturamento"]["maximo"] is None
    assert all(pt["altura"] == 0 for pt in p["series"]["faturamento"]["pontos"])


def test_painel_tem_as_tres_series_das_abas():
    p = montar_painel({date(2026, 10, 31): _doc()}, date(2026, 10, 31), datetime(2026, 10, 31, 12, 0))
    assert set(p["series"]) == {"faturamento", "itens", "lucro"}
    assert p["series"]["itens"]["pontos"][-1]["valor"] == 20
