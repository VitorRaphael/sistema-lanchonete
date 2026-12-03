"""O comparativo do Início (card "Visão Geral"): o mês até hoje contra cada um dos 3 meses anteriores.

Puro (dicionários entram, dicionários saem). O app não soma nem compara dinheiro:
as somas e os `%` vêm prontos daqui.

**O recorte é igual.** Hoje é dia 15: o mês corrente (dias 1 a 15) é comparado com os
dias 1 a 15 de cada um dos 3 meses anteriores, mês a mês (sem média). Mês inteiro contra
mês pela metade pareceria queda todo dia 1. O recorte pode ter 1 dia, 3, 7, 15: quem
decide é o calendário.

Três métricas (decisão do Vitor, 2026-11-02): **Vendas** (valor vendido), **Projeção** e
**Ticket médio**.

**A projeção** responde "no ritmo de agora, este mês termina melhor ou pior que o anterior?".
Ritmo = valor vendido do dia 1 até HOJE (hoje conta, por decisão do Vitor) dividido pelo
número de dias decorridos; projeção = ritmo x dias do mês. Compara-se com o TOTAL do mês anterior inteiro. Dias sem venda (a loja fecha às
segundas) contam no ritmo e nos meses anteriores igualmente, então a comparação é justa.

**A variação** é (mês corrente - mês anterior) / mês anterior, em %. Sem faixa de
tolerância, por decisão do dono: acima de zero melhorou, abaixo piorou, exatamente zero é
igual. Atenção (medido em `tools/backtest_comparativo.py`, dados de teste gerados): com
poucos dias e com composição diferente de dias da semana, essa variação oscila muito.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime
from decimal import Decimal

from sistema_lanchonete.nuvem.consultor import (
    IGUAL,
    MELHOROU,
    PIOROU,
    REAIS,
    SEM_BASE,
    ZERO,
    _formatar,
    variacao_percentual,
)
from sistema_lanchonete.nuvem.produtos import _barra

ID_DO_COMPARATIVO = "comparativo"
MESES_COMPARADOS = 4  # o corrente e os 3 anteriores


def _meses_atras(mes: date, n: int) -> date:
    indice = mes.year * 12 + (mes.month - 1) - n
    return date(indice // 12, indice % 12 + 1, 1)


def _somar(docs: dict[date, dict], mes: date, ate_dia: int) -> dict:
    """Os dias 1..`ate_dia` do mês: valor vendido, vendas e ticket médio."""
    ultimo = min(ate_dia, calendar.monthrange(mes.year, mes.month)[1])
    faturamento, vendas = ZERO, 0
    for dia in range(1, ultimo + 1):
        doc = docs.get(date(mes.year, mes.month, dia))
        if doc is None:
            continue
        faturamento += Decimal(str(doc["faturamento"]))
        vendas += doc["vendas_fechadas"]
    if vendas == 0:
        # Mês sem venda no recorte: sem base, e não "R$ 0,00" para comparar.
        return {"faturamento": None, "ticket_medio": None}
    return {"faturamento": faturamento, "ticket_medio": faturamento / vendas}


def _projecao(docs: dict[date, dict], corrente: date, hoje: date) -> tuple[Decimal | None, Decimal | None]:
    """(projeção do mês, ritmo por dia): o ritmo do dia 1 até hoje, esticado até o fim do mês."""
    decorridos = hoje.day
    vendido = _somar(docs, corrente, decorridos)["faturamento"]
    if vendido is None:
        return None, None
    ritmo = vendido / decorridos
    return ritmo * calendar.monthrange(corrente.year, corrente.month)[1], ritmo


def _situacao(pct: str | None) -> str:
    """Sem faixa de tolerância (decisão do Vitor): acima de zero melhorou, abaixo piorou."""
    if pct is None:
        return SEM_BASE
    valor = Decimal(pct)
    return MELHOROU if valor > ZERO else PIOROU if valor < ZERO else IGUAL


def montar_comparativo(docs: dict[date, dict], hoje: date, gerado_em: datetime) -> dict:
    """`docs`: documento cru de cada dia com movimento, do mês mais antigo até hoje."""
    corrente = hoje.replace(day=1)
    meses = [_meses_atras(corrente, i) for i in range(MESES_COMPARADOS)]  # do mais novo ao mais velho
    somas = {m: _somar(docs, m, hoje.day) for m in meses}
    atual = somas[corrente]

    projecao, ritmo = _projecao(docs, corrente, hoje)
    dias_do_mes = calendar.monthrange(corrente.year, corrente.month)[1]

    def linha(m: date, antes: Decimal | None, depois: Decimal | None) -> dict:
        pct = variacao_percentual(depois, antes)
        return {"mes": f"{m.year}-{m.month:02d}", "valor": _formatar(antes, REAIS), "variacao_pct": pct, "situacao": _situacao(pct)}

    metricas = [
        {
            "id": "faturamento",
            "unidade": REAIS,
            "atual": _formatar(atual["faturamento"], REAIS),
            "anteriores": [linha(m, somas[m]["faturamento"], atual["faturamento"]) for m in meses[1:]],
        },
        {
            "id": "projecao",
            "unidade": REAIS,
            "atual": _formatar(projecao, REAIS),
            "por_dia": _formatar(ritmo, REAIS),
            # Contra o TOTAL do mês anterior inteiro (31 como teto: `_somar` limita ao tamanho do mês).
            "anteriores": [linha(m, _somar(docs, m, 31)["faturamento"], projecao) for m in meses[1:]],
        },
        {
            "id": "ticket_medio",
            "unidade": REAIS,
            "atual": _formatar(atual["ticket_medio"], REAIS),
            "anteriores": [linha(m, somas[m]["ticket_medio"], atual["ticket_medio"]) for m in meses[1:]],
        },
    ]

    return {
        "tipo": "COMPARATIVO",
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "mes": f"{corrente.year}-{corrente.month:02d}",
        "ate_dia": hoje.day,
        # O "X% do mês" do Início (Fase D): o app não divide o dia pelo tamanho do mês.
        # Inteiro de 0 a 100, arredondado como a barra dos produtos (`produtos._barra`).
        "dias_do_mes": dias_do_mes,
        "andamento_pct": _barra(Decimal(hoje.day), Decimal(dias_do_mes)),
        "metricas": metricas,
    }
