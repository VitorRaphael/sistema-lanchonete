"""A oferta inteligente do Finalizar do totem (2026-12-01).

Contrato: `docs/app-totem/contrato-da-api-totem.md` §Oferta inteligente.

Pedido do Vitor: ao tocar em Finalizar, o totem analisa a sacola de CADA
cliente e oferece o complemento que falta, para subir o ticket médio. Só pediu
um lanche? Combo de batata com bebida. Lanche e bebida? Uma porção simples.
Lanche, batata e bebida? Um açaí.

Duas camadas:

* **a escada de regras** decide O QUE oferecer, pelo papel de cada item da
  sacola (lanche, prato, bebida, porção, sobremesa), que vem da seção da
  vitrine da subcategoria dele. Combo vale pelos papéis dos componentes;
* **o histórico** decide QUAIS itens mostrar: entre os candidatos da regra,
  sobem os que mais saíram nas mesmas comandas que os produtos desta sacola
  (últimos 90 dias, comandas fechadas). Empate: o mais vendido; empate: a
  ordem da vitrine.

Uma oferta só, e nunca algo que já está na sacola nem adicional. Se os
candidatos da regra acabam, não há oferta: não se troca de assunto.

Tudo offline, no banco local, sem dinheiro: nenhum valor é calculado aqui.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.dinheiro import dinheiro
from sistema_lanchonete.services.transacao import transacional

LANCHE = "LANCHE"
PRATO = "PRATO"
BEBIDA = "BEBIDA"
PORCAO = "PORCAO"
SOBREMESA = "SOBREMESA"

# A seção da vitrine dá o papel (nomes comparados sem acento e sem caixa).
PAPEL_DA_SECAO = {
    "lanches": LANCHE,
    "churrasco": PRATO,
    "bebidas": BEBIDA,
    "batatas e porcoes": PORCAO,
    "sobremesas": SOBREMESA,
}

REGRA_COMBO_DO_LANCHE = "COMBO_DO_LANCHE"
REGRA_PORCAO = "PORCAO"
REGRA_BEBIDA = "BEBIDA"
REGRA_SOBREMESA = "SOBREMESA"
REGRA_LANCHE = "LANCHE"

# Quantos itens a tela mostra por regra: poucos, para o cliente decidir rápido.
LIMITE_POR_REGRA = {
    REGRA_COMBO_DO_LANCHE: 2,
    REGRA_PORCAO: 3,
    REGRA_BEBIDA: 4,
    REGRA_SOBREMESA: 3,
    REGRA_LANCHE: 4,
}
# As "porções simples": as mais baratas da seção de porções.
PORCOES_SIMPLES = 3
JANELA_DO_HISTORICO = timedelta(days=90)


@dataclass(frozen=True, slots=True)
class OfertaDoTotem:
    regra: str
    titulo: str
    subtitulo: str
    produto_ids: tuple[int, ...]


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return " ".join(sem_acento.casefold().split())


def escolher_regra(papeis: set[str]) -> str | None:
    """A escada: a primeira linha que casar com os papéis da sacola decide."""
    principal = LANCHE in papeis or PRATO in papeis
    bebida = BEBIDA in papeis
    porcao = PORCAO in papeis
    if principal:
        if not bebida and not porcao:
            return REGRA_COMBO_DO_LANCHE if LANCHE in papeis else REGRA_BEBIDA
        if bebida and not porcao:
            return REGRA_PORCAO
        if porcao and not bebida:
            return REGRA_BEBIDA
        if SOBREMESA not in papeis:
            return REGRA_SOBREMESA
        return None
    if papeis == {BEBIDA}:
        return REGRA_LANCHE
    if papeis == {PORCAO}:
        return REGRA_BEBIDA
    return None


@transacional
class OfertaDoTotemService:
    def __init__(self, uow: UnitOfWork, relogio: Callable[[], datetime] = datetime.now) -> None:
        self.uow = uow
        self._relogio = relogio

    def oferta(self, produto_ids: Sequence[int]) -> OfertaDoTotem | None:
        """A oferta para a sacola com estes produtos (os adicionais não entram)."""
        na_sacola = set(produto_ids)
        if not na_sacola:
            return None
        catalogo = _Catalogo.montar(self.uow)
        papeis = {papel for pid in na_sacola for papel in catalogo.papeis(pid)}
        regra = escolher_regra(papeis)
        if regra is None:
            return None

        candidatos = [p for p in catalogo.candidatos(regra) if p not in na_sacola]
        if not candidatos:
            return None
        escolhidos = self._ordenar(candidatos, na_sacola)[: LIMITE_POR_REGRA[regra]]
        titulo, subtitulo = catalogo.textos(regra)
        return OfertaDoTotem(regra=regra, titulo=titulo, subtitulo=subtitulo, produto_ids=tuple(escolhidos))

    def _ordenar(self, candidatos: list[int], na_sacola: set[int]) -> list[int]:
        desde = self._relogio() - JANELA_DO_HISTORICO
        juntos = self.uow.itens.comandas_em_comum(na_sacola, candidatos, desde)
        vendidos = self.uow.itens.comandas_com_produto(candidatos, desde)
        ordem = {pid: indice for indice, pid in enumerate(candidatos)}
        return sorted(candidatos, key=lambda p: (-juntos.get(p, 0), -vendidos.get(p, 0), ordem[p]))


@dataclass
class _Catalogo:
    """O que a escada precisa saber do cardápio, lido de uma vez por oferta."""

    vendaveis: dict[int, Produto]
    papel_da_sub: dict[int, str]
    subs_da_sobremesa: list[int]
    componentes: dict[int, list[tuple[int, int]]]
    adicionais: set[int]
    sugestoes: list[int]
    # Subcategoria dos componentes de combo que não estão à venda avulsa.
    sub_de_componente: dict[int, int | None]

    @classmethod
    def montar(cls, uow: UnitOfWork) -> _Catalogo:
        vendaveis = {p.id: p for p in uow.produtos.listar_para_lancamento()}
        papel_da_sub: dict[int, str] = {}
        subs_da_sobremesa: list[int] = []
        for _secao_id, nome, subcategorias in uow.vitrine.secoes():
            papel = PAPEL_DA_SECAO.get(_normalizar(nome))
            if papel is None:
                continue
            for sub in subcategorias:
                papel_da_sub.setdefault(sub, papel)
            if papel == SOBREMESA and not subs_da_sobremesa:
                subs_da_sobremesa = list(subcategorias)
        adicionais = {p for ids in uow.vitrine.adicionais_por_subcategoria().values() for p in ids}
        componentes = uow.vitrine.componentes_dos_combos()
        sub_de_componente: dict[int, int | None] = {}
        for itens in componentes.values():
            for componente_id, _ in itens:
                if componente_id in vendaveis or componente_id in sub_de_componente:
                    continue
                cadastrado = uow.produtos.buscar_por_id(componente_id)
                sub_de_componente[componente_id] = None if cadastrado is None else cadastrado.subcategoria_id
        return cls(
            vendaveis=vendaveis,
            papel_da_sub=papel_da_sub,
            subs_da_sobremesa=subs_da_sobremesa,
            componentes=componentes,
            adicionais=adicionais,
            sugestoes=uow.vitrine.sugestoes(),
            sub_de_componente=sub_de_componente,
        )

    # ------------------------------------------------------------------

    def _papel_proprio(self, produto_id: int) -> str | None:
        produto = self.vendaveis.get(produto_id)
        if produto is None or produto.subcategoria_id is None:
            return None
        return self.papel_da_sub.get(produto.subcategoria_id)

    def papeis(self, produto_id: int) -> set[str]:
        """Os papéis de um item; o combo vale pelos componentes."""
        produto = self.vendaveis.get(produto_id)
        if produto is None:
            return set()
        if produto.is_combo and self.componentes.get(produto_id):
            return {
                papel
                for componente_id, _ in self.componentes[produto_id]
                if (papel := self._papel_do_componente(componente_id)) is not None
            }
        papel = self._papel_proprio(produto_id)
        return {papel} if papel else set()

    def _papel_do_componente(self, produto_id: int) -> str | None:
        # O componente pode estar fora de venda avulsa: o papel vem da
        # subcategoria do cadastro, não da lista de vendáveis.
        if produto_id in self.vendaveis:
            return self._papel_proprio(produto_id)
        sub = self.sub_de_componente.get(produto_id)
        return None if sub is None else self.papel_da_sub.get(sub)

    def _ofertaveis(self) -> list[Produto]:
        return [p for p in self.vendaveis.values() if p.id not in self.adicionais]

    def _com_papel(self, papel: str) -> list[Produto]:
        return [p for p in self._ofertaveis() if not p.is_combo and self._papel_proprio(p.id) == papel]

    def candidatos(self, regra: str) -> list[int]:
        if regra == REGRA_COMBO_DO_LANCHE:
            # Combo "de acompanhamento": só porção + bebida, sem lanche dentro.
            return [
                p.id
                for p in sorted(self._ofertaveis(), key=lambda p: (dinheiro(p.preco), p.id))
                if p.is_combo and self.componentes.get(p.id) and self.papeis(p.id) == {PORCAO, BEBIDA}
            ]
        if regra == REGRA_PORCAO:
            porcoes = sorted(self._com_papel(PORCAO), key=lambda p: (dinheiro(p.preco), p.id))
            return [p.id for p in porcoes[:PORCOES_SIMPLES]]
        if regra == REGRA_BEBIDA:
            configuradas = [
                pid
                for pid in self.sugestoes
                if pid in self.vendaveis and pid not in self.adicionais and self._papel_proprio(pid) == BEBIDA
            ]
            if configuradas:
                return configuradas
            return [p.id for p in sorted(self._com_papel(BEBIDA), key=lambda p: (dinheiro(p.preco), p.id))]
        if regra == REGRA_SOBREMESA:
            # A primeira subcategoria da seção (Açaí): é a sobremesa que o Vitor pediu.
            primeira = self.subs_da_sobremesa[0] if self.subs_da_sobremesa else None
            sobremesas = [p for p in self._com_papel(SOBREMESA) if p.subcategoria_id == primeira]
            return [p.id for p in sorted(sobremesas, key=lambda p: (dinheiro(p.preco), p.id))]
        if regra == REGRA_LANCHE:
            return [p.id for p in sorted(self._com_papel(LANCHE), key=lambda p: (dinheiro(p.preco), p.id))]
        return []

    def textos(self, regra: str) -> tuple[str, str]:
        if regra == REGRA_COMBO_DO_LANCHE:
            return (
                "Que tal completar com batata e bebida?",
                "Um combo de fritas com bebida para acompanhar o seu lanche.",
            )
        if regra == REGRA_PORCAO:
            return ("Que tal uma porção para acompanhar?", "Batata ou aipim, para comer junto.")
        if regra == REGRA_BEBIDA:
            return ("Que tal uma bebida?", "Para acompanhar o seu pedido.")
        if regra == REGRA_SOBREMESA:
            nome = self._nome_da_primeira_sobremesa()
            return (f"Que tal fechar com {nome}?", "A sobremesa do seu pedido.")
        return ("Que tal um lanche?", "Os mais pedidos da casa.")

    def _nome_da_primeira_sobremesa(self) -> str:
        primeira = self.subs_da_sobremesa[0] if self.subs_da_sobremesa else None
        for produto in self.vendaveis.values():
            if produto.subcategoria_id == primeira and produto.subcategoria is not None:
                return f"um {produto.subcategoria.nome.lower()}"
        return "uma sobremesa"

