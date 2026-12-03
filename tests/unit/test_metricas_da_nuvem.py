"""Os agregados do dia que o app do dono lê (V2 Fase 4).

A promessa é a do app: ele não soma nada, então o número que chega tem que estar
certo, em `Decimal`, e tem que dizer o que NÃO sabe (lucro sem custo).
"""

from datetime import date, datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import FormaPagamento
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria, ClienteQueRecusa
from sistema_lanchonete.nuvem.metricas import (
    TIPO_MES,
    TIPO_SEMANA,
    PublicadorDeMetricas,
    id_da_metrica,
    id_da_semana,
    id_do_mes,
    mes_de,
    montar_metricas_do_dia,
    montar_metricas_do_periodo,
    semana_de,
)
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.pagamento_service import PagamentoService

DIA = date(2026, 10, 30)
GERADO = datetime(2026, 10, 30, 23, 0)


def _item(produto, qtd, preco, custo, cancelado=False):
    total = Decimal(preco) * qtd
    return {
        "produto": produto, "produto_id": hash(produto) % 1000, "categoria": "Lanches",
        "quantidade": qtd, "total": f"{total:.2f}", "cancelado": cancelado,
        "lucro_total": None if custo is None else f"{(Decimal(preco) - Decimal(custo)) * qtd:.2f}",
    }


def _venda(total, fechada_em, itens, status="FECHADA", atendente="Ana", pagamentos=None):
    return {
        "status": status, "fechada_em": fechada_em,
        "cancelada_em": fechada_em if status == "CANCELADA" else None,
        "valor_bruto": total, "valor_total": total,
        "atendente": atendente, "operador": "Caixa", "itens": itens,
        "pagamentos": pagamentos or [{"forma": "PIX", "valor": total}],
    }


def test_faturamento_ticket_e_contagens_em_decimal():
    vendas = [
        _venda("0.10", "2026-10-30T12:05:00", [_item("A", 1, "0.10", "0.05")]),
        _venda("0.20", "2026-10-30T12:40:00", [_item("A", 1, "0.20", "0.05")]),
    ]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    # 0.1 + 0.2 em float daria 0.30000000000000004
    assert m["faturamento"] == "0.30"
    assert m["vendas_fechadas"] == 2
    assert m["ticket_medio"] == "0.15"


def test_dia_sem_venda_nao_inventa_ticket():
    m = montar_metricas_do_dia(DIA, [], [], GERADO)
    assert m["ticket_medio"] is None
    assert m["faturamento"] == "0.00"


def test_cancelada_so_e_contada_e_nao_entra_no_faturamento():
    vendas = [
        _venda("30.00", "2026-10-30T13:00:00", [_item("A", 1, "30.00", "10.00")]),
        _venda("99.00", "2026-10-30T14:00:00", [_item("B", 1, "99.00", "1.00")], status="CANCELADA"),
    ]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    assert (m["vendas_fechadas"], m["vendas_canceladas"]) == (1, 1)
    assert m["faturamento"] == "30.00"
    assert m["lucro_itens"] == "20.00"


def test_so_conta_o_que_pertence_ao_dia():
    vendas = [_venda("50.00", "2026-10-29T23:59:00", [_item("A", 1, "50.00", "1.00")])]
    assert montar_metricas_do_dia(DIA, vendas, [], GERADO)["vendas_fechadas"] == 0


def test_lucro_diz_quantas_unidades_ficaram_sem_custo():
    vendas = [_venda("30.00", "2026-10-30T13:00:00", [
        _item("Com custo", 2, "10.00", "4.00"),
        _item("Sem custo", 1, "10.00", None),
    ])]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    assert m["lucro_itens"] == "12.00"
    assert (m["itens_com_custo"], m["itens_sem_custo"]) == (2, 1)


def test_item_cancelado_nao_vende_mas_aparece_contado():
    vendas = [_venda("10.00", "2026-10-30T13:00:00", [
        _item("A", 1, "10.00", "2.00"),
        _item("B", 3, "5.00", "1.00", cancelado=True),
    ])]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    assert (m["itens_vendidos"], m["itens_cancelados"]) == (1, 3)
    assert [p["produto"] for p in m["por_produto"]] == ["A"]


