"""O contrato v1 exercitado ponta a ponta — V2 Fase 1.

Testes de integração de verdade: sobem o app do FastAPI inteiro (tratadores de
erro, dependências, validação do pydantic) sobre o banco em memória da suíte, e
batem nas rotas com HTTP. O que eles trancam é o que `docs/mobile/contrato-da-api.md`
promete ao app do atendente — se uma destas asserções mudar, é o celular do
garçom que quebra em campo, e a mudança tem que passar pelo documento primeiro.

Os services são os MESMOS do PDV, montados sobre a `Session` da suíte: o
`abrir_contexto` de teste devolve o contexto já pronto e NÃO fecha a sessão no
fim (a fixture `session` é a dona dela).
"""

from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from sistema_lanchonete.api.app import criar_app
from sistema_lanchonete.api.contexto import montar
from sistema_lanchonete.api.rotas import HEADER_DO_TOKEN
from sistema_lanchonete.api.schemas import VERSAO_CONTRATO
from sistema_lanchonete.domain.caixa import Caixa
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.repository.base import Base
from sistema_lanchonete.domain.subcategoria import Subcategoria
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.pareamento_service import PareamentoService
from tests.conftest import PIN_LOGIN

SENHA_ERRADA = "00000000"


@pytest.fixture
def session():
    """Substitui a `session` da suíte por uma que ATRAVESSA THREADS.

    A fixture padrão usa `sqlite:///:memory:` com o pool que o SQLAlchemy
    escolhe sozinho para banco em memória: **uma conexão por thread**, e cada
    conexão em memória é um banco VAZIO diferente. O `TestClient` roda a rota
    numa thread do pool do Starlette, então lá o banco não teria tabela nenhuma
    — "no such table: loja_config" no primeiro teste.

    `StaticPool` + `check_same_thread=False` fazem todas as threads
    compartilharem a MESMA conexão, que é o que torna o banco em memória
    visível para a rota. Não é o desenho da produção (lá cada requisição abre a
    sua conexão contra um arquivo, com WAL e `busy_timeout` cuidando da
    concorrência); é a única forma de um banco em memória ser um banco só.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db_session:
        yield db_session


@pytest.fixture
def caixa_do_gerente(uow, gerente):
    """Turno aberto POR alguém — é de quem o servidor assume a identidade.

    Diferente do `caixa_aberto` da suíte, que não grava `aberto_por_id`: aqui o
    operador importa, porque é o `usuario_id` que vai parar na venda lançada
    pelo celular.
    """
    return uow.caixas.salvar(
        Caixa(
            valor_abertura=Decimal("100.00"),
            aberto_em=datetime(2026, 9, 24, 17, 0),
            aberto_por_id=gerente.id,
        )
    )


@pytest.fixture
def api(uow, driver):
    """O app sobre a Session da suíte, com driver de impressão falso.

    `montar()` e não `abrir_contexto_de_producao()`: o de produção abriria uma
    `Session` nova contra o banco em disco, e o teste passaria a depender da
    máquina de quem o roda.
    """

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        # O driver falso entra por aqui e não pelo `montar`: só o teste precisa
        # trocá-lo, e `montar` não deve ganhar um parâmetro que a produção nunca
        # usa.
        object.__setattr__(
            contexto, "impressao", ImpressaoService(uow, contexto.auth, abrir_driver=driver)
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        yield cliente


@pytest.fixture
def comandas(uow, auth, gerente):
    """O `ComandaService` do PDV, para o teste montar o cenário pelo balcão.

    Existe aqui e não no `conftest` da suíte porque só estes testes precisam
    montar uma conta "pelo lado do PDV" antes de o celular falar com ela.
    """
    from sistema_lanchonete.services.comanda_service import ComandaService

    return ComandaService(uow, auth)


@pytest.fixture
def token(uow):
    return PareamentoService(uow).gerar()


@pytest.fixture
def cabecalho(token):
    return {HEADER_DO_TOKEN: token}


# ----------------------------------------------------------------------
# Saúde e pareamento
# ----------------------------------------------------------------------


def test_saude_responde_sem_token(api):
    """A única rota aberta. Sem ela o app não teria como saber se achou o caixa."""
    resposta = api.get("/api/v1/saude")

    assert resposta.status_code == 200
    assert resposta.json()["versao_contrato"] == VERSAO_CONTRATO


def test_saude_diz_se_ja_existe_pareamento(api, uow):
    assert api.get("/api/v1/saude").json()["pareado"] is False

    PareamentoService(uow).gerar()

    assert api.get("/api/v1/saude").json()["pareado"] is True


@pytest.mark.parametrize("rota", ["/api/v1/cardapio", "/api/v1/mesas"])
def test_rota_protegida_sem_token_devolve_401(api, rota):
    resposta = api.get(rota)

    assert resposta.status_code == 401
    assert resposta.json()["codigo"] == "NaoAutorizadoError"


def test_token_errado_devolve_401(api, token):
    resposta = api.get("/api/v1/cardapio", headers={HEADER_DO_TOKEN: token + "x"})

    assert resposta.status_code == 401


def test_gerar_token_novo_derruba_o_anterior(api, uow, token):
    """A ferramenta do dono quando um celular some: um QR novo desparea o antigo."""
    antigo = {HEADER_DO_TOKEN: token}
    assert api.get("/api/v1/mesas", headers=antigo).status_code == 200

    PareamentoService(uow).gerar()

    assert api.get("/api/v1/mesas", headers=antigo).status_code == 401


def test_revogar_derruba_todo_mundo(api, uow, cabecalho):
    PareamentoService(uow).revogar()

    assert api.get("/api/v1/mesas", headers=cabecalho).status_code == 401


# ----------------------------------------------------------------------
# Cardápio
# ----------------------------------------------------------------------


def test_cardapio_traz_produto_vendavel_com_preco_em_texto(api, cabecalho, produto):
    corpo = api.get("/api/v1/cardapio", headers=cabecalho).json()

    (item,) = corpo["produtos"]
    assert item["nome"] == "X-Burger"
    # String, nunca número: float destrói centavo, e é a regra 1 do contrato.
    assert item["preco"] == "10.00"
    assert isinstance(item["preco"], str)


def test_cardapio_esconde_produto_desativado(api, cabecalho, uow, produto):
    """O mesmo "acabou o pão" que some do balcão tem que sumir do celular."""
    produto.ativo = False
    uow.produtos.salvar(produto)
    uow.commit()

    assert api.get("/api/v1/cardapio", headers=cabecalho).json()["produtos"] == []


def test_cardapio_agrupa_subcategoria_dentro_da_categoria(api, cabecalho, uow, categoria):
    sub = uow.subcategorias.salvar(Subcategoria(nome="Podrão", categoria_id=categoria.id))
    uow.produtos.salvar(
        Produto(
            nome="Podrão Simples",
            preco=Decimal("12.00"),
            categoria_id=categoria.id,
            subcategoria_id=sub.id,
        )
    )
    uow.commit()

    corpo = api.get("/api/v1/cardapio", headers=cabecalho).json()

    (categoria_json,) = corpo["categorias"]
    assert [s["nome"] for s in categoria_json["subcategorias"]] == ["Podrão"]
    assert corpo["produtos"][0]["subcategoria_id"] == sub.id


def test_categoria_sem_produto_vendavel_nao_vira_aba_vazia(api, cabecalho, categoria):
    """Categoria existe, nenhum produto dentro: o garçom não pode ver aba vazia."""
    assert api.get("/api/v1/cardapio", headers=cabecalho).json()["categorias"] == []


# ----------------------------------------------------------------------
# Mesas
# ----------------------------------------------------------------------


def test_mesa_livre_vem_sem_comanda(api, cabecalho, mesa):
    (salao,) = api.get("/api/v1/mesas", headers=cabecalho).json()["mesas"]

    assert salao["numero"] == 1
    assert salao["status"] == "LIVRE"
    assert salao["comanda_id"] is None
    assert salao["total"] == "0.00"


def test_mesa_ocupada_traz_a_comanda_e_o_total(
    api, cabecalho, mesa, produto, caixa_do_gerente, comandas
):
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=2)

    (salao,) = api.get("/api/v1/mesas", headers=cabecalho).json()["mesas"]

    assert salao["status"] == "OCUPADA"
    assert salao["comanda_id"] == comanda.id
    assert salao["total"] == "20.00"


# ----------------------------------------------------------------------
# Pedidos
# ----------------------------------------------------------------------


def _pedido(**campos):
    corpo = {"itens": [{"produto_id": 1, "quantidade": 1}]}
    corpo.update(campos)
    return corpo


def test_pedido_na_mesa_abre_comanda_lanca_e_devolve_201(
    api, cabecalho, mesa, produto, caixa_do_gerente, uow
):
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 2}]),
    )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["origem"] == "MESA"
    assert corpo["itens_lancados"] == 1
    assert corpo["total"] == "20.00"
    assert corpo["versao_contrato"] == VERSAO_CONTRATO

    comanda = uow.comandas.buscar_por_id(corpo["comanda_id"])
    assert comanda.mesa_id == mesa.id


def test_venda_do_celular_fica_no_turno_do_operador_do_pdv(
    api, cabecalho, mesa, produto, caixa_do_gerente, gerente, uow
):
    """A decisão de 2026-09-24: quem "lança" é quem abriu o caixa.

    É o que faz o pedido do celular aparecer no MESMO turno que o pai do Vitor
    vê na tela, com o mesmo nome no relatório de fechamento.
    """
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    comanda = uow.comandas.buscar_por_id(resposta.json()["comanda_id"])
    assert comanda.usuario_id == gerente.id
    assert comanda.caixa_id == caixa_do_gerente.id


def test_pedido_vincula_o_atendente_escolhido_no_app(
    api, cabecalho, mesa, produto, caixa_do_gerente, funcionario, uow
):
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            mesa_id=mesa.id,
            funcionario_id=funcionario.id,
            itens=[{"produto_id": produto.id, "quantidade": 1}],
        ),
    )

    comanda = uow.comandas.buscar_por_id(resposta.json()["comanda_id"])
    assert comanda.atendente_id == funcionario.id


@pytest.mark.parametrize("situacao", ["desativado", "excluido"])
def test_pedido_com_atendente_desativado_ou_excluido_recusa_sem_gravar_nada(
    api, cabecalho, mesa, produto, caixa_do_gerente, funcionarios, situacao
):
    """B2.2: o celular guarda quem está atendendo, e o PDV pode desativar ou
    excluir essa pessoa no meio do turno. O pedido seguinte é recusado com um
    `codigo` próprio — o app volta à escolha por ele, sem ler português e sem
    confundir com "sem caixa aberto" ou "produto arquivado" — e nada fica
    gravado: nem item, nem comanda aberta na mesa.
    """
    ana_id = funcionarios.criar("Ana", "Garçom").id
    if situacao == "desativado":
        funcionarios.desativar(ana_id)
    else:
        funcionarios.excluir(ana_id)

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            mesa_id=mesa.id,
            funcionario_id=ana_id,
            itens=[{"produto_id": produto.id, "quantidade": 1}],
        ),
    )

    assert (resposta.status_code, resposta.json()["codigo"]) == (409, "AtendenteIndisponivelError")
    mensagem = resposta.json()["mensagem"]
    if situacao == "desativado":
        assert mensagem == "O funcionário Ana está desativado e não pode ser vinculado."
    else:
        assert mensagem == f"Funcionário não encontrado (código {ana_id})."
    mesa_no_salao = next(
        m for m in api.get("/api/v1/mesas", headers=cabecalho).json()["mesas"] if m["id"] == mesa.id
    )
    assert (mesa_no_salao["status"], mesa_no_salao["comanda_id"]) == ("LIVRE", None)


def test_acrescentar_com_atendente_desativado_nao_lanca_nem_troca_o_atendente(
    api, cabecalho, mesa, produto, caixa_do_gerente, funcionarios, uow
):
    """Na conta que já está aberta, a recusa também é tudo ou nada: o item não
    entra e a conta continua com quem a abriu."""
    ana_id = funcionarios.criar("Ana", "Garçom").id
    bia_id = funcionarios.criar("Bia", "Garçom").id
    aberta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            mesa_id=mesa.id,
            funcionario_id=ana_id,
            itens=[{"produto_id": produto.id, "quantidade": 1}],
        ),
    )
    comanda_id = aberta.json()["comanda_id"]
    funcionarios.desativar(bia_id)

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            comanda_id=comanda_id,
            funcionario_id=bia_id,
            itens=[{"produto_id": produto.id, "quantidade": 3}],
        ),
    )

    assert (resposta.status_code, resposta.json()["codigo"]) == (409, "AtendenteIndisponivelError")
    conta = api.get(f"/api/v1/comandas/{comanda_id}", headers=cabecalho).json()
    assert [item["quantidade"] for item in conta["itens"]] == [1]
    uow.session.expire_all()
    assert uow.comandas.buscar_por_id(comanda_id).atendente_id == ana_id


def test_acrescentar_por_outro_garcom_mantem_a_conta_com_quem_abriu(
    api, cabecalho, mesa, produto, caixa_do_gerente, funcionarios, uow
):
    """Decisão do Vitor (2026-11-22): a conta fica com o garçom que a abriu.
    Outro garçom pode acrescentar itens, mas o atendente da conta (recibo e
    "quem vendeu quanto" do app do dono) não muda no meio da noite."""
    ana_id = funcionarios.criar("Ana", "Garçom").id
    bia_id = funcionarios.criar("Bia", "Garçom").id
    aberta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            mesa_id=mesa.id,
            funcionario_id=ana_id,
            itens=[{"produto_id": produto.id, "quantidade": 1}],
        ),
    )
    comanda_id = aberta.json()["comanda_id"]

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            comanda_id=comanda_id,
            funcionario_id=bia_id,
            itens=[{"produto_id": produto.id, "quantidade": 2}],
        ),
    )

    assert resposta.status_code == 201
    conta = api.get(f"/api/v1/comandas/{comanda_id}", headers=cabecalho).json()
    assert [item["quantidade"] for item in conta["itens"]] == [1, 2]
    uow.session.expire_all()
    assert uow.comandas.buscar_por_id(comanda_id).atendente_id == ana_id


def test_conta_sem_atendente_fica_com_o_primeiro_garcom_que_pede_por_ela(
    api, cabecalho, mesa, produto, caixa_do_gerente, funcionarios, uow
):
    """Conta aberta sem atendente (ex.: app antigo, ou aberta no PDV sem garçom)
    ganha o primeiro garçom que mandar pedido por ela — e daí em diante fica com ele."""
    ana_id = funcionarios.criar("Ana", "Garçom").id
    bia_id = funcionarios.criar("Bia", "Garçom").id
    aberta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )
    comanda_id = aberta.json()["comanda_id"]
    uow.session.expire_all()
    assert uow.comandas.buscar_por_id(comanda_id).atendente_id is None

    for quem in (ana_id, bia_id):
        api.post(
            "/api/v1/pedidos",
            headers=cabecalho,
            json=_pedido(
                comanda_id=comanda_id,
                funcionario_id=quem,
                itens=[{"produto_id": produto.id, "quantidade": 1}],
            ),
        )

    uow.session.expire_all()
    assert uow.comandas.buscar_por_id(comanda_id).atendente_id == ana_id


def test_segundo_pedido_na_mesma_mesa_acrescenta_na_mesma_comanda(
    api, cabecalho, mesa, produto, caixa_do_gerente
):
    """Duas rodadas do mesmo cliente não podem virar duas contas."""
    primeira = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    ).json()
    segunda = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    ).json()

    assert segunda["comanda_id"] == primeira["comanda_id"]
    assert segunda["total"] == "20.00"


def test_pedido_por_comanda_id_acrescenta_na_conta_existente(
    api, cabecalho, mesa, produto, caixa_do_gerente, comandas
):
    comanda = comandas.abrir_por_mesa(mesa.id)

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(comanda_id=comanda.id, itens=[{"produto_id": produto.id, "quantidade": 3}]),
    )

    assert resposta.status_code == 201
    assert resposta.json()["comanda_id"] == comanda.id
    assert resposta.json()["total"] == "30.00"


def test_mesa_e_comanda_juntas_sao_recusadas(api, cabecalho, mesa, produto, caixa_do_gerente):
    """Bug do app; resolver na marra gravaria na conta errada de um cliente real."""
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, comanda_id=1, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 409
    assert resposta.json()["codigo"] == "RegraDeNegocioError"


def test_pedido_sem_mesa_nem_comanda_e_recusado(api, cabecalho, produto, caixa_do_gerente):
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 409


def test_pedido_nao_pede_senha_e_ignora_o_pin_de_app_antigo(
    api, cabecalho, mesa, produto, caixa_do_gerente
):
    """Decisão de 2026-11-03: o token do aparelho é a autorização. Um app antigo
    que ainda mande `pin` (certo ou errado) não pode ser barrado por isso."""
    for extra in ({}, {"pin": SENHA_ERRADA}, {"pin": PIN_LOGIN}):
        resposta = api.post(
            "/api/v1/pedidos",
            headers=cabecalho,
            json=_pedido(
                mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}], **extra
            ),
        )

        assert resposta.status_code == 201, extra


def test_sem_caixa_aberto_devolve_409_com_a_frase_do_pdv(api, cabecalho, mesa, produto):
    """O garçom precisa ler "não há caixa aberto" e ir avisar o balcão."""
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 409
    assert "caixa aberto" in resposta.json()["mensagem"]


def test_produto_inexistente_devolve_404(api, cabecalho, mesa, caixa_do_gerente):
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": 9999, "quantidade": 1}]),
    )

    assert resposta.status_code == 404
    assert resposta.json()["codigo"] == "RecursoNaoEncontradoError"


def test_mesa_inexistente_devolve_404(api, cabecalho, produto, caixa_do_gerente):
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=9999, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 404


def test_produto_desativado_devolve_409(api, cabecalho, mesa, produto, caixa_do_gerente, uow):
    produto.ativo = False
    uow.produtos.salvar(produto)
    uow.commit()

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )

    assert resposta.status_code == 409


def test_corpo_malformado_devolve_422_sem_vazar_ingles(api, cabecalho, caixa_do_gerente):
    resposta = api.post("/api/v1/pedidos", headers=cabecalho, json={"mesa_id": 1})

    assert resposta.status_code == 422
    assert resposta.json()["codigo"] == "RequisicaoInvalida"
    assert "field required" not in resposta.text


def test_pedido_sem_itens_e_recusado(api, cabecalho, mesa, caixa_do_gerente):
    resposta = api.post(
        "/api/v1/pedidos", headers=cabecalho, json=_pedido(mesa_id=mesa.id, itens=[])
    )

    assert resposta.status_code == 422


def test_limites_de_tamanho_do_atendente_e_saida_totem(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    """B5 (A4-S11): limite exato aceito; limite + 1 → 422 com a mensagem do contrato."""
    from sistema_lanchonete.services.pareamento_service import Papel

    token_totem = PareamentoService(uow).gerar(Papel.TOTEM)
    cabecalho_totem = {HEADER_DO_TOKEN: token_totem}
    msg_422 = "O aplicativo enviou um pedido em formato inválido."

    # 1. Pedido no limite exato: quantidade=99, observacao=200 chars -> 201
    r_ok_item = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            mesa_id=mesa.id,
            itens=[{"produto_id": produto.id, "quantidade": 99, "observacao": "a" * 200}],
        ),
    )
    assert r_ok_item.status_code == 201
    comanda_id = r_ok_item.json()["comanda_id"]

    # Pedido com 50 itens (limite exato da lista) -> 201
    r_ok_lista = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(
            comanda_id=comanda_id,
            itens=[{"produto_id": produto.id, "quantidade": 1} for _ in range(50)],
        ),
    )
    assert r_ok_lista.status_code == 201

    # 2. Pedido acima do limite (limite + 1 e quantidade < 1) -> 422 com mensagem do contrato
    for itens_invalidos in (
        [{"produto_id": produto.id, "quantidade": 0}],
        [{"produto_id": produto.id, "quantidade": 100}],
        [{"produto_id": produto.id, "quantidade": 1, "observacao": "a" * 201}],
        [{"produto_id": produto.id, "quantidade": 1} for _ in range(51)],
    ):
        r_inv = api.post(
            "/api/v1/pedidos",
            headers=cabecalho,
            json=_pedido(comanda_id=comanda_id, itens=itens_invalidos),
        )
        assert r_inv.status_code == 422
        assert r_inv.json()["codigo"] == "RequisicaoInvalida"
        assert r_inv.json()["mensagem"] == msg_422

    # 3. Cancelamento: motivo=200 chars aceito (200); senha=32 chars passa pelo schema (401, não 422)
    item_alvo = uow.itens.listar_por_comanda(comanda_id)[0]
    r_senha_32 = _cancelar_item(
        api, cabecalho, comanda_id, item_alvo.id, senha="1" * 32, motivo="m" * 200
    )
    assert r_senha_32.status_code == 401

    r_motivo_200 = _cancelar_item(
        api, cabecalho, comanda_id, item_alvo.id, senha=PIN_LOGIN, motivo="m" * 200
    )
    assert r_motivo_200.status_code == 200

    # Cancelamento acima do limite: motivo=201 chars ou senha=33 chars -> 422
    for corpo_inv in (
        {"motivo": "m" * 201, "senha": PIN_LOGIN},
        {"motivo": "ok", "senha": "1" * 33},
    ):
        r_canc_inv = api.post(
            f"/api/v1/comandas/{comanda_id}/cancelar",
            headers=cabecalho,
            json=corpo_inv,
        )
        assert r_canc_inv.status_code == 422
        assert r_canc_inv.json()["codigo"] == "RequisicaoInvalida"
        assert r_canc_inv.json()["mensagem"] == msg_422

    # 4. SaidaTotem: senha=32 chars passa pelo schema (401); senha=33 chars -> 422
    r_totem_32 = api.post(
        "/api/v1/totem/sair",
        headers=cabecalho_totem,
        json={"senha": "1" * 32},
    )
    assert r_totem_32.status_code == 401

    r_totem_33 = api.post(
        "/api/v1/totem/sair",
        headers=cabecalho_totem,
        json={"senha": "1" * 33},
    )
    assert r_totem_33.status_code == 422
    assert r_totem_33.json()["codigo"] == "RequisicaoInvalida"
    assert r_totem_33.json()["mensagem"] == msg_422


# ----------------------------------------------------------------------
# A regra 2 do contrato: falha de impressão NÃO é erro
# ----------------------------------------------------------------------


def test_impressora_apagada_nao_derruba_o_pedido(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver_que_falha, uow
):
    """A venda já está gravada e o cliente já pediu: 201, com aviso âmbar.

    O app mostra "pedido registrado, avise a cozinha" e **nunca** oferece
    "tentar de novo" — reenviar duplicaria o pedido.
    """
    from sistema_lanchonete.api.contexto import montar

    # Este teste precisa do driver que falha, então remonta o contexto.
    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto,
            "impressao",
            ImpressaoService(uow, contexto.auth, abrir_driver=driver_que_falha),
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        resposta = cliente.post(
            "/api/v1/pedidos",
            headers=cabecalho,
            json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
        )

    assert resposta.status_code == 201
    impressao = resposta.json()["impressao"]
    assert impressao["sucesso"] is False
    assert impressao["mensagem"]
    # O item foi gravado apesar do papel não ter saído.
    assert uow.itens.listar_por_comanda(resposta.json()["comanda_id"])


# ----------------------------------------------------------------------
# Conta e cancelamento (2026-11-03) — a única ação do atendente que pede senha
# ----------------------------------------------------------------------

from tests.conftest import PIN_OPERACIONAL  # noqa: E402


def _pedir(api, cabecalho, mesa, produto, quantidade=1):
    """Um pedido pelo celular: grava e já imprime na cozinha (impresso_em)."""
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(mesa_id=mesa.id, itens=[{"produto_id": produto.id, "quantidade": quantidade}]),
    )
    assert resposta.status_code == 201
    return resposta.json()["comanda_id"]


def _cancelar_item(api, cabecalho, comanda_id, item_id, senha=PIN_LOGIN, motivo="Cliente desistiu"):
    return api.post(
        f"/api/v1/comandas/{comanda_id}/itens/{item_id}/cancelar",
        headers=cabecalho,
        json={"motivo": motivo, "senha": senha},
    )


def test_ver_comanda_traz_itens_com_id_enviado_e_total(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora
):
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=2)

    resposta = api.get(f"/api/v1/comandas/{comanda_id}", headers=cabecalho)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["total"] == "20.00"
    assert corpo["status"] == "ABERTA"
    (item,) = corpo["itens"]
    assert item["quantidade"] == 2
    assert item["subtotal"] == "20.00"
    assert item["enviado"] is True
    assert isinstance(item["id"], int)


@pytest.mark.parametrize("senha", [PIN_LOGIN, PIN_OPERACIONAL])
def test_cancelar_item_vale_com_senha_de_login_ou_operacional_e_avisa_a_cozinha(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, uow, senha
):
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=2)
    (item,) = uow.itens.listar_por_comanda(comanda_id)
    cupons_antes = driver.cupons_de("Cozinha")

    resposta = _cancelar_item(api, cabecalho, comanda_id, item.id, senha=senha)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["total"] == "0.00"
    assert corpo["impressao"]["sucesso"] is True
    # O cupom de "não fazer" saiu na impressora da categoria, com o motivo.
    assert driver.cupons_de("Cozinha") == cupons_antes + 1
    papel = driver.texto_de("Cozinha")
    assert "CANCELADO" in papel
    assert "Cliente desistiu" in papel
    assert uow.itens.buscar_por_id(item.id).cancelado is True


def test_cancelar_item_com_senha_errada_devolve_401_e_nao_toca_na_conta(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    (item,) = uow.itens.listar_por_comanda(comanda_id)
    cupons_antes = driver.cupons_de("Cozinha")

    resposta = _cancelar_item(api, cabecalho, comanda_id, item.id, senha=SENHA_ERRADA)

    assert resposta.status_code == 401
    assert resposta.json()["codigo"] == "NaoAutorizadoError"
    assert uow.itens.buscar_por_id(item.id).cancelado is False
    assert driver.cupons_de("Cozinha") == cupons_antes


def test_cancelar_item_que_a_cozinha_nunca_viu_nao_gera_cupom(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, comandas, uow
):
    """Item lançado pelo PDV e ainda não impresso: não existe para a cozinha."""
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, produto.id, quantidade=1)
    (item,) = uow.itens.listar_por_comanda(comanda.id)

    resposta = _cancelar_item(api, cabecalho, comanda.id, item.id)

    assert resposta.status_code == 200
    assert resposta.json()["impressao"]["sucesso"] is True
    assert driver.cupons_de("Cozinha") == 0


def test_cancelar_item_de_outra_conta_devolve_404(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    (item,) = uow.itens.listar_por_comanda(comanda_id)

    resposta = _cancelar_item(api, cabecalho, comanda_id + 999, item.id)

    assert resposta.status_code == 404
    assert uow.itens.buscar_por_id(item.id).cancelado is False


def test_cancelar_item_sem_motivo_devolve_409(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    (item,) = uow.itens.listar_por_comanda(comanda_id)

    resposta = _cancelar_item(api, cabecalho, comanda_id, item.id, motivo="   ")

    assert resposta.status_code == 409
    assert uow.itens.buscar_por_id(item.id).cancelado is False


def test_cancelar_sem_caixa_aberto_devolve_409(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    (item,) = uow.itens.listar_por_comanda(comanda_id)
    caixa_do_gerente.fechado_em = datetime(2026, 9, 24, 23, 0)
    caixa_do_gerente.status = __import__(
        "sistema_lanchonete.domain.enums", fromlist=["StatusCaixa"]
    ).StatusCaixa.FECHADO
    uow.caixas.salvar(caixa_do_gerente)

    resposta = _cancelar_item(api, cabecalho, comanda_id, item.id)

    assert resposta.status_code == 409


def test_cancelar_pedido_derruba_a_conta_inteira_e_avisa_a_cozinha_uma_vez(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=3)
    cupons_antes = driver.cupons_de("Cozinha")

    resposta = api.post(
        f"/api/v1/comandas/{comanda_id}/cancelar",
        headers=cabecalho,
        json={"motivo": "Mesa foi embora", "senha": PIN_OPERACIONAL},
    )

    assert resposta.status_code == 200
    assert resposta.json()["total"] == "0.00"
    assert driver.cupons_de("Cozinha") == cupons_antes + 1
    assert "Mesa foi embora" in driver.texto_de("Cozinha")
    comanda = uow.comandas.buscar_por_id(comanda_id)
    assert comanda.status.value == "CANCELADA"


def test_cancelar_pedido_com_senha_errada_devolve_401(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)

    resposta = api.post(
        f"/api/v1/comandas/{comanda_id}/cancelar",
        headers=cabecalho,
        json={"motivo": "x", "senha": SENHA_ERRADA},
    )

    assert resposta.status_code == 401
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "ABERTA"


def test_cancelamento_bloqueia_apos_5_senhas_erradas_zera_no_acerto_e_nao_afeta_totem(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    """B4 (A4-S1): 5 erradas → 429 MUITAS_TENTATIVAS por 5 min mesmo com senha certa;
    passa o tempo → volta a aceitar; acerto zera o contador; contador próprio."""
    from sistema_lanchonete.services.pareamento_service import Papel

    token_totem = PareamentoService(uow).gerar(Papel.TOTEM)
    cabecalho_totem = {HEADER_DO_TOKEN: token_totem}

    agora = [2000.0]
    api.app.state.relogio_cancelamento = lambda: agora[0]

    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=3)
    (item,) = uow.itens.listar_por_comanda(comanda_id)

    # 4 tentativas erradas + 1 acerto zera o contador
    for _ in range(4):
        r_err = _cancelar_item(api, cabecalho, comanda_id, item.id, senha=SENHA_ERRADA)
        assert r_err.status_code == 401
    r_acerto = _cancelar_item(api, cabecalho, comanda_id, item.id, senha=PIN_LOGIN)
    assert r_acerto.status_code == 200

    # Novo item na comanda para testar 5 erros seguidos -> 429
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=2)
    (item2,) = [i for i in uow.itens.listar_por_comanda(comanda_id) if not i.cancelado]

    for _ in range(3):
        assert _cancelar_item(api, cabecalho, comanda_id, item2.id, senha=SENHA_ERRADA).status_code == 401
    for _ in range(2):
        r_err_conta = api.post(
            f"/api/v1/comandas/{comanda_id}/cancelar",
            headers=cabecalho,
            json={"motivo": "Teste", "senha": SENHA_ERRADA},
        )
        assert r_err_conta.status_code == 401

    # 6ª tentativa: 429 mesmo com a senha certa (tanto em item quanto na comanda)
    r_bloq_item = _cancelar_item(api, cabecalho, comanda_id, item2.id, senha=PIN_OPERACIONAL)
    assert r_bloq_item.status_code == 429
    assert r_bloq_item.json()["codigo"] == "MUITAS_TENTATIVAS"
    assert r_bloq_item.json()["mensagem"] == "Muitas tentativas. Aguarde 5 minutos."

    r_bloq_conta = api.post(
        f"/api/v1/comandas/{comanda_id}/cancelar",
        headers=cabecalho,
        json={"motivo": "Teste", "senha": PIN_OPERACIONAL},
    )
    assert r_bloq_conta.status_code == 429
    assert r_bloq_conta.json()["codigo"] == "MUITAS_TENTATIVAS"

    # Contador próprio: o bloqueio do cancelamento não bloqueia /totem/sair
    r_totem = api.post(
        "/api/v1/totem/sair",
        headers=cabecalho_totem,
        json={"senha": PIN_OPERACIONAL},
    )
    assert r_totem.status_code == 204

    # Passam 5 minutos -> volta a aceitar
    agora[0] += 300.0
    r_liberado = api.post(
        f"/api/v1/comandas/{comanda_id}/cancelar",
        headers=cabecalho,
        json={"motivo": "Agora liberado", "senha": PIN_OPERACIONAL},
    )
    assert r_liberado.status_code == 200
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "CANCELADA"


def test_bloqueio_de_cancelamento_e_por_aparelho_e_descarta_entradas_vencidas(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    """B2.0 (ajuste da B4): o bloqueio vale para o IP que errou, não para o salão.

    Um garçom que erra 5 vezes não pode impedir os outros celulares de cancelar
    numa noite cheia. E o dicionário de tentativas não cresce sem fim: entrada
    vencida é descartada na consulta seguinte, de qualquer aparelho.
    """
    agora = [5000.0]
    api.app.state.relogio_cancelamento = lambda: agora[0]
    aparelho_a = TestClient(api.app, raise_server_exceptions=False, client=("10.0.0.11", 50000))
    aparelho_b = TestClient(api.app, raise_server_exceptions=False, client=("10.0.0.12", 50000))

    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=3)
    (item,) = uow.itens.listar_por_comanda(comanda_id)

    for _ in range(5):
        assert _cancelar_item(aparelho_a, cabecalho, comanda_id, item.id, senha=SENHA_ERRADA).status_code == 401
    bloqueado = _cancelar_item(aparelho_a, cabecalho, comanda_id, item.id, senha=PIN_LOGIN)
    assert bloqueado.status_code == 429
    assert bloqueado.json()["codigo"] == "MUITAS_TENTATIVAS"

    # O aparelho B, no mesmo instante, cancela normalmente.
    liberado = _cancelar_item(aparelho_b, cabecalho, comanda_id, item.id, senha=PIN_LOGIN)
    assert liberado.status_code == 200
    assert uow.itens.buscar_por_id(item.id).cancelado is True

    # Passado o bloqueio, a entrada do A é descartada na próxima consulta (do B).
    assert "10.0.0.11" in api.app.state.cancelamento_por_ip
    agora[0] += 300.0
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=1)
    (item2,) = [i for i in uow.itens.listar_por_comanda(comanda_id) if not i.cancelado]
    assert _cancelar_item(aparelho_b, cabecalho, comanda_id, item2.id, senha=SENHA_ERRADA).status_code == 401
    assert "10.0.0.11" not in api.app.state.cancelamento_por_ip
    assert set(api.app.state.cancelamento_por_ip) == {"10.0.0.12"}


def test_falha_de_impressao_no_cancelamento_nao_desfaz_o_cancelamento(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver_que_falha, uow
):
    """Mesma regra 2 do pedido: gravou primeiro, o papel é aviso âmbar."""
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    (item,) = uow.itens.listar_por_comanda(comanda_id)

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto,
            "impressao",
            ImpressaoService(uow, contexto.auth, abrir_driver=driver_que_falha),
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        resposta = _cancelar_item(cliente, cabecalho, comanda_id, item.id)

    assert resposta.status_code == 200
    assert resposta.json()["impressao"]["sucesso"] is False
    assert uow.itens.buscar_por_id(item.id).cancelado is True


# ----------------------------------------------------------------------
# Fechar conta e receber pagamento (2026-11-07) — o mesmo caminho do PDV
# ----------------------------------------------------------------------

ASSINATURA = '{"v":1,"w":400,"h":150,"tracos":[[[10,90],[50,60],[90,110],[130,70]]]}'


def _fechar(api, cabecalho, comanda_id):
    return api.post(f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho)


def _pagar(api, cabecalho, comanda_id, forma="PIX", valor="10.00", **extra):
    return api.post(
        f"/api/v1/comandas/{comanda_id}/pagamentos",
        headers=cabecalho,
        json={"forma": forma, "valor": valor, **extra},
    )


def test_fechar_conta_imprime_a_pre_conta_e_a_comanda_continua_aberta(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=2)
    cupons_antes = driver.cupons_de("Cozinha")

    resposta = _fechar(api, cabecalho, comanda_id)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["status"] == "ABERTA"
    assert corpo["total"] == "20.00"
    assert corpo["restante"] == "20.00"
    assert corpo["por_pessoa"][:3] == ["20.00", "10.00", "6.67"]
    assert corpo["impressao"]["sucesso"] is True
    assert driver.cupons_de("Cozinha") == cupons_antes + 1
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "ABERTA"
    # Não trava: a mesa pode pedir mais uma rodada depois da conta.
    de_novo = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json=_pedido(comanda_id=comanda_id, itens=[{"produto_id": produto.id, "quantidade": 1}]),
    )
    assert de_novo.status_code == 201


def test_fechar_conta_de_novo_imprime_outra_pre_conta(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver
):
    """"Gerar conta" é um botão só e pode ser tocado quantas vezes o cliente pedir."""
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)
    cupons = driver.cupons_de("Cozinha")

    resposta = _fechar(api, cabecalho, comanda_id)

    assert resposta.status_code == 200
    assert resposta.json()["impressao"]["sucesso"] is True
    assert driver.cupons_de("Cozinha") == cupons + 1


def test_pagamento_sem_fechar_a_conta_antes_e_aceito(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    """Não existe passo obrigatório de pré-conta: a comanda aberta já recebe."""
    comanda_id = _pedir(api, cabecalho, mesa, produto)

    resposta = _pagar(api, cabecalho, comanda_id, valor="10.00")

    assert resposta.status_code == 201
    assert resposta.json()["comanda_fechada"] is True
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "FECHADA"


def test_pagamento_que_quita_fecha_a_mesa_e_imprime_o_recibo(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=2)
    _fechar(api, cabecalho, comanda_id)
    cupons = driver.cupons_de("Cozinha")

    resposta = _pagar(api, cabecalho, comanda_id, forma="PIX", valor="20,00")

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["comanda_fechada"] is True
    assert corpo["restante"] == "0.00"
    assert corpo["troco"] is None
    assert corpo["impressao"]["sucesso"] is True
    assert driver.cupons_de("Cozinha") == cupons + 1
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "FECHADA"
    assert uow.mesas.buscar_por_id(mesa.id).status.value == "LIVRE"


def test_pagamento_parcial_fica_na_tela_sem_papel(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto, quantidade=2)
    _fechar(api, cabecalho, comanda_id)
    cupons = driver.cupons_de("Cozinha")

    resposta = _pagar(api, cabecalho, comanda_id, forma="DINHEIRO", valor="5.00")

    corpo = resposta.json()
    assert resposta.status_code == 201
    assert corpo["comanda_fechada"] is False
    assert corpo["total_pago"] == "5.00"
    assert corpo["restante"] == "15.00"
    assert corpo["impressao"] is None
    assert driver.cupons_de("Cozinha") == cupons
    conta = api.get(f"/api/v1/comandas/{comanda_id}/pagamento", headers=cabecalho).json()
    assert conta["restante"] == "15.00"
    assert conta["total_pago"] == "5.00"


def test_dinheiro_acima_do_restante_devolve_o_troco(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    corpo = _pagar(api, cabecalho, comanda_id, forma="DINHEIRO", valor="50.00").json()

    assert corpo["troco"] == "40.00"
    assert corpo["comanda_fechada"] is True


def test_pix_acima_do_restante_e_recusado(api, cabecalho, mesa, produto, caixa_do_gerente, impressora):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    resposta = _pagar(api, cabecalho, comanda_id, forma="PIX", valor="50.00")

    assert resposta.status_code == 409
    assert "Só pagamento em dinheiro gera troco" in resposta.json()["mensagem"]


def test_valor_ilegivel_devolve_409_e_nao_grava(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    resposta = _pagar(api, cabecalho, comanda_id, valor="abc")

    assert resposta.status_code == 409
    assert uow.pagamentos.listar_por_comanda(comanda_id) == []


def test_forma_desconhecida_devolve_422(api, cabecalho, mesa, produto, caixa_do_gerente, impressora):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    assert _pagar(api, cabecalho, comanda_id, forma="CHEQUE").status_code == 422


def test_consumo_interno_exige_funcionario_e_assinatura(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, funcionario
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    sem_assinatura = _pagar(
        api, cabecalho, comanda_id, forma="CONSUMO_INTERNO", funcionario_id=funcionario.id
    )
    assert sem_assinatura.status_code == 409
    assert "assinatura" in sem_assinatura.json()["mensagem"]

    com = _pagar(
        api,
        cabecalho,
        comanda_id,
        forma="CONSUMO_INTERNO",
        funcionario_id=funcionario.id,
        assinatura=ASSINATURA,
    )
    assert com.status_code == 201
    assert com.json()["comanda_fechada"] is True


def test_funcionarios_lista_os_ativos_para_o_consumo(api, cabecalho, funcionario):
    corpo = api.get("/api/v1/funcionarios", headers=cabecalho).json()

    assert {"id": funcionario.id, "nome": "Garçom", "cargo": "Garçom", "eh_dono": False} in corpo["funcionarios"]


def test_funcionarios_traz_o_cargo_para_o_app_escolher_quem_atende(
    api, cabecalho, funcionarios, gerente
):
    """B2.2: na tela "Quem está atendendo?" o app põe os garçons primeiro.

    `cargo` é aditivo: o texto do cadastro, ou `null` no cadastro antigo sem
    cargo. A lista continua a mesma do consumo interno — só os ativos, na
    ordem do nome —, e é o app que agrupa por cargo.
    """
    bia = funcionarios.criar("Bia", "Caixa")
    ze = funcionarios.criar("Zé", "Garçom")
    antiga = funcionarios.criar("Ana")
    saiu = funcionarios.criar("Caio", "Garçom")
    funcionarios.desativar(saiu.id)

    corpo = api.get("/api/v1/funcionarios", headers=cabecalho).json()

    assert corpo["funcionarios"] == [
        {"id": antiga.id, "nome": "Ana", "cargo": None, "eh_dono": False},
        {"id": bia.id, "nome": "Bia", "cargo": "Caixa", "eh_dono": False},
        {"id": ze.id, "nome": "Zé", "cargo": "Garçom", "eh_dono": False},
    ]


def test_falha_do_papel_no_recibo_nao_desfaz_o_pagamento(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, driver_que_falha, uow
):
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto,
            "impressao",
            ImpressaoService(uow, contexto.auth, abrir_driver=driver_que_falha),
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        resposta = _pagar(cliente, cabecalho, comanda_id)

    assert resposta.status_code == 201
    assert resposta.json()["comanda_fechada"] is True
    assert resposta.json()["impressao"]["sucesso"] is False
    assert uow.comandas.buscar_por_id(comanda_id).status.value == "FECHADA"


def test_pedido_de_tres_itens_com_terceiro_arquivado_e_atomico(
    api, cabecalho, mesa, produto, caixa_do_gerente, uow
):
    """R1: falha no 3º item não grava os 2 primeiros nem deixa comanda órfã."""
    from sistema_lanchonete.domain.produto import Produto

    segundo = uow.produtos.salvar(
        Produto(nome="Batata", preco=Decimal("15.00"), categoria_id=produto.categoria_id, ativo=True)
    )
    arquivado = uow.produtos.salvar(
        Produto(
            nome="Lanche Velho",
            preco=Decimal("25.00"),
            categoria_id=produto.categoria_id,
            ativo=False,
            arquivado=True,
        )
    )
    uow.commit()

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json={
            "mesa_id": mesa.id,
            "itens": [
                {"produto_id": produto.id, "quantidade": 1},
                {"produto_id": segundo.id, "quantidade": 2},
                {"produto_id": arquivado.id, "quantidade": 1},
            ],
        },
    )

    assert resposta.status_code == 409
    assert "foi excluído do cardápio e não pode ser vendido" in resposta.json()["mensagem"]
    assert uow.comandas.buscar_aberta_por_mesa(mesa.id) is None
    assert uow.mesas.buscar_por_id(mesa.id).status.value == "LIVRE"


def test_pedido_em_comanda_existente_com_terceiro_arquivado_nao_adiciona_nada(
    api, cabecalho, mesa, produto, caixa_do_gerente, uow
):
    """R1: numa comanda já aberta, 3º item arquivado mantém exatamente os itens anteriores."""
    from sistema_lanchonete.domain.produto import Produto

    comanda_id = _pedir(api, cabecalho, mesa, produto)
    arquivado = uow.produtos.salvar(
        Produto(
            nome="Refrigerante Antigo",
            preco=Decimal("8.00"),
            categoria_id=produto.categoria_id,
            ativo=False,
            arquivado=True,
        )
    )
    uow.commit()

    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json={
            "comanda_id": comanda_id,
            "itens": [
                {"produto_id": produto.id, "quantidade": 1},
                {"produto_id": produto.id, "quantidade": 2},
                {"produto_id": arquivado.id, "quantidade": 1},
            ],
        },
    )

    assert resposta.status_code == 409
    itens = uow.itens.listar_por_comanda(comanda_id)
    assert len(itens) == 1


def test_pedido_com_mesma_chave_duas_vezes_e_idempotente(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    """R2: mesma chave 2x em /pedidos → 1 comanda, itens 1x, impressão 1x, 2ª resposta igual à 1ª."""
    import uuid
    from unittest.mock import MagicMock

    chave = str(uuid.uuid4())
    impressoes = MagicMock(return_value=[])

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        contexto.impressao.imprimir_comanda = impressoes
        yield contexto

    corpo = {
        "chave": chave,
        "mesa_id": mesa.id,
        "itens": [{"produto_id": produto.id, "quantidade": 2}],
    }
    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        r1 = cliente.post("/api/v1/pedidos", headers=cabecalho, json=corpo)
        r2 = cliente.post("/api/v1/pedidos", headers=cabecalho, json=corpo)

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r2.json() == r1.json()
    comanda_id = r1.json()["comanda_id"]
    assert len(uow.itens.listar_por_comanda(comanda_id)) == 1
    assert impressoes.call_count == 1


def test_pagamento_com_mesma_chave_duas_vezes_e_idempotente(
    api, cabecalho, mesa, produto, caixa_do_gerente, impressora, uow
):
    """R2: mesma chave 2x em /pagamentos → 1 pagamento, recibo 1x, 2ª resposta igual à 1ª."""
    import uuid
    from unittest.mock import MagicMock
    from sistema_lanchonete.services.impressao_service import ResultadoImpressao

    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)
    chave = str(uuid.uuid4())
    recibos = MagicMock(return_value=ResultadoImpressao("Balcão", 1, True))

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        contexto.impressao.imprimir_recibo = recibos
        yield contexto

    corpo = {"chave": chave, "forma": "PIX", "valor": "10.00"}
    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        r1 = cliente.post(
            f"/api/v1/comandas/{comanda_id}/pagamentos", headers=cabecalho, json=corpo
        )
        r2 = cliente.post(
            f"/api/v1/comandas/{comanda_id}/pagamentos", headers=cabecalho, json=corpo
        )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r2.json() == r1.json()
    assert len(uow.pagamentos.listar_por_comanda(comanda_id)) == 1
    assert recibos.call_count == 1


def test_gerar_e_revogar_token_totem_nao_afeta_atendente(uow):
    """R3: tokens de atendente e totem são independentes."""
    from sistema_lanchonete.services.pareamento_service import Papel

    servico = PareamentoService(uow)
    token_atendente = servico.gerar(Papel.ATENDENTE)
    token_totem = servico.gerar(Papel.TOTEM)

    assert token_atendente != token_totem
    assert servico.papel_do_token(token_atendente) is Papel.ATENDENTE
    assert servico.papel_do_token(token_totem) is Papel.TOTEM
    assert servico.papel_do_token("invalido") is None
    assert servico.papel_do_token(None) is None

    servico.revogar(Papel.TOTEM)
    assert servico.papel_do_token(token_totem) is None
    assert servico.papel_do_token(token_atendente) is Papel.ATENDENTE

    token_totem_novo = servico.gerar(Papel.TOTEM)
    servico.revogar(Papel.ATENDENTE)
    assert servico.papel_do_token(token_atendente) is None
    assert servico.papel_do_token(token_totem_novo) is Papel.TOTEM


def test_matriz_de_papeis_cobre_todas_as_rotas_e_bloqueia_totem_com_403(
    api, uow, mesa, produto, caixa_do_gerente
):
    """R3: toda rota /api/v1 exceto /saude declara papéis; totem leva 403 nas do atendente."""
    from fastapi.routing import APIRoute

    from sistema_lanchonete.services.pareamento_service import Papel

    servico = PareamentoService(uow)
    token_totem = servico.gerar(Papel.TOTEM)
    cabecalho_totem = {"X-Token-Atendente": token_totem}

    def _coletar_rotas(rotas):
        achadas = []
        for item in rotas:
            if isinstance(item, APIRoute):
                achadas.append(item)
            elif hasattr(item, "original_router"):
                achadas.extend(_coletar_rotas(item.original_router.routes))
        return achadas

    rotas_v1 = [
        rota
        for rota in _coletar_rotas(api.app.routes)
        if rota.path.startswith("/api/v1")
    ]
    assert len(rotas_v1) >= 12

    for rota in rotas_v1:
        if rota.path == "/api/v1/saude":
            continue
        papeis_declarados = [
            getattr(dep.call, "papeis_permitidos", None)
            for dep in rota.dependant.dependencies
            if getattr(dep.call, "papeis_permitidos", None) is not None
        ]
        assert papeis_declarados, f"Rota {rota.methods} {rota.path} não declara exigir_papel"

    # Totem pode acessar cardápio e fotos
    assert api.get("/api/v1/cardapio", headers=cabecalho_totem).status_code == 200
    assert api.get("/api/v1/cardapio/fotos", headers=cabecalho_totem).status_code == 200

    # Totem leva 403 em TODAS as rotas exclusivas do atendente
    rotas_atendente = [
        ("GET", "/api/v1/mesas", None),
        ("POST", "/api/v1/pedidos", {"mesa_id": mesa.id, "itens": [{"produto_id": produto.id, "quantidade": 1}]}),
        ("GET", "/api/v1/comandas/1", None),
        ("POST", "/api/v1/comandas/1/itens/1/cancelar", {"motivo": "x", "senha": "123"}),
        ("POST", "/api/v1/comandas/1/cancelar", {"motivo": "x", "senha": "123"}),
        ("GET", "/api/v1/comandas/1/pagamento", None),
        ("POST", "/api/v1/comandas/1/fechar-conta", None),
        ("GET", "/api/v1/funcionarios", None),
        ("POST", "/api/v1/comandas/1/pagamentos", {"forma": "PIX", "valor": "10.00"}),
    ]
    for metodo, caminho, corpo in rotas_atendente:
        sem_token = api.request(metodo, caminho, json=corpo)
        assert sem_token.status_code == 401, f"{metodo} {caminho} sem token devia dar 401"

        com_totem = api.request(metodo, caminho, headers=cabecalho_totem, json=corpo)
        assert com_totem.status_code == 403, f"{metodo} {caminho} com totem devia dar 403"
        assert com_totem.json()["codigo"] == "AcessoNegadoError"


def test_saude_informa_caixa_aberto_sem_exigir_token(api, uow, gerente):
    """R4: GET /saude responde sem token com caixa_aberto=false/true."""
    from sistema_lanchonete.services.auth_service import AuthService
    from sistema_lanchonete.services.caixa_service import CaixaService

    fechado = api.get("/api/v1/saude")
    assert fechado.status_code == 200
    assert fechado.json()["caixa_aberto"] is False

    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    CaixaService(uow, auth).abrir(Decimal("100.00"))

    aberto = api.get("/api/v1/saude")
    assert aberto.status_code == 200
    assert aberto.json()["caixa_aberto"] is True


def test_chave_de_pedido_reusada_em_pagamento_da_409_sem_gravar(
    api, cabecalho, mesa, produto, caixa_do_gerente, uow
):
    """F1a: chave já usada em /pedidos não pode ser reaproveitada em /pagamentos."""
    import uuid

    chave = str(uuid.uuid4())
    r_pedido = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json={
            "chave": chave,
            "mesa_id": mesa.id,
            "itens": [{"produto_id": produto.id, "quantidade": 1}],
        },
    )
    assert r_pedido.status_code == 201
    comanda_id = r_pedido.json()["comanda_id"]
    _fechar(api, cabecalho, comanda_id)

    r_pag = api.post(
        f"/api/v1/comandas/{comanda_id}/pagamentos",
        headers=cabecalho,
        json={"chave": chave, "forma": "PIX", "valor": "10.00"},
    )
    assert r_pag.status_code == 409
    assert r_pag.json()["mensagem"] == "Esta chave já foi usada em outra operação."
    assert uow.pagamentos.listar_por_comanda(comanda_id) == []


def test_chave_de_pagamento_da_comanda_a_reusada_na_comanda_b_da_409_sem_gravar(
    api, cabecalho, mesa, produto, caixa_do_gerente, uow
):
    """F1a: chave de pagamento da comanda A não pode ser reusada na comanda B."""
    import uuid
    from sistema_lanchonete.domain.mesa import Mesa

    mesa_b = uow.mesas.salvar(Mesa(numero=99))
    uow.commit()

    comanda_a = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_a)
    comanda_b = _pedir(api, cabecalho, mesa_b, produto)
    _fechar(api, cabecalho, comanda_b)

    chave = str(uuid.uuid4())
    r_a = api.post(
        f"/api/v1/comandas/{comanda_a}/pagamentos",
        headers=cabecalho,
        json={"chave": chave, "forma": "PIX", "valor": "10.00"},
    )
    assert r_a.status_code == 201

    r_b = api.post(
        f"/api/v1/comandas/{comanda_b}/pagamentos",
        headers=cabecalho,
        json={"chave": chave, "forma": "PIX", "valor": "10.00"},
    )
    assert r_b.status_code == 409
    assert r_b.json()["mensagem"] == "Esta chave já foi usada em outra operação."
    assert uow.pagamentos.listar_por_comanda(comanda_b) == []


def test_chave_de_pedido_da_comanda_a_reusada_na_comanda_b_da_409(
    api, cabecalho, mesa, produto, caixa_do_gerente, uow
):
    """F1a: chave usada em /pedidos de uma comanda não pode ser reusada noutra comanda."""
    import uuid
    from sistema_lanchonete.domain.mesa import Mesa

    mesa_b = uow.mesas.salvar(Mesa(numero=98))
    uow.commit()
    comanda_b = _pedir(api, cabecalho, mesa_b, produto)

    chave = str(uuid.uuid4())
    r_a = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json={
            "chave": chave,
            "mesa_id": mesa.id,
            "itens": [{"produto_id": produto.id, "quantidade": 1}],
        },
    )
    assert r_a.status_code == 201

    r_b = api.post(
        "/api/v1/pedidos",
        headers=cabecalho,
        json={
            "chave": chave,
            "comanda_id": comanda_b,
            "itens": [{"produto_id": produto.id, "quantidade": 1}],
        },
    )
    assert r_b.status_code == 409
    assert r_b.json()["mensagem"] == "Esta chave já foi usada em outra operação."
    assert len(uow.itens.listar_por_comanda(comanda_b)) == 1


# ---------------------------------------------------------------------------
# Papel dono — "Bater pedidos" no app do dono (2026-11-25)
# ---------------------------------------------------------------------------


@pytest.fixture
def cabecalho_do_dono(uow):
    from sistema_lanchonete.services.pareamento_service import Papel

    return {HEADER_DO_TOKEN: PareamentoService(uow).gerar(Papel.DONO)}


def test_token_do_dono_nasce_uma_vez_e_nao_derruba_o_atendente(uow, token):
    from sistema_lanchonete.services.pareamento_service import Papel

    pareamento = PareamentoService(uow)
    primeiro = pareamento.token_do_dono()

    assert pareamento.token_do_dono() == primeiro
    assert pareamento.papel_do_token(primeiro) is Papel.DONO
    assert pareamento.papel_do_token(token) is Papel.ATENDENTE
    pareamento.gerar(Papel.ATENDENTE)
    assert pareamento.papel_do_token(primeiro) is Papel.DONO


def test_dono_lanca_pedido_como_caixa_mesmo_mandando_funcionario(
    api, cabecalho_do_dono, mesa, produto, funcionario, caixa_do_gerente, impressora, uow
):
    resposta = api.post(
        "/api/v1/pedidos",
        headers=cabecalho_do_dono,
        json=_pedido(
            mesa_id=mesa.id,
            funcionario_id=funcionario.id,
            itens=[{"produto_id": produto.id, "quantidade": 1}],
        ),
    )

    assert resposta.status_code == 201
    assert uow.comandas.buscar_por_id(resposta.json()["comanda_id"]).atendente_id is None


def test_dono_nao_entra_nas_rotas_do_totem(api, cabecalho_do_dono):
    resposta = api.post("/api/v1/totem/sair", headers=cabecalho_do_dono, json={"senha": "0000"})

    assert resposta.status_code == 403


def test_o_dono_so_aparece_para_ele_mesmo(api, cabecalho, cabecalho_do_dono, funcionario, uow):
    do_dono = api.get("/api/v1/funcionarios", headers=cabecalho_do_dono).json()["funcionarios"]
    do_atendente = api.get("/api/v1/funcionarios", headers=cabecalho).json()["funcionarios"]

    assert do_dono[0]["eh_dono"] is True and do_dono[0]["cargo"] == "Dono"
    assert [f["id"] for f in do_dono[1:]] == [f["id"] for f in do_atendente]
    assert not any(f["eh_dono"] for f in do_atendente)
    # nem nas listas do PDV
    assert all(f.cargo != "Dono" for f in uow.funcionarios.listar_todos())


def _id_do_dono(api, cabecalho_do_dono):
    linhas = api.get("/api/v1/funcionarios", headers=cabecalho_do_dono).json()["funcionarios"]
    return next(f["id"] for f in linhas if f["eh_dono"])


def test_consumo_do_dono_sem_assinatura_nasce_quitado(
    api, cabecalho_do_dono, mesa, produto, caixa_do_gerente, impressora, uow
):
    dono_id = _id_do_dono(api, cabecalho_do_dono)
    comanda_id = _pedir(api, cabecalho_do_dono, mesa, produto)
    _fechar(api, cabecalho_do_dono, comanda_id)

    resposta = _pagar(
        api, cabecalho_do_dono, comanda_id, forma="CONSUMO_INTERNO", funcionario_id=dono_id
    )

    assert resposta.status_code == 201
    assert resposta.json()["comanda_fechada"] is True
    consumo = uow.pagamentos.listar_consumos_do_funcionario(dono_id)[0]
    assert consumo.valor_quitado == consumo.valor == Decimal("10.00")
    assert consumo.assinatura is None
    assert uow.funcionarios.buscar_por_id(dono_id).saldo_devedor == Decimal("0")


def test_atendente_nao_lanca_consumo_no_nome_do_dono(
    api, cabecalho, cabecalho_do_dono, mesa, produto, caixa_do_gerente, impressora
):
    dono_id = _id_do_dono(api, cabecalho_do_dono)
    comanda_id = _pedir(api, cabecalho, mesa, produto)
    _fechar(api, cabecalho, comanda_id)

    resposta = _pagar(
        api, cabecalho, comanda_id, forma="CONSUMO_INTERNO", funcionario_id=dono_id, assinatura=ASSINATURA
    )

    assert resposta.status_code == 409
    assert "app do dono" in resposta.json()["mensagem"]


def test_dono_lancando_consumo_de_outra_pessoa_ainda_pede_assinatura(
    api, cabecalho_do_dono, mesa, produto, funcionario, caixa_do_gerente, impressora
):
    comanda_id = _pedir(api, cabecalho_do_dono, mesa, produto)
    _fechar(api, cabecalho_do_dono, comanda_id)

    sem = _pagar(
        api, cabecalho_do_dono, comanda_id, forma="CONSUMO_INTERNO", funcionario_id=funcionario.id
    )
    assert sem.status_code == 409
    com = _pagar(
        api,
        cabecalho_do_dono,
        comanda_id,
        forma="CONSUMO_INTERNO",
        funcionario_id=funcionario.id,
        assinatura=ASSINATURA,
    )
    assert com.status_code == 201


def test_o_dono_nao_se_edita_nem_se_exclui_por_tela_nenhuma(funcionarios, gerente):
    from sistema_lanchonete.services.exceptions import RecursoNaoEncontradoError

    dono = funcionarios.funcionario_do_dono()
    for acao in (
        lambda: funcionarios.editar(dono.id, "Outro"),
        lambda: funcionarios.desativar(dono.id),
        lambda: funcionarios.excluir(dono.id),
    ):
        with pytest.raises(RecursoNaoEncontradoError):
            acao()
