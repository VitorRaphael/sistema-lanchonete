"""Testes do formatador da via do cliente do Totem (58 mm e 80 mm)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.services.via_cliente_formatter import (
    AVISO_NAO_FISCAL,
    INSTRUCAO_PAGAMENTO,
    ItemViaCliente,
    montar_via_cliente,
)


@pytest.mark.parametrize("largura", [32, 48])
def test_montar_via_cliente_58mm_e_80mm_contem_campos_e_respeita_largura(largura):
    itens = [
        ItemViaCliente(quantidade=2, nome="X-Burger", observacao="sem cebola"),
        ItemViaCliente(quantidade=1, nome="Refrigerante lata", observacao=None),
    ]
    doc = montar_via_cliente(
        nome_loja="Food Truck do Zé",
        numero="T-017",
        quando=datetime(2026, 11, 19, 14, 32),
        itens=itens,
        total=Decimal("38.00"),
        largura=largura,
    )

    textos = [bloco.texto for bloco in doc]
    unido = "\n".join(textos)

    assert "Food Truck do Zé" in unido
    assert "PEDIDO" in textos
    assert "T-017" in textos
    assert "19/11/2026 14:32" in unido
    assert "2x X-Burger" in unido
    assert "obs: sem cebola" in unido
    assert "1x Refrigerante lata" in unido
    assert "TOTAL" in unido and "R$ 38,00" in unido
    assert INSTRUCAO_PAGAMENTO in textos
    assert AVISO_NAO_FISCAL in textos

    # PEDIDO e T-017 em destaque (ampliado + negrito + centralizado)
    bloco_pedido = next(b for b in doc if b.texto == "PEDIDO")
    bloco_numero = next(b for b in doc if b.texto == "T-017")
    assert bloco_pedido.ampliado and bloco_pedido.negrito and bloco_pedido.centralizado
    assert bloco_numero.ampliado and bloco_numero.negrito and bloco_numero.centralizado

    # Nenhuma linha normal ultrapassa a largura da bobina
    for bloco in doc:
        if not bloco.ampliado:
            assert len(bloco.texto) <= largura, f"Linha excedeu {largura}: {bloco.texto!r}"


def test_cupom_cozinha_e_recibo_mostram_totem_em_destaque_sem_alterar_balcao_normal(
    uow, auth, gerente, caixa_aberto
):
    """F2b: cozinha e recibo de comanda TOTEM mostram 'TOTEM T-017' em destaque; normal não muda."""
    import uuid
    from contextlib import contextmanager
    from sistema_lanchonete.domain.categoria import Categoria
    from sistema_lanchonete.domain.enums import FormaPagamento, TipoConexaoImpressora
    from sistema_lanchonete.domain.impressora import Impressora
    from sistema_lanchonete.domain.produto import Produto
    from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar
    from sistema_lanchonete.services.funcionario_service import FuncionarioService
    from sistema_lanchonete.services.impressao_service import ImpressaoService
    from sistema_lanchonete.services.pagamento_service import PagamentoService

    imp = uow.impressoras.salvar(
        Impressora(
            nome="Cozinha",
            tipo_conexao=TipoConexaoImpressora.ARQUIVO,
            caminho_arquivo="/tmp/teste_f2b.txt",
            ativa=True,
            padrao=True,
        )
    )
    cat = uow.categorias.salvar(Categoria(nome="Lanches", ativo=True, impressora_id=imp.id))
    prod = uow.produtos.salvar(
        Produto(nome="X-Burger", preco=Decimal("20.00"), categoria_id=cat.id, ativo=True)
    )
    uow.commit()

    comandas = ComandaService(uow, auth)
    funcionarios = FuncionarioService(uow, auth)
    pagamentos = PagamentoService(uow, auth, comandas, funcionarios)

    docs: list[list] = []

    @contextmanager
    def driver_gravador(_parametros):
        class _Driver:
            def imprimir(self, documento):
                docs.append(list(documento))

        yield _Driver()

    impressao = ImpressaoService(uow, auth, abrir_driver=driver_gravador)

    # 1. Comanda TOTEM quitada → cozinha e recibo mostram "TOTEM T-001" em destaque uma única vez,
    # sem "BALCÃO", com nome do cliente e tipo de consumo.
    criado = comandas.criar_pedido_totem(
        [ItemParaLancar(prod.id, 1)],
        str(uuid.uuid4()),
        nome_cliente="Vitor",
        tipo_consumo="VIAGEM",
    )
    impressao.imprimir_via_do_cliente(criado.comanda.id)
    via_cliente_doc = docs.pop()
    texto_via = "\n".join(b.texto for b in via_cliente_doc)
    assert "Cliente: Vitor" in texto_via
    assert "PARA LEVAR" in texto_via

    pagamentos.registrar(criado.comanda.id, FormaPagamento.PIX, Decimal("20.00"))
    impressao.imprimir_ao_quitar(criado.comanda.id)

    assert len(docs) == 2
    cozinha_totem, recibo_totem = docs[0], docs[1]
    texto_cozinha = "\n".join(b.texto for b in cozinha_totem)
    texto_recibo = "\n".join(b.texto for b in recibo_totem)
    assert any(b.texto == "TOTEM T-001" and b.negrito for b in cozinha_totem)
    assert texto_cozinha.count("TOTEM T-001") == 1
    assert "Cliente: Vitor" in texto_cozinha
    assert "PARA LEVAR" in texto_cozinha
    assert "BALCÃO" not in texto_cozinha

    assert any(b.texto == "TOTEM T-001" and b.negrito for b in recibo_totem)
    assert texto_recibo.count("TOTEM T-001") == 1
    assert "Cliente: Vitor" in texto_recibo
    assert "PARA LEVAR" in texto_recibo
    assert "BALCÃO" not in texto_recibo

    # 2. Comanda de balcão normal → continua com "BALCÃO", sem "TOTEM"
    docs.clear()
    normal = comandas.abrir_balcao()
    comandas.lancar_item(normal.id, prod.id, 1)
    impressao.imprimir_comanda(normal.id)
    pagamentos.registrar(normal.id, FormaPagamento.PIX, Decimal("20.00"))
    impressao.imprimir_ao_quitar(normal.id)

    assert len(docs) == 2
    texto_cozinha_normal = "\n".join(b.texto for b in docs[0])
    texto_recibo_normal = "\n".join(b.texto for b in docs[1])
    assert "BALCÃO" in texto_cozinha_normal and "TOTEM" not in texto_cozinha_normal
    assert "BALCÃO" in texto_recibo_normal and "TOTEM" not in texto_recibo_normal
