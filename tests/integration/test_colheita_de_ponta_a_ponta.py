"""Fase D (2026-11-22), D4: "o PVD trata, o app colhe", de ponta a ponta e sem Firebase.

Um banco temporário com vendas em 3 semanas ISO e 2 meses passa pelo `PublicadorDeMetricas` de
verdade, com o `ClienteDeMemoria` no lugar do Firestore. O que se prova é o que o app passou a
supor quando deixou de somar: o documento da semana e o do mês são a soma EXATA dos dias que
eles cobrem (conferida aqui em `Decimal`, venda a venda e documento de dia a documento de dia),
a semana que atravessa a virada do mês fica inteira, e a fatia de 555/10000 sai "5.6" (o
`toFixed(1)` do app dava "5.5").
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import StatusComanda
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria
from sistema_lanchonete.nuvem.metricas import PublicadorDeMetricas, id_da_metrica, id_da_semana, id_do_mes

AGORA = datetime(2026, 11, 4, 22, 0)  # quarta
COLECAO = "restaurantes/loja/metricas"

# (dia, hora, produto, quantidade). Centavos de propósito: 0,10 + 0,20 em float não é 0,30.
VENDAS = [
    (date(2026, 10, 21), 12, "Bala", 3),      # semana 43
    (date(2026, 10, 24), 20, "Chiclete", 7),  # semana 43
    (date(2026, 10, 28), 19, "Bala", 1),      # semana 44
    (date(2026, 10, 31), 21, "Chiclete", 2),  # semana 44, último dia de outubro
    (date(2026, 11, 1), 18, "Bala", 9),       # semana 44, primeiro dia de novembro
    (date(2026, 11, 1), 22, "Chiclete", 1),
    (date(2026, 11, 2), 13, "Bolo", 1),       # semana 45: 5,55 de 100,00
    (date(2026, 11, 3), 20, "Lanche", 1),     # semana 45: 94,45 de 100,00
]
PRECOS = {"Bala": Decimal("0.10"), "Chiclete": Decimal("0.20"), "Bolo": Decimal("5.55"), "Lanche": Decimal("94.45")}


@pytest.fixture
def publicado(uow, gerente, caixa_aberto, categoria):
    produtos = {
        nome: uow.produtos.salvar(Produto(nome=nome, preco=preco, categoria_id=categoria.id))
        for nome, preco in PRECOS.items()
    }
    for dia, hora, nome, quantidade in VENDAS:
        fechada = datetime.combine(dia, datetime.min.time()).replace(hour=hora)
        comanda = uow.comandas.salvar(
            Comanda(
                status=StatusComanda.FECHADA, aberta_em=fechada - timedelta(minutes=30), fechada_em=fechada,
                usuario_id=gerente.id, caixa_id=caixa_aberto.id,
            )
        )
        uow.itens.salvar(
            ItemComanda(
                quantidade=quantidade, preco_unit_congelado=produtos[nome].preco, cancelado=False,
                comanda_id=comanda.id, produto_id=produtos[nome].id,
            )
        )
    uow.commit()
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(AGORA)
    return nuvem.documentos


def _esperado(primeiro: date, ultimo: date) -> Decimal:
    """A soma feita aqui, venda a venda, em Decimal: o número contra o qual o PDV é conferido."""
    return sum(
        (PRECOS[nome] * quantidade for dia, _, nome, quantidade in VENDAS if primeiro <= dia <= ultimo),
        Decimal("0"),
    )


def _soma_dos_dias(documentos, primeiro: date, ultimo: date) -> Decimal:
    total = Decimal("0")
    dia = primeiro
    while dia <= ultimo:
        doc = documentos.get((COLECAO, id_da_metrica(dia)))
        if doc is not None:
            total += Decimal(doc["faturamento"])
        dia += timedelta(days=1)
    return total


@pytest.mark.parametrize(
    ("segunda", "dias_com_venda"),
    [(date(2026, 10, 19), 2), (date(2026, 10, 26), 3), (date(2026, 11, 2), 2)],
    ids=["semana-43", "semana-44-atravessa-o-mes", "semana-45"],
)
def test_o_total_da_semana_e_a_soma_exata_dos_dias_dela(publicado, segunda, dias_com_venda):
    domingo = segunda + timedelta(days=6)
    semana = publicado[(COLECAO, id_da_semana(segunda))]

    assert (semana["inicio"], semana["fim"]) == (segunda.isoformat(), domingo.isoformat())
    assert Decimal(semana["faturamento"]) == _esperado(segunda, domingo)
    assert Decimal(semana["faturamento"]) == _soma_dos_dias(publicado, segunda, domingo)
    assert semana["dias_com_venda"] == dias_com_venda


@pytest.mark.parametrize(
    ("primeiro", "ultimo"),
    [(date(2026, 10, 1), date(2026, 10, 31)), (date(2026, 11, 1), date(2026, 11, 30))],
    ids=["outubro", "novembro"],
)
def test_o_total_do_mes_e_a_soma_exata_dos_dias_dele(publicado, primeiro, ultimo):
    mes = publicado[(COLECAO, id_do_mes(primeiro))]

    assert Decimal(mes["faturamento"]) == _esperado(primeiro, ultimo)
    assert Decimal(mes["faturamento"]) == _soma_dos_dias(publicado, primeiro, ultimo)


def test_os_numeros_conferidos_sao_os_que_o_float_erraria():
    """Sentinela do próprio teste: estes centavos somados em float não fecham."""
    assert _esperado(date(2026, 10, 19), date(2026, 10, 25)) == Decimal("1.70")  # 3 × 0,10 + 7 × 0,20
    assert 0.1 * 3 + 0.2 * 7 != 1.7


def test_a_fatia_de_555_em_10000_sai_5_6(publicado):
    semana = publicado[(COLECAO, id_da_semana(date(2026, 11, 2)))]

    fatias = {p["produto"]: p["participacao_pct"] for p in semana["por_produto"]}
    assert semana["faturamento"] == "100.00"
    assert fatias == {"Lanche": "94.5", "Bolo": "5.6"}  # 5,55% sobe; o float do app dava "5.5"


def test_os_campeoes_de_30_dias_da_previsao_somam_o_mesmo_que_os_dias(publicado):
    previsao = publicado[(COLECAO, "previsao")]
    inicio = AGORA.date() - timedelta(days=29)

    assert Decimal(previsao["ultimos_30_dias"]["faturamento"]) == _esperado(inicio, AGORA.date())
    assert previsao["ultimos_30_dias"]["mais_vendido"]["produto"] == "Bala"  # 13 unidades
