"""Os agregados do dia que o app do dono exibe (V2 Fase 4, escopo de 2026-10-31).

**Por que o PDV soma e o app não.** A regra do app é "nunca calcula dinheiro":
ponto flutuante destrói centavo, e quem faz conta neste sistema é o Núcleo, em
`Decimal`. Então o dashboard do dono não soma nada: ele lê o documento
`restaurantes/{id}/metricas/dia-AAAA-MM-DD` já pronto, com todo valor em `str`.

**Parte das MESMAS linhas que sobem em `vendas`.** A função de montagem recebe
os dicionários de `documentos.py` (e não as entidades), de modo que a definição
de total, custo e lucro de uma linha mora num lugar só. Se este módulo refizesse
a conta a partir da `Comanda`, duas fórmulas do mesmo número divergiriam na
primeira vez que alguém mexesse numa delas.

**Um documento por dia, sobrescrito.** O id é derivado do dia, então reenviar
é idempotente (mesmo princípio do `id_do_documento`). Não passa pela
`fila_nuvem_pendente`: a fila guarda um retrato imutável por (tipo, entidade) e
métrica de hoje MUDA a cada venda; falhou, o ciclo seguinte recalcula e manda de
novo, sem estado para reparar.

**O que cada número quer dizer, e o que ele não é.**

* `faturamento` — soma de `valor_total` das vendas FECHADAS no dia (a data é a
  de `fechada_em`). Cancelada não entra; só é contada em `vendas_canceladas`.
* `lucro_itens` — soma do `lucro_total` das linhas que TÊM custo conhecido.
  `itens_sem_custo` diz quantas unidades ficaram
  de fora: lucro sobre um subconjunto precisa dizer qual, senão parece o todo.
* `pagamentos` — soma de `valor` por forma. O `valor` gravado já é o que entrou
  na conta (o troco fica de fora), então dinheiro aqui não infla.
* `pagamentos_barra` — a fatia de cada forma no total recebido, de 0 a 100,
  para o app desenhar a barra sem dividir dinheiro (layout de 2026-11-01).
* `valor_cancelado` — soma de `valor_total` das vendas CANCELADAS no período:
  a "perda por cancelamento" do Início. Não desconta nada do faturamento, que
  já não contava a cancelada.
* `movimentos` — sangria, reforço, despesa e consumo de funcionário do dia,
  somados por tipo. Sobe separado do faturamento porque é dinheiro que mexe na
  gaveta sem passar por comanda.
* Horas e datas são as da loja (sem fuso), como em todo o espelho.
"""

from __future__ import annotations

import hashlib
import os
import json
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from sistema_lanchonete.core.resilience import logger_do_app
from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import FormaPagamento, StatusCaixa, StatusComanda
from sistema_lanchonete.domain.pagamento import Pagamento
from sistema_lanchonete.domain.funcionario import Funcionario
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.domain.movimento_caixa import MovimentoCaixa
from sistema_lanchonete.nuvem.consumo import (
    MESES_DE_HISTORICO,
    id_do_consumo_do_mes,
    montar_consumo_da_semana,
    montar_consumo_do_mes,
    montar_consumo_em_aberto,
)
from sistema_lanchonete.nuvem.equipe import montar_equipe
from sistema_lanchonete.nuvem.cliente import ClienteDaNuvem, ErroDaNuvem
from sistema_lanchonete.nuvem.cardapio import foto_em_base64, montar_partes
from sistema_lanchonete.nuvem.comparativo import ID_DO_COMPARATIVO, MESES_COMPARADOS, montar_comparativo
from sistema_lanchonete.nuvem.consultor import comparar, montar_painel
from sistema_lanchonete.nuvem.horarios import montar_dias_da_semana, montar_horarios
from sistema_lanchonete.nuvem.pessoas import montar_atendentes, montar_consumo, montar_operadores
from sistema_lanchonete.nuvem.previsao import DIAS_DE_HISTORICO, montar_previsao
from sistema_lanchonete.nuvem.tendencias import JANELA_MINIMA, dias_necessarios, montar_tendencias
from sistema_lanchonete.nuvem.produtos import montar_categorias, montar_ranking
from sistema_lanchonete.nuvem.documentos import documento_da_venda, instante, reais
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.caixa_service import (
    CaixaService,
    ItemVendidoPorProduto,
    ResumoCaixa,
)
from sistema_lanchonete.services.pagamento_service import PagamentoService
from sistema_lanchonete.services.dinheiro import dinheiro

COLECAO = "metricas"
TIPO = "METRICA_DIA"
TIPO_SEMANA = "METRICA_SEMANA"
TIPO_MES = "METRICA_MES"
SEM_NOME = "(sem nome)"

# A palavra que o app mostra. Quem decide é o PDV (olhando o sinal do Decimal);
# o app não compara dinheiro.
SITUACAO_EXATO = "EXATO"
SITUACAO_FALTA = "FALTA"
SITUACAO_SOBRA = "SOBRA"
SITUACAO_NAO_CONFERIDO = "NAO_CONFERIDO"

# Dias do passado (nunca os dois mais recentes) que um ciclo calcula. Contém o
# custo da primeira conexão com histórico: um dia por vez de ~dezenas de vendas,
# 10 por ciclo, e o dono não percebe.
# `GESTOR_DIAS_ANTIGOS_POR_CICLO` só existe para o ambiente de TESTE subir um ano de histórico
# em minutos; a loja usa o padrão.
DIAS_ANTIGOS_POR_CICLO = int(os.environ.get("GESTOR_DIAS_ANTIGOS_POR_CICLO", "10"))

