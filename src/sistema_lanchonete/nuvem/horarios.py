"""Quando a loja enche: horas e dias da semana, classificados no PDV.

O app não compara dinheiro, então "qual é o pico" não pode ser decidido lá. Aqui
cada hora (e cada dia da semana) sai com a **posição**, a **barra** relativa ao
maior e a **classe** — o app só desenha e escolhe a frase. Puro: dicionários
entram (as vendas fechadas do período), dicionários saem.

**As horas formam uma faixa contínua.** Do primeiro ao último horário com venda,
toda hora entra, e a que não vendeu sai com `vendas: 0` e classe `SEM_VENDA`:
um gráfico que pula das 14h para as 18h esconderia justamente a tarde parada.

**O dia da semana usa a MÉDIA por dia, não o total.** Um mês tem cinco sábados e
quatro domingos; somar daria vantagem a quem só aparece mais vezes no calendário.
`dias` diz em quantos dias distintos aquele dia da semana vendeu.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sistema_lanchonete.services.dinheiro import dinheiro

ZERO = Decimal("0")
CEM = Decimal("100")
NOMES_DOS_DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")

PICO = "PICO"
FORTE = "FORTE"
NORMAL = "NORMAL"
FRACA = "FRACA"
SEM_VENDA = "SEM_VENDA"
MELHOR = "MELHOR"
FRACO = "FRACO"

# Barra (0 a 100, relativa ao maior) a partir da qual a hora é "forte" e abaixo
# da qual é "fraca". Em porcentagem do pico, não em reais: vale para qualquer loja.
LIMITE_FORTE = 60
LIMITE_FRACA = 25


def _barra(valor: Decimal, maximo: Decimal) -> int:
    if maximo <= ZERO or valor <= ZERO:
        return 0
    return int((valor / maximo * CEM).quantize(Decimal("1"), ROUND_HALF_UP))


def _pct(parte: Decimal, todo: Decimal) -> str | None:
    if todo <= ZERO:
        return None
    return f"{(parte / todo * CEM).quantize(Decimal('0.1'), ROUND_HALF_UP)}"


def _quando(venda: dict) -> datetime:
    return datetime.fromisoformat(venda["fechada_em"])


def montar_horarios(fechadas: list[dict]) -> list[dict]:
    """As horas do primeiro ao último com venda, em ordem do relógio."""
    por_hora: dict[int, dict] = {}
    for venda in fechadas:
        h = _quando(venda).hour
        linha = por_hora.setdefault(h, {"vendas": 0, "faturamento": ZERO})
        linha["vendas"] += 1
        linha["faturamento"] += Decimal(venda["valor_total"])
    if not por_hora:
        return []

    total = sum((v["faturamento"] for v in por_hora.values()), ZERO)
    maior_fat = max(v["faturamento"] for v in por_hora.values())
    maior_qtd = max(v["vendas"] for v in por_hora.values())
    # Posição 1 = a hora que mais faturou; empate fica com a mais cedo.
    ordem = sorted(por_hora, key=lambda h: (-por_hora[h]["faturamento"], h))
    posicao = {h: n for n, h in enumerate(ordem, start=1)}

    saida = []
    for h in range(min(por_hora), max(por_hora) + 1):
        v = por_hora.get(h, {"vendas": 0, "faturamento": ZERO})
        barra_fat = _barra(v["faturamento"], maior_fat)
        if v["vendas"] == 0:
            classe = SEM_VENDA
        elif posicao[h] == 1:
            classe = PICO
        elif barra_fat >= LIMITE_FORTE:
            classe = FORTE
        elif barra_fat <= LIMITE_FRACA:
            classe = FRACA
        else:
            classe = NORMAL
        saida.append(
            {
                "hora": f"{h:02d}",
                "vendas": v["vendas"],
                "faturamento": f"{dinheiro(v['faturamento']):.2f}",
                "participacao_pct": _pct(v["faturamento"], total),
                "barra_faturamento": barra_fat,
                "barra_vendas": _barra(Decimal(v["vendas"]), Decimal(maior_qtd)),
                "pos_faturamento": posicao.get(h),
                "classe": classe,
            }
        )
    return saida


def montar_dias_da_semana(fechadas: list[dict]) -> list[dict]:
    """Segunda a domingo (só os que venderam), por média. Vazio com um dia só."""
    datas = {_quando(v).date() for v in fechadas}
    if len(datas) < 2:
        return []

    grupos: dict[int, dict] = {}
    for venda in fechadas:
        q = _quando(venda)
        g = grupos.setdefault(q.weekday(), {"datas": set(), "vendas": 0, "faturamento": ZERO})
        g["datas"].add(q.date())
        g["vendas"] += 1
        g["faturamento"] += Decimal(venda["valor_total"])

    medias = {d: g["faturamento"] / len(g["datas"]) for d, g in grupos.items()}
    maior = max(medias.values())
    ordem = sorted(medias, key=lambda d: (-medias[d], d))
    posicao = {d: n for n, d in enumerate(ordem, start=1)}
    ultimo = len(ordem)

    saida = []
    for d in sorted(grupos):
        g = grupos[d]
        if posicao[d] == 1:
            classe = MELHOR
        elif posicao[d] == ultimo and ultimo >= 3:
            classe = FRACO
        else:
            classe = NORMAL
        saida.append(
            {
                "dia": d,
                "nome": NOMES_DOS_DIAS[d],
                "dias": len(g["datas"]),
                "vendas": g["vendas"],
                "faturamento": f"{dinheiro(g['faturamento']):.2f}",
                "faturamento_medio": f"{dinheiro(medias[d]):.2f}",
                "barra": _barra(medias[d], maior),
                "pos": posicao[d],
                "classe": classe,
            }
        )
    return saida
