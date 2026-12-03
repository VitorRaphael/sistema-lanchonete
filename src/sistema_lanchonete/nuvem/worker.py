"""A thread que espelha para a nuvem, e as três coisas que ela nunca faz.

**1. Nunca atrasa uma venda.** Roda numa thread própria, com `Session` própria
— o mesmo desenho da Fase 1 e pela mesma razão: `Session` do SQLAlchemy não é
thread-safe, e a do PDV pertence à thread do Qt. Reaproveitá-la daria corrupção
de estado do mapper sob duas gravações ao mesmo tempo, que é o defeito que não
aparece na bancada e aparece no sábado à noite. O que faz duas conexões
escreverem no mesmo SQLite sem se atropelarem é o par `journal_mode=WAL` +
`busy_timeout=5000` de `repository/base.py`.

**2. Nunca derruba o PDV.** Nenhuma exceção sai deste módulo: o laço engole
tudo para o `sistema_lanchonete.log`, e `subir()` devolve `None` em vez de levantar. Se o
espelho parar, o pai do Vitor continua vendendo e não fica sabendo — que é o
comportamento certo, porque não há nada que ele possa fazer no balcão sobre um
erro do Firestore.

**3. Nunca segura o fechamento do programa.** `daemon=True` e o encerramento
por `Event`, sem `join()` obrigatório: quando a janela fecha, o processo morre.
Um espelho no meio de um `POST` de 30 segundos não pode virar um `.exe` que
fica no Gerenciador de Tarefas depois de o pai clicar no X.

O ciclo é: varre (enfileira o que terminou) → envia o lote pronto → dorme. As
duas metades são separadas de propósito — a varredura fala com o SQLite e não
com a rede, e o envio fala com a rede com a transação do banco já fechada.
"""

from __future__ import annotations

import os

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sistema_lanchonete.core.resilience import logger_do_app
from sistema_lanchonete.domain.fila_nuvem import TENTATIVAS_ATE_DESISTIR, TipoDeEnvio
from sistema_lanchonete.nuvem.cliente import ClienteDaNuvem, ErroDaNuvem, LeitorDePedidos
from sistema_lanchonete.nuvem.coletor import ColetorDaNuvem
from sistema_lanchonete.nuvem.documentos import id_do_documento
from sistema_lanchonete.nuvem.metricas import PublicadorDeMetricas
from sistema_lanchonete.nuvem.pedidos import ProcessadorDePedidos
from sistema_lanchonete.nuvem.avisos_do_dono import ColetorDeAvisos
from sistema_lanchonete.nuvem.rede_local import PublicadorDaRedeLocal
from sistema_lanchonete.repository.unit_of_work import UnitOfWork

# Intervalo entre ciclos. Minutos, e não segundos: o dashboard do dono é uma
# vista de fim de expediente, não um monitor de cozinha, e cada ciclo custa
# consulta num Celeron que pode estar no meio do almoço.
SEGUNDOS_ENTRE_CICLOS = 120.0

# De quanto em quanto tempo o PDV olha os pedidos do app do dono (quando ligado).
# Mais curto que o ciclo do espelho porque é o dono esperando na tela, e barato: é
# UMA consulta com filtro, que devolve vazio quase sempre.
SEGUNDOS_ENTRE_PEDIDOS = 30.0

# Os Avisos do app do dono (caixa aberto/fechado, sangria, cancelamento) andam
# mais depressa que o espelho das vendas: o dono quer saber da sangria quando
# ela acontece, não dois minutos depois. Uma varredura curta, só de avisos.
SEGUNDOS_ENTRE_AVISOS = 30.0

# Quantos documentos por ciclo. Contém o pico da primeira conexão depois de
# dias offline: as linhas sobem em lotes, ciclo a ciclo, e ninguém percebe.
LOTE = int(os.environ.get("GESTOR_LOTE_DO_ESPELHO", "50"))  # a variável é só do ambiente de teste

# O recuo progressivo: 1min, 2min, 4min… até o teto. Sem teto, uma semana
# offline empurraria a próxima tentativa para depois do Natal.
RECUO_INICIAL = timedelta(minutes=1)
RECUO_MAXIMO = timedelta(hours=1)


