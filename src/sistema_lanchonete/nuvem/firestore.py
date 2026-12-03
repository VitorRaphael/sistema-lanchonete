"""O `ClienteDaNuvem` de verdade: Firestore pela API REST, sem SDK do Google.

## Por que REST, e não `firebase-admin`

O caminho documentado do Google puxa `google-cloud-firestore`, `grpcio` e
`protobuf` — medido em outros projetos, isso é de 40 a 60 MB a mais dentro de um
`.exe` que hoje tem 41,5 MB, mais metadados que o PyInstaller precisa empacotar
à mão para o grpc subir no congelado (o tipo de coisa que passa na bancada e
falha na máquina do pai). O que o espelho faz é UM gesto — gravar um documento
por id —, e esse gesto é um `PATCH` HTTP. A conta ficou: `google-auth` (para
assinar com a service account) e mais nada, com a conversão para o formato de
campos do Firestore escrita aqui embaixo e trancada em teste.

É a mesma decisão do `uvicorn` sem `[standard]` da Fase 1, pela mesma razão.

## O formato de campos

O Firestore REST não recebe JSON solto: cada valor vai etiquetado com o tipo
(`{"stringValue": "38.00"}`), e o documento é `{"fields": {...}}`. É o que
`campo()` faz. Duas armadilhas estão trancadas em teste: `bool` é subclasse de
`int` em Python (testar `int` primeiro gravaria `True` como `1`, e
`cancelado: 1` no dashboard não é o mesmo que `cancelado: true`), e
`integerValue` vai como **texto** no JSON, porque o `int64` do Firestore não
cabe no `number` do JSON — a mesma família de defeito que fez todo dinheiro
daqui sair como `str` (`nuvem/documentos.py`).

## `PATCH` sem `updateMask` é o `set()` do SDK

Substitui o documento inteiro, criando se não existir. É exatamente o que o id
derivado (`venda-17`) pede: reenviar a mesma venda sobrescreve, nunca duplica.

## Toda falha vira `ErroDaNuvem`

A camada de cima (`nuvem/worker.py`) não conhece HTTP nem `google.auth`, e é
isso que garante a regra que não cai. O que separa `permanente` de temporária:
credencial recusada, regra do Firestore proibindo a escrita, projeto que não
existe e documento malformado não melhoram com o tempo — vão para o teto de
tentativas e ficam visíveis na fila (`contar_desistidas`), esperando alguém
consertar a causa. Wi-Fi caída, cota estourada e erro do lado do Google recuam
e voltam.

`google.auth` é importado **tardiamente**, dentro de `abrir()`: a suíte inteira
do espelho roda sem ele instalado, com transporte dublê.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from sistema_lanchonete.core.resilience import logger_do_app
from sistema_lanchonete.nuvem.cliente import ErroDaNuvem, PedidoDaNuvem
from sistema_lanchonete.nuvem.credenciais import ConfiguracaoDaNuvem

URL_BASE = "https://firestore.googleapis.com"

# Escrita no Firestore/Datastore. É o menor escopo que serve, e o único que
# esta service account precisa ter.
ESCOPOS = ("https://www.googleapis.com/auth/datastore",)

# Segundos. Generoso porque a Wi-Fi do food truck é ruim, e curto porque o
# worker dorme 2 minutos entre ciclos de qualquer jeito — travar aqui só
# atrasaria o próprio espelho, nunca uma venda (thread separada).
TIMEOUT = 20.0

# Códigos HTTP que não melhoram com o tempo. 400: documento malformado.
# 401/403: credencial recusada ou regra do Firestore proibindo a escrita.
# 404: projeto ou banco que não existe.
PERMANENTES = frozenset({400, 401, 403, 404})


@dataclass(frozen=True)
class RespostaHTTP:
    status: int
    corpo: str


class CredencialDoGoogle(Protocol):
    """A parte do `google-auth` que o transporte usa — três nomes, e nada mais.

    Escrita aqui para o transporte poder ser exercitado com dublê e para não
    importar `google.auth` neste módulo, que é carregado no boot de toda
    máquina, inclusive as que nunca vão ter nuvem.
    """

    valid: bool

    def apply(self, cabecalhos: dict) -> None: ...

    def refresh(self, pedido: object) -> None: ...


class TransporteHTTP(Protocol):
    """A tomada onde o cliente liga: um `PATCH` com JSON, e nada mais.

    Existe para separar o que é Firestore (o formato do documento, a URL, a
    leitura do erro) do que é rede e credencial — e para a suíte exercitar cada
    código de resposta sem tocar na internet.
    """

    def patch_json(self, url: str, corpo: dict) -> RespostaHTTP: ...

    def post_json(self, url: str, corpo: dict) -> RespostaHTTP: ...


def campo(valor: object) -> dict:
    """Um valor Python → o valor etiquetado do Firestore. Ver o cabeçalho."""
    if valor is None:
        return {"nullValue": None}
    # ANTES de `int`: `bool` é subclasse de `int` em Python.
    if isinstance(valor, bool):
        return {"booleanValue": valor}
    if isinstance(valor, int):
        return {"integerValue": str(valor)}
    if isinstance(valor, float):
        return {"doubleValue": valor}
    if isinstance(valor, str):
        return {"stringValue": valor}
    if isinstance(valor, (list, tuple)):
        return {"arrayValue": {"values": [campo(item) for item in valor]}}
    if isinstance(valor, dict):
        return {"mapValue": {"fields": {str(c): campo(v) for c, v in valor.items()}}}
    raise ErroDaNuvem(
        f"Tipo que o Firestore não recebe: {type(valor).__name__}", permanente=True
    )


def documento_para_firestore(documento: dict) -> dict:
    """`{"total": "38.00"}` → `{"fields": {"total": {"stringValue": "38.00"}}}`."""
    return {"fields": {str(chave): campo(valor) for chave, valor in documento.items()}}


def valor_de_campo(valor: dict) -> object:
    """O inverso de `campo()`: o valor etiquetado do Firestore → um valor Python.

    Só os tipos que um pedido do app usa. `integerValue` volta como `int` (vem
    como texto no JSON) e tipo desconhecido vira `None`: um campo que o PDV não
    entende não pode virar um valor inventado.
    """
    if "stringValue" in valor:
        return valor["stringValue"]
    if "integerValue" in valor:
        return int(valor["integerValue"])
    if "doubleValue" in valor:
        return float(valor["doubleValue"])
    if "booleanValue" in valor:
        return bool(valor["booleanValue"])
    if "timestampValue" in valor:
        return valor["timestampValue"]
    if "arrayValue" in valor:
        return [valor_de_campo(v) for v in valor["arrayValue"].get("values", [])]
    if "mapValue" in valor:
        return {c: valor_de_campo(v) for c, v in valor["mapValue"].get("fields", {}).items()}
    return None


def documento_do_firestore(documento: dict) -> dict:
    """`{"fields": {"a": {"stringValue": "x"}}}` → `{"a": "x"}`."""
    return {c: valor_de_campo(v) for c, v in documento.get("fields", {}).items()}


class ClienteFirestore:
    """Grava documentos por id. É um `ClienteDaNuvem` (`nuvem/cliente.py`).

    Também é o `LeitorDePedidos` — as duas coisas dividem o transporte e a
    credencial, mas são contratos separados: quem só grava não ganha leitura.
    """

    def __init__(
        self, projeto_id: str, transporte: TransporteHTTP, base: str = URL_BASE
    ) -> None:
        self._projeto = projeto_id
        self._transporte = transporte
        self._base = base.rstrip("/")

    def enviar(self, colecao: str, documento_id: str, documento: dict) -> None:
        url = (
            f"{self._base}/v1/projects/{self._projeto}"
            f"/databases/(default)/documents/{colecao}/{documento_id}"
        )
        corpo = documento_para_firestore(documento)
        try:
            resposta = self._transporte.patch_json(url, corpo)
        except ErroDaNuvem:
            raise
        except Exception as erro:  # noqa: BLE001 — transporte quebrado não é venda quebrada
            raise ErroDaNuvem(f"Falha de transporte: {erro}") from erro
        if resposta.status == 200:
            return
        raise ErroDaNuvem(
            f"Firestore recusou ({resposta.status}): {_resumo_do_erro(resposta.corpo)}",
            permanente=resposta.status in PERMANENTES,
        )


    def listar_pendentes(self, colecao: str, limite: int = 20) -> list[PedidoDaNuvem]:
        """`restaurantes/{id}/pedidos` com `status == "PENDENTE"` (uma consulta só)."""
        pai, _, nome = colecao.rpartition("/")
        url = (
            f"{self._base}/v1/projects/{self._projeto}"
            f"/databases/(default)/documents/{pai}:runQuery"
        )
        corpo = {
            "structuredQuery": {
                "from": [{"collectionId": nome}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": "status"},
                        "op": "EQUAL",
                        "value": {"stringValue": "PENDENTE"},
                    }
                },
                "limit": limite,
            }
        }
        resposta = self._chamar(lambda: self._transporte.post_json(url, corpo))
        try:
            itens = json.loads(resposta.corpo)
        except ValueError as erro:
            raise ErroDaNuvem(f"Resposta da consulta não é JSON: {erro}") from erro
        pedidos = []
        for item in itens if isinstance(itens, list) else []:
            documento = item.get("document") if isinstance(item, dict) else None
            if not documento:  # a resposta de "nenhum resultado" traz só `readTime`
                continue
            pedidos.append(
                PedidoDaNuvem(documento["name"].rsplit("/", 1)[1], documento_do_firestore(documento))
            )
        return pedidos

    def responder(self, colecao: str, pedido_id: str, campos: dict) -> None:
        """`PATCH` com máscara: grava só estes campos e preserva o que o dono mandou."""
        mascara = "&".join(
            f"updateMask.fieldPaths={urllib.parse.quote(str(c), safe='')}" for c in campos
        )
        url = (
            f"{self._base}/v1/projects/{self._projeto}"
            f"/databases/(default)/documents/{colecao}/{pedido_id}?{mascara}"
        )
        corpo = documento_para_firestore(campos)
        self._chamar(lambda: self._transporte.patch_json(url, corpo))

    def _chamar(self, pedir) -> RespostaHTTP:
        """O pedido HTTP com a mesma tradução de erros do `enviar`."""
        try:
            resposta = pedir()
        except ErroDaNuvem:
            raise
        except Exception as erro:  # noqa: BLE001 — transporte quebrado não é venda quebrada
            raise ErroDaNuvem(f"Falha de transporte: {erro}") from erro
        if resposta.status == 200:
            return resposta
        raise ErroDaNuvem(
            f"Firestore recusou ({resposta.status}): {_resumo_do_erro(resposta.corpo)}",
            permanente=resposta.status in PERMANENTES,
        )


def _resumo_do_erro(corpo: str) -> str:
    """A frase do Google, quando ela existe — é o que vai para `ultimo_erro`.

    O campo da fila corta em 400 caracteres, e um corpo de erro do Google tem
    bem mais que isso em `details`; a mensagem é a única parte que diz a alguém
    o que consertar.
    """
    try:
        erro = json.loads(corpo).get("error") or {}
        mensagem = erro.get("message")
        if mensagem:
            return str(mensagem)
    except Exception:  # noqa: BLE001 — corpo que não é JSON (proxy, portal de Wi-Fi)
        pass
    return corpo.strip()[:200] or "sem detalhe"


class TransporteDoGoogle:
    """`urllib` + o token da service account, renovado pelo `google-auth`.

    O transporte do `google-auth` seria `google.auth.transport.requests`, que
    traz `requests` + `urllib3` + `certifi` junto. Como o único pedido HTTP que
    o espelho faz cabe em dez linhas de `urllib`, o que entra aqui é um
    `Request` mínimo (`_PedidoUrllib`) que o `google-auth` usa só para trocar a
    chave por um token — e que mantém a conta de dependências em uma.
    """

    def __init__(self, credenciais: CredencialDoGoogle) -> None:
        self._credenciais = credenciais

    def patch_json(self, url: str, corpo: dict) -> RespostaHTTP:
        return self._pedir("PATCH", url, corpo)

    def post_json(self, url: str, corpo: dict) -> RespostaHTTP:
        return self._pedir("POST", url, corpo)

    def _pedir(self, metodo: str, url: str, corpo: dict) -> RespostaHTTP:
        cabecalhos = {"Content-Type": "application/json"}
        try:
            self._renovar()
            self._credenciais.apply(cabecalhos)
        except Exception as erro:  # noqa: BLE001
            raise ErroDaNuvem(
                f"Não consegui autenticar na nuvem: {erro}", permanente=_chave_ruim(erro)
            ) from erro

        pedido = urllib.request.Request(
            url,
            data=json.dumps(corpo).encode("utf-8"),
            headers=cabecalhos,
            method=metodo,
        )
        try:
            with urllib.request.urlopen(pedido, timeout=TIMEOUT) as resposta:
                return RespostaHTTP(resposta.status, resposta.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as erro:
            return RespostaHTTP(erro.code, erro.read().decode("utf-8", "replace"))
        except Exception as erro:  # noqa: BLE001 — URLError, timeout, DNS, SSL
            raise ErroDaNuvem(f"Sem conexão com a nuvem: {erro}") from erro

    def _renovar(self) -> None:
        if self._credenciais.valid:
            return
        self._credenciais.refresh(_PedidoUrllib())


def _chave_ruim(erro: Exception) -> bool:
    """Chave revogada/inválida não melhora com o tempo; rede caída, sim."""
    return type(erro).__name__ == "RefreshError"


class _PedidoUrllib:
    """O mínimo que o `google-auth` chama para trocar a chave por um token.

    A interface é a de `google.auth.transport.Request`: um chamável que devolve
    algo com `status`, `headers` e `data`. Herdar da classe abstrata do Google
    exigiria importá-la aqui em cima, e este módulo é carregado no boot de toda
    máquina, inclusive as que nunca vão ter nuvem.
    """

    def __call__(
        self,
        url: str,
        method: str = "GET",
        body: bytes | str | None = None,
        headers: dict | None = None,
        timeout: float | None = TIMEOUT,
        **_: object,
    ) -> "_RespostaCrua":
        dados = body.encode("utf-8") if isinstance(body, str) else body
        pedido = urllib.request.Request(url, data=dados, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(pedido, timeout=timeout or TIMEOUT) as resposta:
                return _RespostaCrua(resposta.status, dict(resposta.headers), resposta.read())
        except urllib.error.HTTPError as erro:
            return _RespostaCrua(erro.code, dict(erro.headers or {}), erro.read())


@dataclass(frozen=True)
class _RespostaCrua:
    status: int
    headers: dict
    data: bytes


def abrir(configuracao: ConfiguracaoDaNuvem | None) -> ClienteFirestore | None:
    """Monta o cliente, ou devolve `None` sem reclamar. **Nunca levanta.**

    Sem configuração, sem `google-auth` instalado ou com credencial ilegível, o
    resultado é o mesmo de hoje: `subir()` recebe `None`, o espelho não sobe, o
    motivo fica no `sistema_lanchonete.log` e o PDV abre igual.
    """
    if configuracao is None:
        return None
    try:
        from google.oauth2 import service_account

        credenciais = service_account.Credentials.from_service_account_file(
            str(configuracao.arquivo_da_credencial), scopes=list(ESCOPOS)
        )
    except ImportError:
        logger_do_app().error(
            "Espelho da nuvem desligado: o pacote google-auth não está instalado."
        )
        return None
    except Exception:  # noqa: BLE001 — JSON de credencial quebrado, chave inválida
        logger_do_app().exception(
            "Espelho da nuvem desligado: não consegui ler a credencial em %s",
            configuracao.arquivo_da_credencial,
        )
        return None
    return ClienteFirestore(configuracao.projeto_id, TransporteDoGoogle(credenciais))
