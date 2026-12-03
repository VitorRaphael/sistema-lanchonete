"""Comandas e seus itens: abertura, lançamento, cancelamento e fechamento.

Porte de ComandaService.java, ItemComandaService.java e da parte de status de
MesaService.java. No Java eram três services separados; aqui comanda e item
vivem no mesmo arquivo porque toda regra de item depende do status da comanda
(§3.5 e §3.6 da arquitetura) e separá-los só criaria uma dependência circular.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from sistema_lanchonete.domain.chave_idempotencia import ChaveIdempotencia
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import SituacaoPreparo, StatusComanda, TipoAtendimento
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.domain.usuario import Usuario
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.dinheiro import ZERO, dinheiro
from sistema_lanchonete.services.exceptions import (
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.transacao import transacional

MAX_ADICIONAIS_POR_ITEM = 6
MAX_QUANTIDADE_DE_ADICIONAL = 5


ORIGEM_TOTEM = "TOTEM"
ORIGEM_BALCAO = "BALCAO"


@dataclass(frozen=True, slots=True)
class AdicionalParaLancar:
    """Um adicional pendurado num item ("+ Bacon" do X-Tudo), 2026-11-26.

    `quantidade` é POR UNIDADE do item: 2x X-Tudo com 1 Bacon grava 2 Bacons.
    Ver `docs/app-totem/contrato-da-api-totem.md` §Vitrine e adicionais.
    """

    produto_id: int
    quantidade: int = 1


@dataclass(frozen=True, slots=True)
class ItemParaLancar:
    """Um item a ser lançado em lote por `ComandaService.lancar_itens`."""

    produto_id: int
    quantidade: int
    observacao: str | None = None
    adicionais: tuple[AdicionalParaLancar, ...] = ()


@dataclass(frozen=True, slots=True)
class LinhaDaPrevia:
    """Uma linha calculada pela prévia do totem, sem gravar no banco.

    Nos `adicionais`, `quantidade` já é o total (por unidade × quantidade do
    item) e `subtotal` é o do adicional; o `subtotal` do item é só dele.
    """

    produto_id: int
    nome: str
    quantidade: int
    unitario: Decimal
    subtotal: Decimal
    observacao: str | None = None
    adicionais: tuple["LinhaDaPrevia", ...] = ()


@dataclass(frozen=True, slots=True)
class Previa:
    """Prévia de preço do pedido do totem: linhas e total em Decimal."""

    linhas: tuple[LinhaDaPrevia, ...]
    total: Decimal


@dataclass(frozen=True, slots=True)
class PedidoTotemCriado:
    """Resultado de `criar_pedido_totem`: a comanda e se veio de reenvio (idempotência)."""

    comanda: Comanda
    ja_existia: bool


@dataclass(frozen=True, slots=True)
class PedidoDoTotemAguardando:
    """Uma linha do painel "Totem · N aguardando" do app do atendente.

    Temporário (B2.3): existe até o totem ter API de pagamento própria. `total`
    é a mesma soma de `calcular_total_a_pagar` (é o que o garçom vai cobrar) e
    `quantidade_itens` conta unidades, só dos itens não cancelados.
    """

    comanda_id: int
    # `Comanda.numero_totem` ("T-017"); `None` só em dado antigo sem número.
    numero: str | None
    nome_cliente: str | None
    aberta_em: datetime
    total: Decimal
    quantidade_itens: int


# A situação de um cartão da fila do caixa.
NA_FILA_AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO"
NA_FILA_EM_PREPARO = "EM_PREPARO"


@dataclass(frozen=True, slots=True)
class PedidoNaFila:
    """Um cartão da fila do caixa: pedido esperando pagamento ou esperando a entrega.

    `numero` é o número do pedido no turno, que também é a senha de chamada.
    `total` é a mesma soma de `calcular_total_a_pagar` e `quantidade_itens`
    conta unidades, só dos itens não cancelados.
    """

    comanda_id: int
    numero: int | None
    nome_cliente: str | None
    origem: str
    situacao: str
    # Quando entrou na situação: a criação (aguardando) ou o pagamento (em preparo).
    desde: datetime
    total: Decimal
    quantidade_itens: int

    @property
    def aguardando_pagamento(self) -> bool:
        return self.situacao == NA_FILA_AGUARDANDO_PAGAMENTO


@dataclass(frozen=True, slots=True)
class LinhaDoPainel:
    """Uma linha das listas de itens da tela da mesa.

    `item_ids` é uma tupla porque a lista de enviados AGRUPA: três lançamentos
    de "Coca-Cola" pelo mesmo preço viram uma linha só de quantidade 3, e o
    Cancelar dessa linha precisa cancelar os três `ItemComanda` por baixo, um a
    um — cancelamento é registro de auditoria por item.
    """

    item_ids: tuple[int, ...]
    nome: str
    observacao: str | None
    preco_unit: Decimal
    quantidade: int

    @property
    def total(self) -> Decimal:
        return dinheiro(self.preco_unit * self.quantidade)


@dataclass(frozen=True, slots=True)
class PainelDaComanda:
    """O instantâneo que a tela da mesa mostra (§9.27).

    Imutável e montado de uma vez, pela lição do §9.4 (todo commit expira as
    instâncias do SQLAlchemy): a tela recarrega a cada item lançado pelo modal
    "Adicionar item", e ler a `Comanda` na hora de pintar levaria a tela ao
    banco a cada repintura. É o mesmo arranjo do `ContaParaPagamento` (§9.25).

    `total` é a soma dos itens não cancelados, enviados ou não, e nada mais —
    sem taxa nenhuma desde o §9.26. Um teste confere que é o mesmo número de
    `calcular_total`.
    """

    comanda_id: int
    status: StatusComanda
    # O instante do primeiro item lançado (`lancar_item` o regrava), e não o do
    # clique na mesa: é o "aberta há" do cabeçalho.
    aberta_em: datetime
    atendente_id: int | None
    atendente_nome: str | None
    atendente_cargo: str | None
    # Ainda não foram para a produção: uma linha por item, cada uma removível.
    pendentes: tuple[LinhaDoPainel, ...]
    # Já foram: agrupados por produto e preço, cancelados com PIN.
    enviados: tuple[LinhaDoPainel, ...]
    total_pago: Decimal
    origem_comanda: str | None = None

    @property
    def totem_aguardando_pagamento(self) -> bool:
        """Comanda do totem ainda não quitada: produção bloqueada até o pagamento."""
        return self.origem_comanda == "TOTEM" and self.status is not StatusComanda.FECHADA

    @property
    def origem(self) -> str:
        """"Totem" ou "Balcão" — como a tela e o cupom chamam o pedido."""
        return "Totem" if self.origem_comanda == "TOTEM" else "Balcão"

    @property
    def aberta(self) -> bool:
        return self.status is StatusComanda.ABERTA

    @property
    def tem_itens(self) -> bool:
        return bool(self.pendentes or self.enviados)

    @property
    def total_pendente(self) -> Decimal:
        return dinheiro(sum((linha.total for linha in self.pendentes), ZERO))

    @property
    def total_enviado(self) -> Decimal:
        return dinheiro(sum((linha.total for linha in self.enviados), ZERO))

    @property
    def total(self) -> Decimal:
        return dinheiro(self.total_pendente + self.total_enviado)

    @property
    def unidades_enviadas(self) -> int:
        return sum(linha.quantidade for linha in self.enviados)

    @property
    def restante(self) -> Decimal:
        """O que ainda falta receber: o total menos o que já entrou (nunca negativo)."""
        return dinheiro(max(self.total - self.total_pago, ZERO))


@transacional
class ComandaService:
    """Abertura, itens, total, fechamento e cancelamento de comanda."""

    def __init__(self, uow: UnitOfWork, auth: AuthService) -> None:
        self.uow = uow
        self.auth = auth

    # ------------------------------------------------------------------
    # Abertura (porte de ComandaService.abrir / abrirBalcao)
    # ------------------------------------------------------------------


    def abrir_balcao(self) -> Comanda:
        """Abre uma comanda de balcão (sem mesa), reaproveitando uma vazia se houver."""
        # Cada clique em "Balcão" no Java criava uma comanda nova, então uma
        # desistência do cliente deixava lixo aberto na tela. Reaproveitar a
        # vazia mantém a lista de comandas abertas limpa.
        for comanda in self.uow.comandas.listar_balcao_abertas():
            if comanda.origem == "TOTEM":
                continue
            if not self.uow.itens.existe_na_comanda(comanda.id):
                return comanda

        return self._criar()

    def _criar_sem_commit(self) -> Comanda:
        # DIVERGÊNCIA do Java: aqui `Comanda.caixa_id` é NOT NULL, porque é o
        # vínculo que o fechamento de caixa usa para saber quais vendas são
        # dele. Sem caixa aberto não há onde pendurar a venda.
        caixa = self.uow.caixas.buscar_aberto()
        if caixa is None:
            raise RegraDeNegocioError(
                "Não há caixa aberto. Abra o caixa antes de iniciar uma comanda."
            )

        usuario = self.auth.usuario_atual()
        comanda = Comanda(
            status=StatusComanda.ABERTA,
            aberta_em=datetime.now(),
            usuario_id=usuario.id,
            caixa_id=caixa.id,
        )
        self.uow.comandas.salvar(comanda)
        return comanda

    def _criar(self) -> Comanda:
        comanda = self._criar_sem_commit()
        self.uow.commit()
        return comanda

    def definir_atendente(
        self,
        comanda_id: int,
        funcionario_id: int | None,
        *,
        confirmar: bool = True,
        somente_se_vazio: bool = False,
    ) -> Comanda:
        """Define/troca qual `Funcionario` (garçom/atendente) atendeu a comanda.

        Independente de quem está logado (`usuario_id`, obrigatório e
        automático) — este é só o vínculo operacional de "quem atendeu",
        opcional e editável a qualquer momento enquanto a comanda existir.

        `somente_se_vazio` é o caminho do celular (decisão do Vitor,
        2026-11-22): a conta fica com o garçom que a abriu, e quem acrescenta
        depois não vira o atendente dela. O funcionário é conferido do mesmo
        jeito (inexistente ou desativado recusa), só não sobrescreve.
        """
        comanda = self.buscar(comanda_id)
        if funcionario_id is not None:
            funcionario = self.uow.funcionarios.buscar_por_id(funcionario_id)
            if funcionario is None:
                raise RecursoNaoEncontradoError(f"Funcionário não encontrado (código {funcionario_id}).")
            if not funcionario.ativo:
                raise RegraDeNegocioError(
                    f"O funcionário {funcionario.nome} está desativado e não pode ser vinculado."
                )
        if somente_se_vazio and comanda.atendente_id is not None:
            return comanda
        comanda.atendente_id = funcionario_id
        self.uow.comandas.salvar(comanda)
        if confirmar:
            self.uow.commit()
        return comanda

    # ------------------------------------------------------------------
    # Consultas
    # ------------------------------------------------------------------

    def buscar(self, comanda_id: int) -> Comanda:
        comanda = self.uow.comandas.buscar_por_id(comanda_id)
        if comanda is None:
            raise RecursoNaoEncontradoError(f"Comanda não encontrada (código {comanda_id}).")
        return comanda

    def listar_abertas(self) -> list[Comanda]:
        """Comandas abertas que já têm item — as que aparecem na tela de atendimento.

        A comanda recém-aberta e ainda vazia fica de fora de propósito: ela é um
        rascunho, não uma venda em andamento.
        """
        return [
            comanda
            for comanda in self.uow.comandas.listar_por_status(StatusComanda.ABERTA)
            if self.uow.itens.existe_na_comanda(comanda.id)
        ]

    def listar_comandas_balcao_ativas(self) -> list[Comanda]:
        """Comandas de balcão/totem em uso (ABERTA) que já têm itens."""
        return [
            comanda
            for comanda in self.uow.comandas.listar_balcao_em_uso()
            if self.uow.itens.existe_na_comanda(comanda.id)
        ]

    def pedidos_do_totem_aguardando_pagamento(self) -> list[PedidoDoTotemAguardando]:
        """Pedidos do totem ainda não quitados (ABERTA), o mais antigo primeiro.

        Temporário (B2.3): é o painel do app do atendente para cobrar o que o
        totem gerou enquanto o totem não cobra sozinho. Duas consultas, qualquer
        que seja o número de pedidos: as comandas sem mesa em uso e os itens de
        todas elas de uma vez — somar pedido a pedido seria uma ida ao banco por
        linha, a cada abertura do painel.
        """
        do_totem = sorted(
            (c for c in self.uow.comandas.listar_balcao_em_uso() if c.origem == "TOTEM"),
            key=lambda comanda: (comanda.aberta_em, comanda.id),
        )
        itens_por_comanda: dict[int, list[ItemComanda]] = {c.id: [] for c in do_totem}
        for item in self.uow.itens.listar_por_comandas(list(itens_por_comanda)):
            itens_por_comanda[item.comanda_id].append(item)
        return [
            PedidoDoTotemAguardando(
                comanda_id=comanda.id,
                numero=comanda.numero_totem,
                nome_cliente=comanda.nome_cliente,
                aberta_em=comanda.aberta_em,
                total=self._somar_itens(itens_por_comanda[comanda.id]),
                quantidade_itens=sum(
                    item.quantidade for item in itens_por_comanda[comanda.id] if not item.cancelado
                ),
            )
            for comanda in do_totem
        ]

    def fila(self) -> list[PedidoNaFila]:
        """A fila do caixa: primeiro os que esperam pagamento, depois os em preparo.

        Cada grupo do mais antigo para o mais novo. Pedido aberto sem nenhum item
        (um balcão que ainda não recebeu o primeiro) não entra: não há o que cobrar.
        Duas consultas de itens no total, qualquer que seja o tamanho da fila.
        """
        aguardando = sorted(self.uow.comandas.listar_balcao_em_uso(), key=lambda c: (c.aberta_em, c.id))
        em_preparo = self.uow.comandas.listar_em_preparo()
        itens_por_comanda: dict[int, list[ItemComanda]] = {c.id: [] for c in aguardando + em_preparo}
        for item in self.uow.itens.listar_por_comandas(list(itens_por_comanda)):
            itens_por_comanda[item.comanda_id].append(item)

        def cartao(comanda: Comanda, situacao: str, desde: datetime) -> PedidoNaFila:
            itens = itens_por_comanda[comanda.id]
            return PedidoNaFila(
                comanda_id=comanda.id,
                numero=comanda.numero_pedido,
                nome_cliente=comanda.nome_cliente,
                origem=comanda.origem or ORIGEM_BALCAO,
                situacao=situacao,
                desde=desde,
                total=self._somar_itens(itens),
                quantidade_itens=sum(item.quantidade for item in itens if not item.cancelado),
            )

        return [
            cartao(c, NA_FILA_AGUARDANDO_PAGAMENTO, c.aberta_em)
            for c in aguardando
            if any(not item.cancelado for item in itens_por_comanda[c.id])
        ] + [cartao(c, NA_FILA_EM_PREPARO, c.fechada_em or c.aberta_em) for c in em_preparo]

    def entregues_recentes(self, limite: int = 8) -> list[Comanda]:
        """Os últimos pedidos entregues, para reabrir um "Marcar como entregue" errado."""
        return self.uow.comandas.listar_entregues_recentes(limite)

    def marcar_entregue(self, comanda_id: int) -> Comanda:
        """Pedido em preparo foi entregue ao cliente: o cartão sai da fila."""
        self.auth.usuario_atual()
        comanda = self.buscar(comanda_id)
        if comanda.preparo is not SituacaoPreparo.EM_PREPARO:
            raise RegraDeNegocioError(f"O pedido {self._rotulo(comanda)} não está em preparo.")
        comanda.preparo = SituacaoPreparo.ENTREGUE
        comanda.entregue_em = datetime.now()
        self.uow.comandas.salvar(comanda)
        self.uow.commit()
        return comanda

    def desfazer_entrega(self, comanda_id: int) -> Comanda:
        """Volta um pedido entregue por engano para "Em preparo". Não mexe no dinheiro."""
        self.auth.usuario_atual()
        comanda = self.buscar(comanda_id)
        if comanda.preparo is not SituacaoPreparo.ENTREGUE:
            raise RegraDeNegocioError(f"O pedido {self._rotulo(comanda)} não está marcado como entregue.")
        comanda.preparo = SituacaoPreparo.EM_PREPARO
        comanda.entregue_em = None
        self.uow.comandas.salvar(comanda)
        self.uow.commit()
        return comanda

    @staticmethod
    def _rotulo(comanda: Comanda) -> str:
        return str(comanda.numero_pedido) if comanda.numero_pedido is not None else f"#{comanda.id}"

    def listar_itens(self, comanda_id: int) -> list[ItemComanda]:
        self.buscar(comanda_id)
        return self.uow.itens.listar_por_comanda(comanda_id)



    def painel_da_comanda(self, comanda_id: int) -> PainelDaComanda:
        """O instantâneo completo da tela da mesa (§9.27). Não grava nada.

        Consultas fixas, qualquer que seja o tamanho da conta: a comanda, a
        mesa, o atendente, os itens com os produtos (um `selectinload`) e os
        pagamentos. A tela antiga fazia uma consulta por item para ler o nome do
        produto, e ainda relia a lista de funcionários a cada item lançado.
        """
        comanda = self.buscar(comanda_id)
        itens = self.uow.itens.listar_ativos_com_produto(comanda_id)
        pendentes = tuple(
            LinhaDoPainel(
                item_ids=(item.id,),
                nome=item.produto.nome,
                observacao=item.observacao,
                preco_unit=dinheiro(item.preco_unit_congelado),
                quantidade=item.quantidade,
            )
            for item in itens
            if item.impresso_em is None
        )
        enviados = self._agrupar_enviados([item for item in itens if item.impresso_em is not None])
        pago = ZERO
        for pagamento in self.uow.pagamentos.listar_por_comanda(comanda_id):
            pago += dinheiro(pagamento.valor)
        atendente = comanda.atendente
        return PainelDaComanda(
            comanda_id=comanda.id,
            status=comanda.status,
            aberta_em=comanda.aberta_em,
            atendente_id=atendente.id if atendente else None,
            atendente_nome=atendente.nome if atendente else None,
            atendente_cargo=atendente.cargo if atendente else None,
            pendentes=pendentes,
            enviados=enviados,
            total_pago=dinheiro(pago),
            origem_comanda=comanda.origem,
        )

    @staticmethod
    def _agrupar_enviados(itens: list[ItemComanda]) -> tuple[LinhaDoPainel, ...]:
        """Os itens que já foram para a produção, somados por (produto, preço).

        Na ordem do primeiro lançamento de cada grupo. A observação só aparece
        quando o grupo tem um item: somar dois lançamentos com observações
        diferentes numa linha e mostrar só uma delas mentiria sobre o outro.
        """
        grupos: dict[tuple[int, Decimal], list[ItemComanda]] = {}
        for item in itens:
            grupos.setdefault((item.produto_id, dinheiro(item.preco_unit_congelado)), []).append(item)
        return tuple(
            LinhaDoPainel(
                item_ids=tuple(item.id for item in grupo),
                nome=grupo[0].produto.nome,
                observacao=grupo[0].observacao if len(grupo) == 1 else None,
                preco_unit=preco,
                quantidade=sum(item.quantidade for item in grupo),
            )
            for (_produto_id, preco), grupo in grupos.items()
        )

    def calcular_total(self, comanda_id: int) -> Decimal:
        """Soma dos itens não cancelados, pelo preço congelado no lançamento."""
        self.buscar(comanda_id)
        return self._calcular_subtotal(comanda_id)

    def calcular_total_a_pagar(self, comanda_id: int) -> Decimal:
        """Subtotal dos itens não cancelados.

        **Nenhum acréscimo ou desconto entra aqui.** O que o cliente paga é o
        que ele consumiu, igual a `calcular_total`.
        """
        self.buscar(comanda_id)
        return self._calcular_subtotal(comanda_id)

    def _calcular_subtotal(self, comanda_id: int) -> Decimal:
        return self._somar_itens(self.uow.itens.listar_por_comanda(comanda_id))

    @staticmethod
    def _somar_itens(itens: Sequence[ItemComanda]) -> Decimal:
        """A soma da conta: itens não cancelados, pelo preço congelado no lançamento.

        Separada de `_calcular_subtotal` só para o painel do totem somar vários
        pedidos lidos numa consulta com a MESMA regra, e não com uma cópia dela.
        """
        total = ZERO
        for item in itens:
            if not item.cancelado:
                total += dinheiro(item.preco_unit_congelado) * item.quantidade
        return dinheiro(total)

    # ------------------------------------------------------------------
    # Itens (porte de ItemComandaService.java)
    # ------------------------------------------------------------------

    def _validar_produto_vendavel(self, produto_id: int, quantidade: int) -> Produto:
        produto = self.uow.produtos.buscar_por_id(produto_id)
        if produto is None:
            raise RecursoNaoEncontradoError(f"Produto não encontrado (código {produto_id}).")
        # `arquivado` antes de `ativo`: a cascata do §9.13 marca os dois juntos,
        # e sem esta linha o operador leria "está desativado" sobre um produto
        # que foi EXCLUÍDO — e ficaria procurando no Cardápio como reativá-lo,
        # numa tela onde ele não aparece mais.
        if produto.arquivado:
            raise RegraDeNegocioError(
                f"O produto {produto.nome} foi excluído do cardápio e não pode ser vendido."
            )
        if not produto.ativo:
            raise RegraDeNegocioError(
                f"O produto {produto.nome} está desativado e não pode ser vendido."
            )

        if isinstance(quantidade, bool) or not isinstance(quantidade, int):
            raise RegraDeNegocioError("Informe a quantidade em número inteiro.")
        if quantidade <= 0:
            raise RegraDeNegocioError("A quantidade deve ser maior que zero.")
        return produto

    def _validar_adicionais(
        self, produto: Produto, entrada: ItemParaLancar
    ) -> list[tuple[Produto, int]]:
        """Confere os adicionais de um item e devolve (adicional, quantidade total).

        A regra do que um item aceita é a MESMA da vitrine
        (`VitrineService.adicionais_aceitos`): o totem só oferece o que este
        método aceita, e um app desatualizado ou adulterado não grava o resto.
        """
        if not entrada.adicionais:
            return []
        if len(entrada.adicionais) > MAX_ADICIONAIS_POR_ITEM:
            raise RegraDeNegocioError(
                f"No máximo {MAX_ADICIONAIS_POR_ITEM} adicionais por item."
            )
        ids = [a.produto_id for a in entrada.adicionais]
        if len(set(ids)) != len(ids):
            raise RegraDeNegocioError("O mesmo adicional veio repetido no item.")

        from sistema_lanchonete.services.vitrine_service import VitrineService

        aceitos = set(VitrineService(self.uow).adicionais_aceitos(produto))
        validados: list[tuple[Produto, int]] = []
        for adicional in entrada.adicionais:
            if (
                isinstance(adicional.quantidade, bool)
                or not isinstance(adicional.quantidade, int)
                or not 1 <= adicional.quantidade <= MAX_QUANTIDADE_DE_ADICIONAL
            ):
                raise RegraDeNegocioError(
                    f"A quantidade de cada adicional vai de 1 a {MAX_QUANTIDADE_DE_ADICIONAL}."
                )
            extra = self._validar_produto_vendavel(adicional.produto_id, adicional.quantidade)
            if extra.id not in aceitos:
                raise RegraDeNegocioError(
                    f"{extra.nome} não pode ser adicionado a {produto.nome}."
                )
            validados.append((extra, adicional.quantidade * entrada.quantidade))
        return validados

    @staticmethod
    def _preco_congelado(produto: Produto) -> Decimal:
        """Regra única de preço congelado — usada na prévia e na gravação."""
        return dinheiro(produto.preco)

    def _montar_item(
        self,
        comanda_id: int,
        produto: Produto,
        quantidade: int,
        observacao: str | None,
        agora: datetime,
    ) -> ItemComanda:
        return ItemComanda(
            comanda_id=comanda_id,
            produto_id=produto.id,
            quantidade=quantidade,
            # Preço congelado: se o cardápio subir de preço no meio do
            # atendimento, a conta do cliente continua a que ele viu.
            preco_unit_congelado=self._preco_congelado(produto),
            # Custo congelado NO MESMO instante que o preço, e não no fechamento
            # da conta: são as duas metades da mesma comparação, e tiradas em
            # instantes diferentes elas comparariam o preço de segunda com o
            # custo de quarta. Sem esta cópia, mudar o custo de um produto
            # reescrevia a margem de toda venda passada dele (`e7c3b5a90d14`).
            #
            # `None` passa direto como `None`: produto sem custo informado gera
            # item sem custo conhecido, e não item que custou zero.
            custo_unit_congelado=dinheiro(produto.custo) if produto.custo is not None else None,
            lancado_em=agora,
            observacao=self._limpar_texto(observacao),
            cancelado=False,
        )

    def _lancar_itens_sem_commit(
        self, comanda: Comanda, itens: Sequence[ItemParaLancar]
    ) -> list[ItemComanda]:
        self._exigir_aberta(comanda, "lançar novos itens")
        if not itens:
            raise RegraDeNegocioError("Informe ao menos um item para lançar.")

        # Valida todos os itens ANTES de gravar qualquer um: se o último falhar,
        # nenhum flush parcial acontece.
        validados = []
        for entrada in itens:
            produto = self._validar_produto_vendavel(entrada.produto_id, entrada.quantidade)
            validados.append((produto, entrada, self._validar_adicionais(produto, entrada)))

        # A comanda existe desde o clique na mesa (precisa de linha própria
        # pra pendurar item nela), mas pro operador ela só "começa" quando o
        # primeiro item é de fato lançado — é o que marca `aberta_em` (e por
        # tabela o relógio mostrado na tela) e ocupa a mesa (`_ocupar_mesa`).
        primeiro_item = not self.uow.itens.existe_na_comanda(comanda.id)
        agora = datetime.now()
        lancados: list[ItemComanda] = []
        for produto, entrada, adicionais in validados:
            item = self._montar_item(
                comanda.id, produto, entrada.quantidade, entrada.observacao, agora
            )
            self.uow.itens.salvar(item)
            lancados.append(item)
            # Cada adicional é um item completo (preço e custo congelados
            # próprios), pendurado no pai pelo id que o `flush` acabou de dar.
            for extra, quantidade in adicionais:
                filho = self._montar_item(comanda.id, extra, quantidade, None, agora)
                filho.item_pai_id = item.id
                self.uow.itens.salvar(filho)
                lancados.append(filho)

        if primeiro_item:
            comanda.aberta_em = agora
            self.uow.comandas.salvar(comanda)

        return lancados

    def previa(self, itens: Sequence[ItemParaLancar]) -> Previa:
        """Calcula linhas e total do pedido do totem sem gravar nada no banco.

        Usa a mesma validação (`_validar_produto_vendavel`) e a mesma função de
        preço (`_preco_congelado`) da gravação, garantindo que a revisão mostre
        o valor exato que será gravado.
        """
        caixa = self.uow.caixas.buscar_aberto()
        if caixa is None:
            raise RegraDeNegocioError(
                "Não há caixa aberto. Abra o caixa antes de iniciar uma comanda."
            )
        if not itens:
            raise RegraDeNegocioError("Informe ao menos um item para lançar.")

        linhas: list[LinhaDaPrevia] = []
        total = ZERO
        for entrada in itens:
            produto = self._validar_produto_vendavel(entrada.produto_id, entrada.quantidade)
            unitario = self._preco_congelado(produto)
            subtotal = dinheiro(unitario * entrada.quantidade)
            total = dinheiro(total + subtotal)
            linhas_dos_adicionais: list[LinhaDaPrevia] = []
            for extra, quantidade in self._validar_adicionais(produto, entrada):
                unitario_extra = self._preco_congelado(extra)
                subtotal_extra = dinheiro(unitario_extra * quantidade)
                total = dinheiro(total + subtotal_extra)
                linhas_dos_adicionais.append(
                    LinhaDaPrevia(
                        produto_id=extra.id,
                        nome=extra.nome,
                        quantidade=quantidade,
                        unitario=unitario_extra,
                        subtotal=subtotal_extra,
                    )
                )
            linhas.append(
                LinhaDaPrevia(
                    produto_id=produto.id,
                    nome=produto.nome,
                    quantidade=entrada.quantidade,
                    unitario=unitario,
                    subtotal=subtotal,
                    observacao=self._limpar_texto(entrada.observacao),
                    adicionais=tuple(linhas_dos_adicionais),
                )
            )
        return Previa(linhas=tuple(linhas), total=total)

    def criar_pedido_totem(
        self,
        itens: Sequence[ItemParaLancar],
        chave: str,
        *,
        nome_cliente: str | None = None,
        tipo_consumo: str | None = None,
    ) -> PedidoTotemCriado:
        """Cria um pedido do totem numa única transação, com número por turno e idempotência.

        Sempre abre comanda nova (`origem="TOTEM"`). Em colisão
        concorrente no número do turno (`IntegrityError`), faz rollback explícito
        e tenta novamente até 3 vezes. Em colisão na chave de idempotência,
        devolve a comanda já gravada (ou 409 se a chave pertencer a outro escopo).
        """
        existente = self.uow.idempotencia.buscar_por_chave(chave)
        if existente is not None:
            return self._pedido_totem_existente(existente)

        nome_limpo = self._limpar_texto(nome_cliente)
        if nome_limpo is not None:
            nome_limpo = nome_limpo[:40]
        consumo_limpo = tipo_consumo if tipo_consumo in ("LOCAL", "VIAGEM") else None

        for _tentativa in range(3):
            try:
                comanda = self._novo_pedido_numerado(ORIGEM_TOTEM, itens, nome_limpo, consumo_limpo)
                self.uow.idempotencia.salvar(
                    ChaveIdempotencia(
                        chave=chave,
                        escopo="PEDIDO_TOTEM",
                        comanda_id=comanda.id,
                        criada_em=datetime.now(),
                    )
                )
                self.uow.commit()
                return PedidoTotemCriado(comanda=comanda, ja_existia=False)
            except IntegrityError:
                self.uow.rollback()
                existente = self.uow.idempotencia.buscar_por_chave(chave)
                if existente is not None:
                    return self._pedido_totem_existente(existente)
            except Exception:
                self.uow.rollback()
                raise

        raise RegraDeNegocioError(
            "Não foi possível gerar o número do pedido agora. Tente novamente."
        )

    def criar_pedido_balcao(
        self, itens: Sequence[ItemParaLancar], *, nome_cliente: str | None = None
    ) -> Comanda:
        """Cria o pedido do "+ Pedido Balcão" já com os itens, numa transação só.

        Usa a mesma sequência de números do totem: o número é também a senha de
        chamada. O pedido nasce aguardando pagamento, como o do totem; quem o
        criou abre o recebimento logo em seguida.
        """
        if not itens:
            raise RegraDeNegocioError("Escolha pelo menos um item para o pedido.")
        nome_limpo = self._limpar_texto(nome_cliente)
        if nome_limpo is not None:
            nome_limpo = nome_limpo[:40]
        for _tentativa in range(3):
            try:
                comanda = self._novo_pedido_numerado(ORIGEM_BALCAO, itens, nome_limpo, None)
                self.uow.commit()
                return comanda
            except IntegrityError:
                self.uow.rollback()
            except Exception:
                self.uow.rollback()
                raise
        raise RegraDeNegocioError("Não foi possível gerar o número do pedido agora. Tente novamente.")

    def _novo_pedido_numerado(
        self,
        origem: str,
        itens: Sequence[ItemParaLancar],
        nome_cliente: str | None,
        tipo_consumo: str | None,
    ) -> Comanda:
        """Grava (sem commit) um pedido com o próximo número do turno e os itens.

        A unicidade (`caixa_id`, `numero_pedido`) é do banco: dois totens
        pedindo no mesmo instante fazem um deles levar `IntegrityError`, e quem
        chama tenta de novo com o número seguinte.
        """
        caixa = self.uow.caixas.buscar_aberto()
        if caixa is None:
            raise RegraDeNegocioError("Não há caixa aberto. Abra o caixa antes de iniciar uma comanda.")
        usuario = self.auth.usuario_atual()
        comanda = Comanda(
            status=StatusComanda.ABERTA,
            aberta_em=datetime.now(),
            usuario_id=usuario.id,
            caixa_id=caixa.id,
            origem=origem,
            numero_pedido=self.uow.comandas.maior_numero_pedido_do_caixa(caixa.id) + 1,
            nome_cliente=nome_cliente,
            tipo_consumo=tipo_consumo,
        )
        self.uow.comandas.salvar(comanda)
        self._lancar_itens_sem_commit(comanda, itens)
        return comanda

    def _pedido_totem_existente(self, registro: ChaveIdempotencia) -> PedidoTotemCriado:
        if registro.escopo != "PEDIDO_TOTEM":
            raise RegraDeNegocioError("Esta chave já foi usada em outra operação.")
        return PedidoTotemCriado(comanda=self.buscar(registro.comanda_id), ja_existia=True)

    def lancar_itens(
        self,
        comanda_id: int,
        itens: Sequence[ItemParaLancar],
        *,
        confirmar: bool = True,
    ) -> list[ItemComanda]:
        """Lança um lote de itens na comanda de forma atômica (tudo ou nada)."""
        comanda = self.buscar(comanda_id)
        lancados = self._lancar_itens_sem_commit(comanda, itens)
        if confirmar:
            self.uow.commit()
        return lancados

    def lancar_item(
        self,
        comanda_id: int,
        produto_id: int,
        quantidade: int,
        observacao: str | None = None,
    ) -> ItemComanda:
        return self.lancar_itens(
            comanda_id,
            [ItemParaLancar(produto_id=produto_id, quantidade=quantidade, observacao=observacao)],
        )[0]

    def remover_item(self, item_id: int) -> None:
        """Apaga o item de vez — erro de digitação, só enquanto não foi impresso."""
        self.auth.usuario_atual()
        item = self._buscar_item(item_id)
        comanda = self.buscar(item.comanda_id)
        self._exigir_aberta(comanda, "remover itens")

        # Item cancelado é registro de auditoria (quem cancelou, por quê):
        # apagá-lo destruiria a única prova de que aquele cancelamento existiu.
        if item.cancelado:
            raise RegraDeNegocioError(
                "Este item já foi cancelado e não pode ser removido, para manter o histórico."
            )

        # A partir da Fase 4 "antes de imprimir" deixou de ser promessa da
        # docstring e virou fato verificável (`impresso_em`). Item que já foi
        # para a produção está sendo feito na chapa: apagá-lo aqui sumiria com a
        # venda do banco sem PIN, sem motivo e sem quem autorizou — o caminho
        # perfeito para a comida sair pela janela sem registro nenhum. Quem
        # precisa desfazer isso usa Cancelar, que exige gerente e grava tudo.
        if item.impresso_em is not None:
            raise RegraDeNegocioError(
                "Este item já foi enviado para a produção e não pode ser apagado. "
                "Use Cancelar, que registra quem autorizou e por quê."
            )

        self._exigir_que_o_total_cubra_o_pago(item)
        # Os adicionais saem junto: "+ Bacon" sem o lanche não é pedido de
        # ninguém. No banco migrado não há FK que faça isso sozinha.
        for filho in self._adicionais_do_item(item):
            self.uow.itens.remover(filho)
        self.uow.itens.remover(item)
        self.uow.commit()

    def alterar_quantidade(self, item_id: int, quantidade: int) -> ItemComanda:
        """Muda a quantidade de um item que a cozinha ainda não viu (o `− 1 +` da tela).

        Só vale para rascunho, pelo mesmo motivo de `remover_item`: item enviado
        está na chapa, e mexer na quantidade dele sumiria com a venda sem PIN e
        sem rastro — quem precisa disso usa Cancelar. Reduzir também respeita o
        que o cliente já pagou.
        """
        self.auth.usuario_atual()
        item = self._buscar_item(item_id)
        comanda = self.buscar(item.comanda_id)
        self._exigir_aberta(comanda, "alterar itens")
        if item.cancelado:
            raise RegraDeNegocioError("Este item já foi cancelado e não pode ser alterado.")
        if item.impresso_em is not None:
            raise RegraDeNegocioError(
                "Este item já foi enviado para a produção e não pode ser alterado. "
                "Use Cancelar, que registra quem autorizou e por quê."
            )
        if isinstance(quantidade, bool) or not isinstance(quantidade, int):
            raise RegraDeNegocioError("Informe a quantidade em número inteiro.")
        if quantidade <= 0:
            raise RegraDeNegocioError("A quantidade deve ser maior que zero.")
        if quantidade < item.quantidade:
            self._exigir_que_o_total_cubra_o_pago(item, item.quantidade - quantidade)
        # Adicional é por unidade do item: 2x X-Tudo com 2 Bacons que vira 3x
        # passa a ter 3 Bacons.
        for filho in self._adicionais_do_item(item):
            filho.quantidade = (filho.quantidade // item.quantidade) * quantidade
            self.uow.itens.salvar(filho)
        item.quantidade = quantidade
        self.uow.itens.salvar(item)
        self.uow.commit()
        return item

    def cancelar_item(self, item_id: int, motivo: str, pin_gerente: str) -> ItemComanda:
        return self._cancelar_item(
            item_id, motivo, lambda: self.auth.validar_pin_gerente(pin_gerente)
        )

    def cancelar_item_autorizado(
        self, item_id: int, motivo: str, autorizado_por: Usuario
    ) -> ItemComanda:
        """O mesmo cancelamento, com a autorização feita por fora.

        Existe para o app do atendente: a senha dele vale no Nível 1 (Login,
        Operacional ou Master) e a cascata do PDV (`validar_pin_gerente`) começa
        no Nível 2. Quem chama confere a senha ANTES e entrega o usuário que
        responde pelo ato; todas as outras recusas (item já cancelado, comanda
        fora de "aberta", motivo vazio) seguem sendo daqui.
        """
        return self._cancelar_item(item_id, motivo, lambda: autorizado_por)

    def _cancelar_item(
        self, item_id: int, motivo: str, autorizar: Callable[[], Usuario]
    ) -> ItemComanda:
        item = self._buscar_item(item_id)
        comanda = self.buscar(item.comanda_id)
        self._exigir_aberta(comanda, "cancelar itens")

        if item.cancelado:
            raise RegraDeNegocioError("Este item já está cancelado.")

        motivo_limpo = self._exigir_motivo(motivo)
        gerente = autorizar()
        self._exigir_que_o_total_cubra_o_pago(item)

        agora = datetime.now()
        # Cancelar o lanche cancela os adicionais dele, com o mesmo motivo e o
        # mesmo gerente: a cozinha não faz "+ Bacon" de um lanche que saiu.
        for alvo in (item, *self._adicionais_do_item(item)):
            alvo.cancelado = True
            alvo.cancelado_em = agora
            alvo.motivo_cancelamento = motivo_limpo
            alvo.cancelado_por_id = gerente.id
            self.uow.itens.salvar(alvo)
        self.uow.commit()
        return item

    # ------------------------------------------------------------------
    # Fechamento e cancelamento (porte de ComandaService.fechar / cancelar)
    # ------------------------------------------------------------------

    def fechar(
        self, comanda_id: int, pin_gerente: str | None = None, *, confirmar: bool = True
    ) -> Comanda:
        """Fecha (quita) a comanda aberta. Exige que ela esteja quitada, a menos
        que um gerente autorize fechar com saldo em aberto (venda fiada, brinde,
        erro de conta)."""
        comanda = self.buscar(comanda_id)
        if comanda.status is StatusComanda.FECHADA:
            raise RegraDeNegocioError(f"A comanda {comanda_id} já está fechada.")
        if comanda.status is StatusComanda.CANCELADA:
            raise RegraDeNegocioError(
                f"A comanda {comanda_id} foi cancelada e não pode ser fechada."
            )
        # Fechar sem receber é a mesma classe de risco que cancelar (§3.7):
        # dinheiro que deveria entrar na gaveta simplesmente some do fechamento
        # do caixa sem deixar rastro. PagamentoService.registrar chama este
        # método sem PIN logo depois de zerar o restante — nesse caso a conta
        # já está paga e não passa por aqui.
        restante = self._restante(comanda_id)
        if restante > ZERO:
            if not pin_gerente:
                raise RegraDeNegocioError(
                    f"A comanda {comanda_id} ainda tem R$ {restante} a receber. "
                    "Registre o pagamento, ou informe o PIN do gerente para fechar mesmo assim."
                )
            self.auth.validar_pin_gerente(pin_gerente)
        else:
            self.auth.usuario_atual()

        comanda.status = StatusComanda.FECHADA
        comanda.fechada_em = datetime.now()
        comanda.preparo = self._situacao_ao_pagar(comanda.id)
        self.uow.comandas.salvar(comanda)

        # A baixa de estoque que o Java fazia aqui entra só na V2 (§5 do backlog).

        if confirmar:
            self.uow.commit()
        return comanda

    def _situacao_ao_pagar(self, comanda_id: int) -> SituacaoPreparo:
        """`EM_PREPARO` se algum item não cancelado é da chapa; senão `SEM_PREPARO`."""
        for item in self.uow.itens.listar_por_comanda(comanda_id):
            if not item.cancelado and item.produto.tipo_atendimento is TipoAtendimento.PREPARO_LOCAL:
                return SituacaoPreparo.EM_PREPARO
        return SituacaoPreparo.SEM_PREPARO

    def _exigir_que_o_total_cubra_o_pago(self, item: ItemComanda, unidades: int | None = None) -> None:
        """Recusa tirar da conta o que faria o total ficar abaixo do já recebido.

        `unidades` é quantas unidades do item saem (todas, se omitido).

        Com a conta aberta durante o recebimento (não há mais "conferência"
        travando os itens), o cliente pode ter pago parte e o operador cancelar
        um item depois: o total cairia abaixo do que já entrou na gaveta, e o
        dinheiro a mais ficaria sem destino. A saída é estornar antes.
        """
        pago = ZERO
        for pagamento in self.uow.pagamentos.listar_por_comanda(item.comanda_id):
            pago += dinheiro(pagamento.valor)
        if pago <= ZERO:
            return
        saem = item.quantidade if unidades is None else unidades
        retirado = dinheiro(item.preco_unit_congelado * saem)
        for filho in self._adicionais_do_item(item):
            por_unidade = filho.quantidade // item.quantidade if item.quantidade else 0
            retirado = dinheiro(retirado + filho.preco_unit_congelado * por_unidade * saem)
        total = self.calcular_total_a_pagar(item.comanda_id)
        if dinheiro(total - retirado) < dinheiro(pago):
            raise RegraDeNegocioError(
                f"A comanda {item.comanda_id} já recebeu R$ {pago}: tirar este item "
                "deixaria o total abaixo do que o cliente já pagou."
            )

    def _adicionais_do_item(self, item: ItemComanda) -> list[ItemComanda]:
        """Os adicionais ainda de pé pendurados em `item` (vazio para item comum)."""
        return [
            filho
            for filho in self.uow.itens.listar_por_comanda(item.comanda_id)
            if filho.item_pai_id == item.id and not filho.cancelado
        ]

    def _restante(self, comanda_id: int) -> Decimal:
        total = self.calcular_total_a_pagar(comanda_id)
        pago = ZERO
        for pagamento in self.uow.pagamentos.listar_por_comanda(comanda_id):
            pago += dinheiro(pagamento.valor)
        return dinheiro(max(total - dinheiro(pago), ZERO))

    def cancelar(self, comanda_id: int, motivo: str, pin_gerente: str) -> Comanda:
        return self._cancelar(
            comanda_id, motivo, lambda: self.auth.validar_pin_gerente(pin_gerente)
        )

    def cancelar_autorizado(
        self, comanda_id: int, motivo: str, autorizado_por: Usuario
    ) -> Comanda:
        """`cancelar` com a autorização feita por fora — ver `cancelar_item_autorizado`."""
        return self._cancelar(comanda_id, motivo, lambda: autorizado_por)

    def _cancelar(
        self, comanda_id: int, motivo: str, autorizar: Callable[[], Usuario]
    ) -> Comanda:
        comanda = self.buscar(comanda_id)
        if comanda.status is StatusComanda.CANCELADA:
            raise RegraDeNegocioError(f"A comanda {comanda_id} já está cancelada.")
        if comanda.status is not StatusComanda.ABERTA:
            raise RegraDeNegocioError(
                f"A comanda {comanda_id} não está aberta (está {comanda.status.value}). "
                "Só é possível cancelar comanda aberta."
            )

        motivo_limpo = self._exigir_motivo(motivo)

        # DIVERGÊNCIA do Java: lá dava para cancelar uma comanda já paga, e o
        # dinheiro recebido ficava preso num registro cancelado, sem estorno.
        # Aqui o pagamento tem que ser resolvido antes.
        if self.uow.pagamentos.listar_por_comanda(comanda_id):
            raise RegraDeNegocioError(
                f"A comanda {comanda_id} já tem pagamento registrado e não pode ser cancelada. "
                "Faça o estorno do pagamento antes."
            )

        gerente = autorizar()
        agora = datetime.now()

        for item in self.uow.itens.listar_por_comanda(comanda_id):
            if not item.cancelado:
                item.cancelado = True
                item.cancelado_em = agora
                item.motivo_cancelamento = motivo_limpo
                item.cancelado_por_id = gerente.id
                self.uow.itens.salvar(item)

        comanda.status = StatusComanda.CANCELADA
        comanda.cancelada_em = agora
        comanda.motivo_cancelamento = motivo_limpo
        comanda.cancelado_por_id = gerente.id
        self.uow.comandas.salvar(comanda)

        self.uow.commit()
        return comanda

    # ------------------------------------------------------------------
    # Apoio
    # ------------------------------------------------------------------

    def _buscar_item(self, item_id: int) -> ItemComanda:
        item = self.uow.itens.buscar_por_id(item_id)
        if item is None:
            raise RecursoNaoEncontradoError(f"Item de comanda não encontrado (código {item_id}).")
        return item

    @staticmethod
    def _exigir_aberta(comanda: Comanda, acao: str) -> None:
        if comanda.status is StatusComanda.ABERTA:
            return
        situacao = {
            StatusComanda.FECHADA: "já foi fechada",
            StatusComanda.CANCELADA: "foi cancelada",
        }[comanda.status]
        raise RegraDeNegocioError(f"A comanda {comanda.id} {situacao} e não permite {acao}.")

    @staticmethod
    def _exigir_motivo(motivo: str) -> str:
        limpo = motivo.strip() if isinstance(motivo, str) else ""
        if not limpo:
            raise RegraDeNegocioError("Informe o motivo do cancelamento.")
        return limpo

    @staticmethod
    def _limpar_texto(texto: str | None) -> str | None:
        if not isinstance(texto, str):
            return None
        return texto.strip() or None


