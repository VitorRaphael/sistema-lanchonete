"""O ranking de produtos do app do dono: posição, margem e classe, em `Decimal`.

O app não ordena nem compara dinheiro. Tudo que depende disso é decidido AQUI e
vai pronto: a **posição** de cada produto em cada ranking (o app ordena por um
inteiro), a **barra** (0 a 100, relativa ao líder) e a **margem**. Este módulo é
puro — dicionários entram, dicionários saem.

**A classe é a parte de consultor.** É a leitura clássica de cardápio, com
popularidade contra margem:

* `ESTRELA` — vende bem e rende bem: manter em destaque.
* `PUXA_VENDA` — vende bem, margem abaixo da média: olhar preço ou custo.
* `OPORTUNIDADE` — margem boa, vende pouco: vale divulgar.
* `REVER` — vende pouco e rende pouco: avaliar se compensa manter.

"Vende bem" é `quantidade >= 70% da média` (a regra dos 70% da engenharia de
cardápio); "margem boa" é margem do produto >= margem média ponderada de todos
com custo conhecido. Sem custo conhecido não se classifica por margem: o produto
fica `SEM_CUSTO` — dizer "rever" de um item cuja margem ninguém mediu seria
chute. E com menos de `MINIMO_PARA_CLASSIFICAR` produtos a média não significa
nada, então não há classe.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sistema_lanchonete.services.dinheiro import dinheiro

ZERO = Decimal("0")
CEM = Decimal("100")
FATOR_DE_POPULARIDADE = Decimal("0.7")
MINIMO_PARA_CLASSIFICAR = 4
SEM_CATEGORIA = "(sem categoria)"

ESTRELA = "ESTRELA"
PUXA_VENDA = "PUXA_VENDA"
OPORTUNIDADE = "OPORTUNIDADE"
REVER = "REVER"
SEM_CUSTO = "SEM_CUSTO"


def _pct(parte: Decimal, todo: Decimal) -> str | None:
    if todo <= ZERO:
        return None
    return f"{(parte / todo * CEM).quantize(Decimal('0.1'), ROUND_HALF_UP)}"


def _barra(valor: Decimal | None, maximo: Decimal) -> int:
    if valor is None or valor <= ZERO or maximo <= ZERO:
        return 0
    return int((valor / maximo * CEM).quantize(Decimal("1"), ROUND_HALF_UP))


def _posicoes(linhas: list[dict], chave) -> dict[int, int]:
    """índice da linha → posição (1 = líder). Empate desempata pelo nome."""
    ordem = sorted(range(len(linhas)), key=lambda i: (-chave(linhas[i]), linhas[i]["produto"]))
    return {i: n for n, i in enumerate(ordem, start=1)}


def _lucro(linha: dict) -> Decimal | None:
    return linha["lucro"] if linha["fat_com_custo"] > ZERO else None


def montar_ranking(linhas: list[dict]) -> list[dict]:
    """`linhas`: produto, categoria, quantidade, faturamento, lucro, fat_com_custo,
    itens_sem_custo (valores em `Decimal`/`int`). Devolve o que sobe, em ordem de
    faturamento."""
    if not linhas:
        return []

    total = sum((ln["faturamento"] for ln in linhas), ZERO)
    maximos = {
        "faturamento": max(ln["faturamento"] for ln in linhas),
        "quantidade": Decimal(max(ln["quantidade"] for ln in linhas)),
        "lucro": max((_lucro(ln) or ZERO for ln in linhas), default=ZERO),
    }
    pos_fat = _posicoes(linhas, lambda ln: ln["faturamento"])
    pos_qtd = _posicoes(linhas, lambda ln: ln["quantidade"])
    com_custo = [i for i, ln in enumerate(linhas) if _lucro(ln) is not None]
    pos_luc_entre = _posicoes([linhas[i] for i in com_custo], lambda ln: ln["lucro"])
    pos_luc = {i: pos_luc_entre[n] for n, i in enumerate(com_custo)}

    # Referências da classificação: média de quantidade e margem ponderada.
    quantidade_media = Decimal(sum(ln["quantidade"] for ln in linhas)) / Decimal(len(linhas))
    fat_conhecido = sum((linhas[i]["fat_com_custo"] for i in com_custo), ZERO)
    lucro_conhecido = sum((linhas[i]["lucro"] for i in com_custo), ZERO)
    margem_media = lucro_conhecido / fat_conhecido if fat_conhecido > ZERO else None
    classificar = len(linhas) >= MINIMO_PARA_CLASSIFICAR

    saida = []
    for i, ln in enumerate(linhas):
        lucro = _lucro(ln)
        margem = (lucro / ln["fat_com_custo"]) if lucro is not None else None
        classe = None
        if classificar:
            if margem is None or margem_media is None:
                classe = SEM_CUSTO
            else:
                popular = Decimal(ln["quantidade"]) >= quantidade_media * FATOR_DE_POPULARIDADE
                alta = margem >= margem_media
                classe = (
                    ESTRELA if popular and alta
                    else PUXA_VENDA if popular
                    else OPORTUNIDADE if alta
                    else REVER
                )
        saida.append(
            {
                "produto": ln["produto"],
                "categoria": ln["categoria"],
                "quantidade": ln["quantidade"],
                "faturamento": f"{dinheiro(ln['faturamento']):.2f}",
                "lucro": f"{dinheiro(lucro):.2f}" if lucro is not None else None,
                "margem_pct": _pct(lucro, ln["fat_com_custo"]) if lucro is not None else None,
                "participacao_pct": _pct(ln["faturamento"], total),
                "itens_sem_custo": ln["itens_sem_custo"],
                "classe": classe,
                "pos_faturamento": pos_fat[i],
                "pos_quantidade": pos_qtd[i],
                "pos_lucro": pos_luc.get(i),
                "barra_faturamento": _barra(ln["faturamento"], maximos["faturamento"]),
                "barra_quantidade": _barra(Decimal(ln["quantidade"]), maximos["quantidade"]),
                "barra_lucro": _barra(lucro, maximos["lucro"]),
            }
        )
    return sorted(saida, key=lambda p: p["pos_faturamento"])


def montar_categorias(linhas: list[dict]) -> list[dict]:
    """O mesmo ranking, agrupado por categoria, em ordem de faturamento."""
    grupos: dict[str, dict] = {}
    for ln in linhas:
        g = grupos.setdefault(
            ln["categoria"] or SEM_CATEGORIA,
            {"quantidade": 0, "faturamento": ZERO, "lucro": ZERO, "fat_com_custo": ZERO, "produtos": 0},
        )
        g["quantidade"] += ln["quantidade"]
        g["faturamento"] += ln["faturamento"]
        g["lucro"] += ln["lucro"]
        g["fat_com_custo"] += ln["fat_com_custo"]
        g["produtos"] += 1
    total = sum((g["faturamento"] for g in grupos.values()), ZERO)
    maximo = max((g["faturamento"] for g in grupos.values()), default=ZERO)
    ordem = sorted(grupos.items(), key=lambda kv: (-kv[1]["faturamento"], kv[0]))
    return [
        {
            "categoria": nome,
            "produtos": g["produtos"],
            "quantidade": g["quantidade"],
            "faturamento": f"{dinheiro(g['faturamento']):.2f}",
            "lucro": f"{dinheiro(g['lucro']):.2f}" if g["fat_com_custo"] > ZERO else None,
            "margem_pct": _pct(g["lucro"], g["fat_com_custo"]) if g["fat_com_custo"] > ZERO else None,
            "participacao_pct": _pct(g["faturamento"], total),
            "barra": _barra(g["faturamento"], maximo),
        }
        for nome, g in ordem
    ]