def test_pagamentos_por_forma_e_movimentos_por_tipo():
    vendas = [_venda("30.00", "2026-10-30T13:00:00", [_item("A", 1, "30.00", "1.00")], pagamentos=[
        {"forma": "DINHEIRO", "valor": "10.00"}, {"forma": "PIX", "valor": "20.00"},
    ])]
    movimentos = [
        {"movimento": "SANGRIA", "valor": "100.00", "registrado_em": "2026-10-30T15:00:00"},
        {"movimento": "SANGRIA", "valor": "50.50", "registrado_em": "2026-10-30T16:00:00"},
        {"movimento": "DESPESA", "valor": "9.00", "registrado_em": "2026-10-29T16:00:00"},
    ]
    m = montar_metricas_do_dia(DIA, vendas, movimentos, GERADO)
    assert m["pagamentos"] == {"DINHEIRO": "10.00", "PIX": "20.00"}
    assert m["movimentos"] == {"SANGRIA": "150.50"}


def test_hora_atendente_e_ranking_de_produto():
    vendas = [
        _venda("40.00", "2026-10-30T12:05:00", [_item("A", 1, "40.00", "1.00")], atendente="Ana"),
        _venda("10.00", "2026-10-30T12:50:00", [_item("B", 1, "10.00", "1.00")], atendente=None),
        _venda("60.00", "2026-10-30T20:10:00", [_item("A", 1, "60.00", "1.00")], atendente="Ana"),
    ]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    assert m["por_hora"] == {
        "12": {"vendas": 2, "faturamento": "50.00"},
        "20": {"vendas": 1, "faturamento": "60.00"},
    }
    assert m["por_atendente"]["Ana"] == {"vendas": 2, "faturamento": "100.00"}
    assert m["por_atendente"]["(sem nome)"]["vendas"] == 1
    assert [p["produto"] for p in m["por_produto"]] == ["A", "B"]


def test_todo_dinheiro_sai_como_texto():
    m = montar_metricas_do_dia(DIA, [_venda("1.00", "2026-10-30T10:00:00", [_item("A", 1, "1.00", "0.5")])], [], GERADO)
    assert "valor_desconto" not in m
    for chave in ("faturamento", "valor_bruto", "ticket_medio", "lucro_itens"):
        assert isinstance(m[chave], str)


# -- o banco de verdade -----------------------------------------------------


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


def _vender(comandas, pagamentos, mesa, produto):
    c = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(c.id, produto.id, quantidade=1)
    pagamentos.registrar(c.id, FormaPagamento.DINHEIRO, Decimal("10.00"))
    return c


def test_o_publicador_sobe_o_dia_e_nao_repete_o_que_nao_mudou(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    venda = _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    agora = datetime.now()

    assert pub.publicar(agora) == 7  # o dia, a semana, o mês, o painel, o comparativo, o consumo e a equipe
    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(venda.fechada_em.date()))]
    assert doc["vendas_fechadas"] == 1
    assert doc["faturamento"] == "10.00"

    assert pub.publicar(agora) == 0  # nada mudou: nada sobe


def test_venda_nova_no_mesmo_dia_reenvia_o_documento_do_dia(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())
    _vender(comandas, pagamentos, mesa, produto)

    assert pub.publicar(datetime.now()) == 5  # o consumo não mudou, então não sobe de novo
    docs = [d for d in nuvem.da_colecao("restaurantes/loja/metricas") if d["tipo"] not in ("PAINEL", "COMPARATIVO", "EQUIPE")]
    assert len(docs) == 3  # sobrescreveu, não duplicou
    assert {d["vendas_fechadas"] for d in docs} == {2}