@dataclass(frozen=True)
class ResultadoDoCiclo:
    """O que um ciclo fez — é o que a suíte inspeciona e o que vai para o log."""

    enfileirados: int = 0
    enviados: int = 0
    falhas: int = 0
    metricas: int = 0


class EspelhoDaNuvem:
    """Um ciclo do espelho, sem thread nenhuma — a parte testável.

    Existe separada do `WorkerDaNuvem` porque tudo que decide alguma coisa
    (o que sobe, em que ordem, o que acontece quando falha) tem que ser
    exercitável sem `sleep`, sem thread e sem relógio de parede.
    """

    def __init__(
        self,
        uow: UnitOfWork,
        cliente: ClienteDaNuvem,
        restaurante_id: str,
        url_da_rede: Callable[[], str | None] = lambda: None,
    ) -> None:
        self._uow = uow
        self._cliente = cliente
        self._restaurante = restaurante_id
        self._coletor = ColetorDaNuvem(uow)
        self._metricas = PublicadorDeMetricas(uow, cliente, restaurante_id)
        self._rede_local = PublicadorDaRedeLocal(uow, cliente, restaurante_id, url_da_rede)
        self._avisos = ColetorDeAvisos(uow, self._diferenca_do_turno)

    def _diferenca_do_turno(self, caixa_id: int):
        # Import tardio: `CaixaService` puxa o resto dos services, e o espelho
        # sem avisos não precisa deles para subir.
        from sistema_lanchonete.services.auth_service import AuthService
        from sistema_lanchonete.services.caixa_service import CaixaService

        return CaixaService(self._uow, AuthService(self._uow)).resumo(caixa_id).diferenca_total

    def ciclo_dos_avisos(self, agora: datetime | None = None, lote: int = LOTE) -> int:
        """Só os avisos (e a chave do dono): varre e envia. Devolve quantos subiram. Nunca levanta.

        A chave da rede local vai neste ciclo curto: ela só sobe quando o IP ou o
        token mudam, e o dono não pode ficar dois minutos sem caixa depois de o
        roteador trocar o IP da máquina.
        """
        agora = agora or datetime.now()
        publicados = self._rede_local.publicar(agora)
        try:
            self._avisos.varrer(agora)
        except Exception:  # noqa: BLE001
            logger_do_app().exception("A varredura dos avisos falhou")
            self._uow.rollback()
            return 0
        enviados, _ = self._enviar_lote(agora, lote)
        return enviados + publicados

    def ciclo(self, agora: datetime | None = None, lote: int = LOTE) -> ResultadoDoCiclo:
        agora = agora or datetime.now()
        enfileirados = self._coletor.varrer(agora=agora)
        try:
            enfileirados += self._avisos.varrer(agora)
        except Exception:  # noqa: BLE001 — aviso quebrado não segura as vendas
            logger_do_app().exception("A varredura dos avisos falhou")
            self._uow.rollback()
        enviados, falhas = self._enviar_lote(agora, lote)
        return ResultadoDoCiclo(
            enfileirados=enfileirados,
            enviados=enviados,
            falhas=falhas,
            metricas=self._publicar_metricas(agora) + self._rede_local.publicar(agora),
        )

    def _publicar_metricas(self, agora: datetime) -> int:
        """Os agregados do app do dono. Falha aqui não derruba o ciclo das vendas."""
        try:
            return self._metricas.publicar(agora)
        except Exception:  # noqa: BLE001
            logger_do_app().exception("Métricas do dia não foram calculadas")
            self._uow.rollback()
            return 0

    def _enviar_lote(self, agora: datetime, lote: int) -> tuple[int, int]:
        prontos = self._uow.fila_nuvem.listar_prontos(agora, limite=lote)
        enviados = falhas = 0
        for item in prontos:
            if self._enviar(item, agora):
                enviados += 1
            else:
                falhas += 1
        if prontos:
            # Um commit para o lote inteiro: gravar linha a linha custaria um
            # `fsync` por documento num Celeron, e o estado intermediário não
            # interessa a ninguém — se o processo morrer no meio, o que não
            # subiu continua pendente, que é exatamente o correto.
            self._uow.commit()
        return enviados, falhas

    def _enviar(self, item, agora: datetime) -> bool:
        """Um documento. Devolve se subiu; **nunca** levanta."""
        colecao = f"restaurantes/{self._restaurante}/{TipoDeEnvio.COLECAO[item.tipo]}"
        try:
            self._cliente.enviar(
                colecao, id_do_documento(item.tipo, item.entidade_id), json.loads(item.documento)
            )
        except ErroDaNuvem as erro:
            self._marcar_falha(item, erro, agora)
            return False
        except Exception as erro:  # noqa: BLE001
            # Um cliente que levanta outra coisa é defeito dele, e a camada de
            # cima não pode pagar por isso: vira falha temporária, vai para o
            # log com rastro, e o espelho segue vivo.
            logger_do_app().exception("Erro inesperado ao enviar %s para a nuvem", item.tipo)
            self._marcar_falha(item, ErroDaNuvem(str(erro)), agora)
            return False

        item.enviado_em = agora
        item.ultimo_erro = None
        item.proxima_tentativa_em = None
        return True

    def _marcar_falha(self, item, erro: ErroDaNuvem, agora: datetime) -> None:
        item.tentativas += 1
        item.ultimo_erro = str(erro)[:400]
        if erro.permanente:
            # Não adianta recuar contra um documento que o Firestore recusa por
            # formato. Vai direto para o teto de tentativas, onde fica pendente
            # e contável (`contar_desistidas`), esperando alguém consertar a
            # causa e chamar `reabilitar_desistidas`.
            item.tentativas = TENTATIVAS_ATE_DESISTIR
            item.proxima_tentativa_em = None
            return
        item.proxima_tentativa_em = agora + _recuo(item.tentativas)

    def podar(self) -> int:
        removidos = self._uow.fila_nuvem.podar_enviados()
        if removidos:
            self._uow.commit()
        return removidos


