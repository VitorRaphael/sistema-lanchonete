"""O retrato que sobe: entidade do Núcleo → documento do Firestore.

Três regras governam tudo aqui, e nenhuma delas é estética.

**1. Todo dinheiro é `str`.** O mesmo motivo de `api/schemas.py`: JSON só tem
`number`, que é float, e `0.1 + 0.2` dá `0.30000000000000004`. No dashboard do
dono isso vira um centavo de diferença que ninguém consegue explicar. Sai daqui
como `"38.00"`, sempre duas casas, pelo `dinheiro()` do Núcleo — o mesmo
ROUND_HALF_UP do resto do sistema.

**2. O documento é autossuficiente.** Nome do produto, número da mesa e nome do
atendente vão escritos, e não como id. O dashboard não pode precisar de um
`join` com tabelas que não subiram, e — mais importante — o retrato tem que
continuar verdadeiro depois de o produto ser renomeado ou o garçom sair da
firma.

**3. Só sobe o que terminou.** As funções aqui são chamadas pelo `coletor` para
venda fechada, turno encerrado e movimento registrado. Item em produção e
comanda aberta não têm função nenhuma neste módulo, de propósito: sincronizar
estado vivo criaria duas verdades sobre o mesmo dinheiro (`docs/nuvem/README`).

O item **cancelado** entra no documento, marcado — e não é detalhe: o
cancelamento é justamente o que o dono quer enxergar de longe, e um documento
que só lista o que foi vendido esconderia a única coisa que ele não consegue
ver de casa.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.fila_nuvem import TipoDeEnvio
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.services.dinheiro import dinheiro


def reais(valor: Decimal | int | str | None) -> str | None:
    """`Decimal("38")` → `"38.00"`. `None` continua `None` — ausência não é zero.

    A distinção importa no turno: `valor_contado_dinheiro` nulo quer dizer "o
    caixa não foi conferido", e virar `"0.00"` faria o dashboard mostrar uma
    gaveta vazia onde havia uma gaveta não contada.
    """
    if valor is None:
        return None
    return f"{dinheiro(valor):.2f}"


def instante(valor: datetime | None) -> str | None:
    """ISO-8601 sem fuso, que é como o Núcleo grava.

    O Núcleo é `datetime.now()` de ponta a ponta: uma máquina, um fuso, sem
    `tzinfo` em lugar nenhum. Inventar UTC aqui seria pior do que a ausência —
    a conversão erraria três horas para sempre se a máquina do food truck
    estivesse em outro horário. Quem consome sabe que é a hora da loja.
    """
    return valor.isoformat(timespec="seconds") if valor is not None else None


def id_do_documento(tipo: str, entidade_id: int) -> str:
    """`VENDA`, 17 → `"venda-17"`. O id no Firestore, derivado e não sorteado.

    É isto que torna o envio idempotente: reenviar a mesma venda sobrescreve o
    mesmo documento em vez de criar um segundo. Sem id derivado, um envio que
    deu certo mas cuja resposta se perdeu no Wi-Fi duplicaria a venda no
    dashboard — e o dono veria o faturamento do sábado maior do que foi.
    """
    return f"{tipo.lower()}-{entidade_id}"


def documento_da_venda(comanda: Comanda) -> dict:
    """A venda fechada, inteira, do jeito que o dashboard vai ler.

    Os totais são recalculados aqui a partir dos itens não cancelados, e não
    lidos de um campo: a `Comanda` não guarda total gravado — a conta da mesa é
    a soma dos itens, e nada mais (§9.26 da V1).
    """
    itens = [_linha_do_item(item) for item in comanda.itens]
    bruto = sum(
        (dinheiro(item.preco_unit_congelado) * item.quantidade for item in comanda.itens if not item.cancelado),
        Decimal("0"),
    )

    return {
        "tipo": TipoDeEnvio.VENDA,
        "id": comanda.id,
        "status": comanda.status.value,
        "mesa": comanda.mesa.numero if comanda.mesa is not None else None,
        "atendente": comanda.atendente.nome if comanda.atendente is not None else None,
        "operador": comanda.usuario.nome if comanda.usuario is not None else None,
        "turno_id": comanda.caixa_id,
        "aberta_em": instante(comanda.aberta_em),
        "fechada_em": instante(comanda.fechada_em),
        "cancelada_em": instante(comanda.cancelada_em),
        "motivo_cancelamento": comanda.motivo_cancelamento,
        "valor_bruto": reais(bruto),
        "valor_total": reais(bruto),
        "itens": itens,
        "pagamentos": [_linha_do_pagamento(p) for p in comanda.pagamentos],
    }


def _linha_do_item(item) -> dict:
    quantidade = item.quantidade
    unitario = dinheiro(item.preco_unit_congelado)
    # Custo congelado no lançamento (`e7c3b5a90d14`). `None` é um dos três
    # estados que o dashboard tem que distinguir: lucro conhecido, lucro zero e
    # lucro DESCONHECIDO. Uma venda anterior àquela migração, ou de um produto
    # sem custo informado, não pode entrar num "lucro do mês" como se fosse
    # R$ 0,00 — afundaria a média do mês inteiro. Quem soma diz sobre quantas
    # vendas somou.
    custo = dinheiro(item.custo_unit_congelado) if item.custo_unit_congelado is not None else None
    return {
        "id": item.id,
        "produto": item.produto.nome if item.produto is not None else None,
        "produto_id": item.produto_id,
        "categoria": (
            item.produto.categoria.nome
            if item.produto is not None and item.produto.categoria is not None
            else None
        ),
        "quantidade": quantidade,
        "preco_unitario": reais(unitario),
        # O total da linha sobe pronto pelo mesmo motivo de o app do atendente
        # não somar nada: quem calcula dinheiro neste sistema é o Núcleo.
        "total": reais(unitario * quantidade),
        "custo_unitario": reais(custo),
        "custo_total": reais(custo * quantidade) if custo is not None else None,
        # O lucro também sobe pronto, e não é o dashboard que subtrai: a
        # definição de lucro da linha mora aqui, num lugar só, como a de margem
        # mora em `margem_percentual`. Duas fórmulas divergiriam na primeira vez
        # que alguém mudasse uma.
        "lucro_total": reais((unitario - custo) * quantidade) if custo is not None else None,
        "lancado_em": instante(item.lancado_em),
        "observacao": item.observacao,
        "cancelado": item.cancelado,
        "cancelado_em": instante(item.cancelado_em),
        "motivo_cancelamento": item.motivo_cancelamento,
    }


def _linha_do_pagamento(pagamento) -> dict:
    return {
        "id": pagamento.id,
        "forma": pagamento.forma.value,
        "valor": reais(pagamento.valor),
        "troco": reais(pagamento.troco),
        "registrado_em": instante(pagamento.registrado_em),
        # Consumo interno é a forma de pagamento que não entrou dinheiro: o
        # dashboard precisa do nome para o dono saber de quem é o saldo.
        "funcionario_consumo": (
            pagamento.funcionario_consumo.nome
            if pagamento.funcionario_consumo is not None
            else None
        ),
    }


def documento_do_turno(caixa: Caixa) -> dict:
    """O turno encerrado: abertura, fechamento e o que a gaveta disse.

    Sobe o contado e o esperado quando existem, e **não** calcula diferença
    aqui: a diferença é regra de negócio do `CaixaService`, e recalculá-la
    neste módulo criaria uma segunda fórmula do mesmo número, que é como dois
    relatórios do mesmo dia passam a discordar.
    """
    return {
        "tipo": TipoDeEnvio.TURNO,
        "id": caixa.id,
        "status": caixa.status.value,
        "numero_sequencial_dia": caixa.numero_sequencial_dia,
        "aberto_em": instante(caixa.aberto_em),
        "fechado_em": instante(caixa.fechado_em),
        "aberto_por": caixa.aberto_por.nome if caixa.aberto_por is not None else None,
        "fechado_por": caixa.fechado_por.nome if caixa.fechado_por is not None else None,
        "valor_abertura": reais(caixa.valor_abertura),
        "valor_contado_dinheiro": reais(caixa.valor_contado_dinheiro),
        "valor_contado_maquininha": reais(caixa.valor_contado_maquininha),
        "observacao_abertura": caixa.observacao_abertura,
        "observacao_fechamento": caixa.observacao_fechamento,
    }


def documento_do_movimento(movimento: MovimentoCaixa) -> dict:
    """Sangria, reforço, despesa e consumo de funcionário.

    Sobe separado da venda de propósito: é dinheiro que entra ou sai da gaveta
    **sem** passar por uma comanda, e é exatamente o que some de um dashboard
    montado só em cima de vendas — o dono fecharia o mês sem enxergar as
    despesas.
    """
    return {
        "tipo": TipoDeEnvio.MOVIMENTO,
        "id": movimento.id,
        "movimento": movimento.tipo.value,
        "valor": reais(movimento.valor),
        "descricao": movimento.descricao,
        "registrado_em": instante(movimento.registrado_em),
        "turno_id": movimento.caixa_id,
        "operador": movimento.usuario.nome if movimento.usuario is not None else None,
    }
