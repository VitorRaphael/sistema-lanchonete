"""Os Avisos do app do dono: o que aconteceu no caixa, um documento por fato (2026-11-25).

O dono quer saber, no celular e como numa caixa de e-mail: caixa aberto, caixa
fechado (certo, sobrando ou faltando), cada sangria, reforço e despesa, e cada
**ação** de cancelamento — o que foi cancelado, onde, a que horas, por quem e
por quê. Tudo sobe para `restaurantes/{id}/avisos`.

**Varredura, como o resto do espelho** (ver `coletor.py`). Nenhum service sabe
que o aviso existe: o caminho do dinheiro continua sem saber da nuvem. A
varredura olha só os últimos `DIAS_DE_AVISO` dias: ligar a nuvem numa máquina
com dois anos de histórico não pode despejar milhares de avisos velhos no
celular do dono.

**Cancelamento por ação, não por item.** No banco, "cancelar 3x X-Burger" são
três itens gravados com milissegundos de diferença, e cancelar a conta inteira
marca todos os itens com o MESMO instante. Aqui eles voltam a ser uma ação:
mesma comanda, mesmo gerente, mesmo motivo, cada item a no máximo
`FOLGA_DA_ACAO` do anterior. O id do aviso é o do primeiro item da ação, e a
ação só sobe depois de `ESPERA_DA_ACAO` parada: senão o retrato guardado na
fila poderia sair com metade dos itens.

O texto é montado aqui, e o dinheiro sai como texto (`reais`): o app só mostra.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.enums import StatusCaixa, StatusComanda, TipoMovimento
from sistema_lanchonete.domain.fila_nuvem import ItemFilaNuvem, TipoDeEnvio
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.nuvem.documentos import id_do_documento, instante, reais
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.dinheiro import dinheiro

DIAS_DE_AVISO = 2
FOLGA_DA_ACAO = timedelta(seconds=5)
ESPERA_DA_ACAO = timedelta(seconds=20)

# O `tipo` do documento: é por ele que o app filtra. Contrato com o app.
ABERTURA = "ABERTURA"
FECHAMENTO = "FECHAMENTO"
CANCELAMENTO = "CANCELAMENTO"
_TIPO_DO_MOVIMENTO = {
    TipoMovimento.SANGRIA: ("SANGRIA", "Sangria"),
    TipoMovimento.REFORCO: ("REFORCO", "Reforço"),
    TipoMovimento.DESPESA: ("DESPESA", "Despesa"),
}

# Mesmas palavras de `metricas.documento_do_turno_conferido`.
SITUACAO_EXATO = "EXATO"
SITUACAO_FALTA = "FALTA"
SITUACAO_SOBRA = "SOBRA"
SITUACAO_NAO_CONFERIDO = "NAO_CONFERIDO"


def _nome(usuario) -> str | None:
    return usuario.nome if usuario is not None else None


def _origem(comanda) -> str:
    if getattr(comanda, "origem", None) == "TOTEM" and comanda.numero_pedido is not None:
        return f"Totem {comanda.numero_totem}"
    return f"Balcão #{comanda.id}"


def _quantidade(n: int) -> str:
    return f"{n}x"


# ---------------------------------------------------------------------------
# Os documentos
# ---------------------------------------------------------------------------


def aviso_da_abertura(caixa: Caixa) -> dict:
    quem = _nome(caixa.aberto_por)
    texto = f"Fundo de troco: R$ {reais(caixa.valor_abertura)}"
    if caixa.observacao_abertura:
        texto += f" · {caixa.observacao_abertura}"
    return {
        "tipo": ABERTURA,
        "quando": instante(caixa.aberto_em),
        "titulo": "Caixa aberto",
        "texto": texto,
        "quem": quem,
        "valor": reais(caixa.valor_abertura),
    }


def aviso_do_fechamento(caixa: Caixa, diferenca: Decimal | None) -> dict:
    """`diferenca` é a do `CaixaService.resumo` (contado − esperado), nunca recalculada aqui."""
    if diferenca is None:
        situacao, titulo = SITUACAO_NAO_CONFERIDO, "Caixa fechado sem conferência"
    elif diferenca < 0:
        situacao, titulo = SITUACAO_FALTA, f"Caixa fechado faltando R$ {reais(-diferenca)}"
    elif diferenca > 0:
        situacao, titulo = SITUACAO_SOBRA, f"Caixa fechado sobrando R$ {reais(diferenca)}"
    else:
        situacao, titulo = SITUACAO_EXATO, "Caixa fechado certo"
    texto = f"Turno de {caixa.aberto_em:%d/%m %H:%M} a {caixa.fechado_em:%H:%M}"
    if caixa.observacao_fechamento:
        texto += f" · {caixa.observacao_fechamento}"
    return {
        "tipo": FECHAMENTO,
        "quando": instante(caixa.fechado_em),
        "titulo": titulo,
        "texto": texto,
        "quem": _nome(caixa.fechado_por),
        "valor": reais(diferenca),
        "situacao": situacao,
    }


def aviso_do_movimento(movimento: MovimentoCaixa) -> dict:
    tipo, rotulo = _TIPO_DO_MOVIMENTO[movimento.tipo]
    return {
        "tipo": tipo,
        "quando": instante(movimento.registrado_em),
        "titulo": f"{rotulo} de R$ {reais(movimento.valor)}",
        "texto": movimento.descricao or "Sem descrição",
        "quem": _nome(movimento.usuario),
        "valor": reais(movimento.valor),
    }


@dataclass
class AcaoDeCancelamento:
    itens: list[ItemComanda] = field(default_factory=list)

    @property
    def primeiro(self) -> ItemComanda:
        return self.itens[0]

    @property
    def ultimo_em(self) -> datetime:
        return self.itens[-1].cancelado_em

    def conta_inteira(self) -> bool:
        comanda = self.primeiro.comanda
        return comanda.status is StatusComanda.CANCELADA and comanda.cancelada_em == self.primeiro.cancelado_em


def aviso_do_cancelamento(acao: AcaoDeCancelamento) -> dict:
    comanda = acao.primeiro.comanda
    por_produto: dict[tuple[str, Decimal], list[int]] = {}
    total = Decimal("0")
    for item in acao.itens:
        chave = (item.produto.nome, dinheiro(item.preco_unit_congelado))
        por_produto.setdefault(chave, []).append(item.quantidade)
        total += dinheiro(item.preco_unit_congelado) * item.quantidade
    linhas = [
        {"produto": nome, "quantidade": sum(qtds), "valor": reais(dinheiro(preco * sum(qtds)))}
        for (nome, preco), qtds in por_produto.items()
    ]
    inteira = acao.conta_inteira()
    origem = _origem(comanda)
    resumo = ", ".join(f"{_quantidade(l['quantidade'])} {l['produto']}" for l in linhas)
    titulo = f"Conta cancelada · {origem}" if inteira else f"Cancelamento · {origem}"
    return {
        "tipo": CANCELAMENTO,
        "quando": instante(acao.primeiro.cancelado_em),
        "titulo": titulo,
        "texto": resumo,
        "quem": _nome(acao.primeiro.cancelado_por),
        "valor": reais(dinheiro(total)),
        "motivo": acao.primeiro.motivo_cancelamento,
        "origem": origem,
        "escopo": "CONTA" if inteira else "ITENS",
        "itens": linhas,
    }


def agrupar_em_acoes(itens: list[ItemComanda]) -> list[AcaoDeCancelamento]:
    """`itens` em ordem de `cancelado_em`; devolve as ações, da mais antiga à mais nova."""
    abertas: dict[tuple, AcaoDeCancelamento] = {}
    acoes: list[AcaoDeCancelamento] = []
    for item in itens:
        chave = (item.comanda_id, item.cancelado_por_id, item.motivo_cancelamento)
        atual = abertas.get(chave)
        if atual is None or item.cancelado_em - atual.ultimo_em > FOLGA_DA_ACAO:
            atual = AcaoDeCancelamento()
            abertas[chave] = atual
            acoes.append(atual)
        atual.itens.append(item)
    return acoes


# ---------------------------------------------------------------------------
# A varredura
# ---------------------------------------------------------------------------


class ColetorDeAvisos:
    def __init__(
        self, uow: UnitOfWork, diferenca_do_turno: Callable[[int], Decimal | None]
    ) -> None:
        """`diferenca_do_turno(caixa_id)` devolve a diferença do `CaixaService.resumo`."""
        self._uow = uow
        self._diferenca_do_turno = diferenca_do_turno

    def varrer(self, agora: datetime) -> int:
        desde = agora - timedelta(days=DIAS_DE_AVISO)
        novas = (
            self._aberturas(desde, agora)
            + self._fechamentos(desde, agora)
            + self._movimentos(desde, agora)
            + self._cancelamentos(desde, agora)
        )
        if novas:
            self._uow.commit()
        return novas

    def _aberturas(self, desde: datetime, agora: datetime) -> int:
        caixas = self._uow.session.scalars(
            select(Caixa).where(Caixa.aberto_em >= desde).order_by(Caixa.id)
        )
        return self._enfileirar(TipoDeEnvio.AVISO_ABERTURA, [(c.id, c) for c in caixas], aviso_da_abertura, agora)

    def _fechamentos(self, desde: datetime, agora: datetime) -> int:
        caixas = self._uow.session.scalars(
            select(Caixa)
            .where(Caixa.status == StatusCaixa.FECHADO, Caixa.fechado_em >= desde)
            .order_by(Caixa.id)
        )
        return self._enfileirar(
            TipoDeEnvio.AVISO_FECHAMENTO,
            [(c.id, c) for c in caixas],
            lambda c: aviso_do_fechamento(c, self._diferenca_do_turno(c.id)),
            agora,
        )

    def _movimentos(self, desde: datetime, agora: datetime) -> int:
        movimentos = self._uow.session.scalars(
            select(MovimentoCaixa)
            .where(
                MovimentoCaixa.registrado_em >= desde,
                MovimentoCaixa.tipo.in_(list(_TIPO_DO_MOVIMENTO)),
            )
            .order_by(MovimentoCaixa.id)
        )
        return self._enfileirar(
            TipoDeEnvio.AVISO_MOVIMENTO, [(m.id, m) for m in movimentos], aviso_do_movimento, agora
        )

    def _cancelamentos(self, desde: datetime, agora: datetime) -> int:
        itens = list(
            self._uow.session.scalars(
                select(ItemComanda)
                .where(ItemComanda.cancelado.is_(True), ItemComanda.cancelado_em >= desde)
                .order_by(ItemComanda.cancelado_em, ItemComanda.id)
            )
        )
        prontas = [a for a in agrupar_em_acoes(itens) if agora - a.ultimo_em >= ESPERA_DA_ACAO]
        return self._enfileirar(
            TipoDeEnvio.AVISO_CANCELAMENTO,
            [(a.primeiro.id, a) for a in prontas],
            aviso_do_cancelamento,
            agora,
        )

    def _enfileirar(self, tipo: str, pares: list[tuple[int, object]], montar, agora: datetime) -> int:
        if not pares:
            return 0
        conhecidos = self._uow.fila_nuvem.ja_conhecidos(tipo, [i for i, _ in pares])
        novas = 0
        for entidade_id, entidade in pares:
            if entidade_id in conhecidos:
                continue
            documento = montar(entidade)
            # O id vai dentro também: é por ele que o app marca visto e apagado.
            documento["id"] = id_do_documento(tipo, entidade_id)
            self._uow.fila_nuvem.salvar(
                ItemFilaNuvem(
                    tipo=tipo,
                    entidade_id=entidade_id,
                    documento=json.dumps(documento, ensure_ascii=False),
                    criado_em=agora,
                )
            )
            novas += 1
        return novas