def test_sem_internet_nao_levanta_e_tenta_de_novo_no_ciclo_seguinte(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _vender(comandas, pagamentos, mesa, produto)
    pub = PublicadorDeMetricas(uow, ClienteQueRecusa(), "loja")
    assert pub.publicar(datetime.now()) == 0

    pub._cliente = ClienteDeMemoria()
    assert pub.publicar(datetime.now()) == 7


# -- semana e mês ------------------------------------------------------------


def test_limites_da_semana_iso_e_do_mes():
    assert semana_de(date(2026, 11, 1)) == (date(2026, 10, 26), date(2026, 11, 1))  # domingo
    assert semana_de(date(2026, 11, 2)) == (date(2026, 11, 2), date(2026, 11, 8))  # segunda
    assert mes_de(date(2026, 12, 15)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert mes_de(date(2028, 2, 10)) == (date(2028, 2, 1), date(2028, 2, 29))  # bissexto
    assert id_da_semana(date(2026, 10, 31)) == "semana-2026-W44"
    assert id_do_mes(date(2026, 3, 9)) == "mes-2026-03"


def test_o_periodo_soma_os_dias_em_decimal_e_ignora_o_que_e_de_fora():
    vendas = [
        _venda("0.10", "2026-10-26T12:00:00", [_item("A", 1, "0.10", "0.05")]),
        _venda("0.20", "2026-10-28T12:00:00", [_item("A", 1, "0.20", "0.05")]),
        _venda("500.00", "2026-11-02T12:00:00", [_item("A", 1, "500.00", "1.00")]),  # outra semana
    ]
    m = montar_metricas_do_periodo(
        TIPO_SEMANA, date(2026, 10, 26), date(2026, 11, 1), vendas, [], GERADO
    )
    assert m["faturamento"] == "0.30"
    assert m["vendas_fechadas"] == 2
    assert (m["inicio"], m["fim"]) == ("2026-10-26", "2026-11-01")
    assert "dia" not in m


def test_o_dia_continua_com_o_campo_dia():
    m = montar_metricas_do_dia(DIA, [], [], GERADO)
    assert m["dia"] == "2026-10-30"
    assert (m["inicio"], m["fim"]) == ("2026-10-30", "2026-10-30")


def test_semana_e_mes_sobem_com_os_totais_do_periodo(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    venda = _vender(comandas, pagamentos, mesa, produto)
    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    dia = venda.fechada_em.date()
    semana = nuvem.documentos[("restaurantes/loja/metricas", id_da_semana(dia))]
    mes = nuvem.documentos[("restaurantes/loja/metricas", id_do_mes(dia))]
    assert (semana["tipo"], mes["tipo"]) == (TIPO_SEMANA, TIPO_MES)
    assert semana["vendas_fechadas"] == mes["vendas_fechadas"] == 2
    assert semana["faturamento"] == mes["faturamento"] == "20.00"


def test_semana_e_mes_so_sao_refeitos_quando_um_dia_dentro_deles_muda(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())
    antes = len(nuvem.envios)

    assert pub.publicar(datetime.now()) == 0
    assert len(nuvem.envios) == antes  # nada mudou, nada subiu

    _vender(comandas, pagamentos, mesa, produto)
    assert pub.publicar(datetime.now()) == 5


def test_falha_no_envio_do_periodo_tenta_de_novo_no_ciclo_seguinte(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    class CaiNoPeriodo(ClienteDeMemoria):
        derrubar = True

        def enviar(self, colecao, documento_id, documento):
            if self.derrubar and not documento_id.startswith("dia-"):
                from sistema_lanchonete.nuvem.cliente import ErroDaNuvem

                raise ErroDaNuvem("caiu")
            super().enviar(colecao, documento_id, documento)

    _vender(comandas, pagamentos, mesa, produto)
    nuvem = CaiNoPeriodo()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    assert pub.publicar(datetime.now()) == 1  # só o dia

    nuvem.derrubar = False
    assert pub.publicar(datetime.now()) == 6  # a semana, o mês, o painel, o comparativo, o consumo e a equipe que ficaram para trás


# -- caixa: turnos conferidos --------------------------------------------------


def _turno(situacao, diferenca, fechado_em="2026-10-30T23:00:00"):
    return {"id": 1, "situacao": situacao, "diferenca_total": diferenca, "fechado_em": fechado_em}


def test_falta_e_sobra_ficam_separadas_e_nao_se_anulam():
    turnos = [_turno("FALTA", "-50.00"), _turno("SOBRA", "50.00"), _turno("EXATO", "0.00")]
    m = montar_metricas_do_dia(DIA, [], [], GERADO, turnos)
    assert m["caixa"] == {
        "turnos": 3, "conferidos": 3, "com_diferenca": 2, "faltas": "50.00", "sobras": "50.00",
    }
    assert len(m["turnos"]) == 3


def test_turno_nao_conferido_nao_entra_na_conta_da_quebra():
    turnos = [_turno("NAO_CONFERIDO", None), _turno("FALTA", "-7.50")]
    caixa = montar_metricas_do_dia(DIA, [], [], GERADO, turnos)["caixa"]
    assert (caixa["turnos"], caixa["conferidos"], caixa["faltas"]) == (2, 1, "7.50")


def test_so_o_documento_do_dia_leva_a_lista_de_turnos():
    turnos = [_turno("EXATO", "0.00")]
    semana = montar_metricas_do_periodo(
        TIPO_SEMANA, date(2026, 10, 26), date(2026, 11, 1), [], [], GERADO, turnos
    )
    assert "turnos" not in semana
    assert semana["caixa"]["turnos"] == 1


def test_turno_de_outro_dia_fica_de_fora():
    turnos = [_turno("FALTA", "-9.00", fechado_em="2026-10-29T23:00:00")]
    assert montar_metricas_do_dia(DIA, [], [], GERADO, turnos)["caixa"]["turnos"] == 0


@pytest.mark.parametrize(
    ("contado", "situacao", "diferenca"),
    [("110.00", "EXATO", "0.00"), ("105.00", "FALTA", "-5.00"), ("130.00", "SOBRA", "20.00")],
)
def test_o_turno_fechado_sobe_com_a_conferencia_do_caixa_service(
    uow, auth, comandas, pagamentos, mesa, produto, gerente, caixa_aberto, contado, situacao, diferenca
):
    from sistema_lanchonete.services.caixa_service import CaixaService

    _vender(comandas, pagamentos, mesa, produto)  # R$ 10,00 em dinheiro
    CaixaService(uow, auth).fechar(caixa_aberto.id, Decimal(contado), Decimal("0.00"))
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    dia = caixa_aberto.fechado_em.date()
    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(dia))]
    (turno,) = doc["turnos"]
    assert turno["esperado_dinheiro"] == "110.00"  # abertura 100 + venda 10
    assert turno["contado_dinheiro"] == f"{Decimal(contado):.2f}"
    assert turno["diferenca_total"] == diferenca
    assert turno["situacao"] == situacao
    assert doc["caixa"]["conferidos"] == 1


def test_turno_ainda_aberto_nao_sobe(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())
    (doc,) = [d for d in nuvem.da_colecao("restaurantes/loja/metricas") if d["tipo"] == "METRICA_DIA"]
    assert doc["turnos"] == []


# -- consultor e painel dentro do publicador -----------------------------------------------


def test_documento_do_dia_leva_o_anterior_e_o_consultor(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    venda = _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(venda.fechada_em.date()))]
    assert doc["consultor"]["veredito"] in {"BEM", "ATENCAO", "SEM_BASE"}
    ids = [m["id"] for m in doc["consultor"]["metricas"]]
    assert "faturamento" in ids and "falta_no_caixa" in ids
    # o dia de hoje ainda está em andamento: o volume não é comparado
    fat = next(m for m in doc["consultor"]["metricas"] if m["id"] == "faturamento")
    assert fat["situacao"] == "EM_ANDAMENTO"


def test_o_painel_sobe_uma_vez_e_so_de_novo_se_mudar(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())

    painel = nuvem.documentos[("restaurantes/loja/metricas", "painel")]
    assert painel["series"]["faturamento"]["pontos"][-1]["valor"] == "10.00"
    assert painel["series"]["faturamento"]["pontos"][-1]["altura"] == 100

    antes = len(nuvem.envios)
    pub.publicar(datetime.now())
    assert len(nuvem.envios) == antes


def test_sem_nenhuma_venda_nao_sobe_painel_de_zeros(uow, gerente, caixa_aberto):
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())
    assert ("restaurantes/loja/metricas", "painel") not in nuvem.documentos


