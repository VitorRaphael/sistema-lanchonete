"""Horas e dias da semana: o que o app não decide sozinho.

O que se prende aqui é o que faria o gráfico mentir: tarde parada escondida por
uma faixa que pula horas, e dia da semana vencendo só por aparecer mais vezes
no mês.
"""

from sistema_lanchonete.nuvem.horarios import montar_dias_da_semana, montar_horarios


def _v(quando, total):
    return {"fechada_em": quando, "valor_total": total}


def _por_hora(lista):
    return {h["hora"]: h for h in lista}


def test_sem_vendas_nao_ha_horas_nem_dias():
    assert montar_horarios([]) == []
    assert montar_dias_da_semana([]) == []


def test_as_horas_formam_uma_faixa_continua_com_a_tarde_parada_visivel():
    h = montar_horarios([_v("2026-10-31T12:10:00", "10.00"), _v("2026-10-31T15:10:00", "10.00")])
    assert [x["hora"] for x in h] == ["12", "13", "14", "15"]
    assert _por_hora(h)["13"]["classe"] == "SEM_VENDA"
    assert _por_hora(h)["13"]["vendas"] == 0
    assert _por_hora(h)["13"]["pos_faturamento"] is None


def test_o_pico_e_a_hora_que_mais_faturou_e_as_barras_sao_relativas_a_ela():
    vendas = [
        _v("2026-10-31T12:00:00", "20.00"),
        _v("2026-10-31T20:00:00", "100.00"),
        _v("2026-10-31T20:30:00", "100.00"),
        _v("2026-10-31T21:00:00", "70.00"),
    ]
    h = _por_hora(montar_horarios(vendas))
    assert h["20"]["classe"] == "PICO"
    assert (h["20"]["pos_faturamento"], h["20"]["barra_faturamento"]) == (1, 100)
    assert h["21"]["barra_faturamento"] == 35  # 70 de 200
    assert h["21"]["classe"] == "NORMAL"
    assert h["12"]["classe"] == "FRACA"  # 10% do pico
    assert h["20"]["vendas"] == 2 and h["20"]["barra_vendas"] == 100


def test_hora_forte_e_hora_normal():
    vendas = [
        _v("2026-10-31T10:00:00", "100.00"),
        _v("2026-10-31T11:00:00", "70.00"),
        _v("2026-10-31T12:00:00", "40.00"),
    ]
    h = _por_hora(montar_horarios(vendas))
    assert (h["10"]["classe"], h["11"]["classe"], h["12"]["classe"]) == ("PICO", "FORTE", "NORMAL")


def test_empate_no_pico_fica_com_a_hora_mais_cedo():
    h = _por_hora(montar_horarios([_v("2026-10-31T09:00:00", "50.00"), _v("2026-10-31T18:00:00", "50.00")]))
    assert h["09"]["classe"] == "PICO"
    assert h["18"]["classe"] != "PICO"


def test_participacao_em_uma_casa_como_texto_e_dinheiro_em_decimal():
    h = _por_hora(montar_horarios([_v("2026-10-31T09:00:00", "0.10"), _v("2026-10-31T09:30:00", "0.20")]))
    assert h["09"]["faturamento"] == "0.30"
    assert h["09"]["participacao_pct"] == "100.0"


def test_um_dia_so_nao_tem_dia_da_semana():
    assert montar_dias_da_semana([_v("2026-10-31T12:00:00", "10.00")]) == []


def test_o_dia_da_semana_usa_a_media_e_nao_o_total():
    """Dois sábados de 60 somam 120, mais que o domingo de 100. Pela média (60 contra
    100), o domingo é o melhor dia: aparecer mais vezes no calendário não conta."""
    vendas = [
        _v("2026-10-24T12:00:00", "60.00"),  # sáb
        _v("2026-10-31T12:00:00", "60.00"),  # sáb
        _v("2026-10-25T12:00:00", "100.00"),  # dom
    ]
    d = {x["nome"]: x for x in montar_dias_da_semana(vendas)}
    assert d["sáb"]["faturamento"] == "120.00" and d["sáb"]["dias"] == 2
    assert d["sáb"]["faturamento_medio"] == "60.00"
    assert d["dom"]["classe"] == "MELHOR"  # a média manda, não o total
    assert d["dom"]["barra"] == 100 and d["sáb"]["barra"] == 60


def test_o_pior_dia_so_e_marcado_com_tres_ou_mais_dias():
    dois = montar_dias_da_semana([_v("2026-10-24T12:00:00", "10.00"), _v("2026-10-25T12:00:00", "90.00")])
    assert {x["classe"] for x in dois} == {"MELHOR", "NORMAL"}
    tres = montar_dias_da_semana([
        _v("2026-10-23T12:00:00", "50.00"),
        _v("2026-10-24T12:00:00", "10.00"),
        _v("2026-10-25T12:00:00", "90.00"),
    ])
    assert {x["nome"]: x["classe"] for x in tres} == {"sex": "NORMAL", "sáb": "FRACO", "dom": "MELHOR"}


def test_os_dias_saem_na_ordem_da_semana():
    vendas = [_v("2026-10-25T12:00:00", "1.00"), _v("2026-10-19T12:00:00", "1.00"), _v("2026-10-22T12:00:00", "1.00")]
    assert [x["nome"] for x in montar_dias_da_semana(vendas)] == ["seg", "qui", "dom"]
