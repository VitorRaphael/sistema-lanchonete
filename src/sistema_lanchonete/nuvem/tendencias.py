"""A tendência de cada atendente: ele agora contra ele mesmo, no mesmo tempo.

Decisão do Vitor (2026-10-31): uma pessoa com X dias de casa é comparada nos
últimos X dias contra os X dias anteriores. Como só dá para comparar com X dias
de histórico DE ANTES, a janela é metade do tempo de casa, com teto de
`JANELA_MAXIMA` dias — quem tem 40 dias de casa compara 20 contra 20; quem tem
dois anos, 30 contra 30. Menos de `JANELA_MINIMA` dias por janela não é base.

**Compara-se por dia trabalhado, e não pelo total.** Quem faltou três turnos na
janela atual venderia menos sem ter piorado em nada; faturamento por dia em que
vendeu mede o ritmo, e não a escala.

**Cuidados porque são números de gente** (as mesmas de `pessoas.py`):

* Poucos dias trabalhados numa das janelas (`MINIMO_DE_DIAS`) = `SEM_BASE`.
* A janela termina **ontem**: o dia em curso não entra, então a tendência muda
  uma vez por dia e nunca compara um dia pela metade.
* Quem não tem o tempo de casa necessário recebe o que falta (`faltam_dias`), e
  nunca "caiu" ou "subiu".
* A direção é neutra (SUBINDO, ESTAVEL, CAINDO): descreve, não julga.

Puro: as vendas por dia (os documentos de `metricas`) e a primeira venda de cada
pessoa entram; um dicionário sai.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sistema_lanchonete.nuvem.consultor import (
    QUANTIDADE,
    REAIS,
    PERCENTUAL,
    MELHOROU,
    PIOROU,
    SEM_BASE,
    situacao_da_metrica,
    variacao_percentual,
)
from sistema_lanchonete.services.dinheiro import dinheiro

ZERO = Decimal("0")
CEM = Decimal("100")

JANELA_MINIMA = 14
JANELA_MAXIMA = 30
MINIMO_DE_DIAS = 5

SUBINDO = "SUBINDO"
ESTAVEL = "ESTAVEL"
CAINDO = "CAINDO"

POUCO_TEMPO = "POUCO_TEMPO"
POUCOS_DIAS = "POUCOS_DIAS"

SEM_NOME = "(sem nome)"

# (id, melhor quando, unidade)
_METRICAS = (
    ("faturamento_por_dia", "MAIOR", REAIS),
    ("vendas_por_dia", "MAIOR", QUANTIDADE),
    ("ticket_medio", "MAIOR", REAIS),
    ("cancelamentos", "MENOR", PERCENTUAL),
)


def janela_da_pessoa(primeira_venda: date, ontem: date) -> tuple[int | None, int]:
    """`(janela, dias_de_casa)`; a janela é `None` quando ainda não há base."""
    dias_de_casa = max(0, (ontem - primeira_venda).days + 1)
    janela = min(JANELA_MAXIMA, dias_de_casa // 2)
    return (janela if janela >= JANELA_MINIMA else None), dias_de_casa


def _somar(docs: dict[date, dict], nome: str, primeiro: date, ultimo: date) -> dict:
    dias: set[date] = set()
    vendas = canceladas = 0
    faturamento = ZERO
    dia = primeiro
    while dia <= ultimo:
        doc = docs.get(dia)
        if doc is not None:
            for a in doc["pessoas"]["atendentes"]:
                if a["nome"] != nome:
                    continue
                vendas += a["vendas"]
                canceladas += a["canceladas"]
                faturamento += Decimal(a["faturamento"])
                if a["vendas"] > 0:
                    dias.add(dia)
        dia += timedelta(days=1)
    return {
        "dias_trabalhados": len(dias),
        "vendas": vendas,
        "canceladas": canceladas,
        "faturamento": faturamento,
    }


def _valores(janela: dict) -> dict[str, Decimal | None]:
    dias, vendas = janela["dias_trabalhados"], janela["vendas"]
    total = vendas + janela["canceladas"]
    return {
        "faturamento_por_dia": janela["faturamento"] / dias if dias else None,
        "vendas_por_dia": Decimal(vendas) / dias if dias else None,
        "ticket_medio": janela["faturamento"] / vendas if vendas else None,
        "cancelamentos": (Decimal(janela["canceladas"]) / total * CEM) if total else None,
    }


def _formatar(valor: Decimal | None, unidade: str) -> str | None:
    if valor is None:
        return None
    if unidade == REAIS:
        return f"{dinheiro(valor):.2f}"
    return f"{valor.quantize(Decimal('0.01'), ROUND_HALF_UP)}"


def _resumo_da_janela(janela: dict) -> dict:
    v = _valores(janela)
    return {
        "dias_trabalhados": janela["dias_trabalhados"],
        "vendas": janela["vendas"],
        "faturamento": f"{dinheiro(janela['faturamento']):.2f}",
        "faturamento_por_dia": _formatar(v["faturamento_por_dia"], REAIS),
        "ticket_medio": _formatar(v["ticket_medio"], REAIS),
        "taxa_cancelamento_pct": _formatar(v["cancelamentos"], PERCENTUAL),
    }


def _tendencia_da_pessoa(nome: str, primeira_venda: date, docs: dict[date, dict], ontem: date) -> dict:
    janela, dias_de_casa = janela_da_pessoa(primeira_venda, ontem)
    base = {"nome": nome, "dias_de_casa": dias_de_casa}
    if janela is None:
        return {
            **base,
            "situacao": SEM_BASE,
            "motivo": POUCO_TEMPO,
            "faltam_dias": 2 * JANELA_MINIMA - dias_de_casa,
            "janela_dias": None,
            "direcao": None,
            "atual": None,
            "anterior": None,
            "metricas": [],
        }

    atual = _somar(docs, nome, ontem - timedelta(days=janela - 1), ontem)
    anterior = _somar(
        docs, nome, ontem - timedelta(days=2 * janela - 1), ontem - timedelta(days=janela)
    )
    base |= {"janela_dias": janela, "atual": _resumo_da_janela(atual), "anterior": _resumo_da_janela(anterior)}
    if atual["dias_trabalhados"] < MINIMO_DE_DIAS or anterior["dias_trabalhados"] < MINIMO_DE_DIAS:
        return {
            **base,
            "situacao": SEM_BASE,
            "motivo": POUCOS_DIAS,
            "faltam_dias": None,
            "direcao": None,
            "metricas": [],
        }

    va, vb = _valores(atual), _valores(anterior)
    metricas = []
    for id_, melhor, unidade in _METRICAS:
        situacao = situacao_da_metrica(va[id_], vb[id_], melhor, False, False)
        metricas.append(
            {
                "id": id_,
                "unidade": unidade,
                "atual": _formatar(va[id_], unidade),
                "anterior": _formatar(vb[id_], unidade),
                "variacao_pct": variacao_percentual(va[id_], vb[id_]),
                "situacao": situacao,
            }
        )
    melhoraram = sum(1 for m in metricas if m["situacao"] == MELHOROU)
    pioraram = sum(1 for m in metricas if m["situacao"] == PIOROU)
    if all(m["situacao"] == SEM_BASE for m in metricas):
        direcao = None
    elif melhoraram > pioraram:
        direcao = SUBINDO
    elif pioraram > melhoraram:
        direcao = CAINDO
    else:
        direcao = ESTAVEL
    return {
        **base,
        "situacao": "COM_BASE",
        "motivo": None,
        "faltam_dias": None,
        "direcao": direcao,
        "metricas": metricas,
    }


def dias_necessarios(primeiras_vendas: dict[str, date], ontem: date) -> int:
    """Quantos dias para trás é preciso ter carregado (2 × a maior janela)."""
    janelas = [janela_da_pessoa(d, ontem)[0] for n, d in primeiras_vendas.items() if n != SEM_NOME]
    return 2 * max((j for j in janelas if j), default=0)


def montar_tendencias(
    primeiras_vendas: dict[str, date],
    docs_dos_dias: dict[date, dict],
    ontem: date,
    gerado_em: datetime,
) -> dict:
    """`primeiras_vendas`: nome → data da primeira venda fechada. Vazio = sem ninguém."""
    pessoas = [
        _tendencia_da_pessoa(nome, primeira, docs_dos_dias, ontem)
        for nome, primeira in sorted(primeiras_vendas.items())
        if nome != SEM_NOME
    ]
    return {
        "tipo": "TENDENCIAS",
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "ate": ontem.isoformat(),
        "pessoas": pessoas,
    }

