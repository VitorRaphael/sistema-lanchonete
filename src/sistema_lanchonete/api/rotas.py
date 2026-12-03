"""As rotas da rede local: a saúde e as do totem.

Nenhuma delas tem regra de negócio dentro. Elas fazem três coisas: conferir o
token, traduzir JSON em chamada de service e traduzir o resultado em JSON. Toda
recusa ("sem caixa aberto", "produto arquivado", "comanda fechada") continua
saindo dos mesmos services que a tela do PDV usa, e vira status HTTP no
`api/erros.py`. É o que garante que o celular e o balcão nunca discordem sobre
o que pode ser vendido.

O que **não** está aqui, de propósito (ver o fim do contrato): pagamento,
fechamento de conta, cancelamento de item, caixa e relatórios. Tudo que pede
olho humano e senha de gerente continua só no PDV.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse

from sistema_lanchonete.api import schemas
from sistema_lanchonete.api.avisos import avisar_sem_quebrar
from sistema_lanchonete.api.contexto import ContextoDaRequisicao
from sistema_lanchonete.services.comanda_service import AdicionalParaLancar, ItemParaLancar
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.impressao_service import ResultadoImpressao
from sistema_lanchonete.services.pareamento_service import Papel

# O header do contrato. O app o manda em toda chamada protegida.
HEADER_DO_TOKEN = "X-Token-Atendente"

roteador = APIRouter(prefix="/api/v1")


def contexto_da(request: Request) -> Iterator[ContextoDaRequisicao]:
    """Abre o contexto desta requisição e o fecha quando a resposta sai.

    Dependência **síncrona** (e não middleware `async`), de propósito: o
    FastAPI roda dependência e rota síncronas na MESMA thread do pool, então a
    `Session` nasce, trabalha e morre num lugar só. Aberta no laço de eventos e
    usada na thread do pool, ela atravessaria fronteira de thread a cada
    chamada — que é exatamente o defeito que este pacote existe para evitar.

    A fábrica vem de `app.state` e não de uma global: é ela que a suíte troca
    pela versão amarrada ao banco em memória.
    """
    with request.app.state.abrir_contexto() as contexto:
        yield contexto


def exigir_papel(*permitidos: Papel) -> Callable[..., ContextoDaRequisicao]:
    """Dependência que confere o token e restringe a rota aos papéis permitidos.

    401 se o token não existe ou não confere com nenhum papel; 403
    (`AcessoNegadoError`) se o papel do token não está em `permitidos`.
    """
    conjunto = frozenset(permitidos)

    def _dependencia(
        request: Request,
        x_token_atendente: str | None = Header(default=None),
        contexto: ContextoDaRequisicao = Depends(contexto_da),
    ) -> ContextoDaRequisicao:
        papel = contexto.pareamento.papel_do_token(x_token_atendente)
        if papel is None:
            raise NaoAutorizadoError(
                "Este aparelho não está pareado com o caixa. Leia o QR de pareamento."
            )
        if papel not in conjunto:
            raise AcessoNegadoError("Este aparelho não tem permissão para esta operação.")
        # A rota que trata o dono diferente (pedido como "Caixa", consumo
        # dele sem assinatura) lê daqui. `request.state` e não um campo do
        # contexto: o contexto é o mesmo para qualquer papel.
        request.state.papel = papel
        return contexto

    _dependencia.papeis_permitidos = conjunto  # type: ignore[attr-defined]
    return _dependencia


exigir_totem = exigir_papel(Papel.TOTEM)


@roteador.get("/saude", response_model=schemas.Saude)
def saude(contexto: ContextoDaRequisicao = Depends(contexto_da)) -> schemas.Saude:
    """Ping. **Fora da regra do token**, e é a única — o app precisa poder
    perguntar "é aqui?" antes de ter qualquer segredo para mandar."""
    return schemas.Saude(
        loja=contexto.loja.dados_da_loja().nome,
        pareado=contexto.pareamento.existe_token(),
        caixa_aberto=contexto.uow.caixas.buscar_aberto() is not None,
    )


def _item_do_totem(item: schemas.ItemDoTotem) -> ItemParaLancar:
    return ItemParaLancar(
        produto_id=item.produto_id,
        quantidade=item.quantidade,
        observacao=item.observacao,
        adicionais=tuple(
            AdicionalParaLancar(produto_id=a.produto_id, quantidade=a.quantidade)
            for a in item.adicionais
        ),
    )


def _versao_da_foto(imagem_path: str | None) -> str | None:
    """A versão da foto de um produto, ou `None` se ele não tem foto em disco.

    É o nome do arquivo (cada foto nova ganha nome novo no PDV), mais `-g`
    quando já existe a versão grande. Não lê o arquivo: a vitrine monta isto
    para o cardápio inteiro a cada abertura do totem.
    """
    from sistema_lanchonete.services.imagem_service import resolver_foto_da_vitrine

    resolvida = resolver_foto_da_vitrine(imagem_path)
    return None if resolvida is None else resolvida[1]


@roteador.get("/totem/vitrine", response_model=schemas.VitrineTotem)
def vitrine_do_totem(
    contexto: ContextoDaRequisicao = Depends(exigir_totem),
) -> schemas.VitrineTotem:
    """O cardápio arrumado para o cliente: seções, adicionais, combos, complementos e sugestões."""
    from sistema_lanchonete.services.vitrine_service import VitrineService

    vitrine = VitrineService(contexto.uow).montar()
    return schemas.VitrineTotem(
        secoes=[
            schemas.SecaoDaVitrine(
                id=secao.id,
                nome=secao.nome,
                filtros=[
                    schemas.FiltroDaVitrine(id=f.id, nome=f.nome, produto_ids=list(f.produto_ids))
                    for f in secao.filtros
                ],
                produto_ids=list(secao.produto_ids),
            )
            for secao in vitrine.secoes
        ],
        produtos=[
            schemas.ProdutoDaVitrine(
                id=item.produto.id,
                nome=item.produto.nome,
                preco=schemas.reais(item.produto.preco),
                descricao=item.produto.descricao,
                is_combo=item.produto.is_combo,
                foto=_versao_da_foto(item.produto.imagem_path),
                adicionais=list(item.adicionais),
                combos=[
                    schemas.ComboOferecido(
                        produto_id=oferta.produto_id,
                        economia=None if oferta.economia is None else schemas.reais(oferta.economia),
                    )
                    for oferta in item.combos
                ],
                complemento_id=item.complemento_id,
            )
            for item in vitrine.produtos
        ],
        complementos=[
            schemas.ComplementoDaVitrine(
                id=complemento.id,
                titulo=complemento.titulo,
                caixas=[
                    schemas.CaixaDoComplemento(
                        titulo=caixa.titulo, tipo=caixa.tipo, produto_ids=list(caixa.produto_ids)
                    )
                    for caixa in complemento.caixas
                ],
            )
            for complemento in vitrine.complementos
        ],
        sugestoes=(
            None
            if vitrine.sugestoes is None
            else schemas.SugestoesDaVitrine(
                secao_id=vitrine.sugestoes.secao_id,
                produto_ids=list(vitrine.sugestoes.produto_ids),
            )
        ),
    )


@roteador.get("/totem/fotos/{produto_id}")
def foto_do_totem(
    produto_id: int,
    if_none_match: str | None = Header(default=None),
    contexto: ContextoDaRequisicao = Depends(exigir_totem),
) -> Response:
    """O JPEG de um produto vendável, com `ETag` para o tablet guardar em cache."""
    from sistema_lanchonete.services.imagem_service import resolver_foto_da_vitrine

    produto = next(
        (p for p in contexto.cardapio.listar_produtos_para_lancamento() if p.id == produto_id),
        None,
    )
    resolvida = None if produto is None else resolver_foto_da_vitrine(produto.imagem_path)
    if resolvida is None:
        raise RecursoNaoEncontradoError("Foto não encontrada.")
    caminho, versao = resolvida
    etag = f'"{versao}"'
    if if_none_match is not None and if_none_match.strip() == etag:
        return Response(status_code=304, headers={"ETag": etag})
    try:
        conteudo = caminho.read_bytes()
    except OSError as exc:
        raise RecursoNaoEncontradoError("Foto não encontrada.") from exc
    return Response(content=conteudo, media_type="image/jpeg", headers={"ETag": etag})


@roteador.post("/totem/previa", response_model=schemas.PreviaTotem)
def previa_totem(
    pedido: schemas.PedidoTotemPrevia,
    contexto: ContextoDaRequisicao = Depends(exigir_totem),
) -> schemas.PreviaTotem:
    """Calcula linhas e total do carrinho do totem em Decimal, sem gravar nada."""
    previa = contexto.comandas.previa(
        [
            _item_do_totem(item)
            for item in pedido.itens
        ]
    )
    return schemas.PreviaTotem(
        linhas=[
            schemas.LinhaDaPreviaTotem(
                produto_id=linha.produto_id,
                nome=linha.nome,
                quantidade=linha.quantidade,
                unitario=schemas.reais(linha.unitario),
                subtotal=schemas.reais(linha.subtotal),
                observacao=linha.observacao,
                adicionais=[
                    schemas.LinhaDoAdicionalDaPrevia(
                        produto_id=extra.produto_id,
                        nome=extra.nome,
                        quantidade=extra.quantidade,
                        unitario=schemas.reais(extra.unitario),
                        subtotal=schemas.reais(extra.subtotal),
                    )
                    for extra in linha.adicionais
                ],
            )
            for linha in previa.linhas
        ],
        total=schemas.reais(previa.total),
    )


@roteador.post("/totem/pedidos", response_model=schemas.PedidoTotemAceito, status_code=201)
def criar_pedido_totem(
    pedido: schemas.PedidoTotem,
    request: Request,
    response: Response,
    contexto: ContextoDaRequisicao = Depends(exigir_totem),
) -> schemas.PedidoTotemAceito:
    """Cria pedido do totem (Modo A): comanda nova, número por turno, idempotência e via do cliente."""
    _assumir_operador_do_turno(contexto)

    criado = contexto.comandas.criar_pedido_totem(
        [
            _item_do_totem(item)
            for item in pedido.itens
        ],
        pedido.chave,
        nome_cliente=pedido.nome_cliente,
        tipo_consumo=pedido.tipo_consumo,
    )
    comanda = criado.comanda
    total = contexto.comandas.calcular_total(comanda.id)

    if criado.ja_existia:
        response.status_code = 200
        return schemas.PedidoTotemAceito(
            comanda_id=comanda.id,
            numero=comanda.numero_totem or f"T-{comanda.id:03d}",
            total=schemas.reais(total),
            impressao=schemas.ResultadoDaImpressao(sucesso=True),
        )

    impressao = _imprimir_sem_levantar(
        contexto,
        lambda: [contexto.impressao.imprimir_via_do_cliente(comanda.id)],
        "O pedido foi registrado, mas a via do cliente não saiu. Anote seu número na tela.",
        "Falha ao imprimir via do cliente do totem",
    )
    avisar_sem_quebrar(request.app.state.avisar_pedido, comanda.id)
    response.status_code = 201
    return schemas.PedidoTotemAceito(
        comanda_id=comanda.id,
        numero=comanda.numero_totem or f"T-{comanda.id:03d}",
        total=schemas.reais(total),
        impressao=impressao,
    )


_TOTEM_SAIR_MAX_TENTATIVAS = 5
_TOTEM_SAIR_BLOQUEIO_SEGUNDOS = 300.0


@roteador.post("/totem/sair", status_code=204)
def sair_totem(
    pedido: schemas.SaidaTotem,
    request: Request,
    contexto: ContextoDaRequisicao = Depends(exigir_totem),
) -> Response:
    """Confere senha Operacional ou Master (nível >= 2) para liberar a saída do modo totem.

    Após 5 senhas erradas seguidas, bloqueia por 5 minutos em memória (429),
    mesmo que a senha correta seja enviada durante o bloqueio.
    """
    relogio = getattr(request.app.state, "relogio_totem_sair", time.monotonic)
    agora = float(relogio())
    bloqueado_ate = getattr(request.app.state, "totem_sair_bloqueado_ate", None)
    if bloqueado_ate is not None:
        if agora < bloqueado_ate:
            return JSONResponse(
                status_code=429,
                content={
                    "codigo": "MUITAS_TENTATIVAS",
                    "mensagem": "Muitas tentativas. Aguarde 5 minutos.",
                },
            )
        request.app.state.totem_sair_bloqueado_ate = None
        request.app.state.totem_sair_tentativas = 0

    if not contexto.auth.validar_pin_nivel(pedido.senha, nivel_minimo=2):
        tentativas = int(getattr(request.app.state, "totem_sair_tentativas", 0)) + 1
        request.app.state.totem_sair_tentativas = tentativas
        if tentativas >= _TOTEM_SAIR_MAX_TENTATIVAS:
            request.app.state.totem_sair_bloqueado_ate = agora + _TOTEM_SAIR_BLOQUEIO_SEGUNDOS
        raise NaoAutorizadoError("Senha inválida.")

    request.app.state.totem_sair_tentativas = 0
    request.app.state.totem_sair_bloqueado_ate = None
    return Response(status_code=204)


def _assumir_operador_do_turno(contexto: ContextoDaRequisicao) -> None:
    """Põe na sessão quem abriu o caixa — é em nome dele que a venda é gravada.

    Sem caixa aberto, 409 com a mesma frase que a tela do PDV mostra: o garçom
    precisa ler "não há caixa aberto" e ir avisar o balcão, não "erro 500".

    `aberto_por_id` é anulável (turno aberto antes de a coluna existir). Nesse
    caso não há operador para assumir, e recusar é o certo: gravar venda sem
    `usuario_id` é impossível — a coluna é NOT NULL — e inventar um usuário
    qualquer sujaria o relatório do turno.
    """
    caixa = contexto.uow.caixas.buscar_aberto()
    if caixa is None:
        raise RegraDeNegocioError(
            "Não há caixa aberto. Abra o caixa antes de iniciar uma comanda."
        )
    operador = (
        contexto.uow.usuarios.buscar_por_id(caixa.aberto_por_id)
        if caixa.aberto_por_id is not None
        else None
    )
    if operador is None:
        raise RegraDeNegocioError(
            "O turno aberto não tem operador registrado. Feche e reabra o caixa no PDV."
        )
    contexto.auth.assumir_operador_do_turno(operador)


def _imprimir_sem_levantar(
    contexto: ContextoDaRequisicao,
    imprimir: Callable[[], list[ResultadoImpressao]],
    mensagem_da_falha: str,
    registro: str,
) -> schemas.ResultadoDaImpressao:
    """Roda a impressão e relata sem nunca levantar.

    A gravação já está commitada quando isto roda. Qualquer exceção daqui para
    baixo — impressora sumida, driver travado, disco cheio ao guardar na fila —
    viraria um 500 sobre algo que **foi aceito**, e o app repetiria o envio,
    duplicando o pedido do cliente. Por isso o `except` largo: o registro
    técnico vai para o `gestor.log` e o garçom recebe o âmbar.

    `enfileirado` é medido, não adivinhado: conta-se a fila de contingência
    antes e depois. Cresceu, o cupom está guardado e o operador reimprime pelo
    PDV; não cresceu com falha, nem para a fila deu (categoria sem impressora
    configurada, por exemplo) e a mensagem do Núcleo diz qual é o caso.
    """
    from sistema_lanchonete.core.resilience import logger_do_app

    try:
        fila_antes = len(contexto.impressao.listar_fila())
        resultados = imprimir()
    except Exception:  # noqa: BLE001 — ver a docstring: a gravação já foi decidida
        logger_do_app().exception(registro)
        return schemas.ResultadoDaImpressao(
            sucesso=False,
            enfileirado=False,
            mensagem=mensagem_da_falha,
        )

    falhas = [resultado for resultado in resultados if not resultado.sucesso]
    if not falhas:
        return schemas.ResultadoDaImpressao(sucesso=True)

    enfileirado = len(contexto.impressao.listar_fila()) > fila_antes
    return schemas.ResultadoDaImpressao(
        sucesso=False,
        enfileirado=enfileirado,
        mensagem=" ".join(falha.erro for falha in falhas if falha.erro) or None,
    )
