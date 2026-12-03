"""Traduz o erro do Núcleo para o corpo `{erro, mensagem, codigo}` do contrato.

O `codigo` é o **nome da classe da exceção**, e isso é um pedido do contrato com
uma razão prática: o app decide comportamento sem ler português. Um
`RegraDeNegocioError` com "Não há caixa aberto" e outro com "produto arquivado"
chegam com o mesmo `codigo` e mensagens diferentes — o app mostra a mensagem, o
`codigo` só lhe diz se é para tratar ou para desistir.

Nenhuma rota escreve status na mão: ela levanta a exceção que o service já
levantava para a tela, e o mapa abaixo decide o número. É o que mantém a regra
de negócio num lugar só — se amanhã `lancar_item` passar a recusar mais uma
coisa, o app recebe o 409 novo sem ninguém tocar aqui.

**O 500 nunca conta o que houve.** O detalhe vai inteiro para o `sistema_lanchonete.log`
(o mesmo do escudo, `Mitigação de Falhas.md` §1.1) e o corpo leva uma frase
genérica: um traceback na tela do celular do garçom não ajuda ninguém e vaza
caminho de arquivo para quem estiver na mesma Wi-Fi.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from sistema_lanchonete.core.resilience import logger_do_app
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    SistemaLanchoneteError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)

# A tabela de status do contrato. A ordem importa: `TurnoAnteriorPendenteError`
# é subclasse de `RegraDeNegocioError`, e a busca vai da classe mais específica
# para a mais genérica pelo MRO da exceção (ver `_status_de`), não por esta
# ordem — mas manter o mais específico em cima deixa a tabela legível.
STATUS_POR_ERRO: tuple[tuple[type[SistemaLanchoneteError], int], ...] = (
    (NaoAutorizadoError, 401),
    (AcessoNegadoError, 403),
    (RecursoNaoEncontradoError, 404),
    (RegraDeNegocioError, 409),
)

MENSAGEM_DE_ERRO_INTERNO = (
    "O sistema do caixa encontrou um erro inesperado. Avise o balcão."
)


def _status_de(erro: SistemaLanchoneteError) -> int:
    """O status da exceção, procurando pelo MRO dela — subclasse herda o status.

    `TurnoAnteriorPendenteError` não precisa de linha própria na tabela: ela é
    um `RegraDeNegocioError` e sai como 409, que é o certo. Se um dia alguém
    criar uma exceção nova sem pensar no HTTP, ela cai no 409 do pai em vez de
    virar 500 — "o Núcleo recusou por regra" é a leitura correta por padrão.
    """
    for classe, status in STATUS_POR_ERRO:
        if isinstance(erro, classe):
            return status
    return 409


def corpo(erro: str, mensagem: str, codigo: str) -> dict[str, str]:
    return {"erro": erro, "mensagem": mensagem, "codigo": codigo}


def registrar_tratadores(app: FastAPI) -> None:
    """Pendura no app os três tratadores: negócio, corpo malformado e o resto."""

    @app.exception_handler(SistemaLanchoneteError)
    async def _erro_de_negocio(requisicao: Request, erro: SistemaLanchoneteError) -> JSONResponse:
        status = _status_de(erro)
        # A recusa fica no log com rota e motivo (nunca o token, que vai no
        # cabeçalho): sem esta linha, um pedido do tablet recusado com 409 não
        # deixava rastro nenhum no PDV, e "não chegou" não tinha como ser lido.
        logger_do_app().warning(
            "API recusou %s %s com %d (%s): %s",
            requisicao.method,
            requisicao.url.path,
            status,
            type(erro).__name__,
            erro,
        )
        return JSONResponse(
            status_code=status,
            content=corpo(
                erro=type(erro).__name__,
                mensagem=str(erro),
                codigo=type(erro).__name__,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def _corpo_malformado(_: Request, erro: RequestValidationError) -> JSONResponse:
        # 422 e não 400: é o número que o contrato publicou. A mensagem do
        # pydantic fica de fora do corpo de propósito — ela vem em inglês e
        # cheia de caminho interno; o app que enviou corpo errado tem um bug,
        # e o lugar de depurá-lo é o log, não a tela do garçom.
        logger_do_app().warning("Requisição malformada do app: %s", erro.errors())
        return JSONResponse(
            status_code=422,
            content=corpo(
                erro="RequisicaoInvalida",
                mensagem="O aplicativo enviou um pedido em formato inválido.",
                codigo="RequisicaoInvalida",
            ),
        )

    @app.exception_handler(Exception)
    async def _erro_inesperado(_: Request, erro: Exception) -> JSONResponse:
        logger_do_app().exception("Erro inesperado no servidor da rede local", exc_info=erro)
        return JSONResponse(
            status_code=500,
            content=corpo(
                erro="ErroInterno",
                mensagem=MENSAGEM_DE_ERRO_INTERNO,
                codigo="ErroInterno",
            ),
        )
