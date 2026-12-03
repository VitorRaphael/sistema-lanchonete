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