ZERO = Decimal("0")


ID_DO_PAINEL = "painel"
ID_DAS_TENDENCIAS = "tendencias"
ID_DA_PREVISAO = "previsao"
COLECAO_DO_CONSUMO = "consumo"
ID_DO_CONSUMO = "em_aberto"


def _periodo_anterior(tipo: str, primeiro: date, ultimo: date) -> tuple[date, date]:
    """O período comparável: o mesmo dia da semana passada, a semana passada, o mês passado."""
    if tipo == TIPO_MES:
        return mes_de(primeiro - timedelta(days=1))
    return primeiro - timedelta(days=7), ultimo - timedelta(days=7)


def id_da_metrica(dia: date) -> str:
    return f"dia-{dia.isoformat()}"


def semana_de(dia: date) -> tuple[date, date]:
    """Segunda a domingo (ISO), a semana que contém `dia`."""
    segunda = dia - timedelta(days=dia.weekday())
    return segunda, segunda + timedelta(days=6)


def id_da_semana(dia: date) -> str:
    ano, semana, _ = dia.isocalendar()
    return f"semana-{ano}-W{semana:02d}"


def mes_de(dia: date) -> tuple[date, date]:
    primeiro = dia.replace(day=1)
    proximo = (primeiro + timedelta(days=32)).replace(day=1)
    return primeiro, proximo - timedelta(days=1)


def id_do_mes(dia: date) -> str:
    return f"mes-{dia.year}-{dia.month:02d}"


def _dec(texto: str | None) -> Decimal:
    return Decimal(texto) if texto is not None else ZERO


def _quando(texto: str | None) -> datetime | None:
    return datetime.fromisoformat(texto) if texto else None


# ---------------------------------------------------------------------------
# A conta (pura: dicionários entram, um dicionário sai)
# ---------------------------------------------------------------------------


def montar_metricas_do_dia(
    dia: date,
    vendas: list[dict],
    movimentos: list[dict],
    gerado_em: datetime,
    turnos: list[dict] | None = None,
) -> dict:
    """Agrega o dia. Só olha o que de fato pertence a `dia` — o carregador filtra,
    mas esta função não confia nisso: dia errado aqui vira faturamento errado."""
    documento = montar_metricas_do_periodo(
        TIPO, dia, dia, vendas, movimentos, gerado_em, turnos
    )
    documento["dia"] = dia.isoformat()
    # A lista dos turnos só viaja no documento do DIA: num mês seriam dezenas de
    # linhas que ninguém abre. Semana e mês levam só o resumo (`caixa`).
    documento["turnos"] = [t for t in (turnos or []) if _no_periodo(t["fechado_em"], dia, dia)]
    return documento


