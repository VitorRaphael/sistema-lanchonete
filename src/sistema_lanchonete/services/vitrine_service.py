"""Monta a vitrine do totem e responde "este item aceita este adicional?".

Contrato: `docs/app-totem/contrato-da-api-totem.md` §Vitrine e adicionais.
As tabelas: `domain/vitrine.py`.

Duas regras moram SÓ aqui, e as duas pontas as usam — a vitrine (o que o
totem oferece) e o `ComandaService` (o que o Núcleo aceita gravar). Escritas em
dois lugares, a primeira manutenção faria o totem oferecer um adicional que o
pedido recusa:

* **adicionais aceitos** por um item: os da subcategoria dele; num combo, os
  da subcategoria do componente principal;
* **componente principal** de um combo: o de maior preço unitário (empate: o
  de menor id), e só conta se vier com quantidade 1 — "2 X-Tudo + 2 Fritas"
  não é o X-Tudo "virando combo", é outro pedido.

E duas regras da folha (segunda rodada, 2026-11-26):

* produto cuja subcategoria tem **complemento** ("Turbine seu Lanche") abre a
  folha com as caixas dele, e a oferta "Quer virar combo?" não aparece: as
  caixas já trazem o combo de fritas e bebida;
* caixa `PRODUTOS` só lista o que está à venda e não é adicional (adicional
  sem lanche não vai para a cozinha); caixa vazia some, e complemento sem caixa
  nenhuma também.

Dinheiro: a economia do combo é calculada aqui, em `Decimal`, e sai como texto.
O app nunca soma.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.domain.vitrine import TIPO_CAIXA_PRODUTOS
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.dinheiro import ZERO, dinheiro
from sistema_lanchonete.services.transacao import transacional

ID_OUTROS = "outros"
NOME_OUTROS = "Mais opções"


@dataclass(frozen=True, slots=True)
class FiltroDaSecao:
    id: int
    nome: str
    produto_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class SecaoDaVitrine:
    id: str
    nome: str
    filtros: tuple[FiltroDaSecao, ...]
    produto_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class OfertaDeCombo:
    produto_id: int
    economia: Decimal | None


@dataclass(frozen=True, slots=True)
class ProdutoDaVitrine:
    produto: Produto
    adicionais: tuple[int, ...]
    combos: tuple[OfertaDeCombo, ...]
    complemento_id: int | None = None


@dataclass(frozen=True, slots=True)
class CaixaDoComplemento:
    titulo: str
    tipo: str
    # Vazio na caixa `ADICIONAIS`: os ids vêm de `ProdutoDaVitrine.adicionais`.
    produto_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ComplementoDaVitrine:
    id: int
    titulo: str
    caixas: tuple[CaixaDoComplemento, ...]


@dataclass(frozen=True, slots=True)
class Sugestoes:
    secao_id: str
    produto_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Vitrine:
    secoes: tuple[SecaoDaVitrine, ...]
    produtos: tuple[ProdutoDaVitrine, ...]
    sugestoes: Sugestoes | None = None
    complementos: tuple[ComplementoDaVitrine, ...] = ()


def componente_principal(
    componentes: Sequence[tuple[int, int]], precos: dict[int, Decimal]
) -> int | None:
    """O produto que "vira combo": o de maior preço, se vier sozinho (quantidade 1)."""
    candidatos = [(produto_id, quantidade) for produto_id, quantidade in componentes if produto_id in precos]
    if not candidatos:
        return None
    produto_id, quantidade = min(candidatos, key=lambda c: (-precos[c[0]], c[0]))
    return produto_id if quantidade == 1 else None


def _principal_para_adicionais(
    componentes: Sequence[tuple[int, int]], precos: dict[int, Decimal]
) -> int | None:
    """No combo, de quem vêm os adicionais: o de maior preço, qualquer quantidade.

    Diferente de `componente_principal`: "2 Smash + 2 Fritas + 2 Coca" não é
    oferecido quando o cliente toca no Smash, mas quem pede esse combo pode,
    sim, pôr bacon — e os adicionais aceitos são os do Smash.
    """
    candidatos = [produto_id for produto_id, _ in componentes if produto_id in precos]
    if not candidatos:
        return None
    return min(candidatos, key=lambda p: (-precos[p], p))


@transacional
class VitrineService:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    # ------------------------------------------------------------------
    # A regra que o pedido também usa
    # ------------------------------------------------------------------

    def adicionais_aceitos(self, produto: Produto) -> list[int]:
        """Ids dos adicionais que `produto` aceita, em ordem (sem conferir se estão à venda)."""
        subcategoria_id = produto.subcategoria_id
        if produto.is_combo:
            componentes = self.uow.vitrine.componentes_do_combo(produto.id)
            precos: dict[int, Decimal] = {}
            subcategorias: dict[int, int | None] = {}
            for componente_id, _ in componentes:
                componente = self.uow.produtos.buscar_por_id(componente_id)
                if componente is not None:
                    precos[componente.id] = dinheiro(componente.preco)
                    subcategorias[componente.id] = componente.subcategoria_id
            principal = _principal_para_adicionais(componentes, precos)
            subcategoria_id = subcategorias.get(principal) if principal is not None else None
        if subcategoria_id is None:
            return []
        return [p for p in self.uow.vitrine.adicionais_da_subcategoria(subcategoria_id) if p != produto.id]

    # ------------------------------------------------------------------
    # A vitrine
    # ------------------------------------------------------------------

    def montar(self) -> Vitrine:
        vendaveis = self.uow.produtos.listar_para_lancamento()
        por_id = {p.id: p for p in vendaveis}
        precos = {p.id: dinheiro(p.preco) for p in vendaveis}

        adicionais_por_sub = self.uow.vitrine.adicionais_por_subcategoria()
        componentes = self.uow.vitrine.componentes_dos_combos()

        # Adicional só entra na lista se estiver à venda agora.
        aceitos_por_sub = {
            sub: tuple(p for p in ids if p in por_id) for sub, ids in adicionais_por_sub.items()
        }
        ids_de_adicionais = {p for ids in aceitos_por_sub.values() for p in ids}

        def aceitos(produto: Produto) -> tuple[int, ...]:
            sub = produto.subcategoria_id
            if produto.is_combo:
                principal = _principal_para_adicionais(componentes.get(produto.id, ()), precos)
                sub = por_id[principal].subcategoria_id if principal is not None else None
            if sub is None:
                return ()
            return tuple(p for p in aceitos_por_sub.get(sub, ()) if p != produto.id)

        ofertas: dict[int, list[OfertaDeCombo]] = {}
        for combo_id, itens in componentes.items():
            combo = por_id.get(combo_id)
            if combo is None or not combo.is_combo:
                continue
            # Combo com componente fora de venda não é oferecido: o cliente
            # trocaria o lanche por algo que a cozinha não tem.
            if any(produto_id not in por_id for produto_id, _ in itens):
                continue
            principal = componente_principal(itens, precos)
            if principal is None:
                continue
            avulso = dinheiro(sum((precos[p] * q for p, q in itens), ZERO))
            economia = dinheiro(avulso - precos[combo_id])
            ofertas.setdefault(principal, []).append(
                OfertaDeCombo(produto_id=combo_id, economia=economia if economia > ZERO else None)
            )

        complementos: list[ComplementoDaVitrine] = []
        complemento_da_sub: dict[int, int] = {}
        for gravado in self.uow.vitrine.complementos():
            caixas = []
            for caixa in gravado.caixas:
                if caixa.tipo != TIPO_CAIXA_PRODUTOS:
                    caixas.append(CaixaDoComplemento(caixa.titulo, caixa.tipo, ()))
                    continue
                ids = tuple(p for p in caixa.produto_ids if p in por_id and p not in ids_de_adicionais)
                if ids:
                    caixas.append(CaixaDoComplemento(caixa.titulo, caixa.tipo, ids))
            if not caixas:
                continue
            complementos.append(ComplementoDaVitrine(gravado.id, gravado.titulo, tuple(caixas)))
            for sub in gravado.subcategoria_ids:
                complemento_da_sub[sub] = gravado.id

        def montar_produto(p: Produto) -> ProdutoDaVitrine:
            complemento_id = complemento_da_sub.get(p.subcategoria_id) if p.subcategoria_id is not None else None
            combos = (
                ()
                if complemento_id is not None
                else tuple(sorted(ofertas.get(p.id, ()), key=lambda o: (precos[o.produto_id], o.produto_id)))
            )
            return ProdutoDaVitrine(produto=p, adicionais=aceitos(p), combos=combos, complemento_id=complemento_id)

        produtos = tuple(montar_produto(p) for p in vendaveis)

        # Produtos que aparecem na grade: vendáveis, que não são adicional e
        # que ninguém tirou da grade.
        fora_da_grade = self.uow.vitrine.produtos_fora_da_grade()
        na_grade = [p for p in vendaveis if p.id not in ids_de_adicionais and p.id not in fora_da_grade]
        por_sub: dict[int | None, list[int]] = {}
        nomes_sub: dict[int, str] = {}
        for p in na_grade:
            por_sub.setdefault(p.subcategoria_id, []).append(p.id)
            if p.subcategoria is not None:
                nomes_sub[p.subcategoria_id] = p.subcategoria.nome

        secoes: list[SecaoDaVitrine] = []
        # Subcategoria de seção desligada ("Doces") sai do totem de vez.
        usadas: set[int] = self.uow.vitrine.subcategorias_fora_do_totem()
        secao_de_sub: dict[int, str] = {}
        for secao_id, nome, subcategorias in self.uow.vitrine.secoes():
            filtros = []
            for sub in subcategorias:
                usadas.add(sub)
                ids = por_sub.get(sub)
                if ids:
                    filtros.append(FiltroDaSecao(sub, nomes_sub[sub], tuple(ids)))
                    secao_de_sub[sub] = str(secao_id)
            if filtros:
                secoes.append(
                    SecaoDaVitrine(
                        str(secao_id),
                        nome,
                        tuple(filtros),
                        tuple(pid for f in filtros for pid in f.produto_ids),
                    )
                )

        # O que ninguém pôs em seção nenhuma não some do totem.
        sobras_filtros = [
            FiltroDaSecao(sub, nomes_sub[sub], tuple(ids))
            for sub, ids in sorted(por_sub.items(), key=lambda kv: nomes_sub.get(kv[0] or 0, "").casefold())
            if sub is not None and sub not in usadas
        ]
        sem_sub = tuple(por_sub.get(None, ()))
        if sobras_filtros or sem_sub:
            secoes.append(
                SecaoDaVitrine(
                    ID_OUTROS,
                    NOME_OUTROS,
                    tuple(sobras_filtros),
                    tuple(pid for f in sobras_filtros for pid in f.produto_ids) + sem_sub,
                )
            )

        sugestoes = None
        ids_sugeridos = tuple(p for p in self.uow.vitrine.sugestoes() if p in por_id and p not in ids_de_adicionais)
        if ids_sugeridos:
            secao = secao_de_sub.get(por_id[ids_sugeridos[0]].subcategoria_id) or ID_OUTROS
            sugestoes = Sugestoes(secao_id=secao, produto_ids=ids_sugeridos)

        return Vitrine(
            secoes=tuple(secoes), produtos=produtos, sugestoes=sugestoes, complementos=tuple(complementos)
        )