def _recuo(tentativas: int) -> timedelta:
    """1min, 2min, 4min… com teto de uma hora."""
    espera = RECUO_INICIAL * (2 ** max(0, tentativas - 1))
    return min(espera, RECUO_MAXIMO)


class WorkerDaNuvem:
    """O `EspelhoDaNuvem` dentro de uma thread daemon, do boot ao fechamento."""

    def __init__(
        self,
        cliente: ClienteDaNuvem,
        restaurante_id: str,
        intervalo: float = SEGUNDOS_ENTRE_CICLOS,
        abrir_uow: Callable[[], UnitOfWork] = UnitOfWork,
        leitor_de_pedidos: LeitorDePedidos | None = None,
        intervalo_dos_pedidos: float = SEGUNDOS_ENTRE_PEDIDOS,
        url_da_rede: Callable[[], str | None] = lambda: None,
    ) -> None:
        self._url_da_rede = url_da_rede
        self._cliente = cliente
        self._leitor = leitor_de_pedidos
        self._intervalo_dos_pedidos = intervalo_dos_pedidos
        self._abrir_uow = abrir_uow
        self._restaurante = restaurante_id
        self._intervalo = intervalo
        self._parar = threading.Event()
        self._thread = threading.Thread(
            target=self._rodar, name="espelho-da-nuvem", daemon=True
        )
        self.ciclos = 0

    def iniciar(self) -> None:
        self._thread.start()

    def encerrar(self, segundos: float = 3.0) -> None:
        """Pede parada e espera um pouco. O PDV não chama isto — ele só morre."""
        self._parar.set()
        self._thread.join(timeout=segundos)

    @property
    def vivo(self) -> bool:
        return self._thread.is_alive()

    def _rodar(self) -> None:
        # A `Session` nasce **dentro** da thread, e não no `__init__`: criada
        # fora, ela pertenceria a quem construiu o worker (a thread do Qt) e a
        # decisão 1 da Fase 1 estaria quebrada de novo, em silêncio. É por isso
        # que o que se injeta é a FÁBRICA de `UnitOfWork`, e não um pronto —
        # a suíte troca o banco sem poder trocar a thread que o abre.
        with self._abrir_uow() as uow:
            espelho = EspelhoDaNuvem(uow, self._cliente, self._restaurante, self._url_da_rede)
            # Sem leitor (o padrão) não existe processador: a nuvem segue só de saída.
            processador = (
                ProcessadorDePedidos(uow, self._leitor, self._restaurante)
                if self._leitor is not None
                else None
            )
            proximo_espelho = 0.0
            while not self._parar.is_set():
                if time.monotonic() >= proximo_espelho:
                    self._ciclo_do_espelho(espelho, uow)
                    proximo_espelho = time.monotonic() + self._intervalo
                else:
                    self._ciclo_dos_avisos(espelho, uow)
                if processador is not None and self._ciclo_dos_pedidos(processador):
                    # Uma quitação mudou o saldo: o espelho republica o consumo AGORA,
                    # na mesma volta. Deixar para a próxima (depois da espera de 30 s)
                    # faria o dono ver o saldo velho meio minuto depois de quitar.
                    self._ciclo_do_espelho(espelho, uow)
                    proximo_espelho = time.monotonic() + self._intervalo
                self.ciclos += 1
                espera = min(self._intervalo, SEGUNDOS_ENTRE_AVISOS)
                if processador is not None:
                    espera = min(espera, self._intervalo_dos_pedidos)
                self._parar.wait(espera)

    def _ciclo_do_espelho(self, espelho: EspelhoDaNuvem, uow: UnitOfWork) -> None:
        try:
            resultado = espelho.ciclo()
            if resultado.enviados or resultado.falhas:
                logger_do_app().info(
                    "Espelho da nuvem: %s enviados, %s falhas, %s novos na fila",
                    resultado.enviados,
                    resultado.falhas,
                    resultado.enfileirados,
                )
            espelho.podar()
        except Exception:  # noqa: BLE001
            # Aqui é o fim da linha: o que escapar daqui mataria a
            # thread e o espelho pararia calado até o próximo boot.
            logger_do_app().exception("Ciclo do espelho da nuvem falhou")
            uow.rollback()

    def _ciclo_dos_avisos(self, espelho: EspelhoDaNuvem, uow: UnitOfWork) -> None:
        try:
            espelho.ciclo_dos_avisos()
        except Exception:  # noqa: BLE001 — cinto: `ciclo_dos_avisos` já promete não levantar
            logger_do_app().exception("Ciclo dos avisos falhou")
            uow.rollback()

    def _ciclo_dos_pedidos(self, processador: ProcessadorDePedidos) -> bool:
        """Roda os pedidos do app. Devolve se alguma quitação foi aplicada."""
        try:
            resultado = processador.ciclo()
        except Exception:  # noqa: BLE001 — o processador já promete não levantar; cinto
            logger_do_app().exception("Ciclo dos pedidos do app falhou")
            return False
        if resultado.aplicados or resultado.recusados:
            logger_do_app().info(
                "Pedidos do app: %s aplicados, %s recusados", resultado.aplicados, resultado.recusados
            )
        return resultado.aplicados > 0


