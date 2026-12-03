"""A previsão de vendas e os campeões da aba Desempenho, calculados no PDV (Fase D, 2026-11-22).

Até a Fase D esta conta rodava no app do dono (`mobile/src/dono/previsao.ts`, versão 1 de
2026-11-01), a partir de 91 documentos de dia. A decisão do Vitor ("o PVD trata, o app colhe")
a trouxe para cá **traduzida fielmente**: os mesmos parâmetros, as mesmas regras e os mesmos
casos de teste (`tests/unit/test_previsao_da_nuvem.py`). A única diferença é o tipo: lá era
ponto flutuante em centavos; aqui é `Decimal` em reais, arredondado por `dinheiro()`
(ROUND_HALF_UP). Onde o float do app errava num empate — o fator 1,005 que `toFixed(2)`
mostrava "1.00" —, vale o daqui ("1.01").

**O que ela é, e o que não é.** Uma estimativa honesta a partir do próprio histórico da loja:
o que cada dia da semana costuma vender (as semanas mais recentes pesam mais) e quanto os
feriados costumam mexer. Não vê clima nem eventos, e por isso sempre vem com uma faixa (mínimo
e máximo prováveis) em vez de um número exato.

**Os campeões dos últimos 30 dias** (o item que mais vende e o que mais dá lucro, lucro e
margem) vão no mesmo documento porque são a outra metade da aba Desempenho e saem dos mesmos
documentos de dia. A soma é feita aqui, em `Decimal`, sobre valores que já são exatos (cada dia
é a soma de valores de duas casas), como em `comparativo.py`.

Puro: os documentos crus dos dias (`montar_metricas_do_dia`; `None` para dia sem documento)
entram, um dicionário sai.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sistema_lanchonete.nuvem.produtos import _barra, _pct
from sistema_lanchonete.services.dinheiro import dinheiro

TIPO = "PREVISAO"

# Os parâmetros do app, sem mudança.
SEMANAS_DE_HISTORICO = 8  # 8 semanas = 56 dias
FATOR_PADRAO_DE_FERIADO = Decimal("1.2")  # quando a loja ainda não tem feriado no histórico
FATOR_MINIMO = Decimal("0.7")
FATOR_MAXIMO = Decimal("2")
DIAS_DE_HISTORICO = 90  # quantos dias para trás a aba lia (mais hoje)
DIAS_DOS_CAMPEOES = 30
DIAS_PREVISTOS = 7

ZERO = Decimal("0")
UM_CENTAVO = Decimal("0.01")

# Índice do JavaScript (`Date.getDay()`): domingo = 0. Mantido para a tradução ficar linha a linha.
SEMANA = ("domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado")


def _dia_da_semana(dia: date) -> int:
    return (dia.weekday() + 1) % 7


# ---------------------------------------------------------------------------
# Feriados nacionais
# ---------------------------------------------------------------------------


def pascoa(ano: int) -> date:
    """Algoritmo gregoriano anônimo (Meeus/Jones/Butcher)."""
    a = ano % 19
    b = ano // 100
    c = ano % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741 - o nome é o do algoritmo
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


_FIXOS = (
    (1, 1, "Ano Novo"),
    (4, 21, "Tiradentes"),
    (5, 1, "Dia do Trabalho"),
    (9, 7, "Independência"),
    (10, 12, "Nossa Senhora Aparecida"),
    (11, 2, "Finados"),
    (11, 15, "Proclamação da República"),
    (11, 20, "Consciência Negra"),
    (12, 25, "Natal"),
)


def feriados_do_ano(ano: int) -> dict[date, str]:
    p = pascoa(ano)
    saida = {date(ano, m, d): nome for m, d, nome in _FIXOS}
    for quando, nome in (
        (p - timedelta(days=47), "Carnaval"),
        (p - timedelta(days=2), "Sexta-feira Santa"),
        (p, "Páscoa"),
        (p + timedelta(days=60), "Corpus Christi"),
    ):
        saida[quando] = nome
    return saida


def feriado_do_dia(dia: date) -> str | None:
    return feriados_do_ano(dia.year).get(dia)


# ---------------------------------------------------------------------------
# O modelo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Base:
    media: Decimal
    desvio: Decimal
    amostras: int


@dataclass(frozen=True)
class Modelo:
    """`base`: média ponderada (recentes pesam mais) de cada dia da semana, sem feriados.
    `abre`: dia da semana → a loja costuma abrir?"""

    base: dict[int, Base] = field(default_factory=dict)
    abre: dict[int, bool] = field(default_factory=dict)
    fator_de_feriado: Decimal = FATOR_PADRAO_DE_FERIADO
    feriados_vistos: int = 0
    dias_de_historico: int = 0


def _dec(texto: str | None) -> Decimal:
    return Decimal(texto) if texto is not None else ZERO


def _media(valores: list[Decimal], pesos: list[int] | None = None) -> Decimal:
    if not valores:
        return ZERO
    p = pesos if pesos is not None else [1] * len(valores)
    return sum((v * w for v, w in zip(valores, p)), ZERO) / sum(p)


def _desvio(valores: list[Decimal]) -> Decimal:
    if len(valores) < 2:
        return ZERO
    m = _media(valores)
    return (sum(((v - m) ** 2 for v in valores), ZERO) / (len(valores) - 1)).sqrt()


def amostras_do_historico(docs: dict[date, dict | None], hoje: date) -> list[tuple[date, Decimal, bool]]:
    """A matéria-prima: dias PASSADOS (hoje fica de fora, está pela metade) em que a loja vendeu."""
    return sorted(
        (dia, _dec(doc["faturamento"]), feriado_do_dia(dia) is not None)
        for dia, doc in docs.items()
        if dia < hoje and doc is not None and doc["vendas_fechadas"] > 0
    )


def aprender(docs: dict[date, dict | None], hoje: date) -> Modelo:
    amostras = amostras_do_historico(docs, hoje)
    janela = SEMANAS_DE_HISTORICO * 7
    # Quantas vezes cada dia da semana caiu na janela (para saber se a loja costuma abrir).
    ocorrencias: dict[int, int] = {}
    for i in range(1, janela + 1):
        w = _dia_da_semana(hoje - timedelta(days=i))
        ocorrencias[w] = ocorrencias.get(w, 0) + 1
    corte = hoje - timedelta(days=janela)
    na_janela = [a for a in amostras if a[0] >= corte]

    base: dict[int, Base] = {}
    abre: dict[int, bool] = {}
    for w in range(7):
        normais = [valor for dia, valor, feriado in na_janela if _dia_da_semana(dia) == w and not feriado]
        abertos = sum(1 for dia, _, _ in na_janela if _dia_da_semana(dia) == w)
        # `abertos / ocorrencias >= 0.5` do app, sem divisão: abriu em metade ou mais das vezes.
        abre[w] = ocorrencias.get(w, 0) > 0 and abertos * 2 >= ocorrencias[w]
        if normais:
            base[w] = Base(_media(normais, list(range(1, len(normais) + 1))), _desvio(normais), len(normais))

    # Quanto o feriado mexe: vendas do feriado ÷ o que aquele dia da semana costuma vender.
    razoes = [
        valor / (base[_dia_da_semana(dia)].media or UM_CENTAVO)
        for dia, valor, feriado in amostras
        if feriado and _dia_da_semana(dia) in base
    ]
    fator = min(FATOR_MAXIMO, max(FATOR_MINIMO, _media(razoes))) if razoes else FATOR_PADRAO_DE_FERIADO
    return Modelo(base, abre, fator, len(razoes), len(amostras))


def prever_dia(modelo: Modelo, dia: date) -> dict:
    """`previsto`/`minimo`/`maximo` em `Decimal` de duas casas; `None` quando fechado ou sem histórico."""
    w = _dia_da_semana(dia)
    feriado = feriado_do_dia(dia)
    b = modelo.base.get(w)
    vazio = {
        "dia": dia,
        "dia_da_semana": SEMANA[w],
        "feriado": feriado,
        "fechado": not modelo.abre.get(w, False) and feriado is None,
        "previsto": None,
        "minimo": None,
        "maximo": None,
    }
    if vazio["fechado"] or b is None:
        return vazio
    fator = modelo.fator_de_feriado if feriado is not None else Decimal(1)
    previsto = dinheiro(b.media * fator)
    folga = dinheiro(b.desvio * fator)
    return {**vazio, "previsto": previsto, "minimo": max(ZERO, previsto - folga), "maximo": previsto + folga}


def prever_proximos_dias(modelo: Modelo, hoje: date, quantos: int) -> list[dict]:
    return [prever_dia(modelo, hoje + timedelta(days=i + 1)) for i in range(quantos)]


def prever_mes(modelo: Modelo, docs: dict[date, dict | None], hoje: date) -> dict:
    """Realizado até hoje + hoje (o maior entre o vendido e o previsto) + os dias que faltam."""
    realizado = sum(
        (
            _dec(doc["faturamento"])
            for dia, doc in docs.items()
            if doc is not None and (dia.year, dia.month) == (hoje.year, hoje.month) and dia <= hoje
        ),
        ZERO,
    )
    previsto = minimo = maximo = ZERO
    de_hoje = prever_dia(modelo, hoje)
    doc_de_hoje = docs.get(hoje)
    vendido_hoje = _dec(doc_de_hoje["faturamento"]) if doc_de_hoje is not None else ZERO
    if de_hoje["previsto"] is not None and de_hoje["previsto"] > vendido_hoje:
        previsto += de_hoje["previsto"] - vendido_hoje
        minimo += max(ZERO, (de_hoje["minimo"] or ZERO) - vendido_hoje)
        maximo += (de_hoje["maximo"] or ZERO) - vendido_hoje
    restantes = 0
    for d in range(hoje.day + 1, calendar.monthrange(hoje.year, hoje.month)[1] + 1):
        p = prever_dia(modelo, hoje.replace(day=d))
        restantes += 1
        if p["previsto"] is not None:
            previsto += p["previsto"]
            minimo += p["minimo"] or ZERO
            maximo += p["maximo"] or ZERO
    return {
        "mes": f"{hoje.year}-{hoje.month:02d}",
        "realizado": realizado,
        "previsto": realizado + previsto,
        "minimo": realizado + minimo,
        "maximo": realizado + maximo,
        "dias_restantes": restantes,
    }


def ranking_da_semana(modelo: Modelo) -> list[dict]:
    """Os dias da semana do melhor para o pior, pela média de cada um (empate: a ordem da semana)."""
    linhas = [
        {"dia": SEMANA[w], "media": dinheiro(b.media), "amostras": b.amostras}
        for w, b in sorted(modelo.base.items())
    ]
    return sorted(linhas, key=lambda linha: -linha["media"])


def ultimos_30_dias(docs: dict[date, dict | None], hoje: date) -> dict:
    """Os campeões, o lucro e a margem dos últimos 30 dias (hoje incluído), somados em `Decimal`.

    Mesma regra da aba: o mais vendido é o de mais unidades (empate: mais faturamento); o de mais
    lucro só entre os que têm custo; a margem é o lucro dos itens com custo sobre o faturamento.
    """
    limite = hoje - timedelta(days=DIAS_DOS_CAMPEOES)
    faturamento = lucro = ZERO
    produtos: dict[str, dict] = {}
    # Do mais novo para o mais velho, como a aba lia: é o que decide um empate perfeito.
    for dia in sorted((d for d in docs if limite < d <= hoje), reverse=True):
        doc = docs[dia]
        if doc is None:
            continue
        faturamento += _dec(doc["faturamento"])
        lucro += _dec(doc.get("lucro_itens"))
        for p in doc["por_produto"]:
            linha = produtos.setdefault(p["produto"], {"produto": p["produto"], "quantidade": 0, "faturamento": ZERO, "lucro": None})
            linha["quantidade"] += p["quantidade"]
            linha["faturamento"] += _dec(p["faturamento"])
            if p["lucro"] is not None:
                linha["lucro"] = (linha["lucro"] or ZERO) + _dec(p["lucro"])
    linhas = sorted(produtos.values(), key=lambda ln: (-ln["quantidade"], -ln["faturamento"]))
    soma = sum((ln["faturamento"] for ln in linhas), ZERO)
    com_lucro = sorted((ln for ln in linhas if ln["lucro"] is not None), key=lambda ln: -ln["lucro"])
    mais_vendido = linhas[0] if linhas else None
    mais_lucro = com_lucro[0] if com_lucro else None
    return {
        "faturamento": faturamento,
        "lucro": lucro,
        "margem_pct": _pct(lucro, faturamento),
        "mais_vendido": None if mais_vendido is None else {
            "produto": mais_vendido["produto"],
            "quantidade": mais_vendido["quantidade"],
            "participacao_pct": _pct(mais_vendido["faturamento"], soma),
        },
        "mais_lucro": None if mais_lucro is None else {"produto": mais_lucro["produto"], "lucro": mais_lucro["lucro"]},
        "algum_sem_custo": any(ln["lucro"] is None for ln in linhas),
    }


# ---------------------------------------------------------------------------
# O documento `metricas/previsao`
# ---------------------------------------------------------------------------


def _reais(valor: Decimal | None) -> str | None:
    return None if valor is None else f"{dinheiro(valor):.2f}"


def montar_previsao(docs: dict[date, dict | None], hoje: date, gerado_em: datetime) -> dict:
    """O que a aba Desempenho mostra, pronto: dinheiro em texto, barras (0 a 100) e % calculados.

    As barras são relativas ao maior da lista (o maior previsto dos 7 dias; a melhor média da
    semana), arredondadas como as dos produtos (`produtos._barra`); as % como a fatia dos
    produtos (`produtos._pct`, uma casa).
    """
    modelo = aprender(docs, hoje)
    proximos = prever_proximos_dias(modelo, hoje, DIAS_PREVISTOS)
    maior = max((p["previsto"] for p in proximos if p["previsto"] is not None), default=ZERO)
    mes = prever_mes(modelo, docs, hoje)
    ranking = ranking_da_semana(modelo)
    melhor = ranking[0]["media"] if ranking else ZERO
    campeoes = ultimos_30_dias(docs, hoje)
    return {
        "tipo": TIPO,
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "hoje": hoje.isoformat(),
        "modelo": {
            "dias_de_historico": modelo.dias_de_historico,
            "feriados_vistos": modelo.feriados_vistos,
            "fator_de_feriado": f"{modelo.fator_de_feriado.quantize(UM_CENTAVO, ROUND_HALF_UP)}",
            "semanas_de_historico": SEMANAS_DE_HISTORICO,
        },
        "proximos_dias": [
            {
                "dia": p["dia"].isoformat(),
                "dia_da_semana": p["dia_da_semana"],
                "feriado": p["feriado"],
                "fechado": p["fechado"],
                "previsto": _reais(p["previsto"]),
                "minimo": _reais(p["minimo"]),
                "maximo": _reais(p["maximo"]),
                "barra": _barra(p["previsto"], maior),
            }
            for p in proximos
        ],
        "mes": {
            "mes": mes["mes"],
            "realizado": _reais(mes["realizado"]),
            "previsto": _reais(mes["previsto"]),
            "minimo": _reais(mes["minimo"]),
            "maximo": _reais(mes["maximo"]),
            "dias_restantes": mes["dias_restantes"],
        },
        "ranking_da_semana": [
            {"dia": d["dia"], "media": _reais(d["media"]), "amostras": d["amostras"], "barra": _barra(d["media"], melhor)}
            for d in ranking
        ],
        # "Sábado e sexta são os dias que mais rendem: X% das médias da semana."
        "melhores_dias_pct": (
            _pct(ranking[0]["media"] + ranking[1]["media"], sum((d["media"] for d in ranking), ZERO))
            if len(ranking) >= 2
            else None
        ),
        "ultimos_30_dias": {
            "faturamento": _reais(campeoes["faturamento"]),
            "lucro": _reais(campeoes["lucro"]),
            "margem_pct": campeoes["margem_pct"],
            "mais_vendido": campeoes["mais_vendido"],
            "mais_lucro": None if campeoes["mais_lucro"] is None else {
                "produto": campeoes["mais_lucro"]["produto"],
                "lucro": _reais(campeoes["mais_lucro"]["lucro"]),
            },
            "algum_sem_custo": campeoes["algum_sem_custo"],
        },
    }
