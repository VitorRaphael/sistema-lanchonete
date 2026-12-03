"""O que já terminou e ainda não chegou na nuvem (V2 Fase 3).

A regra que não cai do Projeto Turing é "o caixa nunca depende da internet", e
é ela que decide o formato desta tabela. O envio para o Firestore **não** pode
acontecer no caminho da venda: se o `POST` fosse feito dentro de
`PagamentoService.registrar`, um Wi-Fi ruim viraria uma venda que demora, e um
Wi-Fi caído viraria uma venda que falha. Então a venda só grava no SQLite — que
é a fonte da verdade — e uma linha aqui diz que ela ainda precisa subir.

**Guarda o documento já montado**, e não só o id, pelo mesmo motivo da
`fila_impressao_pendente`: o que sobe tem que ser o retrato do que aconteceu.
Remontar a partir da comanda três dias depois pegaria preço novo, item
cancelado depois, nome de atendente trocado — e o dashboard do dono mostraria
um número que nunca existiu no caixa.

**A linha não é apagada quando sobe**: ganha `enviado_em`. É isso que torna o
espelho idempotente sem precisar de transação distribuída — a varredura do
`coletor` só enfileira o par (`tipo`, `entidade_id`) que ainda não está aqui, e
a chave única no banco recusa o duplicado mesmo que duas varreduras corram
juntas. Uma linha apagada voltaria a ser enfileirada na varredura seguinte, para
sempre.

**Não tem `ForeignKey` para `comandas` nem `caixas`**, de propósito, e por duas
razões que se somam: a limpeza de vendas antigas (`repository/limpeza_de_vendas`)
apagaria a linha da fila junto com a venda que ela ainda precisa subir, e o
documento aqui já é autossuficiente — não depende da entidade existir para ser
enviado.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from sistema_lanchonete.repository.base import Base

# Teto de linhas JÁ ENVIADAS que ficam guardadas. Diferente da fila de
# impressão, o teto aqui não descarta trabalho pendente: pendente nunca é
# podado, por mais antigo que seja — uma venda de três semanas atrás que nunca
# subiu ainda é dinheiro que o dono não viu. O que é podado é o rastro do que
# já subiu, e podar é seguro porque o id do documento no Firestore é derivado
# do par (tipo, entidade_id): reenviar a mesma venda sobrescreve ela mesma.
ENVIADOS_GUARDADOS = 500

# Teto de tentativas antes de a linha parar de ser tentada a cada ciclo. Ela
# não é apagada nem marcada como enviada — continua pendente e visível, e o
# `reabilitar_desistidas` a traz de volta quando o dono pedir. Um documento que
# o Firestore recusa por defeito de formato tentaria para sempre sem isto, e
# seria uma linha de ERRO a cada ciclo no `sistema_lanchonete.log` até o arquivo encher.
TENTATIVAS_ATE_DESISTIR = 20


class TipoDeEnvio:
    """Os três espelhos da Fase 3, como texto, e não como `enum` do Python.

    Texto porque esta coluna é chave de idempotência e vira parte do id do
    documento no Firestore: um `enum` renomeado num refactor mudaria o id de
    todas as vendas e duplicaria a coleção inteira do dono. Estes três valores
    são contrato, e mudá-los é migração de dados, não renomeação.
    """

    VENDA = "VENDA"
    TURNO = "TURNO"
    MOVIMENTO = "MOVIMENTO"

    # Os Avisos do app do dono (2026-11-25, `nuvem/avisos_do_dono.py`). Um tipo
    # por fato e não um só "AVISO": o par (tipo, entidade_id) é a chave única
    # da fila, e o caixa 5 tem DOIS avisos (abertura e fechamento). Cabem nos
    # 20 caracteres da coluna.
    AVISO_ABERTURA = "AVISO_ABERTURA"
    AVISO_FECHAMENTO = "AVISO_FECHAMENTO"
    AVISO_MOVIMENTO = "AVISO_MOVIMENTO"
    AVISO_CANCELAMENTO = "AVISO_CANCELAMENTO"
    AVISOS = (AVISO_ABERTURA, AVISO_FECHAMENTO, AVISO_MOVIMENTO, AVISO_CANCELAMENTO)

    TODOS = (VENDA, TURNO, MOVIMENTO, *AVISOS)

    # `restaurantes/{id}/vendas` etc. — ver `docs/nuvem/README.md`.
    COLECAO = {
        VENDA: "vendas",
        TURNO: "turnos",
        MOVIMENTO: "movimentos",
        **{aviso: "avisos" for aviso in AVISOS},
    }


class ItemFilaNuvem(Base):
    __tablename__ = "fila_nuvem_pendente"

    # O par é a identidade do que sobe, e a chave única é o que impede a
    # varredura de enfileirar a mesma venda duas vezes — inclusive se duas
    # varreduras correrem juntas, porque quem recusa é o banco, não um `if`.
    __table_args__ = (
        UniqueConstraint("tipo", "entidade_id", name="uq_fila_nuvem_tipo_entidade"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    tipo: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    entidade_id: Mapped[int] = mapped_column(Integer, nullable=False)

    # O documento serializado como JSON — o mesmo motivo da fila de impressão:
    # o arquivo do banco vai para pendrive e precisa ser legível e inofensivo;
    # pickle executaria código na volta. E, como é texto puro, o worker o envia
    # sem levar o SQLAlchemy para dentro da thread de rede.
    documento: Mapped[str] = mapped_column(Text, nullable=False)

    criado_em: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, nullable=False, index=True
    )

    # Nulo enquanto pendente. É o único campo que diz "já está na nuvem".
    enviado_em: Mapped[datetime | None] = mapped_column(DateTime, index=True)

    tentativas: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Quando a próxima tentativa é permitida — o recuo progressivo. Nulo quer
    # dizer "pode agora". Sem ele, um food truck sem internet o dia inteiro
    # bateria no Firestore a cada ciclo, gastando bateria de CPU num Celeron
    # para receber o mesmo timeout.
    proxima_tentativa_em: Mapped[datetime | None] = mapped_column(DateTime)

    ultimo_erro: Mapped[str | None] = mapped_column(String(400))

    @property
    def pendente(self) -> bool:
        return self.enviado_em is None