def test_documento_do_dia_leva_o_ranking_de_produtos_e_categorias(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    venda = _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(venda.fechada_em.date()))]
    (p,) = doc["por_produto"]
    assert p["produto"] == produto.nome
    assert (p["pos_faturamento"], p["pos_quantidade"], p["barra_faturamento"]) == (1, 1, 100)
    assert p["participacao_pct"] == "100.0"
    assert p["classe"] is None  # um produto só: sem média para classificar
    (c,) = doc["por_categoria"]
    assert c["faturamento"] == p["faturamento"]


def test_documento_do_dia_leva_as_horas_e_o_periodo_longo_leva_os_dias_da_semana(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    venda = _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    dia = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(venda.fechada_em.date()))]
    (hora,) = dia["horarios"]
    assert (hora["hora"], hora["classe"], hora["barra_faturamento"]) == (f"{venda.fechada_em.hour:02d}", "PICO", 100)
    assert dia["dias_da_semana"] == []  # um dia só


def test_documento_do_dia_leva_as_pessoas(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    venda = _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(venda.fechada_em.date()))]
    assert set(doc["pessoas"]) == {"atendentes", "operadores", "consumo"}
    (op,) = doc["pessoas"]["operadores"]
    assert (op["vendas"], op["faturamento"], op["pos"], op["barra"]) == (1, "10.00", 1, 100)
    assert doc["pessoas"]["consumo"] == []


