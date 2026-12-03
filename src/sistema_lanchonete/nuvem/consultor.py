"""O consultor do app do dono: compara o período com o anterior, em `Decimal`.

O app não faz conta de dinheiro. Tudo que é comparação ("subiu?", "quanto
%?", "a barra tem que ter que altura?") é decidido AQUI e vai pronto no
documento; o app só escolhe a cor e a frase. Este módulo é puro (dicionários
entram, dicionários saem) para a suíte exercitar sem banco.

**Três regras que evitam o consultor mentir**

1. *Período em andamento não é comparado em volume.* Hoje às 14h contra o
   sábado passado inteiro "piora" o faturamento todo dia de manhã. Faturamento,
   vendas e lucro ficam `EM_ANDAMENTO`; ticket médio e taxa de cancelamento,
   que são razões e sobrevivem a um dia pela metade, continuam comparáveis.
2. *Diferença pequena é `IGUAL`.* Dentro de `TOLERANCIA` do anterior não se
   decreta que algo piorou: cinco vendas a menos num dia não é notícia.
3. *Sem base não há veredito.* Anterior ausente ou zerado onde a razão não
   existe vira `SEM_BASE`, nunca "melhorou 100%".
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sistema_lanchonete.services.dinheiro import dinheiro

ZERO = Decimal("0")
CEM = Decimal("100")
# 5% do valor anterior: abaixo disso é ruído, não tendência.
TOLERANCIA = Decimal("0.05")

MELHOROU = "MELHOROU"
PIOROU = "PIOROU"
IGUAL = "IGUAL"
EM_ANDAMENTO = "EM_ANDAMENTO"
SEM_BASE = "SEM_BASE"

VEREDITO_BEM = "BEM"
VEREDITO_ATENCAO = "ATENCAO"
VEREDITO_SEM_BASE = "SEM_BASE"

REAIS = "REAIS"
QUANTIDADE = "QTD"
PERCENTUAL = "PCT"


def _dec(valor) -> Decimal | None:
    if valor is None:
        return None
    return Decimal(str(valor))


def _taxa_de_cancelamento(doc: dict) -> Decimal | None:
    fechadas, canceladas = doc["vendas_fechadas"], doc["vendas_canceladas"]
    total = fechadas + canceladas
    if total == 0:
        return None
    return (Decimal(canceladas) / Decimal(total) * CEM).quantize(Decimal("0.01"), ROUND_HALF_UP)


# (id, valor no documento, melhor quando, unidade, é volume?)
_METRICAS = (
    ("faturamento", lambda d: _dec(d["faturamento"]), "MAIOR", REAIS, True),
    ("vendas", lambda d: Decimal(d["vendas_fechadas"]), "MAIOR", QUANTIDADE, True),
    ("ticket_medio", lambda d: _dec(d["ticket_medio"]), "MAIOR", REAIS, False),
    ("lucro", lambda d: _dec(d["lucro_itens"]), "MAIOR", REAIS, True),
    ("cancelamentos", _taxa_de_cancelamento, "MENOR", PERCENTUAL, False),
    ("falta_no_caixa", lambda d: _dec(d["caixa"]["faltas"]), "MENOR", REAIS, False),
    ("itens_sem_custo", lambda d: Decimal(d["itens_sem_custo"]), "MENOR", QUANTIDADE, False),
)


def essencial(doc: dict) -> dict:
    """O pedaço do documento que viaja dentro do `anterior` do seguinte."""
    return {
        "inicio": doc["inicio"],
        "fim": doc["fim"],
        "faturamento": doc["faturamento"],
        "vendas_fechadas": doc["vendas_fechadas"],
        "vendas_canceladas": doc["vendas_canceladas"],
        # `.get`: documento antigo, de antes de 2026-11-01, não tinha o campo.
        "valor_cancelado": doc.get("valor_cancelado"),
        "ticket_medio": doc["ticket_medio"],
        "lucro_itens": doc["lucro_itens"],
    }


def _formatar(valor: Decimal | None, unidade: str):
    if valor is None:
        return None
    if unidade == REAIS:
        return f"{dinheiro(valor):.2f}"
    if unidade == PERCENTUAL:
        return f"{valor.quantize(Decimal('0.01'), ROUND_HALF_UP)}"
    return int(valor)


def situacao_da_metrica(
    atual: Decimal | None, anterior: Decimal | None, melhor: str, volume: bool, em_andamento: bool
) -> str:
    if atual is None or anterior is None:
        return SEM_BASE
    if volume and em_andamento:
        return EM_ANDAMENTO
    if anterior == ZERO:
        if atual == ZERO:
            return IGUAL
        # Do nada para algo: melhora se mais é melhor, piora se mais é pior.
        return MELHOROU if melhor == "MAIOR" else PIOROU
    if abs(atual - anterior) <= anterior * TOLERANCIA:
        return IGUAL
    subiu = atual > anterior
    return MELHOROU if subiu == (melhor == "MAIOR") else PIOROU


def variacao_percentual(atual: Decimal | None, anterior: Decimal | None) -> str | None:
    """`"+12.5"` / `"-3.0"`; `None` sem base (anterior zero ou ausente)."""
    if atual is None or anterior is None or anterior == ZERO:
        return None
    pct = ((atual - anterior) / anterior * CEM).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return f"{pct:+}"


def comparar(atual: dict, anterior: dict | None, em_andamento: bool) -> dict:
    """O bloco `consultor` + `anterior` do documento do período."""
    metricas = []
    for id_, extrair, melhor, unidade, volume in _METRICAS:
        a = extrair(atual)
        # O anterior só carrega o essencial; o que ele não tem, não compara.
        try:
            b = extrair(anterior) if anterior is not None else None
        except KeyError:
            b = None
        situacao = situacao_da_metrica(a, b, melhor, volume, em_andamento)
        metricas.append(
            {
                "id": id_,
                "unidade": unidade,
                "atual": _formatar(a, unidade),
                "anterior": _formatar(b, unidade),
                "variacao_pct": variacao_percentual(a, b),
                "situacao": situacao,
            }
        )
    pioraram = sum(1 for m in metricas if m["situacao"] == PIOROU)
    melhoraram = sum(1 for m in metricas if m["situacao"] == MELHOROU)
    iguais = sum(1 for m in metricas if m["situacao"] == IGUAL)
    if pioraram:
        veredito = VEREDITO_ATENCAO
    elif melhoraram + iguais:
        veredito = VEREDITO_BEM
    else:
        veredito = VEREDITO_SEM_BASE
    return {
        "anterior": essencial(anterior) if anterior is not None else None,
        "consultor": {
            "veredito": veredito,
            "melhoraram": melhoraram,
            "pioraram": pioraram,
            "metricas": metricas,
        },
    }


# ---------------------------------------------------------------------------
# O painel: pontos do gráfico já em altura
# ---------------------------------------------------------------------------

_SERIES = (
    ("faturamento", REAIS, lambda d: _dec(d["faturamento"])),
    ("itens", QUANTIDADE, lambda d: Decimal(d["itens_vendidos"])),
    ("lucro", REAIS, lambda d: _dec(d["lucro_itens"])),
)


def montar_painel(docs: dict[date, dict], hoje: date, gerado_em: datetime) -> dict:
    """Os 7 últimos dias e os 7 anteriores, com a altura (0 a 100) de cada barra.

    A altura é relativa ao MAIOR valor das duas janelas juntas, para o período
    anterior poder ser desenhado ao lado na mesma escala. Dia sem documento fica
    com `valor: None` e altura 0 — ausência, e não "R$ 0,00".
    """
    atuais = [hoje - timedelta(days=i) for i in range(6, -1, -1)]
    anteriores = [d - timedelta(days=7) for d in atuais]
    series = {}
    for nome, unidade, extrair in _SERIES:
        valores = {d: (extrair(docs[d]) if d in docs else None) for d in atuais + anteriores}
        maximo = max((v for v in valores.values() if v is not None and v > ZERO), default=ZERO)

        def ponto(d: date) -> dict:
            v = valores[d]
            altura = 0 if v is None or v <= ZERO or maximo == ZERO else int(
                (v / maximo * CEM).quantize(Decimal("1"), ROUND_HALF_UP)
            )
            return {"dia": d.isoformat(), "valor": _formatar(v, unidade), "altura": altura}

        series[nome] = {
            "unidade": unidade,
            "maximo": _formatar(maximo, unidade) if maximo > ZERO else None,
            "pontos": [ponto(d) for d in atuais],
            "anteriores": [ponto(d) for d in anteriores],
        }
    return {
        "tipo": "PAINEL",
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "ate": hoje.isoformat(),
        "series": series,
    }
