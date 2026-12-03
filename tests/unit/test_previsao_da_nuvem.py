"""A previsão da aba Desempenho, agora calculada no PDV (Fase D, 2026-11-22).

Os primeiros casos são os MESMOS de `mobile/src/__tests__/dono_previsao.test.ts` (o teste do app
que deixou de existir junto com a conta): mesma história, mesmo "hoje", mesmos números. Os
seguintes prendem o que o app passava a ler pronto (barras, %, campeões de 30 dias) e o
publicador: sobe no ciclo do espelho, não repete, e não vai ao banco por conta própria.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import StatusComanda
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria, ErroDaNuvem
from sistema_lanchonete.nuvem.metricas import PublicadorDeMetricas
from sistema_lanchonete.nuvem.previsao import (
    FATOR_PADRAO_DE_FERIADO,
    SEMANAS_DE_HISTORICO,
    aprender,
    feriado_do_dia,
    feriados_do_ano,
    montar_previsao,
    prever_dia,
    prever_mes,
    prever_proximos_dias,
    ranking_da_semana,
    ultimos_30_dias,
)
from tests.unit.test_custo_das_consultas import consultas_de

D = Decimal
HOJE = date(2026, 11, 4)  # quarta
GERADO = datetime(2026, 11, 4, 22, 0)


def _doc(faturamento: str, vendas: int = 5, produtos: list[dict] | None = None, lucro: str = "0.00") -> dict:
    return {"faturamento": faturamento, "vendas_fechadas": vendas, "por_produto": produtos or [], "lucro_itens": lucro}


def historia(hoje: date) -> dict:
    """8 semanas de história: sábado vende 300, sexta 200, quarta 100; segunda fecha."""
    docs = {}
    for i in range(1, 57):
        d = hoje - timedelta(days=i)
        valor = {5: "300.00", 4: "200.00", 2: "100.00"}.get(d.weekday())  # sáb, sex, qua
        docs[d] = _doc(valor) if valor else None
    return docs


# -- os casos do app (dono_previsao.test.ts) ----------------------------------------------


def test_feriados_conhece_os_fixos_e_os_moveis_pascoa_2026_foi_5_de_abril():
    assert feriado_do_dia(date(2026, 12, 25)) == "Natal"
    assert feriados_do_ano(2026)[date(2026, 4, 3)] == "Sexta-feira Santa"
    assert feriados_do_ano(2026)[date(2026, 2, 17)] == "Carnaval"
    assert feriado_do_dia(date(2026, 11, 3)) is None


@pytest.fixture
def modelo():
    return aprender(historia(HOJE), HOJE)


def test_aprende_o_que_cada_dia_da_semana_vende_e_que_a_loja_fecha_em_dia_sem_venda(modelo):
    assert prever_dia(modelo, date(2026, 11, 7))["previsto"] == D("300.00")  # sábado
    assert prever_dia(modelo, date(2026, 11, 6))["previsto"] == D("200.00")  # sexta
    assert prever_dia(modelo, date(2026, 11, 9))["fechado"] is True  # segunda
    assert prever_dia(modelo, date(2026, 11, 9))["previsto"] is None


def test_feriado_usa_o_fator_padrao_quando_a_loja_ainda_nao_tem_feriado_no_historico(modelo):
    natal = prever_dia(modelo, date(2026, 12, 25))  # sexta
    assert natal["feriado"] == "Natal"
    assert natal["previsto"] == D("240.00")  # 200 × 1,2
    assert (modelo.fator_de_feriado, modelo.feriados_vistos) == (FATOR_PADRAO_DE_FERIADO, 0)


def test_preve_os_proximos_dias_na_ordem(modelo):
    p = prever_proximos_dias(modelo, HOJE, 3)
    assert [x["dia"] for x in p] == [date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 7)]


def test_o_mes_soma_o_realizado_com_o_que_falta():
    docs = {**historia(HOJE), date(2026, 11, 2): _doc("150.00")}
    m = prever_mes(aprender(docs, HOJE), docs, HOJE)
    assert m["realizado"] >= D("150.00")
    assert m["previsto"] > m["realizado"]
    assert m["minimo"] <= m["previsto"]
    assert m["maximo"] >= m["previsto"]
    assert m["dias_restantes"] == 26
    # Exato, já que aqui é Decimal: hoje (qua) 100 + sextas 200+200+240 (20/11, Consciência Negra)+200
    # + sábados 4×300 + quartas 3×100 = 2.440; o desvio é zero, então a faixa fecha no previsto.
    assert (m["realizado"], m["previsto"], m["minimo"], m["maximo"]) == (
        D("150.00"), D("2590.00"), D("2590.00"), D("2590.00"),
    )


def test_o_melhor_dia_da_semana_vem_primeiro(modelo):
    assert ranking_da_semana(modelo)[0]["dia"] == "sábado"


def test_sem_historico_nao_inventa_numero():
    vazio = aprender({}, HOJE)
    assert prever_dia(vazio, date(2026, 11, 7))["previsto"] is None
    assert SEMANAS_DE_HISTORICO == 8


# -- o que diverge do app: arredondamento (o certo é o do PDV) ------------------------------


def test_fator_de_feriado_1_005_sobe_para_1_01_onde_o_float_do_app_mostrava_1_00():
    """Base da sexta = 200,00; uma Sexta-feira Santa vendeu 201,00 → fator 201/200 = 1,005.

    No app, `(20100 / 20000).toFixed(2)` dava "1.00" (1,005 não existe em binário: é
    1,00499999…). Em `Decimal` o meio sobe, como em todo o PDV: "1.01".
    """
    docs = {d: (_doc("200.00") if d.weekday() == 4 else None) for d in (HOJE - timedelta(days=i) for i in range(1, 57))}
    docs[date(2026, 4, 3)] = _doc("201.00")  # Sexta-feira Santa, fora da janela de 8 semanas
    doc = montar_previsao(docs, HOJE, GERADO)
    assert doc["modelo"]["feriados_vistos"] == 1
    assert doc["modelo"]["fator_de_feriado"] == "1.01"


# -- o documento que o app lê --------------------------------------------------------------


def _produto(nome, qtd, fat, lucro):
    return {"produto": nome, "quantidade": qtd, "faturamento": fat, "lucro": lucro}


def test_o_documento_leva_dinheiro_em_texto_barras_e_porcentagens_prontas():
    doc = montar_previsao(historia(HOJE), HOJE, GERADO)

    assert (doc["tipo"], doc["hoje"]) == ("PREVISAO", "2026-11-04")
    assert doc["modelo"] == {
        "dias_de_historico": 24, "feriados_vistos": 0, "fator_de_feriado": "1.20", "semanas_de_historico": 8,
    }
    sab = next(p for p in doc["proximos_dias"] if p["dia"] == "2026-11-07")
    assert sab == {
        "dia": "2026-11-07", "dia_da_semana": "sábado", "feriado": None, "fechado": False,
        "previsto": "300.00", "minimo": "300.00", "maximo": "300.00", "barra": 100,
    }
    sex = next(p for p in doc["proximos_dias"] if p["dia"] == "2026-11-06")
    assert (sex["previsto"], sex["barra"]) == ("200.00", 67)  # 200/300
    seg = next(p for p in doc["proximos_dias"] if p["dia"] == "2026-11-09")
    assert (seg["fechado"], seg["previsto"], seg["barra"]) == (True, None, 0)
    assert len(doc["proximos_dias"]) == 7
    assert doc["mes"]["mes"] == "2026-11" and isinstance(doc["mes"]["previsto"], str)
    assert [(d["dia"], d["media"], d["barra"]) for d in doc["ranking_da_semana"]] == [
        ("sábado", "300.00", 100), ("sexta", "200.00", 67), ("quarta", "100.00", 33),
    ]
    assert doc["melhores_dias_pct"] == "83.3"  # (300 + 200) / 600


def test_campeoes_de_30_dias_somam_os_dias_em_decimal_e_dizem_quem_ficou_sem_custo():
    docs = {
        HOJE: _doc("0.30", produtos=[_produto("Suco", 2, "0.30", None)], lucro="0.00"),
        HOJE - timedelta(days=1): _doc("100.10", produtos=[
            _produto("X-Bacon", 3, "90.00", "40.00"), _produto("Suco", 1, "10.10", None),
        ], lucro="40.00"),
        HOJE - timedelta(days=29): _doc("50.00", produtos=[_produto("Água", 9, "50.00", "45.00")], lucro="45.00"),
        HOJE - timedelta(days=30): _doc("999.00", produtos=[_produto("Fora", 99, "999.00", "1.00")], lucro="1.00"),
    }
    c = ultimos_30_dias(docs, HOJE)
    assert (c["faturamento"], c["lucro"]) == (D("150.40"), D("85.00"))
    assert c["mais_vendido"] == {"produto": "Água", "quantidade": 9, "participacao_pct": "33.2"}
    assert c["mais_lucro"] == {"produto": "Água", "lucro": D("45.00")}
    assert c["algum_sem_custo"] is True
    assert c["margem_pct"] == "56.5"  # 85,00 / 150,40 = 56,51%

    doc = montar_previsao(docs, HOJE, GERADO)["ultimos_30_dias"]
    assert doc["faturamento"] == "150.40" and doc["mais_lucro"] == {"produto": "Água", "lucro": "45.00"}


def test_sem_produto_nos_30_dias_nao_inventa_campeao():
    c = montar_previsao({HOJE: _doc("0.00", vendas=0)}, HOJE, GERADO)["ultimos_30_dias"]
    assert (c["mais_vendido"], c["mais_lucro"], c["margem_pct"], c["algum_sem_custo"]) == (None, None, None, False)


# -- o publicador -----------------------------------------------------------------------------

AGORA = datetime(2026, 11, 4, 22, 0)


def _venda_em(uow, gerente, caixa, produto, quando: datetime, quantidade: int = 1) -> None:
    comanda = uow.comandas.salvar(
        Comanda(
            status=StatusComanda.FECHADA, aberta_em=quando - timedelta(minutes=20), fechada_em=quando,
            usuario_id=gerente.id, caixa_id=caixa.id,
        )
    )
    uow.itens.salvar(
        ItemComanda(
            quantidade=quantidade, preco_unit_congelado=produto.preco, cancelado=False,
            comanda_id=comanda.id, produto_id=produto.id,
        )
    )
    uow.commit()


def _cinco_semanas(uow, gerente, caixa, produto) -> None:
    """Sextas (2 un) e sábados (3 un) das 5 semanas passadas: com 5 de 8 na janela, a loja
    "costuma abrir" nesses dias (com 3 de 8 a regra do app diria que costuma fechar)."""
    for i in range(1, 36):
        dia = AGORA - timedelta(days=i)
        if dia.weekday() in (4, 5):  # sexta e sábado
            _venda_em(uow, gerente, caixa, produto, dia.replace(hour=20), quantidade=dia.weekday() - 2)


def test_a_previsao_sobe_no_ciclo_do_espelho_e_nao_repete_o_que_nao_mudou(uow, gerente, caixa_aberto, produto):
    _cinco_semanas(uow, gerente, caixa_aberto, produto)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(AGORA)

    doc = nuvem.documentos[("restaurantes/loja/metricas", "previsao")]
    assert doc["modelo"]["dias_de_historico"] == 10
    sab = next(p for p in doc["proximos_dias"] if p["dia"] == "2026-11-07")
    assert sab["previsto"] == "30.00"  # 3 × R$ 10,00 todo sábado
    envios = len(nuvem.envios)

    pub.publicar(AGORA + timedelta(minutes=2))
    assert len(nuvem.envios) == envios  # nada mudou: nada sobe


def test_sem_historico_a_previsao_nao_sobe_documento_de_zeros(uow, gerente, caixa_aberto, produto):
    _venda_em(uow, gerente, caixa_aberto, produto, AGORA.replace(hour=12))  # só hoje, que não conta
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(AGORA)
    assert ("restaurantes/loja/metricas", "previsao") not in nuvem.documentos


class _CaiNaPrevisao(ClienteDeMemoria):
    derrubar = True

    def enviar(self, colecao, documento_id, documento):
        if self.derrubar and documento_id == "previsao":
            raise ErroDaNuvem("caiu")
        super().enviar(colecao, documento_id, documento)


def test_previsao_que_falha_no_envio_tenta_de_novo_no_ciclo_seguinte(uow, gerente, caixa_aberto, produto):
    _cinco_semanas(uow, gerente, caixa_aberto, produto)
    nuvem = _CaiNaPrevisao()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(AGORA)
    assert ("restaurantes/loja/metricas", "previsao") not in nuvem.documentos

    nuvem.derrubar = False
    assert pub.publicar(AGORA + timedelta(minutes=2)) == 1  # só a previsão, que tinha ficado para trás
    assert ("restaurantes/loja/metricas", "previsao") in nuvem.documentos


class _SemPrevisao(PublicadorDeMetricas):
    def _publicar_previsao(self, agora: datetime) -> int:
        return 0


def test_a_previsao_nao_acrescenta_consulta_ao_ciclo(uow, gerente, caixa_aberto, produto):
    """RNF máquina fraca: a previsão lê os mesmos dias que o ciclo já calculou (cache dos dias
    antigos + o hoje/ontem do próprio ciclo) e não vai ao banco por conta própria."""
    _cinco_semanas(uow, gerente, caixa_aberto, produto)
    _venda_em(uow, gerente, caixa_aberto, produto, AGORA.replace(hour=12))
    com = PublicadorDeMetricas(uow, ClienteDeMemoria(), "loja")
    sem = _SemPrevisao(uow, ClienteDeMemoria(), "loja")
    com.publicar(AGORA)  # primeiro ciclo: enche o cache dos dias antigos
    sem.publicar(AGORA)

    quente = AGORA + timedelta(minutes=2)
    com_previsao = consultas_de(uow.session, lambda: com.publicar(quente))
    sem_previsao = consultas_de(uow.session, lambda: sem.publicar(quente))

    assert com_previsao == sem_previsao, (
        f"o ciclo com a previsão custou {com_previsao} consultas, sem ela {sem_previsao}"
    )
