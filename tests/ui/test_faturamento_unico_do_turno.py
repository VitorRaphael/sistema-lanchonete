"""A3-04: o faturamento total do turno tem uma conta só (`ResumoCaixa.total_faturado`).

A mesma soma aparecia em CaixaService, no Histórico Diário e no cupom de
fechamento. Aqui o mesmo turno é lido pelos três caminhos e dá o mesmo número.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda
from sistema_lanchonete.domain.impressora import Impressora
from sistema_lanchonete.domain.pagamento import Pagamento
from sistema_lanchonete.services.dinheiro import dinheiro
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.views.historico_caixa_view import HistoricoCaixaView


@pytest.fixture
def turno(uow, caixas_service, gerente):
    caixa = uow.caixas.salvar(Caixa(valor_abertura=Decimal("100.00"), aberto_em=datetime.now()))
    comanda = uow.comandas.salvar(
        Comanda(
            status=StatusComanda.FECHADA,
            aberta_em=datetime.now(),
            usuario_id=gerente.id,
            caixa_id=caixa.id,
        )
    )
    for forma, valor in (
        (FormaPagamento.DINHEIRO, "36.00"),
        (FormaPagamento.CREDITO, "40.00"),
        (FormaPagamento.CONSUMO_INTERNO, "18.00"),
    ):
        uow.pagamentos.salvar(
            Pagamento(
                forma=forma,
                valor=dinheiro(valor),
                registrado_em=datetime.now(),
                comanda_id=comanda.id,
            )
        )
    caixas_service.fechar(caixa.id, Decimal("136.00"), Decimal("40.00"))
    return caixa


TOTAL = Decimal("94.00")


def test_resumo_expoe_o_total_faturado(caixas_service, turno):
    assert caixas_service.resumo(turno.id).total_faturado == TOTAL


def test_gaveta_do_periodo_usa_a_mesma_soma(caixas_service, turno):
    gaveta = caixas_service.fechamento_da_gaveta_do_periodo([turno.id])

    assert gaveta.total_faturado == caixas_service.resumo(turno.id).total_faturado


def test_cupom_de_fechamento_imprime_a_mesma_soma(uow, auth, driver, turno):
    uow.session.add(Impressora(nome="Balcão", colunas=32, ativa=True, padrao=True))
    uow.commit()

    ImpressaoService(uow, auth, abrir_driver=driver).imprimir_fechamento_caixa(turno.id)

    linha = next(l for l in driver.texto_de("Balcão").splitlines() if "Total em vendas" in l)
    assert "94,00" in linha


def test_historico_diario_mostra_a_mesma_soma(qapp, caixas_service, auth, impressao, funcionarios, turno):
    tela = HistoricoCaixaView(caixas_service, auth, impressao, funcionarios)
    tela.atualizar()

    assert tela._tabela.item(0, 3).text() == formatar_reais(TOTAL)