def _vender_com(comandas, pagamentos, mesa, produto, funcionario, uow):
    comanda = _vender(comandas, pagamentos, mesa, produto)
    comanda.atendente_id = funcionario.id
    uow.commit()
    return comanda


def test_tendencias_sobem_uma_vez_por_dia_e_quem_e_novo_fica_sem_base(
    uow, comandas, pagamentos, mesa, produto, funcionario, gerente, caixa_aberto
):
    _vender_com(comandas, pagamentos, mesa, produto, funcionario, uow)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())

    doc = nuvem.documentos[("restaurantes/loja/metricas", "tendencias")]
    (pessoa,) = doc["pessoas"]
    assert pessoa["nome"] == funcionario.nome
    assert (pessoa["situacao"], pessoa["motivo"]) == ("SEM_BASE", "POUCO_TEMPO")
    assert pessoa["faltam_dias"] == 28  # primeira venda hoje: 0 dias de casa

    antes = len(nuvem.envios)
    pub.publicar(datetime.now())
    assert not [e for e in nuvem.envios[antes:] if e[1] == "tendencias"]  # no mesmo dia, não repete


def test_tendencia_nao_sobe_para_quem_nao_vende_ha_mais_de_duas_semanas(
    uow, comandas, pagamentos, mesa, produto, funcionario, gerente, caixa_aberto
):
    from datetime import timedelta

    _vender_com(comandas, pagamentos, mesa, produto, funcionario, uow)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now() + timedelta(days=20))
    assert ("restaurantes/loja/metricas", "tendencias") not in nuvem.documentos


def test_tendencia_que_falha_no_envio_tenta_de_novo(
    uow, comandas, pagamentos, mesa, produto, funcionario, gerente, caixa_aberto
):
    _vender_com(comandas, pagamentos, mesa, produto, funcionario, uow)
    pub = PublicadorDeMetricas(uow, ClienteQueRecusa(), "loja")
    pub.publicar(datetime.now())
    pub._cliente = ClienteDeMemoria()
    pub.publicar(datetime.now())
    assert ("restaurantes/loja/metricas", "tendencias") in pub._cliente.documentos


# ---------------------------------------------------------------------------
# Layout novo do app do dono (2026-11-01): perda por cancelamento, barras das
# formas de pagamento e o nome da loja no topo. Tudo calculado aqui.
# ---------------------------------------------------------------------------


