"""O comparativo do Início: mesmo recorte de dias, % e situação prontos."""

from datetime import date, datetime
from decimal import Decimal

from sistema_lanchonete.nuvem.comparativo import montar_comparativo


def _dia(faturamento: str, vendas: int, produtos: list[tuple[str, int, str]] | None = None) -> dict:
    return {
        "faturamento": faturamento,
        "vendas_fechadas": vendas,
        "por_produto": [{"produto": n, "quantidade": q, "faturamento": f} for n, q, f in (produtos or [])],
    }


def _comparar(docs, hoje):
    doc = montar_comparativo(docs, hoje, datetime.combine(hoje, datetime.min.time()))
    return doc, {m["id"]: m for m in doc["metricas"]}


def test_compara_so_os_dias_ate_hoje_em_cada_mes_e_so_3_meses():
    docs = {
        date(2026, 11, 1): _dia("120.00", 4),
        date(2026, 10, 1): _dia("100.00", 2),
        date(2026, 10, 2): _dia("80.00", 2),
        date(2026, 10, 3): _dia("900.00", 9),  # depois do recorte: não conta
    }
    doc, m = _comparar(docs, date(2026, 11, 2))
    assert doc["ate_dia"] == 2 and doc["mes"] == "2026-11"
    assert [x["id"] for x in doc["metricas"]] == ["faturamento", "projecao", "ticket_medio"]
    fat = m["faturamento"]
    assert fat["atual"] == "120.00"
    assert fat["anteriores"][0] == {"mes": "2026-10", "valor": "180.00", "variacao_pct": "-33.3", "situacao": "PIOROU"}
    assert [a["mes"] for a in fat["anteriores"]] == ["2026-10", "2026-09", "2026-08"]
    assert m["ticket_medio"]["atual"] == "30.00"  # 120 / 4


def test_sem_faixa_de_tolerancia_qualquer_diferenca_tem_cor():
    docs = {date(2026, 11, 1): _dia("100.10", 1), date(2026, 10, 1): _dia("100.00", 1), date(2026, 9, 1): _dia("100.20", 1),
            date(2026, 8, 1): _dia("100.10", 1)}
    _, m = _comparar(docs, date(2026, 11, 1))
    situacoes = [a["situacao"] for a in m["faturamento"]["anteriores"]]
    assert situacoes == ["MELHOROU", "PIOROU", "IGUAL"]  # +0,1%, -0,1% e exatamente zero


def test_mes_sem_venda_no_recorte_nao_vira_porcentagem():
    docs = {date(2026, 11, 1): _dia("100.00", 1)}
    _, m = _comparar(docs, date(2026, 11, 1))
    anterior = m["faturamento"]["anteriores"][0]
    assert anterior["valor"] is None and anterior["variacao_pct"] is None and anterior["situacao"] == "SEM_BASE"


def test_projecao_estica_o_ritmo_do_dia_1_ate_hoje_e_compara_com_o_mes_anterior_inteiro():
    # Hoje é dia 10 e conta: 10 dias, R$ 1.000 vendidos => ritmo R$ 100/dia => novembro (30 dias) projeta R$ 3.000.
    docs = {date(2026, 11, d): _dia("100.00", 2) for d in range(1, 11)}
    docs.update({date(2026, 10, d): _dia("100.00", 2) for d in range(1, 32)})  # outubro inteiro: R$ 3.100
    _, m = _comparar(docs, date(2026, 11, 10))
    proj = m["projecao"]
    assert proj["atual"] == "3000.00" and proj["por_dia"] == "100.00"
    assert proj["anteriores"][0] == {"mes": "2026-10", "valor": "3100.00", "variacao_pct": "-3.2", "situacao": "PIOROU"}


def test_projecao_conta_o_dia_de_hoje():
    docs = {date(2026, 11, 1): _dia("100.00", 1), date(2026, 11, 2): _dia("300.00", 1)}
    _, m = _comparar(docs, date(2026, 11, 2))
    assert m["projecao"]["por_dia"] == "200.00"  # (100 + 300) / 2 dias, hoje incluído
    assert m["projecao"]["atual"] == "6000.00"


def test_projecao_sem_venda_no_mes_nao_existe():
    docs = {date(2026, 10, 1): _dia("100.00", 1)}
    _, m = _comparar(docs, date(2026, 11, 1))
    assert m["projecao"]["atual"] is None
    assert m["projecao"]["anteriores"][0]["variacao_pct"] is None


