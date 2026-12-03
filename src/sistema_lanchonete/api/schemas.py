"""Os corpos que trafegam no contrato v1 — o formato, não a regra.

**Todo dinheiro é `str`.** Não é preciosismo: JSON só tem `number`, que é float,
e `0.1 + 0.2` em float dá `0.30000000000000004`. O app do atendente nunca soma
nada (regra 1 do contrato), e mandar string é o que torna essa regra impossível
de quebrar por acidente — em JavaScript, `"38.00" + "2.00"` não vira 40, vira
uma string esquisita que aparece na primeira tela de teste, em vez de um centavo
errado que aparece seis meses depois no fechamento.

A conversão mora em `_reais`, um lugar só, sobre o `dinheiro()` do Núcleo — o
mesmo arredondamento do resto do sistema (ROUND_HALF_UP, §`services/dinheiro`).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator

from sistema_lanchonete.services.dinheiro import dinheiro

# A versão do contrato, repetida em TODA resposta (inclusive nas de erro? não:
# só nas de sucesso, como o contrato descreve). Se o app receber um número
# maior do que conhece, ele mostra "atualize o aplicativo" em vez de quebrar em
# campo — é o que permite o Núcleo evoluir sem derrubar o celular do garçom no
# meio do sábado.
VERSAO_CONTRATO = 1


def reais(valor: Decimal | int | str) -> str:
    """`Decimal("38")` → `"38.00"`. Sempre duas casas, sempre texto."""
    return f"{dinheiro(valor):.2f}"


class RespostaBase(BaseModel):
    versao_contrato: int = VERSAO_CONTRATO


class Saude(RespostaBase):
    """O ping. Única rota fora do token: o app precisa pingar ANTES de parear."""

    loja: str | None = None
    # Se `False`, o app sabe que qualquer outra rota vai devolver 401 e pode
    # mandar o garçom procurar o QR, em vez de mostrar "erro de autenticação"
    # para quem nunca pareou.
    pareado: bool = False
    caixa_aberto: bool = False


class SubcategoriaDoCardapio(BaseModel):
    id: int
    nome: str


class CategoriaDoCardapio(BaseModel):
    id: int
    nome: str
    subcategorias: list[SubcategoriaDoCardapio] = Field(default_factory=list)


class ProdutoDoCardapio(BaseModel):
    id: int
    nome: str
    preco: str
    descricao: str | None = None
    categoria_id: int
    subcategoria_id: int | None = None
    is_combo: bool = False


class Cardapio(RespostaBase):
    """Só o que é **vendável agora**.

    Quem decide isso é `listar_produtos_para_lancamento()`, a MESMA consulta
    que enche o "Adicionar item" do PDV — categoria ativa, subcategoria ativa,
    produto ativo e não arquivado. Escrever a regra de novo aqui faria o
    cardápio do celular divergir do cardápio da tela na primeira manutenção, e
    o garçom venderia o que acabou.
    """

    categorias: list[CategoriaDoCardapio] = Field(default_factory=list)
    produtos: list[ProdutoDoCardapio] = Field(default_factory=list)


class FotosDoCardapio(RespostaBase):
    """A miniatura (JPEG 120x120, em base64) de cada produto vendável que tem foto.

    Rota separada de `/cardapio` de propósito: a lista de produtos precisa abrir
    rápido no PDV fraco da loja, e as fotos (uns 6 KB cada) podem chegar depois.
    A chave é o id do produto, como texto (JSON só tem chave de texto).
    """

    fotos: dict[str, str] = Field(default_factory=dict)


class MesaDoSalao(BaseModel):
    id: int
    numero: int
    # "LIVRE" ou "OCUPADA" — o `.value` do enum, não o nome do membro em Python.
    status: str
    # A comanda em uso, quando há. É o que o app manda de volta em
    # `POST /pedidos` para acrescentar itens ao que já está na mesa, em vez de
    # abrir uma segunda conta para o mesmo cliente.
    comanda_id: int | None = None
    total: str = "0.00"


class Mesas(RespostaBase):
    mesas: list[MesaDoSalao] = Field(default_factory=list)


class ItemDoPedido(BaseModel):
    produto_id: int
    quantidade: int = Field(ge=1, le=99)
    observacao: str | None = Field(default=None, max_length=200)


class Pedido(BaseModel):
    """O que o garçom mandou da mesa.

    `mesa_id` e `comanda_id` são as duas portas de entrada: mesa, para abrir (ou
    reaproveitar) a conta daquela mesa; comanda, para acrescentar a uma conta
    que o app já conhece. Uma das duas, nunca as duas — quem recusa a
    combinação é a rota, que tem a mensagem em português para devolver.

    Não há senha aqui: o token do aparelho pareado é a autorização (decisão de
    2026-11-03). Um `pin` mandado por app antigo é ignorado, porque o modelo não
    proíbe campo a mais. Quem lançou vem do `funcionario_id` — que o app escolhe
    numa lista e o Núcleo grava por `definir_atendente`.
    """

    mesa_id: int | None = None
    comanda_id: int | None = None
    funcionario_id: int | None = None
    chave: str | None = None
    itens: list[ItemDoPedido] = Field(min_length=1, max_length=50)


class ResultadoDaImpressao(BaseModel):
    """Falha de impressão **não é erro** — ver a regra 2 do contrato.

    A venda já está gravada e o cliente já pediu. Por isso isto é um campo
    dentro do 201, e não um status 5xx: o app pinta em âmbar ("pedido
    registrado, avise a cozinha") e **nunca** oferece "tentar de novo", porque
    reenviar duplicaria o pedido.
    """

    sucesso: bool
    # `True` quando o cupom que não saiu foi parar na fila de contingência do
    # PDV, de onde o operador reimprime. `False` com `sucesso=False` significa
    # que nem para a fila deu (categoria sem impressora configurada, por
    # exemplo) — a `mensagem` diz qual dos dois.
    enfileirado: bool = False
    mensagem: str | None = None


class PedidoAceito(RespostaBase):
    comanda_id: int
    # "MESA" ou "BALCAO", como o PDV chama nas telas.
    origem: str
    itens_lancados: int
    total: str
    impressao: ResultadoDaImpressao


class ItemDaComanda(BaseModel):
    """Uma linha da conta, do jeito que o garçom a vê antes de cancelar.

    `id` é o que a rota de cancelamento recebe. `enviado` diz se a cozinha já
    viu o item — é o que decide se o cancelamento vai gerar cupom lá. Os itens
    cancelados não vêm: a conta que o app mostra é a que o cliente vai pagar.
    """

    id: int
    produto_id: int
    produto: str
    quantidade: int
    observacao: str | None = None
    enviado: bool
    # Preço × quantidade, calculado no Núcleo (regra 1: o app não soma).
    subtotal: str


class ComandaDetalhada(RespostaBase):
    comanda_id: int
    status: str
    # `None` na comanda de balcão.
    mesa_numero: int | None = None
    itens: list[ItemDaComanda]
    total: str


class Cancelamento(BaseModel):
    """O pedido de cancelamento: o motivo e a senha de quem o autoriza.

    A `senha` é a Senha de Login ou a Operacional da loja (a Master também vale,
    porque nível mais alto autentica onde um mais baixo é exigido). É a única
    ação do atendente que pede senha.
    """

    motivo: str = Field(max_length=200)
    senha: str = Field(max_length=32)


class CancelamentoAceito(RespostaBase):
    comanda_id: int
    # O que sobrou a pagar depois do cancelamento (`"0.00"` se foi a conta toda).
    total: str
    # O aviso à produção. Falha aqui NÃO desfaz o cancelamento — ver o contrato.
    impressao: ResultadoDaImpressao


class LinhaDaConta(BaseModel):
    """Uma linha da tela de pagamento: o que a mesa consumiu, já com o valor."""

    produto_id: int
    quantidade: int
    descricao: str
    # Preço × quantidade, do Núcleo.
    valor: str


class ContaParaPagamento(RespostaBase):
    """O instantâneo da tela "Receber pagamento" (o mesmo `ContaParaPagamento` do PDV)."""

    comanda_id: int
    status: str
    mesa_numero: int | None = None
    atendente: str | None = None
    itens: list[LinhaDaConta]
    total: str
    total_pago: str
    # O que falta receber. Vem pronto: o app nunca subtrai.
    restante: str
    # O "Por pessoa (N)" para N = 1..6, nessa ordem (a posição 0 é N=1). Arredonda
    # para cima, como o PDV: com R$ 10,00 entre 3 ninguém fica devendo um centavo.
    por_pessoa: list[str]


class ContaFechada(ContaParaPagamento):
    """A resposta de "Fechar conta": a conta e o aviso da pré-conta.

    `impressao` é `None` quando nada foi ao papel (pedido do totem, ou comanda
    que já foi paga ou cancelada).
    """

    impressao: ResultadoDaImpressao | None = None


class FuncionarioDoConsumo(BaseModel):
    id: int
    nome: str
    # Aditivo (B2.2): o app põe os garçons primeiro em "quem está atendendo".
    # `None` no cadastro antigo sem cargo.
    cargo: str | None = None
    # Aditivo (2026-11-25): `True` só na linha do próprio dono, que só o token do
    # dono recebe. É por ela que o app sabe que este consumo dispensa assinatura.
    eh_dono: bool = False


class FuncionariosDoConsumo(RespostaBase):
    funcionarios: list[FuncionarioDoConsumo]


class Pagamento(BaseModel):
    """Um recebimento. `valor` é texto (regra 1) e aceita vírgula ("44,00")."""

    forma: Literal["DINHEIRO", "PIX", "DEBITO", "CREDITO", "CONSUMO_INTERNO"]
    valor: str
    # Só no consumo interno: quem pegou e o traço da assinatura (o JSON do PDV).
    funcionario_id: int | None = None
    assinatura: str | None = None
    chave: str | None = None


class PagamentoAceito(RespostaBase):
    comanda_id: int
    total_conta: str
    total_pago: str
    restante: str
    # Só em dinheiro acima do que faltava.
    troco: str | None = None
    # `True` = quitou: a mesa está livre e o recibo foi mandado ao papel.
    comanda_fechada: bool
    # O recibo de pagamento. `None` enquanto a conta não quitou (parcial não tem papel).
    impressao: ResultadoDaImpressao | None = None


class AdicionalDoItemTotem(BaseModel):
    """Um adicional pendurado no item; `quantidade` é por unidade do item."""

    produto_id: int
    quantidade: int = Field(default=1, ge=1, le=5)


class ItemDoTotem(BaseModel):
    """Uma linha enviada pelo totem, com os limites do contrato v1."""

    produto_id: int
    quantidade: int = Field(ge=1, le=20)
    observacao: str | None = Field(default=None, max_length=80)
    # Acréscimo de 2026-11-26 (contrato §Vitrine e adicionais). Ausente = [].
    adicionais: list[AdicionalDoItemTotem] = Field(default_factory=list, max_length=6)

    @field_validator("adicionais")
    @classmethod
    def _adicional_sem_repetir(cls, valor: list[AdicionalDoItemTotem]) -> list[AdicionalDoItemTotem]:
        ids = [a.produto_id for a in valor]
        if len(set(ids)) != len(ids):
            raise ValueError("O mesmo adicional veio repetido no item.")
        return valor


class PedidoTotemPrevia(BaseModel):
    itens: list[ItemDoTotem] = Field(min_length=1, max_length=30)


class LinhaDoAdicionalDaPrevia(BaseModel):
    produto_id: int
    nome: str
    # Já é o total: por unidade × quantidade do item.
    quantidade: int
    unitario: str
    subtotal: str


class LinhaDaPreviaTotem(BaseModel):
    produto_id: int
    nome: str
    quantidade: int
    unitario: str
    subtotal: str
    observacao: str | None = None
    adicionais: list[LinhaDoAdicionalDaPrevia] = Field(default_factory=list)


class FiltroDaVitrine(BaseModel):
    id: int
    nome: str
    produto_ids: list[int]


class SecaoDaVitrine(BaseModel):
    id: str
    nome: str
    filtros: list[FiltroDaVitrine] = Field(default_factory=list)
    produto_ids: list[int]


class ComboOferecido(BaseModel):
    produto_id: int
    # Soma avulsa − preço do combo, calculada no Núcleo. `None` = sem economia.
    economia: str | None = None


class ProdutoDaVitrine(BaseModel):
    id: int
    nome: str
    preco: str
    descricao: str | None = None
    is_combo: bool = False
    # A versão da foto (vai no `ETag` de `/totem/fotos/{id}`); `None` = sem foto.
    foto: str | None = None
    adicionais: list[int] = Field(default_factory=list)
    combos: list[ComboOferecido] = Field(default_factory=list)
    # O complemento da folha ("Turbine seu Lanche"); `None` = folha sem caixas.
    complemento_id: int | None = None


class CaixaDoComplemento(BaseModel):
    titulo: str
    # "ADICIONAIS": os do próprio produto (`ProdutoDaVitrine.adicionais`), que
    # viram filhos dele; "PRODUTOS": itens que entram como linha própria.
    tipo: Literal["ADICIONAIS", "PRODUTOS"]
    produto_ids: list[int] = Field(default_factory=list)


class ComplementoDaVitrine(BaseModel):
    id: int
    titulo: str
    caixas: list[CaixaDoComplemento]


class SugestoesDaVitrine(BaseModel):
    secao_id: str
    produto_ids: list[int]


class VitrineTotem(RespostaBase):
    """O cardápio arrumado para o cliente. Contrato: §Vitrine e adicionais."""

    secoes: list[SecaoDaVitrine]
    produtos: list[ProdutoDaVitrine]
    sugestoes: SugestoesDaVitrine | None = None
    complementos: list[ComplementoDaVitrine] = Field(default_factory=list)


class PreviaTotem(RespostaBase):
    linhas: list[LinhaDaPreviaTotem]
    total: str


class OfertaDoTotem(BaseModel):
    regra: str
    titulo: str
    subtitulo: str
    produto_ids: list[int]


class RespostaOfertaTotem(RespostaBase):
    """A oferta do Finalizar. Contrato: §Oferta inteligente do Finalizar."""

    oferta: OfertaDoTotem | None = None


class PedidoTotem(BaseModel):
    chave: str
    itens: list[ItemDoTotem] = Field(min_length=1, max_length=30)
    nome_cliente: str | None = Field(default=None, max_length=40)
    tipo_consumo: Literal["LOCAL", "VIAGEM"] | None = None

    @field_validator("chave")
    @classmethod
    def _chave_deve_ser_uuid4(cls, valor: str) -> str:
        try:
            analisado = uuid.UUID(valor)
        except ValueError as exc:
            raise ValueError("Chave de idempotência deve ser um UUID v4 válido.") from exc
        if analisado.version != 4 or str(analisado) != valor.lower():
            raise ValueError("Chave de idempotência deve ser um UUID v4 válido.")
        return valor.lower()


class PedidoTotemAceito(RespostaBase):
    comanda_id: int
    numero: str
    total: str
    impressao: ResultadoDaImpressao


class SaidaTotem(BaseModel):
    senha: str = Field(max_length=32)


class ComandaDoTotem(BaseModel):
    """Um pedido do totem aguardando pagamento, no painel do app do atendente.

    Temporário (B2.3), até o totem ter API de pagamento própria. `total` é o
    mesmo de `GET /comandas/{id}/pagamento` (texto, do Núcleo); `quantidade_itens`
    são as unidades dos itens não cancelados.
    """

    id: int
    numero: str
    nome_cliente: str | None = None
    total: str
    aberta_em: datetime
    quantidade_itens: int


class ComandasDoTotem(RespostaBase):
    """`GET /totem/comandas`: o mais antigo primeiro; lista vazia quando nada espera."""

    comandas: list[ComandaDoTotem] = Field(default_factory=list)