def test_perda_por_cancelamento_soma_so_as_canceladas_em_decimal():
    vendas = [
        _venda("30.00", "2026-10-30T13:00:00", [_item("A", 1, "30.00", "10.00")]),
        _venda("0.10", "2026-10-30T14:00:00", [_item("B", 1, "0.10", None)], status="CANCELADA"),
        _venda("0.20", "2026-10-30T15:00:00", [_item("B", 1, "0.20", None)], status="CANCELADA"),
    ]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    assert m["valor_cancelado"] == "0.30"
    assert m["faturamento"] == "30.00"


def test_sem_cancelamento_a_perda_e_zero_e_nao_ausente():
    m = montar_metricas_do_dia(DIA, [], [], GERADO)
    assert m["valor_cancelado"] == "0.00"


def test_barras_dos_pagamentos_sao_a_fatia_do_total():
    vendas = [_venda("994.00", "2026-10-30T13:00:00", [_item("A", 1, "994.00", None)], pagamentos=[
        {"forma": "PIX", "valor": "457.24"},
        {"forma": "CARTAO_CREDITO", "valor": "377.72"},
        {"forma": "DINHEIRO", "valor": "159.04"},
    ])]
    m = montar_metricas_do_dia(DIA, vendas, [], GERADO)
    assert m["pagamentos_barra"] == {"CARTAO_CREDITO": 38, "DINHEIRO": 16, "PIX": 46}


def test_forma_pequena_nao_some_da_barra():
    vendas = [_venda("1000.00", "2026-10-30T13:00:00", [_item("A", 1, "1000.00", None)], pagamentos=[
        {"forma": "PIX", "valor": "999.00"}, {"forma": "DINHEIRO", "valor": "1.00"},
    ])]
    assert montar_metricas_do_dia(DIA, vendas, [], GERADO)["pagamentos_barra"]["DINHEIRO"] == 1


def test_o_anterior_leva_a_perda_por_cancelamento(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())
    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(date.today()))]
    assert doc["anterior"]["valor_cancelado"] == "0.00"


def test_o_painel_leva_o_nome_da_loja_e_sobe_de_novo_quando_ele_muda(
    uow, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    from sistema_lanchonete.domain.loja_config import LojaConfig

    _vender(comandas, pagamentos, mesa, produto)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())
    painel = ("restaurantes/loja/metricas", "painel")
    assert nuvem.documentos[painel]["loja"] is None

    config = uow.loja_config.obter()
    if config is None:
        config = LojaConfig()
        uow.session.add(config)
    config.nome_loja = "  Scooby Lanches "
    uow.commit()
    pub.publicar(datetime.now())
    assert nuvem.documentos[painel]["loja"] == "Scooby Lanches"


def test_periodo_corrente_nao_soma_venda_de_dia_futuro():
    """O mês e a semana correntes terminam no futuro: venda datada de amanhã não entra no total de hoje."""
    import inspect

    from sistema_lanchonete.nuvem import metricas

    fonte = inspect.getsource(metricas.PublicadorDeMetricas._calcular_cru)
    assert "min(ultimo, agora.date())" in fonte


def test_o_turno_fechado_leva_os_itens_vendidos_como_o_cupom_de_fechamento(
    uow, auth, comandas, pagamentos, mesa, produto, gerente, caixa_aberto
):
    """"Ao verificar os fechamentos do caixa, todos os itens que saíram no dia"
    (2026-11-07): a mesma lista da seção ITENS VENDIDOS NO TURNO do cupom, por
    produto e preço praticado, com o subtotal já calculado pelo `CaixaService`."""
    from sistema_lanchonete.services.caixa_service import CaixaService

    c = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(c.id, produto.id, quantidade=3)
    pagamentos.registrar(c.id, FormaPagamento.DINHEIRO, Decimal("30.00"))
    servico = CaixaService(uow, auth)
    esperado = servico.resumo_vendas(caixa_aberto.id)
    servico.fechar(caixa_aberto.id, Decimal("130.00"), Decimal("0.00"))
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    doc = nuvem.documentos[("restaurantes/loja/metricas", id_da_metrica(caixa_aberto.fechado_em.date()))]
    (turno,) = doc["turnos"]
    assert turno["itens"] == [
        {
            "produto": produto.nome,
            "quantidade": 3,
            "valor_unitario": "10.00",
            "valor": "30.00",
        }
    ]
    assert [i["produto"] for i in turno["itens"]] == [i.produto_nome for i in esperado]



