"""A fronteira com o Firebase — uma interface, e nenhum SDK ainda.

Este módulo existe para que o resto da Fase 3 (fila, varredura, worker) fique
pronto, testado e auditável **antes** de existir um projeto no console do
Firebase. Não é adiamento: é a mesma costura de teste que o `ImpressaoService`
tem desde a V1 (`FabricaDeDriverFalso`), e que permite a suíte exercitar falha
de rede, recuo progressivo e reenvio sem tocar em hardware nem em internet.

Quando o `firebase-admin` entrar, ele vira **mais um** `ClienteDaNuvem`, ao
lado dos daqui — nada do worker muda, e os testes seguem rodando sem rede.

**Toda falha vira `ErroDaNuvem`.** O worker não pode conhecer
`google.api_core.exceptions`: a regra que não cai diz que nenhuma falha de rede
pode virar erro de venda, e a maneira de garantir isso é a camada de cima só
saber de uma exceção, que ela sempre trata.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class ErroDaNuvem(Exception):
    """Não deu para enviar. A venda está gravada; o que faltou foi a nuvem.

    `permanente=True` diz que tentar de novo não vai adiantar — documento
    malformado, credencial recusada, regra do Firestore proibindo a escrita. O
    worker usa isso para não queimar ciclo: falha temporária recua e volta,
    permanente vai direto para o teto de tentativas, onde fica **visível e
    pendente**, esperando alguém consertar a causa.
    """

    def __init__(self, mensagem: str, permanente: bool = False) -> None:
        super().__init__(mensagem)
        self.permanente = permanente


class ClienteDaNuvem(Protocol):
    """O único gesto do espelho: gravar um documento numa coleção, por id.

    Não tem `ler`, e a ausência é a decisão: a nuvem não é fonte da verdade e
    não escreve de volta (`docs/nuvem/README`). Um método de leitura aqui
    convidaria, meses depois, alguém a consultar o Firestore no caminho de uma
    operação de caixa — e a regra que não cai cairia.
    """

    def enviar(self, colecao: str, documento_id: str, documento: dict) -> None:
        """Grava (ou sobrescreve) o documento. Levanta `ErroDaNuvem` se não deu."""
        ...


class ClienteDeMemoria:
    """Guarda o que receberia, para a suíte e para o `tools/fumaca_v3.py`.

    Sobrescreve por id, igual ao Firestore, e é isso que torna o teste de
    idempotência honesto: reenviar a mesma venda tem que deixar UM documento.
    """

    def __init__(self) -> None:
        self.documentos: dict[tuple[str, str], dict] = {}
        self.envios: list[tuple[str, str]] = []

    def enviar(self, colecao: str, documento_id: str, documento: dict) -> None:
        self.documentos[(colecao, documento_id)] = documento
        self.envios.append((colecao, documento_id))

    def da_colecao(self, colecao: str) -> list[dict]:
        return [doc for (col, _), doc in self.documentos.items() if col == colecao]


class ClienteQueRecusa:
    """Falha em todo envio — a internet caída do food truck, na bancada.

    `permanente` escolhe qual dos dois caminhos do worker está sendo exercitado:
    o recuo progressivo (temporária) ou a desistência visível (permanente).
    """

    def __init__(self, mensagem: str = "Sem conexão com a nuvem.", permanente: bool = False) -> None:
        self.mensagem = mensagem
        self.permanente = permanente
        self.tentativas: list[tuple[str, str]] = []

    def enviar(self, colecao: str, documento_id: str, documento: dict) -> None:
        self.tentativas.append((colecao, documento_id))
        raise ErroDaNuvem(self.mensagem, permanente=self.permanente)


# ---------------------------------------------------------------------------
# Pedidos do app do dono (V2 Fase 4)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PedidoDaNuvem:
    """Um pedido que o app do dono criou, com os campos já em tipos do Python."""

    id: str
    dados: dict


class LeitorDePedidos(Protocol):
    """A **única** leitura da nuvem que o PDV faz — e por isso ela é separada.

    O `ClienteDaNuvem` não tem `ler` de propósito: um método de leitura ali
    convidaria alguém a consultar o Firestore no caminho de uma operação de caixa.
    Este contrato é só do `ProcessadorDePedidos`, que roda na thread do espelho,
    nunca no caminho da venda, e só olha a coleção `pedidos`.
    """

    def listar_pendentes(self, colecao: str, limite: int = 20) -> list[PedidoDaNuvem]:
        """Os pedidos com `status == "PENDENTE"`, no máximo `limite`."""
        ...

    def responder(self, colecao: str, pedido_id: str, campos: dict) -> None:
        """Grava SÓ estes campos no pedido (os demais — o que o dono mandou — ficam)."""
        ...


class PedidosEmMemoria:
    """O Firestore de mentira dos pedidos, para a suíte e para a bancada.

    `responder` faz o que o `updateMask` faz: mescla campos em vez de substituir.
    """

    def __init__(self) -> None:
        self.pedidos: dict[tuple[str, str], dict] = {}
        self.respostas: list[tuple[str, str, dict]] = []

    def semear(self, colecao: str, pedido_id: str, dados: dict) -> None:
        self.pedidos[(colecao, pedido_id)] = dict(dados)

    def listar_pendentes(self, colecao: str, limite: int = 20) -> list[PedidoDaNuvem]:
        achados = [
            PedidoDaNuvem(pid, dict(dados))
            for (col, pid), dados in sorted(self.pedidos.items())
            if col == colecao and dados.get("status") == "PENDENTE"
        ]
        return achados[:limite]

    def responder(self, colecao: str, pedido_id: str, campos: dict) -> None:
        self.pedidos[(colecao, pedido_id)].update(campos)
        self.respostas.append((colecao, pedido_id, dict(campos)))


class PedidosQueRecusam:
    """A nuvem caída, na bancada: toda leitura e toda resposta falham."""

    def __init__(self, mensagem: str = "Sem conexão com a nuvem.", permanente: bool = False) -> None:
        self.mensagem = mensagem
        self.permanente = permanente

    def listar_pendentes(self, colecao: str, limite: int = 20) -> list[PedidoDaNuvem]:
        raise ErroDaNuvem(self.mensagem, permanente=self.permanente)

    def responder(self, colecao: str, pedido_id: str, campos: dict) -> None:
        raise ErroDaNuvem(self.mensagem, permanente=self.permanente)