def montar_metricas_do_periodo(
    tipo: str,
    inicio: date,
    fim: date,
    vendas: list[dict],
    movimentos: list[dict],
    gerado_em: datetime,
    turnos: list[dict] | None = None,
) -> dict:
    """A conta única: dia, semana e mês passam por aqui, `inicio` a `fim` inclusive.

    É isto que permite ao app não somar nada: a soma de uma semana é feita aqui,
    em `Decimal`, sobre as mesmas linhas — e não somando os documentos dos dias,
    que arredondariam duas vezes.
    """
    fechadas = [
        v for v in vendas
        if v["status"] == StatusComanda.FECHADA.value
        and (q := _quando(v["fechada_em"])) is not None and inicio <= q.date() <= fim
    ]
    canceladas = [
        v for v in vendas
        if v["status"] == StatusComanda.CANCELADA.value
        and (q := _quando(v["cancelada_em"])) is not None and inicio <= q.date() <= fim
    ]

    bruto = sum((_dec(v["valor_bruto"]) for v in fechadas), ZERO)
    faturamento = sum((_dec(v["valor_total"]) for v in fechadas), ZERO)
    valor_cancelado = sum((_dec(v["valor_total"]) for v in canceladas), ZERO)

    itens_vendidos = itens_cancelados = unidades_com_custo = unidades_sem_custo = 0
    lucro = ZERO
    por_produto: dict[tuple[int | None, str], dict] = {}
    pagamentos: dict[str, Decimal] = defaultdict(lambda: ZERO)
    por_hora: dict[str, dict] = {}
    por_atendente: dict[str, dict] = {}
    por_operador: dict[str, dict] = {}

    for venda in fechadas:
        total_da_venda = _dec(venda["valor_total"])
        hora = f"{_quando(venda['fechada_em']).hour:02d}"  # type: ignore[union-attr]
        _acumular(por_hora, hora, total_da_venda)
        _acumular(por_atendente, venda["atendente"] or SEM_NOME, total_da_venda)
        _acumular(por_operador, venda["operador"] or SEM_NOME, total_da_venda)

        for pagamento in venda["pagamentos"]:
            pagamentos[pagamento["forma"]] += _dec(pagamento["valor"])

        for item in venda["itens"]:
            quantidade = item["quantidade"]
            if item["cancelado"]:
                itens_cancelados += quantidade
                continue
            itens_vendidos += quantidade
            linha = por_produto.setdefault(
                (item["produto_id"], item["produto"] or SEM_NOME),
                {
                    "produto": item["produto"] or SEM_NOME,
                    "categoria": item["categoria"],
                    "quantidade": 0,
                    "faturamento": ZERO,
                    "lucro": ZERO,
                    "fat_com_custo": ZERO,
                    "itens_sem_custo": 0,
                },
            )
            linha["quantidade"] += quantidade
            linha["faturamento"] += _dec(item["total"])
            if item["lucro_total"] is None:
                unidades_sem_custo += quantidade
                linha["itens_sem_custo"] += quantidade
            else:
                unidades_com_custo += quantidade
                lucro += _dec(item["lucro_total"])
                linha["lucro"] += _dec(item["lucro_total"])
                linha["fat_com_custo"] += _dec(item["total"])

    por_tipo: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for mov in movimentos:
        registrado = _quando(mov["registrado_em"])
        if registrado is not None and inicio <= registrado.date() <= fim:
            por_tipo[mov["movimento"]] += _dec(mov["valor"])

    n = len(fechadas)
    mesas = sum(1 for v in fechadas if v.get("mesa") is not None)
    return {
        "tipo": tipo,
        "inicio": inicio.isoformat(),
        "fim": fim.isoformat(),
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "vendas_fechadas": n,
        "vendas_canceladas": len(canceladas),
        # Dias distintos com venda FECHADA no período (dia só de cancelamento não conta): o
        # "N dias com venda" da aba Produtos, que o app deixou de contar somando dias (Fase D).
        "dias_com_venda": len({_quando(v["fechada_em"]).date() for v in fechadas}),  # type: ignore[union-attr]
        # Vendas fechadas em MESA (as de balcão ficam de fora): o "número de mesas" do dono.
        "mesas_atendidas": mesas,
        "faturamento": reais(faturamento),
        "valor_bruto": reais(bruto),
        # Sem venda não há ticket: None é "não se aplica", e 0,00 seria um ticket
        # que nunca existiu.
        "ticket_medio": reais(faturamento / n) if n else None,
        "itens_vendidos": itens_vendidos,
        "itens_cancelados": itens_cancelados,
        "lucro_itens": reais(lucro),
        "itens_com_custo": unidades_com_custo,
        "itens_sem_custo": unidades_sem_custo,
        "pagamentos": {forma: reais(v) for forma, v in sorted(pagamentos.items())},
        "pagamentos_barra": _barras_dos_pagamentos(pagamentos),
        "valor_cancelado": reais(valor_cancelado),
        "movimentos": {tipo: reais(v) for tipo, v in sorted(por_tipo.items())},
        "caixa": _resumo_do_caixa(
            [t for t in (turnos or []) if _no_periodo(t["fechado_em"], inicio, fim)]
        ),
        "por_hora": {h: _fecha(por_hora[h]) for h in sorted(por_hora)},
        "por_atendente": {k: _fecha(v) for k, v in sorted(por_atendente.items())},
        "por_operador": {k: _fecha(v) for k, v in sorted(por_operador.items())},
        "pessoas": {
            "atendentes": montar_atendentes(fechadas, canceladas),
            "operadores": montar_operadores(fechadas),
            "consumo": montar_consumo(fechadas),
        },
        "horarios": montar_horarios(fechadas),
        "dias_da_semana": montar_dias_da_semana(fechadas),
        "por_produto": montar_ranking(list(por_produto.values())),
        "por_categoria": montar_categorias(list(por_produto.values())),
    }


def _barras_dos_pagamentos(pagamentos: dict[str, Decimal]) -> dict[str, int]:
    """A fatia de cada forma no total recebido, inteira de 0 a 100.

    O app só desenha: dividir dinheiro lá seria a conta que a regra proíbe.
    Forma com valor mas fatia abaixo de 1% ganha 1, senão a barra sumiria e
    pareceria que a forma não entrou.
    """
    total = sum(pagamentos.values(), ZERO)
    if total <= ZERO:
        return {forma: 0 for forma in sorted(pagamentos)}
    barras = {}
    for forma in sorted(pagamentos):
        fatia = int((pagamentos[forma] / total * 100).quantize(Decimal("1"), ROUND_HALF_UP))
        barras[forma] = max(1, fatia) if pagamentos[forma] > ZERO else 0
    return barras


def _no_periodo(instante: str | None, inicio: date, fim: date) -> bool:
    quando = _quando(instante)
    return quando is not None and inicio <= quando.date() <= fim


def _resumo_do_caixa(turnos: list[dict]) -> dict:
    """Quebra e sobra do período, somadas aqui e não no app.

    Falta e sobra ficam em campos separados, ambos POSITIVOS: somar tudo num
    saldo só deixaria uma falta de 50 e uma sobra de 50 se anularem, e o dono
    leria "caixa fechou redondo" onde houve dois erros.
    """
    conferidos = [t for t in turnos if t["situacao"] != SITUACAO_NAO_CONFERIDO]
    faltas = sum((-_dec(t["diferenca_total"]) for t in conferidos if t["situacao"] == SITUACAO_FALTA), ZERO)
    sobras = sum((_dec(t["diferenca_total"]) for t in conferidos if t["situacao"] == SITUACAO_SOBRA), ZERO)
    return {
        "turnos": len(turnos),
        "conferidos": len(conferidos),
        "com_diferenca": sum(1 for t in conferidos if t["situacao"] in (SITUACAO_FALTA, SITUACAO_SOBRA)),
        "faltas": reais(faltas),
        "sobras": reais(sobras),
    }