def subir(
    cliente: ClienteDaNuvem | None,
    restaurante_id: str | None,
    intervalo: float = SEGUNDOS_ENTRE_CICLOS,
    abrir_uow: Callable[[], UnitOfWork] = UnitOfWork,
    leitor_de_pedidos: LeitorDePedidos | None = None,
    intervalo_dos_pedidos: float = SEGUNDOS_ENTRE_PEDIDOS,
    url_da_rede: Callable[[], str | None] = lambda: None,
) -> WorkerDaNuvem | None:
    """Sobe o espelho, ou devolve `None` sem reclamar. **Nunca levanta.**

    `cliente` ou `restaurante_id` ausentes é o caso normal de hoje, e não um
    erro: a nuvem ainda não está configurada, o PDV abre igual, e a fila
    continua sendo preenchida pela varredura do próximo boot que tiver nuvem —
    nada se perde no intervalo, porque o que enfileira olha o banco, e não um
    evento que passou.
    """
    if cliente is None or not restaurante_id:
        return None
    try:
        worker = WorkerDaNuvem(
            cliente,
            restaurante_id,
            intervalo,
            abrir_uow,
            leitor_de_pedidos,
            intervalo_dos_pedidos,
            url_da_rede,
        )
        worker.iniciar()
    except Exception:  # noqa: BLE001
        logger_do_app().exception(
            "O espelho da nuvem não subiu. O PDV continua funcionando normalmente."
        )
        return None
    logger_do_app().info("Espelho da nuvem no ar (restaurante %s)", restaurante_id)
    return worker
