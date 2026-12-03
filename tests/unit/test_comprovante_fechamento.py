"""Texto do comprovante digital de fechamento (C5).

O gerente confere dinheiro neste papel: sangria, reforço, despesa, o que foi
cancelado e a diferença da gaveta (falta, sobra ou exato) têm que sair certos.
Os dados vêm do `CaixaService` de verdade; só a hora de emissão é fixa.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda, TipoMovimento
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.domain.pagamento import Pagamento
from sistema_lanchonete.services import comprovante_fechamento as comprovante
from sistema_lanchonete.services.caixa_service import CaixaService
from sistema_lanchonete.services.dinheiro import dinheiro

AGORA = datetime(2026, 8, 21, 23, 30)


@pytest.fixture
def caixas(uow, auth):
    return CaixaService(uow, auth)


def _vender(uow, caixa, gerente, produto):
    """4 X-Burger (R$ 40,00) pagos em dinheiro + 3 cancelados, que não contam."""
    comanda = uow.comandas.salvar(
        Comanda(
            status=StatusComanda.FECHADA,
            aberta_em=datetime(2026, 8, 20, 12, 0),
            usuario_id=gerente.id,
            caixa_id=caixa.id,
        )
    )
    uow.itens.salvar(
        ItemComanda(
            quantidade=4,
            preco_unit_congelado=produto.preco,
            comanda_id=comanda.id,
            produto_id=produto.id,
        )
    )
    uow.itens.salvar(
        ItemComanda(
            quantidade=3,
            preco_unit_congelado=produto.preco,
            comanda_id=comanda.id,
            produto_id=produto.id,
            cancelado=True,
            motivo_cancelamento="Pedido errado",
        )
    )
    uow.pagamentos.salvar(
        Pagamento(
            forma=FormaPagamento.DINHEIRO,
            valor=dinheiro("40.00"),
            registrado_em=datetime(2026, 8, 20, 12, 30),
            comanda_id=comanda.id,
        )
    )


def _texto(caixas, caixa_id) -> str:
    caixa = caixas.buscar(caixa_id)
    documento = comprovante.montar_documento(
        caixa=caixa,
        titulo_fechamento=(
            caixas.titulo_fechamento(caixa_id) if caixa.fechado_em is not None else None
        ),
        conferencia=caixas.conferencia_pagamentos(caixa_id),
        grupos_categoria=caixas.resumo_vendas_por_categoria(caixa_id),
        movimentos=caixas.listar_movimentos(caixa_id),
        conferido_por="Gerente",
        agora=AGORA,
    )
    return comprovante.renderizar_texto(documento)


@pytest.fixture
def turno(uow, caixas, gerente, caixa_aberto, produto):
    """Abertura 100 + vendas 40 + reforço 50 - sangria 30 - despesa 20 = 140 na gaveta."""
    _vender(uow, caixa_aberto, gerente, produto)
    caixas.registrar_movimento(TipoMovimento.REFORCO, Decimal("50.00"), "Troco extra")
    caixas.registrar_movimento(TipoMovimento.SANGRIA, Decimal("30.00"), "Cofre")
    caixas.registrar_movimento(TipoMovimento.DESPESA, Decimal("20.00"), "Gás")
    return caixa_aberto


def _linha(texto: str, trecho: str) -> str:
    return next(linha for linha in texto.splitlines() if trecho in linha)


def test_movimentos_saem_nas_secoes_certas_com_o_sinal_certo(caixas, turno):
    texto = _texto(caixas, turno.id)

    entradas, saidas = texto.split("PAGAMENTOS / SANGRIAS")
    assert "Fundo de Caixa (abertura)" in entradas and "100,00" in _linha(entradas, "Fundo de Caixa")
    assert "Troco extra" in entradas and "50,00" in _linha(entradas, "Troco extra")
    assert "-30,00" in _linha(saidas, "Cofre")
    assert "-20,00" in _linha(saidas, "Gás")


def test_descricao_padrao_quando_o_movimento_nao_tem_texto(caixas, turno):
    caixas.registrar_movimento(TipoMovimento.SANGRIA, Decimal("5.00"))
    caixas.registrar_movimento(TipoMovimento.DESPESA, Decimal("6.00"))
    caixas.registrar_movimento(TipoMovimento.REFORCO, Decimal("7.00"))

    texto = _texto(caixas, turno.id)

    assert "-5,00" in _linha(texto, "Sangria")
    assert "-6,00" in _linha(texto, "Pagamento de conta")
    assert "7,00" in _linha(texto, "Reforço de caixa")


def test_item_cancelado_nao_entra_nos_produtos_vendidos(caixas, turno):
    texto = _texto(caixas, turno.id)

    secao = texto.split("PRODUTOS VENDIDOS")[1].split("ENTRADAS E SUPRIMENTOS")[0]
    # Negrito é impresso em maiúsculas (`renderizar_texto`): "4 UN".
    assert "4 UN | R$ 40,00" in _linha(secao, "TOTAL GERAL")
    assert "7 UN" not in secao and "3 UN" not in secao
    assert "LANCHES" in secao


def test_falta_na_gaveta_aparece_como_diferenca_negativa(caixas, turno):
    caixas.fechar(turno.id, Decimal("130.00"), Decimal("0"))

    texto = _texto(caixas, turno.id)

    assert "R$ -10,00" in _linha(texto, "Diferença")
    assert "FECHADO" in _linha(texto, "Situação")


def test_sobra_na_gaveta_aparece_como_diferenca_positiva(caixas, turno):
    caixas.fechar(turno.id, Decimal("150.00"), Decimal("0"))

    assert "R$ 10,00" in _linha(_texto(caixas, turno.id), "Diferença")


def test_gaveta_exata_tem_diferenca_zero(caixas, turno):
    caixas.fechar(turno.id, Decimal("140.00"), Decimal("0"))

    texto = _texto(caixas, turno.id)

    diferencas = [l for l in texto.splitlines() if "Diferença" in l]
    assert diferencas and all("R$ 0,00" in l for l in diferencas)


def test_turno_aberto_nao_mostra_conferido_nem_fechamento(caixas, turno):
    texto = _texto(caixas, turno.id)

    assert "em aberto" in _linha(texto, "Fechado em")
    assert "ABERTO" in _linha(texto, "Situação")
    assert all("—" in l for l in texto.splitlines() if "Conferido" in l and "por" not in l)


def test_turno_sem_nada_diz_que_nao_houve_venda_nem_saida(caixas, caixa_aberto, gerente):
    texto = _texto(caixas, caixa_aberto.id)

    assert "Nenhum item vendido neste turno." in texto
    assert "Nenhuma sangria ou pagamento neste turno." in texto


def test_renderizar_texto_negrito_vira_maiuscula_e_centraliza_e_quebra():
    from sistema_lanchonete.hardware.impressora_escpos import BlocoTexto

    documento = [
        BlocoTexto("titulo", negrito=True, centralizado=True),
        BlocoTexto("   "),
        BlocoTexto("palavra " * 8),
    ]

    linhas = comprovante.renderizar_texto(documento, largura=20).splitlines()

    assert linhas[0] == "TITULO".center(20)
    assert linhas[1] == ""
    assert len(linhas) > 3 and all(len(l) <= 20 for l in linhas[2:])


def test_quem_abriu_e_quem_fechou_saem_no_cabecalho(uow, caixas, turno, gerente):
    turno.aberto_por_id = gerente.id
    uow.caixas.salvar(turno)
    uow.commit()
    caixas.fechar(turno.id, Decimal("140.00"), Decimal("0"))

    texto = _texto(caixas, turno.id)

    assert "Aberto por: Gerente" in texto
    assert "Fechado por: Gerente" in texto
    assert "Conferido por: Gerente" in texto