def documento_do_turno_conferido(
    caixa: Caixa,
    resumo: ResumoCaixa,
    itens_vendidos: Sequence[ItemVendidoPorProduto] = (),
) -> dict:
    """Um turno fechado, com a conferência que o `CaixaService` já calculou.

    Nada é recalculado aqui (`documento_do_turno` diz por quê): esperado,
    contado e diferença vêm do `ResumoCaixa`, a regra única. Este módulo só
    decide a PALAVRA — `situacao` — para o app não precisar comparar dinheiro.

    `itens_vendidos` é a seção "ITENS VENDIDOS NO TURNO" do cupom de fechamento,
    tal qual `CaixaService.resumo_vendas` a monta (por produto e preço praticado):
    o dono vê no celular exatamente o que sai na bobina.
    """
    diferenca = resumo.diferenca_total
    if diferenca is None:
        situacao = SITUACAO_NAO_CONFERIDO
    elif diferenca < 0:
        situacao = SITUACAO_FALTA
    elif diferenca > 0:
        situacao = SITUACAO_SOBRA
    else:
        situacao = SITUACAO_EXATO
    return {
        "id": caixa.id,
        "numero": caixa.numero_sequencial_dia,
        "aberto_em": instante(caixa.aberto_em),
        "fechado_em": instante(caixa.fechado_em),
        "aberto_por": caixa.aberto_por.nome if caixa.aberto_por is not None else None,
        "fechado_por": caixa.fechado_por.nome if caixa.fechado_por is not None else None,
        "valor_abertura": reais(resumo.valor_abertura),
        "vendas_dinheiro": reais(resumo.total_dinheiro),
        "vendas_maquininha": reais(resumo.total_maquininha),
        "consumo_interno": reais(resumo.total_consumo_interno),
        "reforcos": reais(resumo.reforcos),
        "sangrias": reais(resumo.sangrias),
        "despesas": reais(resumo.despesas),
        "esperado_dinheiro": reais(resumo.saldo_esperado),
        "contado_dinheiro": reais(resumo.valor_contado_dinheiro),
        "diferenca_dinheiro": reais(resumo.diferenca_dinheiro),
        "esperado_maquininha": reais(resumo.total_maquininha),
        "contado_maquininha": reais(resumo.valor_contado_maquininha),
        "diferenca_maquininha": reais(resumo.diferenca_maquininha),
        "diferenca_total": reais(diferenca),
        "situacao": situacao,
        "comandas": resumo.quantidade_comandas,
        "observacao_fechamento": caixa.observacao_fechamento,
        "itens": [
            {
                "produto": i.produto_nome,
                "quantidade": i.quantidade,
                "valor_unitario": reais(i.valor_unitario),
                "valor": reais(i.valor_total),
            }
            for i in itens_vendidos
        ],
    }


def _acumular(grupo: dict[str, dict], chave: str, total: Decimal) -> None:
    linha = grupo.setdefault(chave, {"vendas": 0, "faturamento": ZERO})
    linha["vendas"] += 1
    linha["faturamento"] += total


def _fecha(linha: dict) -> dict:
    return {"vendas": linha["vendas"], "faturamento": reais(linha["faturamento"])}


# ---------------------------------------------------------------------------
# O banco (lê) e o envio (idempotente)
# ---------------------------------------------------------------------------


