"""Quem vendeu quanto: atendentes, operadores de caixa e consumo de funcionário.

O app não compara dinheiro, então a posição, a barra e os selos saem prontos
daqui, em `Decimal`. Puro: as vendas do período entram, dicionários saem.

**Duas cautelas, porque aqui os números são de gente.**

1. *Amostra pequena não vira ranking de qualidade.* Ticket médio de quem vendeu
   uma ou duas vezes é ruído: `poucas_vendas` marca quem tem menos de
   `MINIMO_PARA_TICKET`, e essa pessoa nunca recebe o selo de melhor ticket.
2. *Cancelamento é fato, não acusação.* O número e a taxa de cada um vão
   escritos; o selo `CANCELAMENTOS` só diz que a pessoa concentra metade ou mais
   dos cancelamentos do período (com um mínimo de ocorrências). Cancelar é, muitas
   vezes, o certo — o selo pede conferência, não julga.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sistema_lanchonete.services.dinheiro import dinheiro

ZERO = Decimal("0")
CEM = Decimal("100")
SEM_NOME = "(sem nome)"

# Abaixo disto o ticket médio não entra em comparação.
MINIMO_PARA_TICKET = 3
# Um selo de cancelamentos exige este mínimo de ocorrências e metade do total.
MINIMO_DE_CANCELAMENTOS = 3

DESTAQUE_VENDAS = "DESTAQUE_VENDAS"
MELHOR_TICKET = "MELHOR_TICKET"
CANCELAMENTOS = "CANCELAMENTOS"


def _pct(parte: Decimal, todo: Decimal) -> str | None:
    if todo <= ZERO:
        return None
    return f"{(parte / todo * CEM).quantize(Decimal('0.1'), ROUND_HALF_UP)}"


def _barra(valor: Decimal, maximo: Decimal) -> int:
    if maximo <= ZERO or valor <= ZERO:
        return 0
    return int((valor / maximo * CEM).quantize(Decimal("1"), ROUND_HALF_UP))


def _posicoes(grupos: dict[str, dict], chave) -> dict[str, int]:
    ordem = sorted(grupos, key=lambda nome: (-chave(grupos[nome]), nome))
    return {nome: n for n, nome in enumerate(ordem, start=1)}


def _agrupar(vendas: list[dict], campo: str) -> dict[str, dict]:
    grupos: dict[str, dict] = {}
    for venda in vendas:
        g = grupos.setdefault(venda[campo] or SEM_NOME, {"vendas": 0, "faturamento": ZERO})
        g["vendas"] += 1
        g["faturamento"] += Decimal(venda["valor_total"])
    return grupos


def montar_atendentes(fechadas: list[dict], canceladas: list[dict]) -> list[dict]:
    grupos = _agrupar(fechadas, "atendente")
    cancelados = {}
    for venda in canceladas:
        nome = venda["atendente"] or SEM_NOME
        cancelados[nome] = cancelados.get(nome, 0) + 1
        grupos.setdefault(nome, {"vendas": 0, "faturamento": ZERO})
    if not grupos:
        return []

    total_fat = sum((g["faturamento"] for g in grupos.values()), ZERO)
    total_cancelados = sum(cancelados.values())
    maior_fat = max(g["faturamento"] for g in grupos.values())
    for g in grupos.values():
        g["ticket"] = g["faturamento"] / g["vendas"] if g["vendas"] else ZERO
    maior_ticket = max(g["ticket"] for g in grupos.values())

    pos_fat = _posicoes(grupos, lambda g: g["faturamento"])
    pos_ticket = _posicoes(grupos, lambda g: g["ticket"])
    # O melhor ticket só vale entre quem tem amostra, e só se houver com quem comparar.
    com_amostra = {n: g for n, g in grupos.items() if g["vendas"] >= MINIMO_PARA_TICKET}
    melhor_ticket = (
        min(com_amostra, key=lambda n: (-com_amostra[n]["ticket"], n)) if len(com_amostra) >= 2 else None
    )

    saida = []
    for nome, g in grupos.items():
        canc = cancelados.get(nome, 0)
        selos = []
        if len(grupos) >= 2 and pos_fat[nome] == 1 and g["vendas"] > 0:
            selos.append(DESTAQUE_VENDAS)
        if nome == melhor_ticket:
            selos.append(MELHOR_TICKET)
        if canc >= MINIMO_DE_CANCELAMENTOS and canc * 2 >= total_cancelados:
            selos.append(CANCELAMENTOS)
        saida.append(
            {
                "nome": nome,
                "vendas": g["vendas"],
                "faturamento": f"{dinheiro(g['faturamento']):.2f}",
                "ticket_medio": f"{dinheiro(g['ticket']):.2f}" if g["vendas"] else None,
                "participacao_pct": _pct(g["faturamento"], total_fat),
                "barra_faturamento": _barra(g["faturamento"], maior_fat),
                "barra_ticket": _barra(g["ticket"], maior_ticket),
                "pos_faturamento": pos_fat[nome],
                "pos_ticket": pos_ticket[nome] if g["vendas"] else None,
                "canceladas": canc,
                "taxa_cancelamento_pct": _pct(Decimal(canc), Decimal(g["vendas"] + canc)),
                "poucas_vendas": g["vendas"] < MINIMO_PARA_TICKET,
                "selos": selos,
            }
        )
    return sorted(saida, key=lambda p: p["pos_faturamento"])


def montar_operadores(fechadas: list[dict]) -> list[dict]:
    grupos = _agrupar(fechadas, "operador")
    if not grupos:
        return []
    total = sum((g["faturamento"] for g in grupos.values()), ZERO)
    maior = max(g["faturamento"] for g in grupos.values())
    pos = _posicoes(grupos, lambda g: g["faturamento"])
    return sorted(
        (
            {
                "nome": nome,
                "vendas": g["vendas"],
                "faturamento": f"{dinheiro(g['faturamento']):.2f}",
                "participacao_pct": _pct(g["faturamento"], total),
                "barra": _barra(g["faturamento"], maior),
                "pos": pos[nome],
            }
            for nome, g in grupos.items()
        ),
        key=lambda p: p["pos"],
    )


def montar_consumo(fechadas: list[dict]) -> list[dict]:
    """O que cada funcionário consumiu (forma CONSUMO_INTERNO), do maior para o menor."""
    grupos: dict[str, dict] = {}
    for venda in fechadas:
        for pagamento in venda["pagamentos"]:
            if pagamento["forma"] != "CONSUMO_INTERNO":
                continue
            g = grupos.setdefault(
                pagamento.get("funcionario_consumo") or SEM_NOME,
                {"pagamentos": 0, "valor": ZERO},
            )
            g["pagamentos"] += 1
            g["valor"] += Decimal(pagamento["valor"])
    if not grupos:
        return []
    total = sum((g["valor"] for g in grupos.values()), ZERO)
    maior = max(g["valor"] for g in grupos.values())
    ordem = sorted(grupos, key=lambda n: (-grupos[n]["valor"], n))
    return [
        {
            "nome": nome,
            "pagamentos": grupos[nome]["pagamentos"],
            "valor": f"{dinheiro(grupos[nome]['valor']):.2f}",
            "participacao_pct": _pct(grupos[nome]["valor"], total),
            "barra": _barra(grupos[nome]["valor"], maior),
            "pos": n,
        }
        for n, nome in enumerate(ordem, start=1)
    ]