def test_projecao_conta_dia_sem_venda_dos_dois_lados():
    # Loja fecha às segundas: novembro vendeu 100 em cada dia de funcionamento (6 dos 7 primeiros dias),
    # e o mês anterior seguiu o mesmo ritmo; a projeção tem de cair perto do total anterior, não acima.
    from datetime import timedelta as td

    def mes_com_segunda_fechada(ano, mes, ate):
        d, out = date(ano, mes, 1), {}
        while d.month == mes and d.day <= ate:
            if d.weekday() != 0:
                out[d] = _dia("100.00", 2)
            d += td(days=1)
        return out

    docs = {**mes_com_segunda_fechada(2026, 11, 14), **mes_com_segunda_fechada(2026, 10, 31)}
    _, m = _comparar(docs, date(2026, 11, 14))
    pct = Decimal(m["projecao"]["anteriores"][0]["variacao_pct"])
    assert abs(pct) < 10


def test_consumo_do_mes_traz_assinatura_e_situacao():
    from decimal import Decimal as D

    from sistema_lanchonete.nuvem.consumo import montar_consumo_do_mes, situacao_da_retirada

    base = {"funcionario_id": 1, "nome": "Zé", "assinatura": '{"v":1}'}
    r = [
        {**base, "id": 1, "em": datetime(2026, 11, 2, 20), "valor": D("10"), "quitado": D("0"), "pendente": D("10")},
        {**base, "id": 2, "em": datetime(2026, 11, 3, 20), "valor": D("10"), "quitado": D("10"), "pendente": D("0")},
        {**base, "id": 3, "em": datetime(2026, 10, 3, 20), "valor": D("5"), "quitado": D("0"), "pendente": D("5")},
    ]
    doc = montar_consumo_do_mes(r, 2026, 11, datetime(2026, 11, 4))
    assert [x["id"] for x in doc["retiradas"]] == [2, 1]  # só o mês, a mais nova primeiro
    assert [x["situacao"] for x in doc["retiradas"]] == ["PAGO", "ABERTO"]
    assert doc["total"] == "20.00" and doc["em_aberto"] == "10.00"
    assert doc["retiradas"][0]["assinatura"] == '{"v":1}'
    assert situacao_da_retirada(D("10"), D("4")) == "PARCIAL"


def test_fotos_do_cardapio_saem_em_partes_com_o_nome_do_produto():
    from sistema_lanchonete.nuvem.cardapio import POR_PARTE, montar_partes

    fotos = [{"produto_id": i, "nome": f"Item {i:03d}", "categoria": "X", "foto": "QUJD"} for i in range(POR_PARTE + 5)]
    partes = montar_partes(fotos, datetime(2026, 11, 1))
    assert [p[0] for p in partes] == ["fotos-1", "fotos-2"]
    assert partes[0][1]["partes"] == 2 and len(partes[0][1]["produtos"]) == POR_PARTE
    assert partes[1][1]["produtos"][0]["nome"] == f"Item {POR_PARTE:03d}"
    assert montar_partes([], datetime(2026, 11, 1))[0][1]["produtos"] == []  # cardápio sem foto: um documento vazio


def test_nome_do_arquivo_e_o_nome_do_produto_sem_ambiguidade():
    from sistema_lanchonete.nuvem.cardapio import nome_do_arquivo

    usados: set[str] = set()
    assert nome_do_arquivo("Coca Cola 2,0L Zero", 1, usados) == "Coca_Cola_2_0L_Zero.jpg"
    assert nome_do_arquivo("Pão de Alho!", 2, usados) == "Pao_de_Alho.jpg"
    assert nome_do_arquivo("pão de alho", 3, usados) == "pao_de_alho-3.jpg"  # igual ao anterior, sem caixa: leva o id
    assert nome_do_arquivo("???", 4, usados) == "produto.jpg"


def test_o_andamento_do_mes_sai_pronto_em_inteiro_de_0_a_100():
    """Fase D: o "X% do mês" do Início era dia ÷ dias do mês arredondado no app."""
    docs = {date(2026, 11, 1): _dia("100.00", 1)}
    doc, _ = _comparar(docs, date(2026, 11, 21))
    assert (doc["dias_do_mes"], doc["andamento_pct"]) == (30, 70)
    doc, _ = _comparar(docs, date(2026, 11, 1))
    assert doc["andamento_pct"] == 3  # 1/30 = 3,33%
    doc, _ = _comparar({date(2028, 2, 1): _dia("1.00", 1)}, date(2028, 2, 29))
    assert (doc["dias_do_mes"], doc["andamento_pct"]) == (29, 100)
    doc, _ = _comparar({date(2026, 12, 1): _dia("1.00", 1)}, date(2026, 12, 16))
    assert doc["andamento_pct"] == 52  # 16/31 = 51,6% sobe para 52