class PublicadorDeMetricas:
    """Calcula e sobe o agregado dos dias que mudaram. Nunca levanta para fora.

    Estado em memória apenas: o resumo (hash) do último documento enviado por
    dia. Depois de reiniciar o programa, cada dia é reenviado uma vez — barato e
    seguro, porque sobrescrever o mesmo documento é o gesto idempotente.
    """

    def __init__(self, uow: UnitOfWork, cliente: ClienteDaNuvem, restaurante_id: str) -> None:
        self._uow = uow
        self._cliente = cliente
        self._colecao = f"restaurantes/{restaurante_id}/{COLECAO}"
        self._enviados: dict[date, str] = {}
        self._periodos: dict[str, str] = {}
        self._dias_crus: dict[date, dict] = {}
        self._resumo_do_painel: str | None = None
        self._resumo_do_comparativo: str | None = None
        self._tendencias_de: date | None = None
        self._resumo_do_consumo: str | None = None
        self._resumos_do_consumo_mensal: dict[str, str] = {}
        self._resumo_da_equipe: str | None = None
        self._resumo_das_fotos: str | None = None
        self._resumo_da_previsao: str | None = None
        # Os documentos de HOJE e ONTEM calculados neste ciclo (`agora` → dia → documento). Painel,
        # comparativo e previsão pedem os mesmos dois dias: sem isto cada um voltava ao banco.
        self._do_ciclo: tuple[datetime | None, dict[date, dict]] = (None, {})
        self._colecao_do_cardapio = f"restaurantes/{restaurante_id}/cardapio"
        self._colecao_do_consumo = f"restaurantes/{restaurante_id}/{COLECAO_DO_CONSUMO}"
        # (id do documento, tipo, primeiro dia, último dia) de semana/mês a refazer.
        self._sujos: set[tuple[str, str, date, date]] = set()

    def publicar(self, agora: datetime) -> int:
        """Um ciclo. Devolve quantos documentos subiram (dias + semanas + meses)."""
        hoje = agora.date()
        recentes = [hoje, hoje - timedelta(days=1)]
        antigos = [d for d in self._dias_com_movimento() if d not in recentes and d not in self._enviados]
        # Os mais novos primeiro: o dono quer ver o mês corrente antes de 2024.
        candidatos = recentes + sorted(antigos, reverse=True)[:DIAS_ANTIGOS_POR_CICLO]
        enviados = 0
        for dia in candidatos:
            documento = self._calcular(dia, dia, TIPO, agora)
            resumo = _resumo(documento)
            if self._enviados.get(dia) == resumo:
                continue
            # Dia sem nada e nunca enviado: não vale um documento de zeros.
            if dia not in self._enviados and _vazio(documento):
                self._enviados[dia] = resumo
                continue
            try:
                self._cliente.enviar(self._colecao, id_da_metrica(dia), documento)
            except ErroDaNuvem as erro:
                logger_do_app().info("Métricas de %s não subiram: %s", dia, erro)
                return enviados  # sem rede, nada mais subiria
            self._enviados[dia] = resumo
            enviados += 1
            # O dia mudou, então a semana e o mês que o contêm também mudaram.
            self._sujos.add((id_da_semana(dia), TIPO_SEMANA, *semana_de(dia)))
            self._sujos.add((id_do_mes(dia), TIPO_MES, *mes_de(dia)))
        return (
            enviados
            + self._publicar_periodos(agora)
            + self._publicar_painel(agora)
            + self._publicar_comparativo(agora)
            + self._publicar_tendencias(agora)
            + self._publicar_consumo(agora)
            + self._publicar_consumo_mensal(agora)
            + self._publicar_equipe(agora)
            + self._publicar_fotos_do_cardapio(agora)
            + self._publicar_previsao(agora)
        )

    def _publicar_periodos(self, agora: datetime) -> int:
        """Semana e mês só são refeitos quando um dia dentro deles mudou.

        Recalcular o mês a cada dois minutos num Celeron para descobrir que nada
        mudou seria o custo sem o ganho; o dia mudar é o sinal barato. Se o envio
        falha, o período continua sujo e o ciclo seguinte tenta de novo.
        """
        enviados = 0
        for chave in sorted(self._sujos, key=lambda c: c[3], reverse=True):
            doc_id, tipo, inicio, fim = chave
            documento = self._calcular(inicio, fim, tipo, agora)
            resumo = _resumo(documento)
            if self._periodos.get(doc_id) == resumo:
                self._sujos.discard(chave)
                continue
            try:
                self._cliente.enviar(self._colecao, doc_id, documento)
            except ErroDaNuvem as erro:
                logger_do_app().info("Métricas %s não subiram: %s", doc_id, erro)
                break
            self._periodos[doc_id] = resumo
            self._sujos.discard(chave)
            enviados += 1
        return enviados

    def _publicar_consumo(self, agora: datetime) -> int:
        """Quanto cada funcionário deve do consumo interno. Só espelho: o app lê e
        (em outra etapa) pede a quitação; quem altera o saldo é o PDV.

        Uma consulta só por ciclo, e o documento só sobe quando muda. Publica
        também o documento vazio (ninguém deve nada): é o que faz a tela do app
        passar de "deve R$ X" para "nada em aberto" depois de uma quitação."""
        retiradas = [
            {
                "id": c.id,
                "funcionario_id": c.funcionario_consumo_id,
                "nome": c.funcionario_consumo.nome,
                "ativo": c.funcionario_consumo.ativo,
                "em": c.registrado_em,
                "valor": dinheiro(c.valor),
                "quitado": dinheiro(c.valor_quitado),
                "pendente": PagamentoService.pendente_do_consumo(c),
            }
            for c in self._uow.pagamentos.listar_consumos_com_saldo()
        ]
        documento = montar_consumo_em_aberto(retiradas, agora)
        resumo = _resumo(documento)
        if resumo == self._resumo_do_consumo:
            return 0
        try:
            self._cliente.enviar(self._colecao_do_consumo, ID_DO_CONSUMO, documento)
        except ErroDaNuvem as erro:
            logger_do_app().info("Consumo em aberto não subiu: %s", erro)
            return 0
        self._resumo_do_consumo = resumo
        return 1

    def _publicar_consumo_mensal(self, agora: datetime) -> int:
        """Todas as retiradas de consumo, mês a mês e semana a semana, com assinatura e situação.

        Um documento por mês (`consumo/mes-AAAA-MM`) e um por semana ISO
        (`consumo/semana-AAAA-Www`), só dos últimos 13 meses, e só sobe o que mudou:
        quitar uma retirada muda o resumo do mês e da semana dela.
        """
        corte = agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        for _ in range(MESES_DE_HISTORICO - 1):
            corte = (corte - timedelta(days=1)).replace(day=1)
        consumos = self._uow.session.scalars(
            select(Pagamento)
            .options(selectinload(Pagamento.funcionario_consumo), selectinload(Pagamento.assinatura))
            .where(
                Pagamento.forma == FormaPagamento.CONSUMO_INTERNO,
                Pagamento.funcionario_consumo_id.is_not(None),
                Pagamento.registrado_em >= corte,
            )
        ).all()
        # Os itens de todas as comandas das retiradas, numa consulta só (e não uma
        # por retirada): é o que o funcionário levou, como no modal do PDV.
        itens_por_comanda: dict[int, list[ItemComanda]] = {}
        for item in self._uow.session.scalars(
            select(ItemComanda)
            .options(selectinload(ItemComanda.produto))
            .where(
                ItemComanda.comanda_id.in_({c.comanda_id for c in consumos}),
                ItemComanda.cancelado.is_(False),
            )
            .order_by(ItemComanda.id)
        ):
            itens_por_comanda.setdefault(item.comanda_id, []).append(item)
        retiradas = [
            {
                "id": c.id,
                "funcionario_id": c.funcionario_consumo_id,
                "nome": c.funcionario_consumo.nome,
                "em": c.registrado_em,
                "valor": dinheiro(c.valor),
                "quitado": dinheiro(c.valor_quitado),
                "pendente": PagamentoService.pendente_do_consumo(c),
                "assinatura": None if c.assinatura is None else c.assinatura.traco_json,
                "itens": [
                    {
                        "produto": i.produto.nome,
                        "quantidade": i.quantidade,
                        "valor_unitario": dinheiro(i.preco_unit_congelado),
                        "valor": dinheiro(dinheiro(i.preco_unit_congelado) * i.quantidade),
                        "em": i.lancado_em or c.registrado_em,
                    }
                    for i in itens_por_comanda.get(c.comanda_id, [])
                ],
            }
            for c in consumos
        ]
        meses = sorted({(r["em"].year, r["em"].month) for r in retiradas}, reverse=True)
        # A semana ISO de cada retirada (Fase D): as mesmas linhas, sem consulta nova. A semana
        # que começa antes do corte dos 13 meses fica de fora: sairia com a parte de antes faltando.
        segundas = sorted({semana_de(r["em"].date())[0] for r in retiradas}, reverse=True)
        documentos = [
            (id_do_consumo_do_mes(ano, mes), montar_consumo_do_mes(retiradas, ano, mes, agora))
            for ano, mes in meses
        ] + [
            (id_da_semana(segunda), montar_consumo_da_semana(retiradas, segunda, agora))
            for segunda in segundas
            if segunda >= corte.date()
        ]
        enviados = 0
        for doc_id, documento in documentos:
            resumo = _resumo(documento)
            if self._resumos_do_consumo_mensal.get(doc_id) == resumo:
                continue
            try:
                self._cliente.enviar(self._colecao_do_consumo, doc_id, documento)
            except ErroDaNuvem as erro:
                logger_do_app().info("Consumo de %s não subiu: %s", doc_id, erro)
                break
            self._resumos_do_consumo_mensal[doc_id] = resumo
            enviados += 1
        return enviados

    def _publicar_fotos_do_cardapio(self, agora: datetime) -> int:
        """As miniaturas que o dono já cadastrou no PDV, ligadas ao nome do produto.

        O resumo sai só de (id, nome, nome do arquivo): a foto de um produto é um
        arquivo novo a cada troca, então os arquivos só são lidos quando algo mudou.
        """
        from sistema_lanchonete.services.imagem_service import resolver_caminho_thumbnail

        produtos = [p for p in self._uow.produtos.listar_para_lancamento() if p.imagem_path]
        resumo = _resumo({"fotos": sorted((p.id, p.nome, p.imagem_path) for p in produtos)})
        if resumo == self._resumo_das_fotos:
            return 0
        if not produtos and self._resumo_das_fotos is None:
            self._resumo_das_fotos = resumo  # nunca houve foto: não vale um documento vazio
            return 0
        fotos = []
        for p in produtos:
            caminho = resolver_caminho_thumbnail(p.imagem_path)
            texto = foto_em_base64(caminho) if caminho is not None else None
            if texto is not None:
                fotos.append({"produto_id": p.id, "nome": p.nome, "categoria": p.categoria.nome, "foto": texto})
        enviados = 0
        for doc_id, documento in montar_partes(fotos, agora):
            try:
                self._cliente.enviar(self._colecao_do_cardapio, doc_id, documento)
            except ErroDaNuvem as erro:
                logger_do_app().info("Fotos do cardápio não subiram (%s): %s", doc_id, erro)
                return enviados  # o resumo não é guardado: o ciclo seguinte tenta de novo
            enviados += 1
        self._resumo_das_fotos = resumo
        return enviados

    def _publicar_equipe(self, agora: datetime) -> int:
        """A lista de funcionários (ativos e demitidos). Um documento só."""
        linhas = [
            {"id": f.id, "nome": f.nome, "cargo": f.cargo, "telefone": f.telefone,
             "turno_horario": f.turno_horario, "ativo": f.ativo}
            for f in self._uow.funcionarios.listar_todos()
        ]
        documento = montar_equipe(linhas, agora)
        resumo = _resumo(documento)
        if resumo == self._resumo_da_equipe:
            return 0
        try:
            self._cliente.enviar(self._colecao, "equipe", documento)
        except ErroDaNuvem as erro:
            logger_do_app().info("A equipe não subiu: %s", erro)
            return 0
        self._resumo_da_equipe = resumo
        return 1

    def _publicar_tendencias(self, agora: datetime) -> int:
        """A tendência de cada atendente, uma vez por dia.

        A janela termina ONTEM (o dia em curso não entra), então o resultado só
        muda quando vira o dia: recalcular a cada ciclo seria custo sem ganho. Os
        dias antigos vêm do cache de `_cru`; só a primeira execução, ou depois de
        reiniciar, calcula até 60 dias. Falha de envio deixa para o ciclo seguinte.
        """
        hoje = agora.date()
        if self._tendencias_de == hoje:
            return 0
        ontem = hoje - timedelta(days=1)
        primeiras = self._primeiras_vendas(ontem)
        docs = {}
        for i in range(1, dias_necessarios(primeiras, ontem) + 1):
            dia = hoje - timedelta(days=i)
            docs[dia] = self._cru(dia, dia, TIPO, agora, usar_cache=True)
        documento = montar_tendencias(primeiras, docs, ontem, agora)
        if not documento["pessoas"]:
            self._tendencias_de = hoje
            return 0
        try:
            self._cliente.enviar(self._colecao, ID_DAS_TENDENCIAS, documento)
        except ErroDaNuvem as erro:
            logger_do_app().info("Tendências não subiram: %s", erro)
            return 0
        self._tendencias_de = hoje
        return 1

    def _publicar_previsao(self, agora: datetime) -> int:
        """A previsão e os campeões da aba Desempenho (`nuvem/previsao.py`), um documento só.

        Lê os mesmos documentos de dia que o painel e o comparativo: os antigos vêm do cache de
        `_cru` e hoje/ontem do próprio ciclo, então não acrescenta consulta ao banco
        (`test_a_previsao_nao_acrescenta_consulta_ao_ciclo`). Sem nenhum dia passado com venda
        não sobe um documento de zeros: o app já diz "ainda sem histórico".
        """
        hoje = agora.date()
        docs: dict[date, dict | None] = {}
        for i in range(DIAS_DE_HISTORICO + 1):
            dia = hoje - timedelta(days=i)
            doc = self._cru(dia, dia, TIPO, agora, usar_cache=True)
            docs[dia] = None if _vazio(doc) else doc  # dia vazio nunca subiu: para o app, não existia
        previsao = montar_previsao(docs, hoje, agora)
        if previsao["modelo"]["dias_de_historico"] == 0 and self._resumo_da_previsao is None:
            return 0
        resumo = _resumo(previsao)
        if resumo == self._resumo_da_previsao:
            return 0
        try:
            self._cliente.enviar(self._colecao, ID_DA_PREVISAO, previsao)
        except ErroDaNuvem as erro:
            logger_do_app().info("A previsão não subiu: %s", erro)
            return 0
        self._resumo_da_previsao = resumo
        return 1

    def _primeiras_vendas(self, ontem: date) -> dict[str, date]:
        """Nome → data da primeira venda fechada, de quem vendeu nas últimas duas
        semanas. Quem saiu da loja não ganha tendência: "caindo" para alguém que
        não trabalha mais seria só ruído."""
        linhas = self._uow.session.execute(
            select(Funcionario.nome, func.min(Comanda.fechada_em), func.max(Comanda.fechada_em))
            .join(Comanda, Comanda.atendente_id == Funcionario.id)
            .where(Comanda.status == StatusComanda.FECHADA, Comanda.fechada_em.is_not(None))
            .group_by(Funcionario.nome)
        )
        corte = ontem - timedelta(days=JANELA_MINIMA)
        return {nome: primeira.date() for nome, primeira, ultima in linhas if ultima.date() >= corte}

    def _publicar_comparativo(self, agora: datetime) -> int:
        """O mês até hoje contra os meses anteriores NO MESMO RECORTE de dias.

        Um documento só (`comparativo`). Os dias passados vêm do cache de `_cru`;
        só hoje e ontem são refeitos a cada ciclo. Mês corrente (1 a 15) contra o
        mês passado inteiro seria sempre "queda": o recorte igual é o que torna
        a comparação justa.
        """
        hoje = agora.date()
        primeiro = hoje.replace(day=1)
        for _ in range(MESES_COMPARADOS - 1):
            primeiro = (primeiro - timedelta(days=1)).replace(day=1)
        docs: dict[date, dict] = {}
        dia = primeiro
        while dia <= hoje:
            doc = self._cru(dia, dia, TIPO, agora, usar_cache=True)
            if not _vazio(doc):
                docs[dia] = doc
            dia += timedelta(days=1)
        if not docs:
            return 0
        comparativo = montar_comparativo(docs, hoje, agora)
        resumo = _resumo(comparativo)
        if resumo == self._resumo_do_comparativo:
            return 0
        try:
            self._cliente.enviar(self._colecao, ID_DO_COMPARATIVO, comparativo)
        except ErroDaNuvem as erro:
            logger_do_app().info("Comparativo não subiu: %s", erro)
            return 0
        self._resumo_do_comparativo = resumo
        return 1

    def _publicar_painel(self, agora: datetime) -> int:
        """Os pontos do gráfico do Início, já em altura. Um documento só (`painel`)."""
        hoje = agora.date()
        docs: dict[date, dict] = {}
        for i in range(14):
            dia = hoje - timedelta(days=i)
            doc = self._cru(dia, dia, TIPO, agora, usar_cache=True)
            if not _vazio(doc):
                docs[dia] = doc
        if not docs:
            return 0  # nada vendido em duas semanas: não vale um painel de zeros
        painel = montar_painel(docs, hoje, agora)
        # O nome que o app mostra no topo. Vai no painel (e não num documento
        # próprio) porque é o documento que o Início já lê; trocar o nome nas
        # Configurações muda o resumo e o painel sobe de novo.
        painel["loja"] = self._nome_da_loja()
        resumo = _resumo(painel)
        if resumo == self._resumo_do_painel:
            return 0
        try:
            self._cliente.enviar(self._colecao, ID_DO_PAINEL, painel)
        except ErroDaNuvem as erro:
            logger_do_app().info("Painel das métricas não subiu: %s", erro)
            return 0
        self._resumo_do_painel = resumo
        return 1

    def _nome_da_loja(self) -> str | None:
        config = self._uow.loja_config.obter()
        nome = (config.nome_loja or "").strip() if config is not None else ""
        return nome or None

    def _calcular(self, primeiro: date, ultimo: date, tipo: str, agora: datetime) -> dict:
        """O documento do período, já com o `anterior` e o `consultor`."""
        documento = self._cru(primeiro, ultimo, tipo, agora, usar_cache=False)
        ini, fim = _periodo_anterior(tipo, primeiro, ultimo)
        anterior = self._cru(ini, fim, tipo, agora, usar_cache=tipo == TIPO)
        # Período que ainda não terminou não tem o volume comparado (ver consultor.py).
        documento.update(comparar(documento, anterior, em_andamento=ultimo >= agora.date()))
        return documento

    def _cru(
        self, primeiro: date, ultimo: date, tipo: str, agora: datetime, usar_cache: bool
    ) -> dict:
        """A conta do período sem comparação. Dia antigo vem do cache: um dia que
        passou não muda, e recalculá-lo a cada ciclo seria custo sem ganho."""
        antigo = tipo == TIPO and primeiro < agora.date() - timedelta(days=1)
        if usar_cache and antigo and primeiro in self._dias_crus:
            return self._dias_crus[primeiro]
        # Hoje e ontem mudam, mas não DENTRO de um ciclo: calculados uma vez por `agora`.
        recente = tipo == TIPO and not antigo
        if recente and self._do_ciclo[0] != agora:
            self._do_ciclo = (agora, {})
        if recente and primeiro in self._do_ciclo[1]:
            return self._do_ciclo[1][primeiro]
        documento = self._calcular_cru(primeiro, ultimo, tipo, agora)
        if tipo == TIPO and antigo:
            self._dias_crus[primeiro] = documento
        elif recente:
            self._do_ciclo[1][primeiro] = documento
        return documento

    def _calcular_cru(self, primeiro: date, ultimo: date, tipo: str, agora: datetime) -> dict:
        inicio = datetime.combine(primeiro, time.min)
        # Nunca além de HOJE: a semana e o mês correntes terminam no futuro, e venda com data de amanhã
        # (só existe no ambiente de teste, que simula dias à frente) não pode entrar no total de hoje.
        fim = datetime.combine(min(ultimo, agora.date()) + timedelta(days=1), time.min)
        comandas = self._uow.session.scalars(
            select(Comanda).where(
                Comanda.status.in_((StatusComanda.FECHADA, StatusComanda.CANCELADA)),
                (Comanda.fechada_em >= inicio) & (Comanda.fechada_em < fim)
                | (Comanda.cancelada_em >= inicio) & (Comanda.cancelada_em < fim),
            )
        )
        movimentos = self._uow.session.scalars(
            select(MovimentoCaixa).where(
                MovimentoCaixa.registrado_em >= inicio, MovimentoCaixa.registrado_em < fim
            )
        )
        from sistema_lanchonete.nuvem.documentos import documento_do_movimento

        caixas = self._uow.session.scalars(
            select(Caixa).where(
                Caixa.status == StatusCaixa.FECHADO,
                Caixa.fechado_em >= inicio,
                Caixa.fechado_em < fim,
            )
        )
        servico = CaixaService(self._uow, AuthService(self._uow))
        turnos = [
            documento_do_turno_conferido(c, servico.resumo(c.id), servico.resumo_vendas(c.id))
            for c in caixas
        ]

        vendas = [documento_da_venda(c) for c in comandas]
        movs = [documento_do_movimento(m) for m in movimentos]
        if tipo == TIPO:  # o documento do dia leva também a lista dos turnos
            return montar_metricas_do_dia(primeiro, vendas, movs, agora, turnos)
        return montar_metricas_do_periodo(tipo, primeiro, ultimo, vendas, movs, agora, turnos)

    def _dias_com_movimento(self) -> set[date]:
        dias: set[date] = set()
        linhas = self._uow.session.execute(
            select(Comanda.fechada_em, Comanda.cancelada_em).where(
                Comanda.status.in_((StatusComanda.FECHADA, StatusComanda.CANCELADA))
            )
        )
        for fechada, cancelada in linhas:
            for quando in (fechada, cancelada):
                if quando is not None:
                    dias.add(quando.date())
        for registrado in self._uow.session.scalars(select(MovimentoCaixa.registrado_em)):
            dias.add(registrado.date())
        return dias


def _resumo(documento: dict) -> str:
    """Hash do documento SEM o `gerado_em`: a hora muda sempre e não é conteúdo."""
    corpo = {k: v for k, v in documento.items() if k != "gerado_em"}
    return hashlib.sha256(json.dumps(corpo, sort_keys=True).encode()).hexdigest()


def _vazio(documento: dict) -> bool:
    return (
        documento["vendas_fechadas"] == 0
        and documento["vendas_canceladas"] == 0
        and not documento["movimentos"]
    )
