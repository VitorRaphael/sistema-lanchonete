"""O consumo em aberto dos funcionários, para o app do dono quitar pelo celular.

Decisão do Vitor (2026-10-31): o PDV só LANÇA o consumo e o dono quita pelo
telefone, o total por padrão ou um valor parcial. Este módulo é o primeiro passo
e é só **espelho**: publica quanto cada funcionário deve e quais retiradas ainda
têm saldo. Quem altera saldo continua sendo o PDV — o app nunca grava um saldo,
só (mais adiante) pede uma quitação, e o PDV a aplica.

Puro: as retiradas pendentes entram, um dicionário sai. O pendente de cada uma
já vem calculado por `PagamentoService.pendente_do_consumo`, a fórmula única
(valor menos o quitado); aqui só se soma e se agrupa.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from sistema_lanchonete.nuvem.documentos import instante
from sistema_lanchonete.services.dinheiro import dinheiro

ZERO = Decimal("0")

# Quantas retiradas de cada pessoa vão no documento. A lista só serve para o dono
# ver "do que é essa dívida"; o saldo, esse sempre cobre todas.
MAXIMO_DE_RETIRADAS = 20

TIPO = "CONSUMO_EM_ABERTO"


def montar_consumo_em_aberto(retiradas: list[dict], gerado_em: datetime) -> dict:
    """`retiradas`: id, funcionario_id, nome, ativo, em (datetime), valor, quitado,
    pendente (todos `Decimal`), na ordem da fila de dívida (mais antiga primeiro)."""
    por_pessoa: dict[int, dict] = {}
    for r in retiradas:
        if r["pendente"] <= ZERO:
            continue
        pessoa = por_pessoa.setdefault(
            r["funcionario_id"],
            {"nome": r["nome"], "ativo": r["ativo"], "saldo": ZERO, "retiradas": []},
        )
        pessoa["saldo"] += r["pendente"]
        pessoa["retiradas"].append(r)

    funcionarios = []
    for funcionario_id, p in sorted(por_pessoa.items(), key=lambda kv: (kv[1]["nome"], kv[0])):
        visiveis = p["retiradas"][:MAXIMO_DE_RETIRADAS]
        funcionarios.append(
            {
                "funcionario_id": funcionario_id,
                "nome": p["nome"],
                "ativo": p["ativo"],
                "saldo": f"{dinheiro(p['saldo']):.2f}",
                "retiradas": [
                    {
                        "id": r["id"],
                        "em": instante(r["em"]),
                        "valor": f"{dinheiro(r['valor']):.2f}",
                        "quitado": f"{dinheiro(r['quitado']):.2f}",
                        "pendente": f"{dinheiro(r['pendente']):.2f}",
                    }
                    for r in visiveis
                ],
                "retiradas_omitidas": len(p["retiradas"]) - len(visiveis),
            }
        )
    total = sum((p["saldo"] for p in por_pessoa.values()), ZERO)
    return {
        "tipo": TIPO,
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "total_em_aberto": f"{dinheiro(total):.2f}",
        "funcionarios": funcionarios,
    }


# ---------------------------------------------------------------------------
# O histórico mês a mês (aba Funcionários → Consumo do app do dono)
# ---------------------------------------------------------------------------

TIPO_DO_MES = "CONSUMO_DO_MES"
TIPO_DA_SEMANA = "CONSUMO_DA_SEMANA"
MESES_DE_HISTORICO = 13

ABERTO = "ABERTO"
PARCIAL = "PARCIAL"
PAGO = "PAGO"


def id_do_consumo_do_mes(ano: int, mes: int) -> str:
    return f"mes-{ano}-{mes:02d}"


def situacao_da_retirada(valor: Decimal, pendente: Decimal) -> str:
    """ABERTO (nada pago), PARCIAL (pago em parte) ou PAGO. A conta é do PDV."""
    if pendente <= ZERO:
        return PAGO
    return ABERTO if pendente >= valor else PARCIAL


def montar_consumo_do_mes(retiradas: list[dict], ano: int, mes: int, gerado_em: datetime) -> dict:
    """Todas as retiradas do mês — abertas e pagas — com a assinatura de cada uma.

    `retiradas`: id, funcionario_id, nome, em (datetime), valor, quitado, pendente
    (`Decimal`) e `assinatura` (o JSON do traço, ou `None` nos consumos lançados
    antes da assinatura existir). O app só lê: ele desenha o traço e escolhe a cor
    de Aberto/Pago pela palavra que vem daqui.

    `itens` (opcional, lista vazia se faltar): o que o funcionário levou nessa
    retirada — `produto`, `quantidade`, `valor_unitario`, `valor` (`Decimal`) e
    `em` (quando o item foi lançado; é a data da retirada nos itens antigos que
    não guardaram a sua). É a mesma discriminação do modal de detalhes do PDV.
    """
    doMes = [r for r in retiradas if r["em"].year == ano and r["em"].month == mes]
    return {
        "tipo": TIPO_DO_MES,
        "mes": f"{ano}-{mes:02d}",
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        **_corpo_do_periodo(doMes),
    }


def montar_consumo_da_semana(retiradas: list[dict], segunda: date, gerado_em: datetime) -> dict:
    """O mesmo documento do mês, para a semana ISO (segunda a domingo) que começa em `segunda`.

    Existe porque a visão Semana do app (Fase D, 2026-11-22) não pode somar dois documentos de
    mês quando a semana atravessa a virada: o total de cada um sai pronto daqui.
    """
    domingo = segunda + timedelta(days=6)
    daSemana = [r for r in retiradas if segunda <= r["em"].date() <= domingo]
    return {
        "tipo": TIPO_DA_SEMANA,
        "inicio": segunda.isoformat(),
        "fim": domingo.isoformat(),
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        **_corpo_do_periodo(daSemana),
    }


def _corpo_do_periodo(doPeriodo: list[dict]) -> dict:
    """As retiradas do período e os totais que o app mostra, somados aqui em `Decimal`.

    `por_funcionario` (do maior consumo para o menor, com `pos`) e `por_dia` (`AAAA-MM-DD` →
    total, em aberto e os funcionários daquele dia) existem para o app não somar centavos:
    a visão Dia lê `por_dia`, as visões Semana e Mês leem `por_funcionario`.
    """
    doPeriodo = sorted(doPeriodo, key=lambda r: (r["em"], r["id"]), reverse=True)
    por_dia: dict[str, list[dict]] = {}
    for r in doPeriodo:
        por_dia.setdefault(r["em"].date().isoformat(), []).append(r)
    return {
        **_totais(doPeriodo),
        "por_funcionario": _por_funcionario(doPeriodo),
        "por_dia": {
            dia: {**_totais(lista), "funcionarios": _por_funcionario(lista)}
            for dia, lista in sorted(por_dia.items())
        },
        "retiradas": [
            {
                "id": r["id"],
                "funcionario_id": r["funcionario_id"],
                "nome": r["nome"],
                "em": instante(r["em"]),
                "valor": f"{dinheiro(r['valor']):.2f}",
                "quitado": f"{dinheiro(r['quitado']):.2f}",
                "pendente": f"{dinheiro(r['pendente']):.2f}",
                "situacao": situacao_da_retirada(r["valor"], r["pendente"]),
                "assinatura": r.get("assinatura"),
                "itens": [
                    {
                        "produto": i["produto"],
                        "quantidade": i["quantidade"],
                        "valor_unitario": f"{dinheiro(i['valor_unitario']):.2f}",
                        "valor": f"{dinheiro(i['valor']):.2f}",
                        "em": instante(i["em"]),
                    }
                    for i in r.get("itens", [])
                ],
            }
            for r in doPeriodo
        ],
    }


def _totais(retiradas: list[dict]) -> dict:
    total = sum((r["valor"] for r in retiradas), ZERO)
    pendente = sum((r["pendente"] for r in retiradas), ZERO)
    return {"total": f"{dinheiro(total):.2f}", "em_aberto": f"{dinheiro(pendente):.2f}"}


def _por_funcionario(retiradas: list[dict]) -> list[dict]:
    """Um por funcionário, do maior consumo para o menor (empate: nome, depois id)."""
    grupos: dict[int, dict] = {}
    for r in retiradas:
        g = grupos.setdefault(
            r["funcionario_id"], {"nome": r["nome"], "retiradas": 0, "total": ZERO, "em_aberto": ZERO}
        )
        g["retiradas"] += 1
        g["total"] += r["valor"]
        g["em_aberto"] += r["pendente"]
    ordem = sorted(grupos.items(), key=lambda kv: (-kv[1]["total"], kv[1]["nome"], kv[0]))
    return [
        {
            "funcionario_id": funcionario_id,
            "nome": g["nome"],
            "retiradas": g["retiradas"],
            "total": f"{dinheiro(g['total']):.2f}",
            "em_aberto": f"{dinheiro(g['em_aberto']):.2f}",
            "pos": pos,
        }
        for pos, (funcionario_id, g) in enumerate(ordem, start=1)
    ]
