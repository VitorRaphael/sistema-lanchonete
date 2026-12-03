"""Recebimento da conta e a dívida de consumo interno dos funcionários.

Porte de PagamentoService.java e QuitacaoConsumoService.java (§3.7 e §3.8). No
Java eram dois services; aqui viraram um só porque a dívida de consumo interno
não é uma entidade própria — ela É a soma dos pagamentos na forma
CONSUMO_INTERNO. Separá-los criaria um service cujo único trabalho seria ler a
tabela do outro.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import uuid
from datetime import datetime
from decimal import ROUND_UP, Decimal

from sqlalchemy.exc import IntegrityError

from sistema_lanchonete.domain.chave_idempotencia import ChaveIdempotencia
from sistema_lanchonete.domain.consumo_sessao_assinatura import ConsumoSessaoAssinatura
from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda
from sistema_lanchonete.domain.funcionario import Funcionario
from sistema_lanchonete.domain.pagamento import Pagamento
from sistema_lanchonete.domain.quitacao_consumo import QuitacaoConsumo
from sistema_lanchonete.domain.usuario import Usuario
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.assinatura import ler_assinatura
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.dinheiro import CENTAVOS, ZERO, dinheiro
from sistema_lanchonete.services.exceptions import RegraDeNegocioError
from sistema_lanchonete.services.funcionario_service import FuncionarioService
from sistema_lanchonete.services.transacao import transacional


@dataclass(frozen=True)
class ResumoPagamento:
    """O que a tela de pagamento mostra depois de receber um valor."""

    comanda_id: int
    total_conta: Decimal
    total_pago: Decimal
    restante: Decimal
    troco: Decimal | None
    comanda_fechada: bool
    pagamento_id: int | None = None
    ja_existia: bool = False


@dataclass(frozen=True)
class LinhaDaConta:
    """Uma linha da lista de consumo na tela de pagamento (§9.25)."""

    quantidade: int
    descricao: str
    valor: Decimal
    # O produto da linha: o app do atendente casa com a foto do cardápio.
    produto_id: int = 0


@dataclass(frozen=True)
class ContaParaPagamento:
    """O instantâneo que a tela "Receber Pagamento" mostra (§9.25).

    Imutável e montado de uma vez, pela lição do §9.4: a tela redesenha a cada
    pagamento parcial e a cada troca de forma, e todo commit expira as
    instâncias do SQLAlchemy — ler a comanda na hora de pintar levaria a tela
    ao banco a cada repintura.
    """

    comanda_id: int
    mesa_numero: int | None
    atendente_nome: str | None
    itens: list[LinhaDaConta]
    subtotal: Decimal
    total: Decimal
    total_pago: Decimal
    restante: Decimal

    @property
    def origem(self) -> str:
        """"Mesa 12" ou "Balcão" — como a tela e o cupom chamam a conta."""
        return "Balcão" if self.mesa_numero is None else f"Mesa {self.mesa_numero}"

    def por_pessoa(self, pessoas: int) -> Decimal:
        """O "Por pessoa (N)" do rodapé da lista — só conta de dividir.

        Arredonda para cima nos centavos: com R$ 10,00 entre 3, três vezes
        R$ 3,33 deixam um centavo na mesa. O programa prefere a conta que
        FECHA — quem paga por último não fica devendo um centavo ao caixa.
        """
        if pessoas <= 1:
            return self.total
        return dinheiro((self.total / pessoas).quantize(CENTAVOS, rounding=ROUND_UP))


@dataclass(frozen=True)
class SaldoDevedor:
    """Uma linha da lista de funcionários que devem consumo interno."""

    funcionario_id: int
    nome: str
    saldo: Decimal


@dataclass(frozen=True)
class ExtratoConsumo:
    """Extrato completo de um funcionário: o que consumiu e o que já pagou."""

    funcionario_id: int
    nome: str
    saldo: Decimal
    consumos: list[Pagamento]
    quitacoes: list[QuitacaoConsumo]


@dataclass(frozen=True)
class ItemDaRetirada:
    """Uma linha da discriminação no modal de detalhes da retirada."""

    quantidade: int
    descricao: str
    preco_unitario: Decimal
    preco_total: Decimal


@dataclass(frozen=True)
class SessaoDeRetirada:
    """Uma retirada de consumo interno: o pagamento, os itens e a assinatura.

    `traco_json` é `None` nos consumos lançados antes da assinatura existir
    (autorizados por PIN). `ativa` é a retirada ainda não baixada.
    """

    pagamento_id: int
    id_sessao: str | None
    data_hora: datetime
    funcionario_nome: str
    valor: Decimal
    itens: list[ItemDaRetirada]
    traco_json: str | None
    ativa: bool

    @property
    def identificador(self) -> str:
        """O "#XXXX" do cartão: o começo do UUID, ou o nº do pagamento nos antigos."""
        if self.id_sessao:
            return self.id_sessao[:4].upper()
        return f"{self.pagamento_id:04d}"

    @property
    def quantidade_itens(self) -> int:
        return sum(item.quantidade for item in self.itens)


@dataclass(frozen=True)
class ResultadoDaQuitacao:
    """O que uma baixa de consumo fez: quanto abateu, o saldo que ficou e o registro."""

    valor: Decimal
    saldo_depois: Decimal
    quitacao_id: int


@transacional
class PagamentoService:
    """Pagamento parcial/múltiplo, troco e quitação de consumo interno (§3.7, §3.8)."""

    def __init__(
        self,
        uow: UnitOfWork,
        auth: AuthService,
        comandas: ComandaService,
        funcionarios: FuncionarioService,
    ) -> None:
        self.uow = uow
        self.auth = auth
        self.comandas = comandas
        self.funcionarios = funcionarios
        # Entre o §9.25 e o §9.26 este service recebia também um `CaixaService`,
        # pelo repasse de comissão, que saía da gaveta. A comissão saiu com a
        # taxa de serviço (§9.26): receber pagamento não mexe mais em movimento
        # de caixa nenhum.

    # ------------------------------------------------------------------
    # Recebimento (porte de PagamentoService.registrar)
    # ------------------------------------------------------------------

    def registrar(
        self,
        comanda_id: int,
        forma: FormaPagamento,
        valor_recebido: Decimal,
        funcionario_consumo_id: int | None = None,
        traco_assinatura: str | None = None,
        chave_idempotencia: str | None = None,
        lancado_pelo_dono: bool = False,
    ) -> ResumoPagamento:
        """Lança um pagamento na comanda e fecha a conta se ela ficar quitada.

        Consumo interno exige `traco_assinatura` — o JSON do traço do
        colaborador (`services/assinatura.py`). É ela, e não mais o PIN do
        gerente, que prova quem pegou; o pagamento e a assinatura entram no
        mesmo commit.

        **Consumo do próprio dono** (cargo `Dono`, 2026-11-25): só quem lança
        é o app do dono (`lancado_pelo_dono`), sem assinatura, e o pagamento
        nasce quitado — baixa o estoque e aparece no relatório de consumo, mas
        não vira dívida (o dono não deve a si mesmo).

        Quando `chave_idempotencia` é informada, pagamento, fechamento da
        comanda e registro da chave entram num único `commit()`. Reenvio com a
        mesma chave devolve o resumo do pagamento já gravado (`ja_existia=True`).
        """
        # DIVERGÊNCIA do Java: lá o endpoint aceitava pagamento sem sessão. Num
        # caixa físico, todo dinheiro recebido tem que ter um responsável.
        self.auth.usuario_atual()

        if chave_idempotencia is not None:
            existente = self.uow.idempotencia.buscar_por_chave(chave_idempotencia)
            if existente is not None:
                return self._resumo_da_chave_existente(existente, comanda_id)

        comanda = self.comandas.buscar(comanda_id)
        if comanda.status is not StatusComanda.ABERTA:
            situacao = (
                "já foi fechada" if comanda.status is StatusComanda.FECHADA else "foi cancelada"
            )
            raise RegraDeNegocioError(
                f"A comanda {comanda_id} {situacao} e não aceita mais pagamento."
            )

        if not isinstance(forma, FormaPagamento):
            raise RegraDeNegocioError(
                "Selecione a forma de pagamento: dinheiro, crédito, débito, PIX ou consumo interno."
            )

        recebido = self._valor_monetario(valor_recebido, "valor do pagamento")
        if recebido <= ZERO:
            raise RegraDeNegocioError("O valor do pagamento deve ser maior que zero.")

        consumidor = None
        assinatura = None
        consumo_do_dono = False
        if forma is FormaPagamento.CONSUMO_INTERNO:
            consumidor = self._consumidor(funcionario_consumo_id)
            consumo_do_dono = self.funcionarios.eh_o_dono(consumidor)
            if consumo_do_dono and not lancado_pelo_dono:
                raise RegraDeNegocioError("Este consumo só pode ser lançado pelo app do dono.")
            if not consumo_do_dono:
                assinatura = ler_assinatura(traco_assinatura)

        total_conta = self.comandas.calcular_total_a_pagar(comanda_id)
        if total_conta <= ZERO:
            raise RegraDeNegocioError(
                f"A comanda {comanda_id} não tem nenhum item lançado. "
                "Lance os itens antes de receber o pagamento."
            )

        restante = dinheiro(total_conta - self.calcular_total_pago(comanda_id))
        if restante <= ZERO:
            raise RegraDeNegocioError(f"A comanda {comanda_id} já está quitada.")

        if recebido > restante:
            if forma is not FormaPagamento.DINHEIRO:
                raise RegraDeNegocioError(
                    f"O valor de R$ {recebido} passa do que falta receber (R$ {restante}). "
                    "Só pagamento em dinheiro gera troco."
                )
            # Só o que faltava entra na conta; o excedente sai da gaveta como
            # troco e não pode ser contado como venda.
            valor_lancado = restante
            troco = dinheiro(recebido - restante)
        else:
            valor_lancado = recebido
            troco = None

        pagamento = Pagamento(
            comanda_id=comanda.id,
            forma=forma,
            valor=valor_lancado,
            troco=troco,
            valor_quitado=valor_lancado if consumo_do_dono else ZERO,
            registrado_em=datetime.now(),
            funcionario_consumo_id=None if consumidor is None else consumidor.id,
        )
        self.uow.pagamentos.salvar(pagamento)

        if consumidor is not None and not consumo_do_dono:
            # `Funcionario.saldo_devedor` é cache: a verdade é a soma dos
            # pagamentos (calcular_saldo_devedor). Ele existe para a lista de
            # funcionários não varrer a tabela de pagamentos linha a linha.
            consumidor.saldo_devedor = dinheiro(
                dinheiro(consumidor.saldo_devedor) + valor_lancado
            )
            self.uow.funcionarios.salvar(consumidor)
            self.uow.assinaturas_consumo.salvar(
                ConsumoSessaoAssinatura(
                    id_funcionario=consumidor.id,
                    id_sessao=str(uuid.uuid4()),
                    data_hora=pagamento.registrado_em,
                    valor_total_sessao=valor_lancado,
                    traco_json=assinatura.para_json(),
                    id_pagamento=pagamento.id,
                )
            )

        total_pago = self.calcular_total_pago(comanda_id)
        restante_final = dinheiro(total_conta - total_pago)
        comanda_fechada = restante_final <= ZERO
        try:
            if comanda_fechada:
                # Sem commit interno: pagamento, fechamento e chave entram no mesmo commit.
                self.comandas.fechar(comanda_id, confirmar=False)

            if chave_idempotencia is not None:
                self.uow.idempotencia.salvar(
                    ChaveIdempotencia(
                        chave=chave_idempotencia,
                        escopo="PAGAMENTO",
                        comanda_id=comanda.id,
                        pagamento_id=pagamento.id,
                        criada_em=datetime.now(),
                    )
                )

            self.uow.commit()
        except IntegrityError:
            self.uow.rollback()
            if chave_idempotencia is not None:
                existente = self.uow.idempotencia.buscar_por_chave(chave_idempotencia)
                if existente is not None:
                    return self._resumo_da_chave_existente(existente, comanda_id)
            raise

        return ResumoPagamento(
            comanda_id=comanda.id,
            total_conta=total_conta,
            total_pago=total_pago,
            restante=restante_final,
            troco=troco,
            comanda_fechada=comanda_fechada,
            pagamento_id=pagamento.id,
            ja_existia=False,
        )

    def _resumo_da_chave_existente(
        self, registro: ChaveIdempotencia, comanda_id: int
    ) -> ResumoPagamento:
        if registro.escopo != "PAGAMENTO" or registro.comanda_id != comanda_id:
            raise RegraDeNegocioError("Esta chave já foi usada em outra operação.")
        comanda = self.comandas.buscar(registro.comanda_id)
        total_conta = self.comandas.calcular_total_a_pagar(comanda.id)
        total_pago = self.calcular_total_pago(comanda.id)
        restante = dinheiro(max(total_conta - total_pago, ZERO))
        troco: Decimal | None = None
        if registro.pagamento_id is not None:
            pagamento = self.uow.pagamentos.buscar_por_id(registro.pagamento_id)
            if pagamento is not None and pagamento.troco is not None:
                troco = dinheiro(pagamento.troco)
        return ResumoPagamento(
            comanda_id=comanda.id,
            total_conta=total_conta,
            total_pago=total_pago,
            restante=restante,
            troco=troco,
            comanda_fechada=comanda.status is StatusComanda.FECHADA,
            pagamento_id=registro.pagamento_id,
            ja_existia=True,
        )

    # ------------------------------------------------------------------
    # A conta na tela de pagamento (§9.25)
    # ------------------------------------------------------------------

    def conta_para_pagamento(self, comanda_id: int) -> ContaParaPagamento:
        """O instantâneo completo da conta, para a tela "Receber Pagamento".

        Uma chamada por recarga da tela: itens, totais e o que já foi pago. Não
        grava nada.
        """
        comanda = self.comandas.buscar(comanda_id)
        itens = [
            LinhaDaConta(
                quantidade=item.quantidade,
                descricao=item.produto.nome,
                valor=dinheiro(dinheiro(item.preco_unit_congelado) * item.quantidade),
                produto_id=item.produto_id,
            )
            for item in self.uow.itens.listar_por_comanda(comanda_id)
            if not item.cancelado
        ]
        subtotal = self.comandas.calcular_total(comanda_id)
        total = self.comandas.calcular_total_a_pagar(comanda_id)
        pago = self.calcular_total_pago(comanda_id)
        return ContaParaPagamento(
            comanda_id=comanda.id,
            mesa_numero=comanda.mesa.numero if comanda.mesa else None,
            atendente_nome=comanda.atendente.nome if comanda.atendente else None,
            itens=itens,
            subtotal=subtotal,
            total=total,
            total_pago=pago,
            restante=dinheiro(max(total - pago, ZERO)),
        )

    # ------------------------------------------------------------------
    # Consultas da comanda
    # ------------------------------------------------------------------

    def listar_por_comanda(self, comanda_id: int) -> list[Pagamento]:
        self.comandas.buscar(comanda_id)
        return self.uow.pagamentos.listar_por_comanda(comanda_id)

    def calcular_total_pago(self, comanda_id: int) -> Decimal:
        self.comandas.buscar(comanda_id)
        total = ZERO
        for pagamento in self.uow.pagamentos.listar_por_comanda(comanda_id):
            total += dinheiro(pagamento.valor)
        return dinheiro(total)

    def calcular_restante(self, comanda_id: int) -> Decimal:
        restante = self.comandas.calcular_total_a_pagar(comanda_id) - self.calcular_total_pago(comanda_id)
        # Nunca negativo: se um item for cancelado depois da conta já paga, a
        # tela precisa dizer "nada a receber", não mostrar um valor negativo.
        return dinheiro(max(restante, ZERO))

    # ------------------------------------------------------------------
    # Consumo interno e quitação (porte de QuitacaoConsumoService.java)
    # ------------------------------------------------------------------

    def calcular_saldo_devedor(self, funcionario_id: int) -> Decimal:
        """Fonte da verdade da dívida: o que foi consumido menos o que já foi quitado."""
        self.auth.exigir_gerente()  # §3.1/§3.8: dívida de um funcionário não é leitura livre
        self.funcionarios.buscar(funcionario_id)
        return self._somar_pendente(
            self.uow.pagamentos.listar_consumos_do_funcionario(funcionario_id)
        )

    def listar_funcionarios_com_saldo(self) -> list[SaldoDevedor]:
        self.auth.exigir_gerente()  # §3.1/§3.8
        # DIVERGÊNCIA do Java: lá a lista saía de `listarAtivos`, então desativar
        # um funcionário fazia a dívida dele sumir da tela sem ter sido paga.
        # Aqui aparece quem deve, ativo ou não.
        saldos: list[SaldoDevedor] = []
        for funcionario in self.uow.funcionarios.listar_todos():
            saldo = self._somar_pendente(
                self.uow.pagamentos.listar_consumos_do_funcionario(funcionario.id)
            )
            if saldo > ZERO:
                saldos.append(SaldoDevedor(funcionario.id, funcionario.nome, saldo))
        saldos.sort(key=lambda linha: linha.nome)
        return saldos

    def listar_consumos(self, funcionario_id: int) -> ExtratoConsumo:
        self.auth.exigir_gerente()  # §3.1/§3.8
        funcionario = self.funcionarios.buscar(funcionario_id)
        consumos = self.uow.pagamentos.listar_consumos_do_funcionario(funcionario_id)
        return ExtratoConsumo(
            funcionario_id=funcionario.id,
            nome=funcionario.nome,
            saldo=self._somar_pendente(consumos),
            consumos=consumos,
            quitacoes=self.uow.quitacoes.listar_por_funcionario(funcionario_id),
        )

    def sessoes_de_retirada(self, funcionario_id: int) -> list[SessaoDeRetirada]:
        """As retiradas do funcionário, da mais nova para a mais antiga.

        Ativas e já baixadas juntas: a tela separa pelo `ativa`. Montadas de
        uma vez (lição do §9.4), para a tela não voltar ao banco ao repintar.
        """
        self.auth.exigir_gerente()  # §3.1/§3.8
        funcionario = self.funcionarios.buscar(funcionario_id)
        sessoes = []
        for consumo in self.uow.pagamentos.listar_consumos_do_funcionario(funcionario_id):
            assinatura = consumo.assinatura
            itens = [
                ItemDaRetirada(
                    quantidade=item.quantidade,
                    descricao=item.produto.nome,
                    preco_unitario=dinheiro(item.preco_unit_congelado),
                    preco_total=dinheiro(dinheiro(item.preco_unit_congelado) * item.quantidade),
                )
                for item in self.uow.itens.listar_por_comanda(consumo.comanda_id)
                if not item.cancelado
            ]
            sessoes.append(
                SessaoDeRetirada(
                    pagamento_id=consumo.id,
                    id_sessao=None if assinatura is None else assinatura.id_sessao,
                    data_hora=consumo.registrado_em,
                    funcionario_nome=funcionario.nome,
                    valor=dinheiro(consumo.valor),
                    itens=itens,
                    traco_json=None if assinatura is None else assinatura.traco_json,
                    ativa=self._pendente(consumo) > ZERO,
                )
            )
        sessoes.reverse()
        return sessoes

    def dar_baixa_no_consumo(self, funcionario_id: int, pin_gerente: str) -> None:
        """Baixa TUDO que o funcionário tem em aberto, numa transação só.

        As retiradas não são apagadas: viram histórico pelo `valor_quitado`,
        com itens e assinatura intactos, e a baixa fica num `QuitacaoConsumo`
        com o gerente que autorizou.
        """
        self.auth.exigir_gerente()
        saldo = self._somar_pendente(
            self.uow.pagamentos.listar_consumos_do_funcionario(funcionario_id)
        )
        self.quitar(funcionario_id, saldo, pin_gerente)

    def quitar(self, funcionario_id: int, valor: Decimal, pin_gerente: str) -> Decimal:
        """Abate a dívida do mais antigo para o mais novo e devolve o saldo que sobrou."""
        self.funcionarios.buscar(funcionario_id)
        gerente = self.auth.validar_pin_gerente(pin_gerente)
        return self._baixar(funcionario_id, valor, gerente).saldo_depois

    def quitar_autorizado(
        self,
        funcionario_id: int,
        valor: Decimal | None,
        autorizado_por: Usuario,
        confirmar: bool = True,
    ) -> ResultadoDaQuitacao:
        """A mesma baixa, sem PIN: a autorização veio de fora.

        Existe para o pedido de quitação que o dono faz pelo app (`nuvem/pedidos.py`):
        quem autoriza ali é o login dele na nuvem, e o PDV só aplica. `valor=None`
        é "quitar o total", e o total é o saldo **da hora de aplicar**, dentro da
        mesma transação — o saldo que o dono viu na tela pode já ter mudado.

        `confirmar=False` deixa o `commit` para quem chamou. O processador de
        pedidos precisa gravar o registro do pedido NA MESMA transação da baixa: se
        o PDV caísse entre dois commits, a quitação ficaria aplicada sem o pedido
        registrado, e o ciclo seguinte a aplicaria de novo.
        """
        return self._baixar(funcionario_id, valor, autorizado_por, confirmar)

    def _baixar(
        self,
        funcionario_id: int,
        valor: Decimal | None,
        gerente: Usuario,
        confirmar: bool = True,
    ) -> ResultadoDaQuitacao:
        funcionario = self.funcionarios.buscar(funcionario_id)

        # A ordem das recusas é a de sempre (valor, depois saldo): as telas e os
        # testes conhecem essas mensagens, e `valor=None` (o total) pula a primeira.
        montante = None if valor is None else self._valor_monetario(valor, "valor da quitação")
        if montante is not None and montante <= ZERO:
            raise RegraDeNegocioError("O valor a quitar deve ser maior que zero.")

        consumos = self.uow.pagamentos.listar_consumos_do_funcionario(funcionario_id)
        saldo_devedor = self._somar_pendente(consumos)
        if saldo_devedor <= ZERO:
            raise RegraDeNegocioError(f"{funcionario.nome} não tem consumo em aberto para dar baixa.")
        if montante is None:
            montante = saldo_devedor
        if montante > saldo_devedor:
            raise RegraDeNegocioError(
                f"O valor a quitar (R$ {montante}) passa do consumo em aberto de R$ {saldo_devedor}."
            )

        # FIFO (§3.8): o consumo mais antigo é abatido primeiro, para o extrato
        # ser lido de cima para baixo como uma fila de dívida sendo paga.
        a_aplicar = montante
        for consumo in consumos:
            if a_aplicar <= ZERO:
                break
            pendente = self._pendente(consumo)
            if pendente <= ZERO:
                continue
            aplicado = min(pendente, a_aplicar)
            consumo.valor_quitado = dinheiro(dinheiro(consumo.valor_quitado) + aplicado)
            self.uow.pagamentos.salvar(consumo)
            a_aplicar = dinheiro(a_aplicar - aplicado)

        quitacao = self.uow.quitacoes.salvar(
            QuitacaoConsumo(
                valor_quitado=montante,
                quitado_em=datetime.now(),
                funcionario_id=funcionario.id,
                autorizado_por_id=gerente.id,
            )
        )

        novo_saldo = self._somar_pendente(
            self.uow.pagamentos.listar_consumos_do_funcionario(funcionario_id)
        )
        funcionario.saldo_devedor = novo_saldo
        self.uow.funcionarios.salvar(funcionario)
        if confirmar:
            self.uow.commit()
        return ResultadoDaQuitacao(montante, novo_saldo, quitacao.id)

    # ------------------------------------------------------------------
    # Apoio
    # ------------------------------------------------------------------

    def _consumidor(self, funcionario_consumo_id: int | None) -> Funcionario:
        """Consumo interno vira dívida de alguém, então precisa de dono (§3.7)."""
        if funcionario_consumo_id is None:
            raise RegraDeNegocioError("Informe qual funcionário está consumindo.")

        funcionario = self.funcionarios.buscar(funcionario_consumo_id)
        if not funcionario.ativo:
            raise RegraDeNegocioError(
                f"O funcionário {funcionario.nome} está desativado e não pode lançar consumo interno."
            )
        return funcionario

    @staticmethod
    def pendente_do_consumo(consumo: Pagamento) -> Decimal:
        """Quanto de UMA retirada ainda não foi quitado. Pública porque o espelho da
        nuvem publica o consumo em aberto e não pode ter a sua própria fórmula."""
        return dinheiro(dinheiro(consumo.valor) - dinheiro(consumo.valor_quitado))

    @staticmethod
    def _pendente(consumo: Pagamento) -> Decimal:
        return PagamentoService.pendente_do_consumo(consumo)

    @classmethod
    def _somar_pendente(cls, consumos: Iterable[Pagamento]) -> Decimal:
        total = ZERO
        for consumo in consumos:
            total += cls._pendente(consumo)
        return dinheiro(total)

    @staticmethod
    def _valor_monetario(valor: Decimal | int | str | None, rotulo: str) -> Decimal:
        if valor is None:
            raise RegraDeNegocioError(f"Informe o {rotulo}.")
        try:
            return dinheiro(valor)
        except ValueError:
            # float não é convertido aqui de propósito: `dinheiro()` levanta
            # TypeError, e passar float é erro de programação da tela, não do
            # operador — tem que estourar no teste, não virar aviso na venda.
            raise RegraDeNegocioError(
                f"{rotulo.capitalize()} inválido. Informe um valor em reais, como 50.00."
            ) from None
