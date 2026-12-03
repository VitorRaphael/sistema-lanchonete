import enum


class PerfilUsuario(enum.Enum):
    """Perfis de quem loga no sistema (§3.1). Funcionário de atendimento
    (garçom, cozinha) não tem perfil nenhum — não loga, ver `Funcionario`."""

    ADMIN = "ADMIN"
    GERENTE = "GERENTE"
    OPERADOR_CAIXA = "OPERADOR_CAIXA"


class StatusComanda(enum.Enum):
    ABERTA = "ABERTA"
    FECHADA = "FECHADA"
    CANCELADA = "CANCELADA"


class TipoAtendimento(enum.Enum):
    """Como o produto chega ao cliente.

    `PRONTO` sai na hora, no balcão (expositor, bebida, doce e o que só é
    aquecido). `PREPARO_LOCAL` é feito na chapa: o pedido que tem um deles
    imprime a comanda de preparo e a senha, e espera ser marcado como entregue.
    """

    PRONTO = "PRONTO"
    PREPARO_LOCAL = "PREPARO_LOCAL"


class SituacaoPreparo(enum.Enum):
    """O eixo da ENTREGA do pedido, independente do eixo do dinheiro (`StatusComanda`).

    Nasce no pagamento: `SEM_PREPARO` quando todo item é `PRONTO` (entregue na
    hora), `EM_PREPARO` quando há pelo menos um item da chapa. "Marcar como
    entregue" leva a `ENTREGUE`, e "Desfazer" traz de volta a `EM_PREPARO` sem
    tocar no dinheiro. Pedido ainda não pago não tem situação (`None`).
    """

    SEM_PREPARO = "SEM_PREPARO"
    EM_PREPARO = "EM_PREPARO"
    ENTREGUE = "ENTREGUE"


class FormaPagamento(enum.Enum):
    CREDITO = "CREDITO"
    DEBITO = "DEBITO"
    DINHEIRO = "DINHEIRO"
    PIX = "PIX"
    CONSUMO_INTERNO = "CONSUMO_INTERNO"


class StatusCaixa(enum.Enum):
    ABERTO = "ABERTO"
    FECHADO = "FECHADO"


class TipoMovimento(enum.Enum):
    SANGRIA = "SANGRIA"
    REFORCO = "REFORCO"
    DESPESA = "DESPESA"
    CONSUMO_FUNCIONARIO = "CONSUMO_FUNCIONARIO"
    # Houve um quinto tipo entre o §9.25 e o §9.26, `COMISSAO`: o repasse da
    # taxa de serviço ao garçom. Saiu junto com a taxa. A coluna é `VARCHAR` sem
    # `CHECK`, então nada no schema guardava a lista — mas uma linha antiga com
    # o texto "COMISSAO" estouraria ao ser lida por este enum, e por isso a
    # migração `c5d9e17a24b8` reescreve essas linhas como `DESPESA` (o dinheiro
    # saiu da gaveta de verdade e não pode sumir do fechamento do turno).


# O cargo do dono da loja (2026-11-25, "Bater pedidos" no app do dono). Fica
# FORA de `CargoFuncionario` de propósito: ninguém escolhe este cargo no modal
# de Funcionários nem pelo app. O Núcleo cria a única pessoa com ele
# (`FuncionarioService.funcionario_do_dono`), e ela fica escondida de toda
# lista — "o dono não aparece para ninguém além dele mesmo" (decisão do Vitor).
CARGO_DONO = "Dono"


class CargoFuncionario(enum.Enum):
    """Opções fixas do seletor "Cargo" em Funcionários (§3.13). Guardado
    como texto (`Funcionario.cargo` é `String`, não `Enum` de banco) para não
    exigir migração de dado histórico — validado em `FuncionarioService`.

    A ORDEM aqui é a ordem em que os cards aparecem na grade do modal de
    cadastro (`ui/widgets/funcionario_dialog.py`), e o texto é o que vai para o
    banco. Renomear um valor é mudança de dado, não de rótulo: quem já estava
    gravado com o texto antigo precisa de migração junto — foi o caso de
    `ATENDENTE` ("Atendente"), que virou `ENTREGADOR` ("Entregador") em
    2026-09-08 a pedido do Vitor, com a migração `a7f3c2e5d918` reescrevendo as
    linhas existentes. "Atendente" não descrevia função nenhuma do food truck:
    todo mundo atende. Quem leva o pedido do delivery, sim.
    """

    GERENTE = "Gerente"
    CAIXA = "Caixa"
    GARCOM = "Garçom"
    COZINHA = "Cozinha"
    ENTREGADOR = "Entregador"


class TipoConexaoImpressora(enum.Enum):
    """Como o cupom chega até a impressora térmica (§3.12).

    Os quatro primeiros são os drivers do python-escpos. ARQUIVO é uma
    DIVERGÊNCIA do Java: grava o cupom num .txt em vez de mandar pra porta,
    e é o que permite testar o fluxo inteiro antes de a impressora física
    chegar no food truck.
    """

    USB = "USB"
    SERIAL = "SERIAL"
    REDE = "REDE"
    WINDOWS = "WINDOWS"
    ARQUIVO = "ARQUIVO"
