"""O que sai na impressora quando o caixa recebe um pedido (P5).

- só itens prontos: nada (o pedido é entregue na hora, no balcão);
- algum item da chapa: a comanda de preparo, só com os itens da chapa (e os
  adicionais deles), e a via do cliente com a senha e todos os itens (o
  adicional embaixo do lanche está em `tests/integration/test_vitrine_totem.py`);
- nada sai antes do pagamento.
"""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from decimal import Decimal

import pytest

from sistema_lanchonete.domain.categoria import Categoria
from sistema_lanchonete.domain.enums import FormaPagamento, TipoAtendimento, TipoConexaoImpressora
from sistema_lanchonete.domain.impressora import Impressora
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar
from sistema_lanchonete.services.exceptions import RegraDeNegocioError
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.pagamento_service import PagamentoService


@pytest.fixture
def envios():
    return []


@pytest.fixture
def impressao(uow, auth, envios):
    @contextmanager
    def driver_gravador(_parametros):
        class _Driver:
            def imprimir(self, documento):
                envios.append("\n".join(b.texto for b in documento))

        yield _Driver()

    return ImpressaoService(uow, auth, abrir_driver=driver_gravador)


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


@pytest.fixture
def cardapio(uow):
    balcao = uow.impressoras.salvar(
        Impressora(
            nome="Balcão",
            tipo_conexao=TipoConexaoImpressora.ARQUIVO,
            caminho_arquivo="/dev/null",
            ativa=True,
            padrao=True,
        )
    )
    categoria = uow.categorias.salvar(Categoria(nome="Lanches", ativo=True, impressora_id=balcao.id))

    def produto(nome, preco, tipo=TipoAtendimento.PRONTO):
        return uow.produtos.salvar(
            Produto(nome=nome, preco=Decimal(preco), categoria_id=categoria.id, ativo=True, tipo_atendimento=tipo)
        )

    itens = {
        "suco": produto("Suco de laranja", "7.00"),
        "misto": produto("Misto quente", "9.00", TipoAtendimento.PREPARO_LOCAL),
        "queijo": produto("Queijo extra", "2.50"),
    }
    uow.commit()
    return itens


def _receber(comandas, pagamentos, impressao, itens, valor):
    pedido = comandas.criar_pedido_balcao(itens)
    pagamentos.registrar(pedido.id, FormaPagamento.DINHEIRO, Decimal(valor))
    return pedido, impressao.imprimir_ao_quitar(pedido.id)


def test_pedido_so_com_itens_prontos_nao_imprime(
    comandas, pagamentos, impressao, envios, gerente, caixa_aberto, cardapio
):
    _, resultados = _receber(comandas, pagamentos, impressao, [ItemParaLancar(cardapio["suco"].id, 2)], "14.00")
    assert resultados == []
    assert envios == []


def test_pedido_com_item_da_chapa_imprime_preparo_e_via_com_senha(
    comandas, pagamentos, impressao, envios, gerente, caixa_aberto, cardapio
):
    pedido, resultados = _receber(
        comandas,
        pagamentos,
        impressao,
        [ItemParaLancar(cardapio["suco"].id, 1), ItemParaLancar(cardapio["misto"].id, 1, observacao="sem tomate")],
        "16.00",
    )

    assert len(resultados) == 2 and all(r.sucesso for r in resultados)
    preparo, via = envios
    assert "Misto quente" in preparo
    assert "Suco de laranja" not in preparo  # o pronto não vai para a chapa
    assert "SENHA" in via and pedido.senha in via
    assert "1x Misto quente" in via and "1x Suco de laranja" in via
    assert "obs: sem tomate" in via
    assert "AGUARDE A CHAMADA DA SENHA" in via


def test_adicional_vai_para_a_chapa_junto_com_o_lanche():
    def item(id_, tipo, pai=None):
        return SimpleNamespace(id=id_, item_pai_id=pai, produto=SimpleNamespace(tipo_atendimento=tipo))

    misto = item(1, TipoAtendimento.PREPARO_LOCAL)
    queijo_do_misto = item(2, TipoAtendimento.PRONTO, pai=1)
    suco = item(3, TipoAtendimento.PRONTO)
    gelo_do_suco = item(4, TipoAtendimento.PRONTO, pai=3)

    escolhidos = ImpressaoService._itens_de_preparo([misto, queijo_do_misto, suco, gelo_do_suco])
    assert escolhidos == [misto, queijo_do_misto]


def test_nada_vai_para_o_preparo_antes_do_pagamento(comandas, impressao, envios, gerente, caixa_aberto, cardapio):
    pedido = comandas.criar_pedido_balcao([ItemParaLancar(cardapio["misto"].id, 1)])
    with pytest.raises(RegraDeNegocioError):
        impressao.imprimir_preparo(pedido.id)
    assert impressao.imprimir_ao_quitar(pedido.id) == []
    assert envios == []


def test_receber_de_novo_nao_reimprime_o_preparo(
    comandas, pagamentos, impressao, envios, gerente, caixa_aberto, cardapio
):
    pedido, _ = _receber(comandas, pagamentos, impressao, [ItemParaLancar(cardapio["misto"].id, 1)], "9.00")
    assert impressao.imprimir_preparo(pedido.id) == []
