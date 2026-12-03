"""A tendência por pessoa: ele contra ele mesmo, no mesmo tempo.

O que se prende: janela = metade do tempo de casa (teto de 30), comparação por
dia trabalhado (quem faltou não "piora"), sem base quando falta tempo ou dias, e
a janela terminando ontem.
"""

from datetime import date, datetime, timedelta

from sistema_lanchonete.nuvem.tendencias import (
    JANELA_MAXIMA,
    dias_necessarios,
    janela_da_pessoa,
    montar_tendencias,
)

HOJE = date(2026, 10, 31)
ONTEM = date(2026, 10, 30)
GERADO = datetime(2026, 10, 31, 8, 0)


def _dia(nome, vendas, faturamento, canceladas=0):
    return {
        "pessoas": {
            "atendentes": [
                {"nome": nome, "vendas": vendas, "faturamento": faturamento, "canceladas": canceladas}
            ]
        }
    }


def _docs(nome, janela, atual, anterior, dias_atual=None, dias_anterior=None):
    """`atual`/`anterior`: (vendas, faturamento) por dia trabalhado."""
    docs = {}
    for i in range(janela):
        if i < (dias_atual if dias_atual is not None else janela):
            docs[ONTEM - timedelta(days=i)] = _dia(nome, *atual)
        if i < (dias_anterior if dias_anterior is not None else janela):
            docs[ONTEM - timedelta(days=janela + i)] = _dia(nome, *anterior)
    return docs


def _tend(nome="Ana", casa=60, **kw):
    primeira = ONTEM - timedelta(days=casa - 1)
    janela = min(JANELA_MAXIMA, casa // 2)
    docs = _docs(nome, janela, kw.pop("atual", (10, "200.00")), kw.pop("anterior", (10, "200.00")), **kw)
    return montar_tendencias({nome: primeira}, docs, ONTEM, GERADO)["pessoas"][0]


def test_janela_e_metade_do_tempo_de_casa_com_teto():
    assert janela_da_pessoa(ONTEM - timedelta(days=39), ONTEM) == (20, 40)
    assert janela_da_pessoa(ONTEM - timedelta(days=729), ONTEM) == (JANELA_MAXIMA, 730)
    assert janela_da_pessoa(ONTEM - timedelta(days=27), ONTEM) == (14, 28)


def test_menos_de_28_dias_de_casa_nao_tem_base_e_diz_quanto_falta():
    t = _tend(casa=20)
    assert (t["situacao"], t["motivo"], t["janela_dias"]) == ("SEM_BASE", "POUCO_TEMPO", None)
    assert t["dias_de_casa"] == 20
    assert t["faltam_dias"] == 8  # 28 - 20
    assert t["direcao"] is None and t["metricas"] == []


def test_venda_de_hoje_no_mesmo_dia_nao_conta_como_tempo_de_casa():
    # primeira venda hoje: ontem - hoje = -1 → zero dias de casa, nunca negativo
    assert janela_da_pessoa(HOJE, ONTEM)[1] == 0


def test_ritmo_igual_e_estavel():
    t = _tend(casa=60)
    assert (t["situacao"], t["direcao"]) == ("COM_BASE", "ESTAVEL")
    assert t["janela_dias"] == 30
    assert {m["situacao"] for m in t["metricas"]} == {"IGUAL"}


def test_ritmo_maior_sobe_e_menor_cai():
    sobe = _tend(atual=(15, "400.00"), anterior=(10, "200.00"))
    assert sobe["direcao"] == "SUBINDO"
    fat = next(m for m in sobe["metricas"] if m["id"] == "faturamento_por_dia")
    assert (fat["atual"], fat["anterior"], fat["variacao_pct"], fat["situacao"]) == ("400.00", "200.00", "+100.0", "MELHOROU")
    cai = _tend(atual=(5, "100.00"), anterior=(10, "200.00"))
    assert cai["direcao"] == "CAINDO"


def test_compara_por_dia_trabalhado_quem_faltou_nao_piorou():
    """Trabalhou 15 dos 30 dias na janela atual, no MESMO ritmo da anterior (30 dias)."""
    t = _tend(casa=60, dias_atual=15)
    assert t["atual"]["dias_trabalhados"] == 15 and t["anterior"]["dias_trabalhados"] == 30
    assert t["atual"]["faturamento"] == "3000.00" and t["anterior"]["faturamento"] == "6000.00"
    assert t["direcao"] == "ESTAVEL"  # o total caiu pela metade, o ritmo não


def test_poucos_dias_trabalhados_em_uma_janela_nao_tem_base():
    t = _tend(casa=60, dias_atual=3)
    assert (t["situacao"], t["motivo"]) == ("SEM_BASE", "POUCOS_DIAS")
    assert t["atual"]["dias_trabalhados"] == 3  # o dado vai, o veredito não
    t2 = _tend(casa=60, dias_anterior=4)
    assert t2["motivo"] == "POUCOS_DIAS"


def test_cancelamento_subindo_e_pior_e_dinheiro_sai_como_texto():
    docs = {}
    for i in range(15):
        docs[ONTEM - timedelta(days=i)] = _dia("Ana", 8, "160.00", canceladas=2)
        docs[ONTEM - timedelta(days=15 + i)] = _dia("Ana", 10, "200.00", canceladas=0)
    t = montar_tendencias({"Ana": ONTEM - timedelta(days=29)}, docs, ONTEM, GERADO)["pessoas"][0]
    canc = next(m for m in t["metricas"] if m["id"] == "cancelamentos")
    assert (canc["atual"], canc["anterior"], canc["situacao"]) == ("20.00", "0.00", "PIOROU")
    assert isinstance(t["atual"]["faturamento_por_dia"], str)


def test_so_conta_o_atendente_certo_e_dia_sem_documento_e_ausencia():
    docs = _docs("Ana", 30, (10, "200.00"), (10, "200.00"))
    docs[ONTEM] = {"pessoas": {"atendentes": [
        {"nome": "Ana", "vendas": 10, "faturamento": "200.00", "canceladas": 0},
        {"nome": "Beto", "vendas": 99, "faturamento": "9999.00", "canceladas": 0},
    ]}}
    del docs[ONTEM - timedelta(days=1)]  # um dia sem documento
    t = montar_tendencias({"Ana": ONTEM - timedelta(days=59)}, docs, ONTEM, GERADO)["pessoas"][0]
    assert t["atual"]["dias_trabalhados"] == 29
    assert t["atual"]["vendas"] == 290


def test_documento_traz_o_dia_de_corte_e_ignora_sem_nome():
    doc = montar_tendencias({"(sem nome)": ONTEM - timedelta(days=90)}, {}, ONTEM, GERADO)
    assert doc["pessoas"] == [] and doc["ate"] == "2026-10-30" and doc["tipo"] == "TENDENCIAS"


def test_dias_necessarios_e_o_dobro_da_maior_janela():
    pessoas = {"A": ONTEM - timedelta(days=39), "B": ONTEM - timedelta(days=400), "C": ONTEM - timedelta(days=3)}
    assert dias_necessarios(pessoas, ONTEM) == 2 * JANELA_MAXIMA
    assert dias_necessarios({"C": ONTEM - timedelta(days=3)}, ONTEM) == 0
    assert dias_necessarios({}, ONTEM) == 0
