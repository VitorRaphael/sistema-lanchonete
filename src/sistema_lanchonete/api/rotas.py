"""As quatro rotas do contrato v1: saúde, cardápio, mesas e pedidos.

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

import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from sistema_lanchonete.api import schemas
from sistema_lanchonete.api.avisos import avisar_sem_quebrar
from sistema_lanchonete.api.contexto import ContextoDaRequisicao
from sistema_lanchonete.domain.chave_idempotencia import ChaveIdempotencia
from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda
from sistema_lanchonete.services.comanda_service import AdicionalParaLancar, ItemParaLancar
from sistema_lanchonete.services.dinheiro import dinheiro
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    AtendenteIndisponivelError,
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


# "Atendente" aqui é quem atende o salão: o garçom e, desde 2026-11-25, o dono
# pelo "Bater pedidos" do app dele (ver o contrato, "Papel dono").
exigir_atendente = exigir_papel(Papel.ATENDENTE, Papel.DONO)
exigir_totem = exigir_papel(Papel.TOTEM)
exigir_atendente_ou_totem = exigir_papel(Papel.ATENDENTE, Papel.TOTEM, Papel.DONO)


def _eh_o_dono(request: Request) -> bool:
    return getattr(request.state, "papel", None) is Papel.DONO


@roteador.get("/saude", response_model=schemas.Saude)
def saude(contexto: ContextoDaRequisicao = Depends(contexto_da)) -> schemas.Saude:
    """Ping. **Fora da regra do token**, e é a única — o app precisa poder
    perguntar "é aqui?" antes de ter qualquer segredo para mandar."""
    return schemas.Saude(
        loja=contexto.loja.dados_da_loja().nome,
        pareado=contexto.pareamento.existe_token(),
        caixa_aberto=contexto.uow.caixas.buscar_aberto() is not None,
    )


@roteador.get("/cardapio", response_model=schemas.Cardapio)
def cardapio(
    contexto: ContextoDaRequisicao = Depends(exigir_atendente_ou_totem),
) -> schemas.Cardapio:
    """O cardápio vendável agora, com as categorias e subdivisões para agrupar.

    As categorias saem da lista de produtos, e não de `listar_categorias_ativas()`:
    categoria ativa mas sem nenhum produto vendável viraria uma aba vazia no
    celular, e o garçom tocaria nela no meio do atendimento para não achar nada.
    """
    produtos = contexto.cardapio.listar_produtos_para_lancamento()

    categorias: dict[int, schemas.CategoriaDoCardapio] = {}
    subcategorias_vistas: dict[int, set[int]] = {}
    for produto in produtos:
        categoria = produto.categoria
        if categoria.id not in categorias:
            categorias[categoria.id] = schemas.CategoriaDoCardapio(
                id=categoria.id, nome=categoria.nome
            )
            subcategorias_vistas[categoria.id] = set()
        sub = produto.subcategoria
        if sub is not None and sub.id not in subcategorias_vistas[categoria.id]:
            subcategorias_vistas[categoria.id].add(sub.id)
            categorias[categoria.id].subcategorias.append(
                schemas.SubcategoriaDoCardapio(id=sub.id, nome=sub.nome)
            )

    return schemas.Cardapio(
        categorias=list(categorias.values()),
        produtos=[
            schemas.ProdutoDoCardapio(
                id=produto.id,
                nome=produto.nome,
                preco=schemas.reais(produto.preco),
                descricao=produto.descricao,
                categoria_id=produto.categoria_id,
                subcategoria_id=produto.subcategoria_id,
                is_combo=produto.is_combo,
            )
            for produto in produtos
        ],
    )


@roteador.get("/cardapio/fotos", response_model=schemas.FotosDoCardapio)
def fotos_do_cardapio(
    contexto: ContextoDaRequisicao = Depends(exigir_atendente_ou_totem),
) -> schemas.FotosDoCardapio:
    """As fotos que o dono já cadastrou no PDV, por id de produto. Só leitura."""
    from sistema_lanchonete.nuvem.cardapio import foto_em_base64
    from sistema_lanchonete.services.imagem_service import resolver_caminho_thumbnail

    fotos: dict[str, str] = {}
    for produto in contexto.cardapio.listar_produtos_para_lancamento():
        caminho = resolver_caminho_thumbnail(produto.imagem_path)
        texto = foto_em_base64(caminho) if caminho is not None else None
        if texto is not None:
            fotos[str(produto.id)] = texto
    return schemas.FotosDoCardapio(fotos=fotos)


@roteador.get("/mesas", response_model=schemas.Mesas)
def mesas(contexto: ContextoDaRequisicao = Depends(exigir_atendente)) -> schemas.Mesas:
    """O salão como o PDV o vê: número, situação, e a conta em aberto de cada uma."""
    em_uso = contexto.comandas.comandas_em_uso_por_mesa()
    salao = []
    for mesa in contexto.comandas.listar_mesas():
        comanda = em_uso.get(mesa.id)
        total = (
            contexto.comandas.calcular_total(comanda.id) if comanda is not None else Decimal("0")
        )
        salao.append(
            schemas.MesaDoSalao(
                id=mesa.id,
                numero=mesa.numero,
                status=mesa.status.value,
                comanda_id=comanda.id if comanda is not None else None,
                total=schemas.reais(total),
            )
        )
    return schemas.Mesas(mesas=salao)


@roteador.post("/pedidos", response_model=schemas.PedidoAceito, status_code=201)
def lancar_pedido(
    pedido: schemas.Pedido,
    request: Request,
    response: Response,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.PedidoAceito:
    """Lança os itens numa comanda e manda o que for novo para a produção.

    A ordem aqui é deliberada e é a regra 2 do contrato feita em código:
    **gravar primeiro, imprimir depois**. Quando a impressão é alcançada, a
    venda já está commitada — daí a falha do papel voltar como campo dentro do
    201, e não como erro.
    """
    _assumir_operador_do_turno(contexto)

    if pedido.chave is not None:
        existente = contexto.uow.idempotencia.buscar_por_chave(pedido.chave)
        if existente is not None:
            response.status_code = 201
            return _resposta_pedido_repetido(contexto, existente, pedido)

    try:
        comanda = _comanda_do_pedido(contexto, pedido, confirmar=False)
        # O dono bate pedido como "Caixa": sem atendente, como o balcão do PDV.
        if pedido.funcionario_id is not None and not _eh_o_dono(request):
            try:
                contexto.comandas.definir_atendente(
                    comanda.id, pedido.funcionario_id, confirmar=False, somente_se_vazio=True
                )
            except (RecursoNaoEncontradoError, RegraDeNegocioError) as recusa:
                # A regra (existe e está ativo) continua no service, com a
                # frase dele; aqui só ganha o código do contrato, para o app
                # voltar à escolha de quem atende. A comanda acabou de sair de
                # `_comanda_do_pedido`, então a recusa só pode ser do funcionário.
                raise AtendenteIndisponivelError(str(recusa)) from recusa

        contexto.comandas.lancar_itens(
            comanda.id,
            [
                ItemParaLancar(
                    produto_id=item.produto_id,
                    quantidade=item.quantidade,
                    observacao=item.observacao,
                )
                for item in pedido.itens
            ],
            confirmar=False,
        )
        if pedido.chave is not None:
            contexto.uow.idempotencia.salvar(
                ChaveIdempotencia(
                    chave=pedido.chave,
                    escopo="PEDIDO",
                    comanda_id=comanda.id,
                    criada_em=datetime.now(),
                )
            )
        contexto.uow.commit()
    except IntegrityError:
        contexto.uow.rollback()
        if pedido.chave is not None:
            existente = contexto.uow.idempotencia.buscar_por_chave(pedido.chave)
            if existente is not None:
                response.status_code = 201
                return _resposta_pedido_repetido(contexto, existente, pedido)
        raise
    except Exception:
        contexto.uow.rollback()
        raise

    impressao = _imprimir_a_producao(contexto, comanda.id)

    painel = contexto.comandas.painel_da_comanda(comanda.id)

    # O caminho de volta, DEPOIS de gravar e imprimir e ANTES de responder:
    # quando a tela do PDV reagir, o que ela vai ler do banco já é o estado
    # final deste pedido. Nunca levanta — ver `api/avisos.py`.
    avisar_sem_quebrar(request.app.state.avisar_pedido, comanda.id)

    response.status_code = 201
    return schemas.PedidoAceito(
        comanda_id=comanda.id,
        origem="BALCAO" if comanda.mesa_id is None else "MESA",
        itens_lancados=len(pedido.itens),
        total=schemas.reais(painel.total),
        impressao=impressao,
    )


@roteador.get("/comandas/{comanda_id}", response_model=schemas.ComandaDetalhada)
def ver_comanda(
    comanda_id: int,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.ComandaDetalhada:
    """A conta como está: o que o garçom precisa ver para cancelar um item."""
    comanda = contexto.comandas.buscar(comanda_id)
    itens = [
        schemas.ItemDaComanda(
            id=item.id,
            produto_id=item.produto_id,
            produto=item.produto.nome,
            quantidade=item.quantidade,
            observacao=item.observacao,
            enviado=item.impresso_em is not None,
            subtotal=schemas.reais(dinheiro(item.preco_unit_congelado) * item.quantidade),
        )
        for item in contexto.uow.itens.listar_por_comanda(comanda.id)
        if not item.cancelado
    ]
    return schemas.ComandaDetalhada(
        comanda_id=comanda.id,
        status=comanda.status.value,
        mesa_numero=comanda.mesa.numero if comanda.mesa else None,
        itens=itens,
        total=schemas.reais(contexto.comandas.calcular_total(comanda.id)),
    )


@roteador.post(
    "/comandas/{comanda_id}/itens/{item_id}/cancelar",
    response_model=schemas.CancelamentoAceito,
)
def cancelar_item(
    comanda_id: int,
    item_id: int,
    pedido: schemas.Cancelamento,
    request: Request,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.CancelamentoAceito | JSONResponse:
    """Cancela UM item. Pede a senha: é a única ação do atendente que pede.

    Ordem deliberada, a mesma do pedido: senha, operador do turno, **gravar**,
    e só então avisar a cozinha — quando o papel é alcançado, o cancelamento já
    está commitado e a falha de impressão volta como campo, não como erro.
    """
    autorizador = _autorizar_cancelamento(contexto, pedido.senha, request)
    if isinstance(autorizador, JSONResponse):
        return autorizador

    item = contexto.uow.itens.buscar_por_id(item_id)
    if item is None or item.comanda_id != comanda_id:
        raise RecursoNaoEncontradoError(f"Item não encontrado nesta conta (código {item_id}).")

    contexto.comandas.cancelar_item_autorizado(item_id, pedido.motivo, autorizador)

    impressao = _imprimir_sem_levantar(
        contexto,
        lambda: contexto.impressao.imprimir_cancelamento(comanda_id, [item_id]),
        "O item foi cancelado, mas não foi possível avisar a cozinha. Avise-a.",
        "Falha ao imprimir cancelamento de item vindo do app do atendente",
    )
    return schemas.CancelamentoAceito(
        comanda_id=comanda_id,
        total=schemas.reais(contexto.comandas.calcular_total(comanda_id)),
        impressao=impressao,
    )


@roteador.post("/comandas/{comanda_id}/cancelar", response_model=schemas.CancelamentoAceito)
def cancelar_pedido(
    comanda_id: int,
    pedido: schemas.Cancelamento,
    request: Request,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.CancelamentoAceito | JSONResponse:
    """Cancela a conta inteira (todos os itens e a comanda). Pede a senha."""
    autorizador = _autorizar_cancelamento(contexto, pedido.senha, request)
    if isinstance(autorizador, JSONResponse):
        return autorizador

    # O que ainda estava de pé ANTES: é o que este cancelamento derruba, e é
    # para esses itens (e só eles) que a cozinha recebe o aviso.
    derrubados = [
        item.id
        for item in contexto.uow.itens.listar_por_comanda(comanda_id)
        if not item.cancelado
    ]
    contexto.comandas.cancelar_autorizado(comanda_id, pedido.motivo, autorizador)

    impressao = _imprimir_sem_levantar(
        contexto,
        lambda: contexto.impressao.imprimir_cancelamento(comanda_id, derrubados),
        "O pedido foi cancelado, mas não foi possível avisar a cozinha. Avise-a.",
        "Falha ao imprimir cancelamento de pedido vindo do app do atendente",
    )
    return schemas.CancelamentoAceito(
        comanda_id=comanda_id,
        total=schemas.reais(contexto.comandas.calcular_total(comanda_id)),
        impressao=impressao,
    )


def _conta(contexto: ContextoDaRequisicao, comanda_id: int) -> schemas.ContaParaPagamento:
    """A conta como o PDV a mostra em "Receber pagamento", em texto."""
    conta = contexto.pagamentos.conta_para_pagamento(comanda_id)
    status = contexto.comandas.buscar(comanda_id).status.value
    return schemas.ContaParaPagamento(
        comanda_id=conta.comanda_id,
        status=status,
        mesa_numero=conta.mesa_numero,
        atendente=conta.atendente_nome,
        itens=[
            schemas.LinhaDaConta(
                produto_id=linha.produto_id,
                quantidade=linha.quantidade,
                descricao=linha.descricao,
                valor=schemas.reais(linha.valor),
            )
            for linha in conta.itens
        ],
        total=schemas.reais(conta.total),
        total_pago=schemas.reais(conta.total_pago),
        restante=schemas.reais(conta.restante),
        por_pessoa=[schemas.reais(conta.por_pessoa(n)) for n in range(1, 7)],
    )


@roteador.get("/comandas/{comanda_id}/pagamento", response_model=schemas.ContaParaPagamento)
def ver_conta_para_pagamento(
    comanda_id: int,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.ContaParaPagamento:
    """A tela "Receber pagamento": itens, total, o que já foi pago e o que falta."""
    return _conta(contexto, comanda_id)


@roteador.post("/comandas/{comanda_id}/fechar-conta", response_model=schemas.ContaFechada)
def fechar_conta(
    comanda_id: int,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.ContaFechada:
    """"Fechar conta": imprime a pré-conta — o "Gerar conta" do PDV.

    Não muda a comanda: ela continua `ABERTA` e aceitando itens até o
    pagamento quitar (a mesa não tem mais o estado "em conferência"). Por isso
    o botão pode ser tocado quantas vezes o cliente pedir a conta, e cada
    toque imprime uma pré-conta.

    Pedido do totem não imprime pré-conta (decisão do Vitor, 2026-11-22): o
    cliente já levou a via do totem com o total, e o papel a mais só atrasaria
    a fila. `impressao` vem `None`, como quando nada foi ao papel. Comanda já
    paga ou cancelada também não imprime: devolve a conta para o app mostrar
    o desfecho.
    """
    _assumir_operador_do_turno(contexto)
    comanda = contexto.comandas.buscar(comanda_id)
    do_totem = comanda.origem == "TOTEM"

    impressao = None
    if comanda.status is StatusComanda.ABERTA and not do_totem:
        impressao = _imprimir_sem_levantar(
            contexto,
            lambda: [contexto.impressao.imprimir_pre_conta(comanda_id)],
            "A pré-conta não saiu. Avise o caixa.",
            "Falha ao imprimir pré-conta vinda do app do atendente",
        )

    conta = _conta(contexto, comanda_id)
    return schemas.ContaFechada(**conta.model_dump(), impressao=impressao)


@roteador.get("/funcionarios", response_model=schemas.FuncionariosDoConsumo)
def funcionarios_do_consumo(
    request: Request,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.FuncionariosDoConsumo:
    """Os funcionários ativos, como no PDV: quem consome na conta e quem atende.

    O `cargo` vai junto para o app pôr os garçons primeiro na escolha de quem
    está atendendo (B2.2); a ordem continua a do nome.
    """
    linhas = [
        schemas.FuncionarioDoConsumo(id=f.id, nome=f.nome, cargo=f.cargo)
        for f in contexto.funcionarios.listar_ativos()
    ]
    if _eh_o_dono(request):
        # O dono só aparece para ele mesmo, e primeiro: é quem mais consome por aqui.
        dono = contexto.funcionarios.funcionario_do_dono()
        linhas.insert(
            0, schemas.FuncionarioDoConsumo(id=dono.id, nome=dono.nome, cargo=dono.cargo, eh_dono=True)
        )
    return schemas.FuncionariosDoConsumo(funcionarios=linhas)


@roteador.post(
    "/comandas/{comanda_id}/pagamentos",
    response_model=schemas.PagamentoAceito,
    status_code=201,
)
def registrar_pagamento(
    comanda_id: int,
    pagamento: schemas.Pagamento,
    request: Request,
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.PagamentoAceito:
    """"Registrar pagamento": o `PagamentoService` do PDV, sem regra nova.

    Quitou → a comanda fecha, a mesa libera e **sai o recibo de pagamento**
    (o `_ao_pagamento_concluido` do PDV). Parcial → fica na tela com o que
    falta, sem papel. A gravação vem antes do recibo: falha de impressão é
    âmbar dentro do 201, nunca erro — o dinheiro já entrou.
    """
    _assumir_operador_do_turno(contexto)
    valor = pagamento.valor.strip().replace(",", ".")
    resumo = contexto.pagamentos.registrar(
        comanda_id,
        FormaPagamento(pagamento.forma),
        valor,
        funcionario_consumo_id=pagamento.funcionario_id,
        traco_assinatura=pagamento.assinatura,
        chave_idempotencia=pagamento.chave,
        lancado_pelo_dono=_eh_o_dono(request),
    )

    impressao = None
    if resumo.comanda_fechada:
        if resumo.ja_existia:
            impressao = schemas.ResultadoDaImpressao(sucesso=True)
        else:
            impressao = _imprimir_sem_levantar(
                contexto,
                lambda: contexto.impressao.imprimir_ao_quitar(comanda_id),
                "O pagamento foi registrado, mas o recibo não saiu. Avise o caixa.",
                "Falha ao imprimir recibo vindo do app do atendente",
            )
    if not resumo.ja_existia:
        avisar_sem_quebrar(request.app.state.avisar_pedido, comanda_id)

    return schemas.PagamentoAceito(
        comanda_id=comanda_id,
        total_conta=schemas.reais(resumo.total_conta),
        total_pago=schemas.reais(resumo.total_pago),
        restante=schemas.reais(resumo.restante),
        troco=None if resumo.troco is None else schemas.reais(resumo.troco),
        comanda_fechada=resumo.comanda_fechada,
        impressao=impressao,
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


@roteador.post("/totem/sugestoes", response_model=schemas.RespostaOfertaTotem)
def oferta_do_totem(
    pedido: schemas.PedidoTotemPrevia,
    contexto: ContextoDaRequisicao = Depends(exigir_totem),
) -> schemas.RespostaOfertaTotem:
    """A oferta do Finalizar: o complemento que falta nesta sacola, sem gravar nada.

    A sacola passa antes pela prévia: os erros são os mesmos dela (caixa
    fechado, produto inexistente ou desativado), e nunca se oferece nada para
    um pedido que o Núcleo recusaria.
    """
    from sistema_lanchonete.services.oferta_do_totem_service import OfertaDoTotemService

    contexto.comandas.previa([_item_do_totem(item) for item in pedido.itens])
    oferta = OfertaDoTotemService(contexto.uow).oferta([item.produto_id for item in pedido.itens])
    if oferta is None:
        return schemas.RespostaOfertaTotem(oferta=None)
    return schemas.RespostaOfertaTotem(
        oferta=schemas.OfertaDoTotem(
            regra=oferta.regra,
            titulo=oferta.titulo,
            subtitulo=oferta.subtitulo,
            produto_ids=list(oferta.produto_ids),
        )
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


@roteador.get("/totem/comandas", response_model=schemas.ComandasDoTotem)
def comandas_do_totem(
    contexto: ContextoDaRequisicao = Depends(exigir_atendente),
) -> schemas.ComandasDoTotem:
    """Os pedidos do totem que esperam pagamento, para o garçom cobrar pelo celular.

    **Temporário (B2.3)**: até o totem ter API de pagamento própria. Só o
    atendente lê (apesar do prefixo `/totem/`): o tablet do cliente não pode
    ver os pedidos dos outros. O pagamento em si segue pelas rotas de sempre
    (`fechar-conta` e `pagamentos`), que ao quitar chamam o mesmo
    `imprimir_ao_quitar` do PDV.
    """
    return schemas.ComandasDoTotem(
        comandas=[
            schemas.ComandaDoTotem(
                id=pedido.comanda_id,
                numero=pedido.numero or f"T-{pedido.comanda_id:03d}",
                nome_cliente=pedido.nome_cliente,
                total=schemas.reais(pedido.total),
                aberta_em=pedido.aberta_em,
                quantidade_itens=pedido.quantidade_itens,
            )
            for pedido in contexto.comandas.pedidos_do_totem_aguardando_pagamento()
        ]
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


_CANCELAMENTO_MAX_TENTATIVAS = 5
_CANCELAMENTO_BLOQUEIO_SEGUNDOS = 300.0
_TRAVA_CANCELAMENTO = threading.Lock()


@dataclass
class _TentativasDeCancelamento:
    """Senhas erradas de cancelamento de UM aparelho (um IP)."""

    tentativas: int = 0
    ultima_errada: float = 0.0
    bloqueado_ate: float | None = None

    def vencido(self, agora: float) -> bool:
        if self.bloqueado_ate is not None:
            return agora >= self.bloqueado_ate
        return agora - self.ultima_errada >= _CANCELAMENTO_BLOQUEIO_SEGUNDOS


def _autorizar_cancelamento(
    contexto: ContextoDaRequisicao, senha: str, request: Request
):
    """Confere a senha (Nível 1: Login, Operacional ou Master) e devolve quem responde.

    Após 5 senhas erradas seguidas, bloqueia novas tentativas de cancelamento
    por 5 minutos em memória (429 `MUITAS_TENTATIVAS`), com contador próprio
    independente do `/totem/sair`. O contador é **por aparelho** (IP de origem):
    um garçom que erra não impede os outros celulares de cancelar. Entradas
    vencidas (bloqueio terminado, ou última senha errada há mais de 5 minutos)
    saem do dicionário a cada consulta, para ele não crescer sem fim. Senha
    errada → 401 antes de qualquer outra coisa. O usuário que responde pelo ato
    é o operador do turno, como no PDV (`validar_pin_gerente`): a senha não é
    pessoal de ninguém. Sem caixa aberto, 409 com a frase do PDV.
    """
    relogio = getattr(request.app.state, "relogio_cancelamento", time.monotonic)
    agora = float(relogio())
    ip = request.client.host if request.client is not None else "desconhecido"
    # As rotas síncronas rodam no pool de threads: duas requisições ao mesmo
    # tempo não podem varrer e alterar o dicionário juntas.
    with _TRAVA_CANCELAMENTO:
        por_ip: dict[str, _TentativasDeCancelamento] | None = getattr(
            request.app.state, "cancelamento_por_ip", None
        )
        if por_ip is None:
            por_ip = request.app.state.cancelamento_por_ip = {}
        for ip_vencido in [chave for chave, item in por_ip.items() if item.vencido(agora)]:
            del por_ip[ip_vencido]
        registro = por_ip.get(ip)
        bloqueado = registro is not None and registro.bloqueado_ate is not None

    if bloqueado:
        return JSONResponse(
            status_code=429,
            content={
                "erro": "MUITAS_TENTATIVAS",
                "codigo": "MUITAS_TENTATIVAS",
                "mensagem": "Muitas tentativas. Aguarde 5 minutos.",
            },
        )

    if not contexto.auth.validar_pin_nivel(senha, nivel_minimo=1):
        with _TRAVA_CANCELAMENTO:
            registro = por_ip.setdefault(ip, _TentativasDeCancelamento())
            registro.tentativas += 1
            registro.ultima_errada = agora
            if registro.tentativas >= _CANCELAMENTO_MAX_TENTATIVAS:
                registro.bloqueado_ate = agora + _CANCELAMENTO_BLOQUEIO_SEGUNDOS
        raise NaoAutorizadoError("Senha inválida.")

    with _TRAVA_CANCELAMENTO:
        por_ip.pop(ip, None)
    _assumir_operador_do_turno(contexto)
    return contexto.auth.usuario_atual()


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


def _resposta_pedido_repetido(
    contexto: ContextoDaRequisicao, registro: ChaveIdempotencia, pedido: schemas.Pedido
) -> schemas.PedidoAceito:
    """Devolve o pedido já gravado para a mesma chave de idempotência, sem reimprimir."""
    if registro.escopo != "PEDIDO":
        raise RegraDeNegocioError("Esta chave já foi usada em outra operação.")
    if pedido.comanda_id is not None and registro.comanda_id != pedido.comanda_id:
        raise RegraDeNegocioError("Esta chave já foi usada em outra operação.")
    comanda = contexto.comandas.buscar(registro.comanda_id)
    if pedido.mesa_id is not None and comanda.mesa_id != pedido.mesa_id:
        raise RegraDeNegocioError("Esta chave já foi usada em outra operação.")
    painel = contexto.comandas.painel_da_comanda(comanda.id)
    return schemas.PedidoAceito(
        comanda_id=comanda.id,
        origem="BALCAO" if comanda.mesa_id is None else "MESA",
        itens_lancados=len(pedido.itens),
        total=schemas.reais(painel.total),
        impressao=schemas.ResultadoDaImpressao(sucesso=True),
    )


def _comanda_do_pedido(
    contexto: ContextoDaRequisicao, pedido: schemas.Pedido, *, confirmar: bool = True
):
    """Mesa ou comanda — uma das duas, nunca as duas, nunca nenhuma.

    Recusar a combinação em vez de eleger um vencedor é proposital: "mandei
    mesa 12 e comanda 41" é um bug do app, e resolver na marra gravaria o
    pedido na conta errada de um cliente de verdade.
    """
    if (pedido.mesa_id is None) == (pedido.comanda_id is None):
        raise RegraDeNegocioError("Informe a mesa OU a comanda do pedido, nunca as duas.")

    if pedido.mesa_id is not None:
        return contexto.comandas.abrir_por_mesa(pedido.mesa_id, confirmar=confirmar)

    # Sem conferir o status aqui: quem recusa comanda fechada ou cancelada é `lancar_item`, com a mesma frase que o operador lê na tela
    # do PDV. Repetir a checagem criaria uma segunda verdade sobre a mesma
    # regra, e seria ela a divergir na primeira manutenção.
    return contexto.comandas.buscar(pedido.comanda_id)


def _imprimir_a_producao(
    contexto: ContextoDaRequisicao, comanda_id: int
) -> schemas.ResultadoDaImpressao:
    """Imprime o que a cozinha ainda não viu e relata sem nunca levantar."""
    return _imprimir_sem_levantar(
        contexto,
        lambda: contexto.impressao.imprimir_comanda(comanda_id),
        "O pedido foi registrado, mas não foi possível imprimir. Avise a cozinha.",
        "Falha ao imprimir pedido vindo do app do atendente",
    )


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
