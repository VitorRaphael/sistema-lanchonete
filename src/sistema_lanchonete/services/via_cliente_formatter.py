"""Formatador da via do cliente do Totem (Modo A — pague no caixa).

Puro, como `recibo_formatter.py` e `formatador_cupom.py`: recebe dados já lidos
e devolve `Documento` pronto para a impressora térmica em 58 mm (32 col) ou
80 mm (48 col).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sistema_lanchonete.hardware.impressora_escpos import BlocoTexto, Documento
from sistema_lanchonete.services import formatador_cupom as cupom
from sistema_lanchonete.services.dinheiro import dinheiro

INSTRUCAO_PAGAMENTO = "AGUARDE A CHAMADA DA SENHA"
AVISO_NAO_FISCAL = "COMPROVANTE SEM VALOR FISCAL"

_ROTULOS_CONSUMO = {
    "LOCAL": "CONSUMIR NO LOCAL",
    "VIAGEM": "PARA LEVAR",
}


def rotulo_tipo_consumo(tipo_consumo: str | None) -> str | None:
    """Traduz `'LOCAL'`/`'VIAGEM'` para o rótulo impresso nos cupons."""
    if not tipo_consumo:
        return None
    return _ROTULOS_CONSUMO.get(tipo_consumo.upper())


@dataclass(frozen=True, slots=True)
class ItemViaCliente:
    """Uma linha do pedido impresso na via do cliente."""

    quantidade: int
    nome: str
    observacao: str | None = None
    # (quantidade total, nome curto) dos adicionais pendurados no item.
    adicionais: tuple[tuple[int, str], ...] = ()


def montar_via_cliente(
    *,
    nome_loja: str | None,
    numero: str,
    quando: datetime,
    itens: Sequence[ItemViaCliente],
    total: Decimal,
    largura: int,
    nome_cliente: str | None = None,
    tipo_consumo: str | None = None,
) -> Documento:
    """Monta a via do cliente, impressa depois do pagamento, com a senha em destaque."""
    documento: Documento = []
    loja = (nome_loja or "").strip()
    if loja:
        for linha in cupom.quebrar(loja, largura):
            documento.append(BlocoTexto(linha, negrito=True, centralizado=True))
    documento.append(BlocoTexto(cupom.separador(largura)))

    documento.append(BlocoTexto("SENHA", negrito=True, centralizado=True, ampliado=True))
    documento.append(BlocoTexto(numero, negrito=True, centralizado=True, ampliado=True))
    consumo = rotulo_tipo_consumo(tipo_consumo)
    if consumo:
        documento.append(BlocoTexto(consumo, negrito=True, centralizado=True))
    cliente = (nome_cliente or "").strip()
    if cliente:
        for linha in cupom.quebrar(f"Cliente: {cliente}", largura):
            documento.append(BlocoTexto(linha, negrito=True, centralizado=True))
    documento.append(BlocoTexto(cupom.data_hora(quando)))
    documento.append(BlocoTexto(cupom.separador(largura)))

    for item in itens:
        texto_item = f"{item.quantidade}x {item.nome}"
        for linha in cupom.quebrar(texto_item, largura):
            documento.append(BlocoTexto(linha))
        # Mesmo recuo da observação: tudo que pende do item fica na mesma coluna.
        for quantidade_extra, nome_extra in item.adicionais:
            for linha_extra in cupom.linha_secundaria(f"+ {quantidade_extra}x {nome_extra}", largura):
                documento.append(BlocoTexto(linha_extra))
        for linha_obs in cupom.linha_secundaria(item.observacao, largura, prefixo="   obs: "):
            documento.append(BlocoTexto(linha_obs))

    documento.append(BlocoTexto(cupom.separador(largura)))
    documento.append(
        BlocoTexto(
            cupom.duas_colunas("TOTAL", f"R$ {cupom.moeda(dinheiro(total))}", largura),
            negrito=True,
        )
    )
    documento.append(BlocoTexto(cupom.separador(largura)))
    documento.append(BlocoTexto(INSTRUCAO_PAGAMENTO, negrito=True, centralizado=True))
    documento.append(BlocoTexto(AVISO_NAO_FISCAL, centralizado=True))
    return documento
