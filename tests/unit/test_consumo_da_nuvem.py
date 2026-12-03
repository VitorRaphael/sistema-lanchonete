"""O consumo em aberto que o app do dono lê (V2 Fase 4).

É só espelho: o que se prende é que o saldo publicado é o do PDV (a fórmula
única), que quem não deve nada some, e que o documento vazio também sobe — é ele
que tira da tela do dono uma dívida já quitada.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.enums import FormaPagamento
from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria
from sistema_lanchonete.nuvem.consumo import MAXIMO_DE_RETIRADAS, montar_consumo_em_aberto
from sistema_lanchonete.nuvem.metricas import PublicadorDeMetricas
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.pagamento_service import PagamentoService
from tests.conftest import PIN_GERENTE

D = Decimal
GERADO = datetime(2026, 10, 31, 12, 0)
ASSINATURA = '{"v":1,"w":400,"h":150,"tracos":[[[10,90],[50,60],[90,110],[130,70]]]}'


def _r(id_, func_id, nome, valor, quitado="0", dia=1, ativo=True):
    valor, quitado = D(valor), D(quitado)
    return {
        "id": id_, "funcionario_id": func_id, "nome": nome, "ativo": ativo,
        "em": datetime(2026, 10, dia, 12, 0), "valor": valor, "quitado": quitado,
        "pendente": valor - quitado,
    }


def test_soma_o_saldo_por_funcionario_e_o_total():
    d = montar_consumo_em_aberto(
        [_r(1, 7, "Zé", "10.00"), _r(2, 7, "Zé", "20.00", "5.00"), _r(3, 9, "Ana", "8.50")], GERADO
    )
    assert d["total_em_aberto"] == "33.50"
    assert [(f["nome"], f["saldo"]) for f in d["funcionarios"]] == [("Ana", "8.50"), ("Zé", "25.00")]
    ze = d["funcionarios"][1]
    assert ze["funcionario_id"] == 7
    assert [r["pendente"] for r in ze["retiradas"]] == ["10.00", "15.00"]
    assert ze["retiradas"][1] == {"id": 2, "em": "2026-10-01T12:00:00", "valor": "20.00", "quitado": "5.00", "pendente": "15.00"}


def test_retirada_ja_quitada_nao_entra_e_quem_nao_deve_some():
    d = montar_consumo_em_aberto([_r(1, 7, "Zé", "10.00", "10.00")], GERADO)
    assert d["funcionarios"] == [] and d["total_em_aberto"] == "0.00"


def test_sem_nenhuma_retirada_o_documento_vazio_existe():
    d = montar_consumo_em_aberto([], GERADO)
    assert d["tipo"] == "CONSUMO_EM_ABERTO" and d["funcionarios"] == []


def test_a_fila_mantem_a_ordem_do_mais_antigo_e_corta_a_lista_sem_cortar_o_saldo():
    retiradas = [_r(i, 7, "Zé", "1.00", dia=1) for i in range(1, MAXIMO_DE_RETIRADAS + 6)]
    ze = montar_consumo_em_aberto(retiradas, GERADO)["funcionarios"][0]
    assert len(ze["retiradas"]) == MAXIMO_DE_RETIRADAS
    assert ze["retiradas_omitidas"] == 5
    assert ze["saldo"] == f"{MAXIMO_DE_RETIRADAS + 5:.2f}"  # o saldo cobre as 25, não as 20
    assert [r["id"] for r in ze["retiradas"]][:2] == [1, 2]


def test_desativado_continua_aparecendo_porque_a_divida_nao_some_com_ele():
    d = montar_consumo_em_aberto([_r(1, 7, "Zé", "10.00", ativo=False)], GERADO)
    assert d["funcionarios"][0]["ativo"] is False


def test_dinheiro_em_decimal_e_texto():
    d = montar_consumo_em_aberto([_r(1, 7, "Zé", "0.10"), _r(2, 7, "Zé", "0.20")], GERADO)
    assert d["funcionarios"][0]["saldo"] == "0.30"


# -- o banco de verdade ----------------------------------------------------------------


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


def _consumir(comandas, pagamentos, produto, funcionario_id, quantidade=1):
    comanda = comandas.abrir_balcao()
    comandas.lancar_item(comanda.id, produto.id, quantidade)
    pagamentos.registrar(
        comanda.id, FormaPagamento.CONSUMO_INTERNO, D(produto.preco) * quantidade,
        traco_assinatura=ASSINATURA, funcionario_consumo_id=funcionario_id,
    )


def _doc(nuvem):
    return nuvem.documentos[("restaurantes/loja/consumo", "em_aberto")]


def test_o_pdv_publica_o_saldo_e_acompanha_a_quitacao_parcial_e_total(
    uow, comandas, pagamentos, produto, funcionario, gerente, caixa_aberto
):
    _consumir(comandas, pagamentos, produto, funcionario.id, quantidade=2)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())

    saldo = pagamentos.calcular_saldo_devedor(funcionario.id)
    (pessoa,) = _doc(nuvem)["funcionarios"]
    assert (pessoa["funcionario_id"], pessoa["nome"], pessoa["saldo"]) == (funcionario.id, funcionario.nome, f"{saldo:.2f}")

    # quitação parcial feita pelo PDV: o documento acompanha
    pagamentos.quitar(funcionario.id, D("1.00"), PIN_GERENTE)
    pub.publicar(datetime.now())
    assert _doc(nuvem)["funcionarios"][0]["saldo"] == f"{saldo - D('1.00'):.2f}"
    assert _doc(nuvem)["funcionarios"][0]["retiradas"][0]["quitado"] == "1.00"

    # quitação total: o documento vazio sobe e tira a dívida da tela
    pagamentos.dar_baixa_no_consumo(funcionario.id, PIN_GERENTE)
    pub.publicar(datetime.now())
    assert _doc(nuvem)["funcionarios"] == [] and _doc(nuvem)["total_em_aberto"] == "0.00"


def test_o_consumo_nao_sobe_de_novo_se_nada_mudou(
    uow, comandas, pagamentos, produto, funcionario, gerente, caixa_aberto
):
    _consumir(comandas, pagamentos, produto, funcionario.id)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())
    antes = [e for e in nuvem.envios if e[1] == "em_aberto"]
    pub.publicar(datetime.now())
    assert [e for e in nuvem.envios if e[1] == "em_aberto"] == antes


def test_sem_nenhum_consumo_o_documento_vazio_sobe_uma_vez(uow, gerente, caixa_aberto):
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    pub.publicar(datetime.now())
    assert _doc(nuvem)["funcionarios"] == []
    pub.publicar(datetime.now())
    assert len([e for e in nuvem.envios if e[1] == "em_aberto"]) == 1


def test_saldo_publicado_bate_com_o_do_service_para_mais_de_um_funcionario(
    uow, comandas, pagamentos, produto, funcionarios, funcionario, gerente, caixa_aberto
):
    outro = funcionarios.criar("Outro", "Cozinha")
    _consumir(comandas, pagamentos, produto, funcionario.id)
    _consumir(comandas, pagamentos, produto, outro.id, quantidade=3)
    nuvem = ClienteDeMemoria()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(datetime.now())

    publicados = {f["funcionario_id"]: f["saldo"] for f in _doc(nuvem)["funcionarios"]}
    for f in (funcionario, outro):
        assert publicados[f.id] == f"{pagamentos.calcular_saldo_devedor(f.id):.2f}"


# -- a retirada com os itens (2026-11-07) ---------------------------------------------------


def _mes(nuvem, ano, mes):
    return nuvem.documentos[("restaurantes/loja/consumo", f"mes-{ano}-{mes:02d}")]


def test_a_retirada_do_mes_leva_os_itens_que_o_funcionario_pegou(
    uow, comandas, pagamentos, produto, funcionario, gerente, caixa_aberto
):
    """Ao abrir uma retirada o dono vê, abaixo da assinatura, o que foi levado:
    produto, quantidade, valor e quando (a discriminação do modal do PDV)."""
    _consumir(comandas, pagamentos, produto, funcionario.id, quantidade=2)
    nuvem = ClienteDeMemoria()
    agora = datetime.now()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(agora)

    (retirada,) = _mes(nuvem, agora.year, agora.month)["retiradas"]
    (item,) = retirada["itens"]
    assert item["produto"] == produto.nome
    assert item["quantidade"] == 2
    assert item["valor_unitario"] == f"{D(produto.preco):.2f}"
    assert item["valor"] == f"{D(produto.preco) * 2:.2f}"
    assert item["em"].startswith(f"{agora.year}-{agora.month:02d}")
    assert retirada["assinatura"] == ASSINATURA


def test_item_cancelado_nao_entra_na_retirada(
    uow, comandas, pagamentos, produto, funcionario, gerente, caixa_aberto
):
    comanda = comandas.abrir_balcao()
    comandas.lancar_item(comanda.id, produto.id, 1)
    cancelado = comandas.lancar_item(comanda.id, produto.id, 5)
    comandas.cancelar_item(cancelado.id, "Lançado errado", PIN_GERENTE)
    pagamentos.registrar(
        comanda.id, FormaPagamento.CONSUMO_INTERNO, D(produto.preco),
        traco_assinatura=ASSINATURA, funcionario_consumo_id=funcionario.id,
    )
    nuvem = ClienteDeMemoria()
    agora = datetime.now()
    PublicadorDeMetricas(uow, nuvem, "loja").publicar(agora)

    (retirada,) = _mes(nuvem, agora.year, agora.month)["retiradas"]
    assert [i["quantidade"] for i in retirada["itens"]] == [1]


def test_retirada_antiga_sem_itens_no_documento_continua_valida():
    from sistema_lanchonete.nuvem.consumo import montar_consumo_do_mes

    r = [{
        "id": 1, "funcionario_id": 1, "nome": "Zé", "em": datetime(2026, 11, 2, 20),
        "valor": D("10"), "quitado": D("0"), "pendente": D("10"), "assinatura": None,
    }]
    assert montar_consumo_do_mes(r, 2026, 11, GERADO)["retiradas"][0]["itens"] == []


# -- Fase D (2026-11-22): o total de cada um sai pronto, por mês, por semana e por dia ----------


def _ret(id_, func_id, nome, em, valor, quitado="0"):
    valor, quitado = D(valor), D(quitado)
    return {
        "id": id_, "funcionario_id": func_id, "nome": nome, "em": em,
        "valor": valor, "quitado": quitado, "pendente": valor - quitado, "assinatura": None,
    }


def test_consumo_do_mes_traz_o_total_de_cada_funcionario_e_de_cada_dia():
    from sistema_lanchonete.nuvem.consumo import montar_consumo_do_mes

    r = [
        _ret(1, 7, "Zé", datetime(2026, 11, 2, 20), "10.00"),
        _ret(2, 7, "Zé", datetime(2026, 11, 3, 20), "10.00", quitado="10.00"),
        _ret(3, 9, "Ana", datetime(2026, 11, 3, 21), "7.50", quitado="5.00"),
        _ret(4, 9, "Ana", datetime(2026, 10, 31, 21), "99.00"),  # outro mês
    ]
    doc = montar_consumo_do_mes(r, 2026, 11, GERADO)

    assert doc["por_funcionario"] == [
        {"funcionario_id": 7, "nome": "Zé", "retiradas": 2, "total": "20.00", "em_aberto": "10.00", "pos": 1},
        {"funcionario_id": 9, "nome": "Ana", "retiradas": 1, "total": "7.50", "em_aberto": "2.50", "pos": 2},
    ]
    assert doc["por_dia"]["2026-11-02"] == {
        "total": "10.00",
        "em_aberto": "10.00",
        "funcionarios": [
            {"funcionario_id": 7, "nome": "Zé", "retiradas": 1, "total": "10.00", "em_aberto": "10.00", "pos": 1},
        ],
    }
    assert doc["por_dia"]["2026-11-03"]["total"] == "17.50"
    assert doc["por_dia"]["2026-11-03"]["em_aberto"] == "2.50"
    assert [f["nome"] for f in doc["por_dia"]["2026-11-03"]["funcionarios"]] == ["Zé", "Ana"]
    assert sorted(doc["por_dia"]) == ["2026-11-02", "2026-11-03"]


def test_a_semana_do_consumo_atravessa_dois_meses_e_so_leva_a_sua_semana():
    from datetime import date

    from sistema_lanchonete.nuvem.consumo import montar_consumo_da_semana

    r = [
        _ret(1, 7, "Zé", datetime(2026, 10, 30, 20), "0.10"),
        _ret(2, 7, "Zé", datetime(2026, 11, 1, 20), "0.20"),
        _ret(3, 7, "Zé", datetime(2026, 11, 2, 20), "50.00"),  # segunda seguinte: outra semana
    ]
    doc = montar_consumo_da_semana(r, date(2026, 10, 26), GERADO)

    assert (doc["tipo"], doc["inicio"], doc["fim"]) == ("CONSUMO_DA_SEMANA", "2026-10-26", "2026-11-01")
    assert [x["id"] for x in doc["retiradas"]] == [2, 1]
    assert (doc["total"], doc["em_aberto"]) == ("0.30", "0.30")  # 0.1 + 0.2 sem o erro do float
    assert doc["por_funcionario"][0]["total"] == "0.30"
    assert sorted(doc["por_dia"]) == ["2026-10-30", "2026-11-01"]


def test_o_pdv_publica_o_consumo_da_semana_e_o_refaz_na_quitacao(
    uow, comandas, pagamentos, produto, funcionario, gerente, caixa_aberto
):
    from sistema_lanchonete.nuvem.metricas import id_da_semana

    _consumir(comandas, pagamentos, produto, funcionario.id, quantidade=2)
    nuvem = ClienteDeMemoria()
    pub = PublicadorDeMetricas(uow, nuvem, "loja")
    agora = datetime.now()
    pub.publicar(agora)

    chave = ("restaurantes/loja/consumo", id_da_semana(agora.date()))
    devido = f"{D(produto.preco) * 2:.2f}"
    (pessoa,) = nuvem.documentos[chave]["por_funcionario"]
    assert (pessoa["funcionario_id"], pessoa["total"], pessoa["em_aberto"]) == (funcionario.id, devido, devido)

    pagamentos.quitar(funcionario.id, D("1.00"), PIN_GERENTE)
    pub.publicar(datetime.now())
    assert nuvem.documentos[chave]["por_funcionario"][0]["em_aberto"] == f"{D(produto.preco) * 2 - D('1.00'):.2f}"

    envios = len(nuvem.envios)
    pub.publicar(datetime.now())
    assert len(nuvem.envios) == envios  # nada mudou: a semana não sobe de novo
