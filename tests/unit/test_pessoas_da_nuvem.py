"""Quem vendeu quanto. O que se prende: amostra pequena não vira "melhor", o
selo de cancelamento é só concentração (e exige volume), e o consumo de
funcionário soma só a forma certa."""

from sistema_lanchonete.nuvem.pessoas import montar_atendentes, montar_consumo, montar_operadores


def _v(atendente, total, operador="Caixa", pagamentos=None):
    return {
        "atendente": atendente, "operador": operador, "valor_total": total,
        "pagamentos": pagamentos or [{"forma": "PIX", "valor": total}],
    }


def _c(atendente):
    return {"atendente": atendente, "operador": "Caixa", "valor_total": "10.00", "pagamentos": []}


def _por_nome(lista):
    return {p["nome"]: p for p in lista}


def test_sem_vendas_nao_ha_ninguem():
    assert montar_atendentes([], []) == []
    assert montar_operadores([]) == []
    assert montar_consumo([]) == []


def test_posicao_barra_ticket_e_participacao_vem_do_pdv():
    fechadas = [_v("Ana", "50.00")] * 4 + [_v("Beto", "30.00")] * 2
    a = _por_nome(montar_atendentes(fechadas, []))
    assert (a["Ana"]["vendas"], a["Ana"]["faturamento"], a["Ana"]["ticket_medio"]) == (4, "200.00", "50.00")
    assert (a["Ana"]["pos_faturamento"], a["Beto"]["pos_faturamento"]) == (1, 2)
    assert (a["Ana"]["barra_faturamento"], a["Beto"]["barra_faturamento"]) == (100, 30)
    assert a["Ana"]["participacao_pct"] == "76.9"  # 200 de 260
    assert [p["nome"] for p in montar_atendentes(fechadas, [])] == ["Ana", "Beto"]


def test_destaque_de_vendas_so_com_alguem_para_comparar():
    so_um = montar_atendentes([_v("Ana", "10.00")] * 5, [])
    assert so_um[0]["selos"] == []
    dois = _por_nome(montar_atendentes([_v("Ana", "10.00")] * 5 + [_v("Beto", "10.00")] * 2, []))
    assert "DESTAQUE_VENDAS" in dois["Ana"]["selos"]
    assert "DESTAQUE_VENDAS" not in dois["Beto"]["selos"]


def test_ticket_de_amostra_pequena_nunca_e_o_melhor():
    """Beto vendeu UMA vez, por R$ 500: o ticket dele não é um dado."""
    fechadas = [_v("Ana", "40.00")] * 4 + [_v("Caio", "30.00")] * 4 + [_v("Beto", "500.00")]
    a = _por_nome(montar_atendentes(fechadas, []))
    assert a["Beto"]["poucas_vendas"] is True
    assert "MELHOR_TICKET" not in a["Beto"]["selos"]
    assert "MELHOR_TICKET" in a["Ana"]["selos"]


def test_melhor_ticket_exige_duas_pessoas_com_amostra():
    a = montar_atendentes([_v("Ana", "40.00")] * 4 + [_v("Beto", "500.00")], [])
    assert all("MELHOR_TICKET" not in p["selos"] for p in a)


def test_cancelamento_e_fato_com_taxa_e_o_selo_exige_volume_e_concentracao():
    fechadas = [_v("Ana", "10.00")] * 8 + [_v("Beto", "10.00")] * 8
    canceladas = [_c("Ana")] * 3 + [_c("Beto")]
    a = _por_nome(montar_atendentes(fechadas, canceladas))
    assert (a["Ana"]["canceladas"], a["Ana"]["taxa_cancelamento_pct"]) == (3, "27.3")  # 3 de 11
    assert "CANCELAMENTOS" in a["Ana"]["selos"]  # 3 de 4: concentra
    assert "CANCELAMENTOS" not in a["Beto"]["selos"]


def test_poucos_cancelamentos_nao_geram_selo_mesmo_concentrados():
    a = _por_nome(montar_atendentes([_v("Ana", "10.00")] * 5, [_c("Ana"), _c("Ana")]))
    assert a["Ana"]["selos"] == []


def test_quem_so_cancelou_aparece_sem_ticket():
    a = _por_nome(montar_atendentes([_v("Ana", "10.00")] * 3, [_c("Fulano")]))
    assert a["Fulano"]["vendas"] == 0
    assert (a["Fulano"]["ticket_medio"], a["Fulano"]["pos_ticket"]) == (None, None)


def test_venda_sem_atendente_vira_sem_nome():
    assert montar_atendentes([_v(None, "10.00")], [])[0]["nome"] == "(sem nome)"


def test_dinheiro_em_decimal_e_texto():
    a = montar_atendentes([_v("Ana", "0.10"), _v("Ana", "0.20")], [])[0]
    assert a["faturamento"] == "0.30" and a["ticket_medio"] == "0.15"


def test_operadores_ordenados_por_faturamento():
    o = montar_operadores([_v("A", "10.00", operador="X"), _v("A", "30.00", operador="Y")])
    assert [(p["nome"], p["pos"], p["barra"]) for p in o] == [("Y", 1, 100), ("X", 2, 33)]


def test_consumo_soma_so_a_forma_certa_por_funcionario():
    pag = lambda forma, valor, quem=None: {"forma": forma, "valor": valor, "funcionario_consumo": quem}  # noqa: E731
    fechadas = [
        _v("A", "20.00", pagamentos=[pag("CONSUMO_INTERNO", "12.00", "Zé"), pag("PIX", "8.00")]),
        _v("A", "30.00", pagamentos=[pag("CONSUMO_INTERNO", "30.00", "Zé")]),
        _v("A", "10.00", pagamentos=[pag("CONSUMO_INTERNO", "10.00", "Lia")]),
        _v("A", "99.00", pagamentos=[pag("DINHEIRO", "99.00")]),
    ]
    c = montar_consumo(fechadas)
    assert [(p["nome"], p["pagamentos"], p["valor"], p["pos"], p["barra"]) for p in c] == [
        ("Zé", 2, "42.00", 1, 100),
        ("Lia", 1, "10.00", 2, 24),
    ]
    assert c[0]["participacao_pct"] == "80.8"  # 42 de 52
