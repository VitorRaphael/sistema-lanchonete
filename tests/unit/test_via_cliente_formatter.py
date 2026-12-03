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
        nome_loja="Lanche Bom",
        numero="017",
        quando=datetime(2026, 11, 19, 14, 32),
        itens=itens,
        total=Decimal("38.00"),
        largura=largura,
    )

    textos = [bloco.texto for bloco in doc]
    unido = "\n".join(textos)

    assert "Lanche Bom" in unido
    assert "SENHA" in textos
    assert "017" in textos
    assert "19/11/2026 14:32" in unido
    assert "2x X-Burger" in unido
    assert "obs: sem cebola" in unido
    assert "1x Refrigerante lata" in unido
    assert "TOTAL" in unido and "R$ 38,00" in unido
    assert INSTRUCAO_PAGAMENTO in textos
    assert AVISO_NAO_FISCAL in textos

    # SENHA e o número em destaque (ampliado + negrito + centralizado)
    bloco_pedido = next(b for b in doc if b.texto == "SENHA")
    bloco_numero = next(b for b in doc if b.texto == "017")
    assert bloco_pedido.ampliado and bloco_pedido.negrito and bloco_pedido.centralizado
    assert bloco_numero.ampliado and bloco_numero.negrito and bloco_numero.centralizado

    # Nenhuma linha normal ultrapassa a largura da bobina
    for bloco in doc:
        if not bloco.ampliado:
            assert len(bloco.texto) <= largura, f"Linha excedeu {largura}: {bloco.texto!r}"