# -- Fase D (2026-11-22): semana e mês são o que o app lê, sem somar dia nenhum -------


def test_semana_que_atravessa_dois_meses_soma_os_dois_lados_em_decimal():
    """Semana ISO de 26/out a 1/nov: as vendas de outubro e de novembro entram juntas, a fatia e
    a barra de cada produto saem prontas, e cada mês só leva o seu lado."""
    vendas = [
        _venda("5.55", "2026-10-30T12:00:00", [_item("A", 1, "5.55", "1.00")], atendente="Ana"),
        _venda("94.45", "2026-11-01T19:00:00", [_item("B", 1, "94.45", "40.00")], atendente="Bia"),
    ]
    semana = montar_metricas_do_periodo(TIPO_SEMANA, date(2026, 10, 26), date(2026, 11, 1), vendas, [], GERADO)
    outubro = montar_metricas_do_periodo(TIPO_MES, date(2026, 10, 1), date(2026, 10, 31), vendas, [], GERADO)
    novembro = montar_metricas_do_periodo(TIPO_MES, date(2026, 11, 1), date(2026, 11, 30), vendas, [], GERADO)

    assert (semana["faturamento"], semana["vendas_fechadas"], semana["dias_com_venda"]) == ("100.00", 2, 2)
    assert semana["ticket_medio"] == "50.00"
    assert [(p["produto"], p["participacao_pct"], p["barra_faturamento"]) for p in semana["por_produto"]] == [
        ("B", "94.5", 100),
        ("A", "5.6", 6),  # 5,55% sobe para 5,6 (ROUND_HALF_UP); em float JS dava "5.5"
    ]
    assert [(a["nome"], a["faturamento"], a["participacao_pct"]) for a in semana["pessoas"]["atendentes"]] == [
        ("Bia", "94.45", "94.5"),
        ("Ana", "5.55", "5.6"),
    ]
    assert (outubro["faturamento"], outubro["dias_com_venda"]) == ("5.55", 1)
    assert (novembro["faturamento"], novembro["dias_com_venda"]) == ("94.45", 1)


def test_mes_sem_venda_sai_zerado_sem_ticket_e_sem_ranking():
    vendas = [_venda("10.00", "2026-10-30T12:00:00", [_item("A", 1, "10.00", "1.00")])]
    m = montar_metricas_do_periodo(TIPO_MES, date(2026, 9, 1), date(2026, 9, 30), vendas, [], GERADO)
    assert (m["faturamento"], m["ticket_medio"], m["dias_com_venda"]) == ("0.00", None, 0)
    assert m["por_produto"] == []
    assert m["pessoas"] == {"atendentes": [], "operadores": [], "consumo": []}


def test_dias_com_venda_conta_dias_distintos_e_ignora_dia_so_de_cancelamento():
    vendas = [
        _venda("10.00", "2026-10-26T12:00:00", [_item("A", 1, "10.00", "1.00")]),
        _venda("10.00", "2026-10-26T20:00:00", [_item("A", 1, "10.00", "1.00")]),
        _venda("10.00", "2026-10-28T12:00:00", [_item("A", 1, "10.00", "1.00")]),
        _venda("10.00", "2026-10-29T12:00:00", [_item("A", 1, "10.00", "1.00")], status="CANCELADA"),
    ]
    m = montar_metricas_do_periodo(TIPO_SEMANA, date(2026, 10, 26), date(2026, 11, 1), vendas, [], GERADO)
    assert m["dias_com_venda"] == 2
    assert montar_metricas_do_dia(date(2026, 10, 29), vendas, [], GERADO)["dias_com_venda"] == 0
