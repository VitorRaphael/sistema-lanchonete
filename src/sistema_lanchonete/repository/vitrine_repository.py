"""Leituras da vitrine do totem (`domain/vitrine.py`).

Tudo aqui é consulta curta e de lote — a vitrine é montada a cada abertura do
totem no PDV fraco da loja, então nada de uma consulta por produto.
"""

from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from sistema_lanchonete.domain.combo_item import ComboItem
from sistema_lanchonete.domain.vitrine import (
    AdicionalDaSubcategoria,
    VitrineComplemento,
    VitrineComplementoCaixa,
    VitrineComplementoProduto,
    VitrineComplementoSubcategoria,
    VitrineProdutoForaDaGrade,
    VitrineSecao,
    VitrineSecaoSubcategoria,
    VitrineSugestao,
)


class CaixaGravada(NamedTuple):
    titulo: str
    tipo: str
    produto_ids: tuple[int, ...]


class ComplementoGravado(NamedTuple):
    id: int
    titulo: str
    subcategoria_ids: tuple[int, ...]
    caixas: tuple[CaixaGravada, ...]


class VitrineRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def secoes(self) -> list[tuple[int, str, list[int]]]:
        """(id, nome, subcategorias em ordem) das seções ativas, em ordem."""
        linhas = self.session.execute(
            select(VitrineSecao.id, VitrineSecao.nome, VitrineSecaoSubcategoria.subcategoria_id)
            .outerjoin(VitrineSecaoSubcategoria, VitrineSecaoSubcategoria.secao_id == VitrineSecao.id)
            .where(VitrineSecao.ativo.is_(True))
            .order_by(VitrineSecao.ordem, VitrineSecao.id, VitrineSecaoSubcategoria.ordem, VitrineSecaoSubcategoria.id)
        ).all()
        resultado: list[tuple[int, str, list[int]]] = []
        for secao_id, nome, subcategoria_id in linhas:
            if not resultado or resultado[-1][0] != secao_id:
                resultado.append((secao_id, nome, []))
            if subcategoria_id is not None:
                resultado[-1][2].append(subcategoria_id)
        return resultado

    def adicionais_por_subcategoria(self) -> dict[int, list[int]]:
        """subcategoria → ids dos adicionais que ela aceita, em ordem."""
        linhas = self.session.execute(
            select(AdicionalDaSubcategoria.subcategoria_id, AdicionalDaSubcategoria.produto_id).order_by(
                AdicionalDaSubcategoria.subcategoria_id,
                AdicionalDaSubcategoria.ordem,
                AdicionalDaSubcategoria.id,
            )
        ).all()
        resultado: dict[int, list[int]] = defaultdict(list)
        for subcategoria_id, produto_id in linhas:
            resultado[subcategoria_id].append(produto_id)
        return dict(resultado)

    def adicionais_da_subcategoria(self, subcategoria_id: int) -> list[int]:
        return list(
            self.session.scalars(
                select(AdicionalDaSubcategoria.produto_id)
                .where(AdicionalDaSubcategoria.subcategoria_id == subcategoria_id)
                .order_by(AdicionalDaSubcategoria.ordem, AdicionalDaSubcategoria.id)
            )
        )

    def sugestoes(self) -> list[int]:
        return list(
            self.session.scalars(
                select(VitrineSugestao.produto_id).order_by(VitrineSugestao.ordem, VitrineSugestao.id)
            )
        )

    def componentes_dos_combos(self) -> dict[int, list[tuple[int, int]]]:
        """combo → [(produto, quantidade)], de todos os combos de uma vez."""
        linhas = self.session.execute(
            select(ComboItem.combo_id, ComboItem.produto_id, ComboItem.quantidade).order_by(
                ComboItem.combo_id, ComboItem.id
            )
        ).all()
        resultado: dict[int, list[tuple[int, int]]] = defaultdict(list)
        for combo_id, produto_id, quantidade in linhas:
            resultado[combo_id].append((produto_id, quantidade))
        return dict(resultado)

    def componentes_do_combo(self, combo_id: int) -> list[tuple[int, int]]:
        return [
            (produto_id, quantidade)
            for produto_id, quantidade in self.session.execute(
                select(ComboItem.produto_id, ComboItem.quantidade)
                .where(ComboItem.combo_id == combo_id)
                .order_by(ComboItem.id)
            )
        ]

    def subcategorias_fora_do_totem(self) -> set[int]:
        """Subcategorias de seção desligada: não aparecem nem em "Mais opções"."""
        return set(
            self.session.scalars(
                select(VitrineSecaoSubcategoria.subcategoria_id)
                .join(VitrineSecao, VitrineSecao.id == VitrineSecaoSubcategoria.secao_id)
                .where(VitrineSecao.ativo.is_(False))
            )
        )

    def produtos_fora_da_grade(self) -> set[int]:
        return set(self.session.scalars(select(VitrineProdutoForaDaGrade.produto_id)))

    def complementos(self) -> list[ComplementoGravado]:
        """Os complementos da folha, com subcategorias, caixas e produtos, em 3 consultas."""
        cabecas = self.session.execute(
            select(VitrineComplemento.id, VitrineComplemento.titulo).order_by(VitrineComplemento.id)
        ).all()
        if not cabecas:
            return []
        subcategorias: dict[int, list[int]] = defaultdict(list)
        for complemento_id, subcategoria_id in self.session.execute(
            select(VitrineComplementoSubcategoria.complemento_id, VitrineComplementoSubcategoria.subcategoria_id)
            .order_by(VitrineComplementoSubcategoria.id)
        ):
            subcategorias[complemento_id].append(subcategoria_id)

        produtos: dict[int, list[int]] = defaultdict(list)
        for caixa_id, produto_id in self.session.execute(
            select(VitrineComplementoProduto.caixa_id, VitrineComplementoProduto.produto_id).order_by(
                VitrineComplementoProduto.caixa_id, VitrineComplementoProduto.ordem, VitrineComplementoProduto.id
            )
        ):
            produtos[caixa_id].append(produto_id)

        caixas: dict[int, list[CaixaGravada]] = defaultdict(list)
        for caixa_id, complemento_id, titulo, tipo in self.session.execute(
            select(
                VitrineComplementoCaixa.id,
                VitrineComplementoCaixa.complemento_id,
                VitrineComplementoCaixa.titulo,
                VitrineComplementoCaixa.tipo,
            ).order_by(VitrineComplementoCaixa.complemento_id, VitrineComplementoCaixa.ordem, VitrineComplementoCaixa.id)
        ):
            caixas[complemento_id].append(CaixaGravada(titulo, tipo, tuple(produtos.get(caixa_id, ()))))

        return [
            ComplementoGravado(
                id=complemento_id,
                titulo=titulo,
                subcategoria_ids=tuple(subcategorias.get(complemento_id, ())),
                caixas=tuple(caixas.get(complemento_id, ())),
            )
            for complemento_id, titulo in cabecas
        ]
