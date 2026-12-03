"""Testes de integração da API local do Totem (Modo A — Fase 2)."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from sistema_lanchonete.api.app import criar_app
from sistema_lanchonete.api.contexto import montar
from sistema_lanchonete.domain.categoria import Categoria
from sistema_lanchonete.domain.enums import PerfilUsuario, TipoConexaoImpressora
from sistema_lanchonete.domain.impressora import Impressora
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.domain.usuario import Usuario
from sistema_lanchonete.repository.base import Base
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.caixa_service import CaixaService
from sistema_lanchonete.services.pareamento_service import Papel, PareamentoService


@pytest.fixture
def uow():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessao = sessionmaker(bind=engine)()
    unidade = UnitOfWork(session=sessao)
    yield unidade
    sessao.close()


@pytest.fixture
def api(uow):
    @contextmanager
    def abrir_contexto():
        yield montar(uow)

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        yield cliente


@pytest.fixture
def gerente(uow):
    usuario = uow.usuarios.salvar(
        Usuario(nome="Gerente", perfil=PerfilUsuario.GERENTE, ativo=True)
    )
    uow.commit()
    return usuario


@pytest.fixture
def caixa_aberto(uow, gerente):
    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    return CaixaService(uow, auth).abrir(Decimal("100.00"))


@pytest.fixture
def produtos(uow):
    cat = uow.categorias.salvar(Categoria(nome="Lanches", ativo=True))
    p1 = uow.produtos.salvar(
        Produto(nome="X-Burger", preco=Decimal("19.00"), categoria_id=cat.id, ativo=True)
    )
    p2 = uow.produtos.salvar(
        Produto(nome="Refrigerante", preco=Decimal("7.50"), categoria_id=cat.id, ativo=True)
    )
    inativo = uow.produtos.salvar(
        Produto(nome="Desativado", preco=Decimal("10.00"), categoria_id=cat.id, ativo=False)
    )
    arquivado = uow.produtos.salvar(
        Produto(
            nome="Arquivado",
            preco=Decimal("10.00"),
            categoria_id=cat.id,
            ativo=False,
            arquivado=True,
        )
    )
    uow.commit()
    return p1, p2, inativo, arquivado


@pytest.fixture
def cabecalho_totem(uow):
    token = PareamentoService(uow).gerar(Papel.TOTEM)
    return {"X-Token-Atendente": token}


@pytest.fixture
def cabecalho_atendente(uow):
    token = PareamentoService(uow).gerar(Papel.ATENDENTE)
    return {"X-Token-Atendente": token}


@pytest.fixture
def impressora_padrao(uow):
    imp = uow.impressoras.salvar(
        Impressora(
            nome="Balcão",
            tipo_conexao=TipoConexaoImpressora.ARQUIVO,
            caminho_arquivo="/tmp/cupom_teste_totem.txt",
            ativa=True,
            padrao=True,
        )
    )
    uow.commit()
    return imp


def test_previa_calcula_linhas_e_total_sem_gravar_nada(
    api, cabecalho_totem, caixa_aberto, produtos, uow
):
    p1, p2, _, _ = produtos

    resposta = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={
            "itens": [
                {"produto_id": p1.id, "quantidade": 2, "observacao": "sem cebola"},
                {"produto_id": p2.id, "quantidade": 1},
            ]
        },
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["versao_contrato"] == 1
    assert corpo["total"] == "45.50"
    assert corpo["linhas"] == [
        {
            "produto_id": p1.id,
            "nome": "X-Burger",
            "quantidade": 2,
            "unitario": "19.00",
            "subtotal": "38.00",
            "observacao": "sem cebola",
            "adicionais": [],
        },
        {
            "produto_id": p2.id,
            "nome": "Refrigerante",
            "quantidade": 1,
            "unitario": "7.50",
            "subtotal": "7.50",
            "observacao": None,
            "adicionais": [],
        },
    ]
    assert uow.comandas.listar_todos() == []
    assert uow.itens.listar_todos() == []


def test_previa_recusa_sem_caixa_aberto_e_produto_arquivado_ou_desativado(
    api, cabecalho_totem, produtos, uow, gerente
):
    p1, _, inativo, arquivado = produtos

    sem_caixa = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={"itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    assert sem_caixa.status_code == 409
    assert "Não há caixa aberto" in sem_caixa.json()["mensagem"]

    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    CaixaService(uow, auth).abrir(Decimal("50.00"))

    r_arq = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={"itens": [{"produto_id": arquivado.id, "quantidade": 1}]},
    )
    assert r_arq.status_code == 409
    assert "excluído do cardápio" in r_arq.json()["mensagem"]

    r_ina = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={"itens": [{"produto_id": inativo.id, "quantidade": 1}]},
    )
    assert r_ina.status_code == 409
    assert "está desativado" in r_ina.json()["mensagem"]


@pytest.mark.parametrize(
    "payload",
    [
        {"itens": []},
        {"itens": [{"produto_id": 1, "quantidade": 1}] * 31},
        {"itens": [{"produto_id": 1, "quantidade": 0}]},
        {"itens": [{"produto_id": 1, "quantidade": 21}]},
        {"itens": [{"produto_id": 1, "quantidade": 1, "observacao": "x" * 81}]},
    ],
)
def test_previa_aplica_limites_pydantic_422(api, cabecalho_totem, caixa_aberto, payload):
    resposta = api.post("/api/v1/totem/previa", headers=cabecalho_totem, json=payload)
    assert resposta.status_code == 422


def test_previa_bloqueia_atendente_com_403_e_sem_token_com_401(
    api, cabecalho_atendente, caixa_aberto, produtos
):
    p1, *_ = produtos
    corpo = {"itens": [{"produto_id": p1.id, "quantidade": 1}]}

    assert api.post("/api/v1/totem/previa", json=corpo).status_code == 401
    assert (
        api.post("/api/v1/totem/previa", headers=cabecalho_atendente, json=corpo).status_code == 403
    )


def test_criar_pedido_totem_bate_com_previa_cria_comandas_novas_e_numera_por_turno(
    api, cabecalho_totem, caixa_aberto, produtos, uow, gerente
):
    import uuid
    from sistema_lanchonete.services.comanda_service import ComandaService

    p1, p2, _, _ = produtos
    itens = [
        {"produto_id": p1.id, "quantidade": 2, "observacao": "sem cebola"},
        {"produto_id": p2.id, "quantidade": 1},
    ]

    r_previa = api.post("/api/v1/totem/previa", headers=cabecalho_totem, json={"itens": itens})
    assert r_previa.status_code == 200

    r1 = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": itens},
    )
    r2 = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    r3 = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": p2.id, "quantidade": 1}]},
    )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r3.status_code == 201
    assert r1.json()["total"] == r_previa.json()["total"]
    assert [r1.json()["numero"], r2.json()["numero"], r3.json()["numero"]] == [
        "T-001",
        "T-002",
        "T-003",
    ]
    assert len({r1.json()["comanda_id"], r2.json()["comanda_id"], r3.json()["comanda_id"]}) == 3

    c1 = uow.comandas.buscar_por_id(r1.json()["comanda_id"])
    assert c1.origem == "TOTEM"
    assert c1.mesa_id is None
    assert c1.numero_pedido == 1

    # Fecha o caixa atual (ignorando comandas abertas) e abre novo turno → volta para T-001
    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    caixa_srv = CaixaService(uow, auth)
    caixa_srv.fechar(
        caixa_aberto.id,
        Decimal("0"),
        Decimal("0"),
        "050727",
        ignorar_comandas_abertas=True,
    )
    caixa_srv.abrir(Decimal("100.00"))

    r_novo_turno = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    assert r_novo_turno.status_code == 201
    assert r_novo_turno.json()["numero"] == "T-001"


def test_pedido_totem_reenvio_com_mesma_chave_devolve_200_sem_duplicar(
    api, cabecalho_totem, caixa_aberto, produtos, uow
):
    import uuid

    p1, *_ = produtos
    chave = str(uuid.uuid4())
    corpo = {"chave": chave, "itens": [{"produto_id": p1.id, "quantidade": 2}]}

    r1 = api.post("/api/v1/totem/pedidos", headers=cabecalho_totem, json=corpo)
    r2 = api.post("/api/v1/totem/pedidos", headers=cabecalho_totem, json=corpo)

    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r2.json()["comanda_id"] == r1.json()["comanda_id"]
    assert r2.json()["numero"] == r1.json()["numero"] == "T-001"
    assert r2.json()["total"] == r1.json()["total"]
    assert len(uow.comandas.listar_todos()) == 1
    assert len(uow.itens.listar_por_comanda(r1.json()["comanda_id"])) == 1


def test_pedido_totem_falha_no_ultimo_item_nao_grava_comanda_item_nem_chave(
    api, cabecalho_totem, caixa_aberto, produtos, uow
):
    import uuid

    p1, p2, _, arquivado = produtos
    chave = str(uuid.uuid4())

    r = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={
            "chave": chave,
            "itens": [
                {"produto_id": p1.id, "quantidade": 1},
                {"produto_id": p2.id, "quantidade": 1},
                {"produto_id": arquivado.id, "quantidade": 1},
            ],
        },
    )

    assert r.status_code == 409
    assert uow.comandas.listar_todos() == []
    assert uow.itens.listar_todos() == []
    assert uow.idempotencia.buscar_por_chave(chave) is None


def test_pedido_totem_sem_caixa_409_e_chave_invalida_422_e_reuso_escopo_409(
    api, cabecalho_totem, cabecalho_atendente, produtos, uow, gerente
):
    import uuid
    from sistema_lanchonete.domain.mesa import Mesa

    p1, *_ = produtos
    sem_caixa = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    assert sem_caixa.status_code == 409
    assert "Não há caixa aberto" in sem_caixa.json()["mensagem"]

    invalida = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": "nao-e-uuid4", "itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    assert invalida.status_code == 422

    # Abre caixa e grava chave no escopo PEDIDO (atendente), depois tenta reusar no totem → 409
    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    CaixaService(uow, auth).abrir(Decimal("50.00"))
    mesa = uow.mesas.salvar(Mesa(numero=1))
    uow.commit()

    chave = str(uuid.uuid4())
    r_atend = api.post(
        "/api/v1/pedidos",
        headers=cabecalho_atendente,
        json={"chave": chave, "mesa_id": mesa.id, "itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    assert r_atend.status_code == 201

    r_totem = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": chave, "itens": [{"produto_id": p1.id, "quantidade": 1}]},
    )
    assert r_totem.status_code == 409
    assert r_totem.json()["mensagem"] == "Esta chave já foi usada em outra operação."


def test_pedido_totem_concorrencia_em_arquivo_temporario_gera_numeros_distintos(tmp_path):
    """T4: dois pedidos simultâneos em SQLite em arquivo (tmp_path) recebem números diferentes."""
    import threading
    import uuid
    from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar

    arquivo = tmp_path / "concorrencia_totem.db"
    engine = create_engine(f"sqlite:///{arquivo}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Fabrica = sessionmaker(bind=engine)

    with UnitOfWork(session=Fabrica()) as uow_setup:
        gerente = uow_setup.usuarios.salvar(
            Usuario(nome="Gerente", perfil=PerfilUsuario.GERENTE, ativo=True)
        )
        cat = uow_setup.categorias.salvar(Categoria(nome="Lanches", ativo=True))
        prod = uow_setup.produtos.salvar(
            Produto(nome="X-Burger", preco=Decimal("20.00"), categoria_id=cat.id, ativo=True)
        )
        uow_setup.commit()
        auth_setup = AuthService(uow_setup)
        auth_setup.assumir_operador_do_turno(gerente)
        CaixaService(uow_setup, auth_setup).abrir(Decimal("100.00"))
        gerente_id = gerente.id
        prod_id = prod.id

    barreira = threading.Barrier(2)
    numeros: list[str] = []
    erros: list[Exception] = []
    trava = threading.Lock()

    def trabalhador():
        try:
            with UnitOfWork(session=Fabrica()) as uow_t:
                auth_t = AuthService(uow_t)
                op = uow_t.usuarios.buscar_por_id(gerente_id)
                auth_t.assumir_operador_do_turno(op)
                srv = ComandaService(uow_t, auth_t)
                barreira.wait(timeout=5.0)
                criado = srv.criar_pedido_totem(
                    [ItemParaLancar(prod_id, 1)], str(uuid.uuid4())
                )
                with trava:
                    numeros.append(criado.comanda.numero_totem)
        except Exception as exc:  # noqa: BLE001
            with trava:
                erros.append(exc)

    t1 = threading.Thread(target=trabalhador)
    t2 = threading.Thread(target=trabalhador)
    t1.start()
    t2.start()
    t1.join(timeout=10.0)
    t2.join(timeout=10.0)
    engine.dispose()

    assert erros == [], f"Erros na concorrência: {erros}"
    assert set(numeros) == {"T-001", "T-002"}


def test_pedido_totem_falha_de_impressora_devolve_201_e_enfileira_via_do_cliente(
    cabecalho_totem, caixa_aberto, produtos, impressora_padrao, uow
):
    """T5: falha de papel não derruba pedido (201, impressao.sucesso=False, enfileirado=True)."""
    import uuid
    from sistema_lanchonete.hardware.impressora_escpos import ErroDeImpressao
    from sistema_lanchonete.services.impressao_service import ImpressaoService

    p1, *_ = produtos

    @contextmanager
    def driver_que_falha(_parametros):
        raise ErroDeImpressao("Impressora sem papel")
        yield  # pragma: no cover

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
            "/api/v1/totem/pedidos",
            headers=cabecalho_totem,
            json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": p1.id, "quantidade": 1}]},
        )

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["numero"] == "T-001"
    assert corpo["impressao"]["sucesso"] is False
    assert corpo["impressao"]["enfileirado"] is True
    assert len(uow.fila_impressao.listar_pendentes()) == 1


def test_pedido_totem_reenvio_nao_reimprime_via_do_cliente(
    cabecalho_totem, caixa_aberto, produtos, impressora_padrao, uow
):
    """T5: reenvio com a mesma chave devolve 200 e NÃO chama imprimir_via_do_cliente novamente."""
    import uuid
    from unittest.mock import MagicMock
    from sistema_lanchonete.services.impressao_service import ResultadoImpressao

    p1, *_ = produtos
    chave = str(uuid.uuid4())
    vias = MagicMock(return_value=ResultadoImpressao("Balcão", 1, True))

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        contexto.impressao.imprimir_via_do_cliente = vias
        yield contexto

    corpo = {"chave": chave, "itens": [{"produto_id": p1.id, "quantidade": 1}]}
    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        r1 = cliente.post("/api/v1/totem/pedidos", headers=cabecalho_totem, json=corpo)
        r2 = cliente.post("/api/v1/totem/pedidos", headers=cabecalho_totem, json=corpo)

    assert r1.status_code == 201
    assert r2.status_code == 200
    assert vias.call_count == 1


def test_totem_cozinha_so_imprime_ao_quitar_e_nao_na_criacao_nem_no_parcial(
    cabecalho_totem, cabecalho_atendente, caixa_aberto, produtos, impressora_padrao, uow
):
    """T6: TOTEM não imprime produção na criação nem no parcial; imprime produção + recibo ao quitar."""
    import uuid
    from unittest.mock import MagicMock
    from sistema_lanchonete.services.impressao_service import ImpressaoService, ResultadoImpressao

    p1, *_ = produtos
    envios: list[str] = []

    @contextmanager
    def driver_gravador(_parametros):
        class _Driver:
            def imprimir(self, documento):
                envios.append("\n".join(b.texto for b in documento))

        yield _Driver()

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto,
            "impressao",
            ImpressaoService(uow, contexto.auth, abrir_driver=driver_gravador),
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        # 1. Criação do pedido no totem: sai SÓ a via do cliente; nada na cozinha
        r_cria = cliente.post(
            "/api/v1/totem/pedidos",
            headers=cabecalho_totem,
            json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": p1.id, "quantidade": 1}]},
        )
        assert r_cria.status_code == 201
        comanda_id = r_cria.json()["comanda_id"]
        assert len(envios) == 1
        assert "PAGUE NO CAIXA" in envios[0]
        itens_apos_criacao = uow.itens.listar_por_comanda(comanda_id)
        assert all(i.impresso_em is None for i in itens_apos_criacao)

        # 2. Pede a conta e paga PARCIAL (10 de 19): ainda não imprime produção nem recibo
        assert (
            cliente.post(
                f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho_atendente
            ).status_code
            == 200
        )
        envios.clear()
        r_parcial = cliente.post(
            f"/api/v1/comandas/{comanda_id}/pagamentos",
            headers=cabecalho_atendente,
            json={"forma": "PIX", "valor": "10.00"},
        )
        assert r_parcial.status_code == 201
        assert r_parcial.json()["comanda_fechada"] is False
        assert envios == []
        assert all(i.impresso_em is None for i in uow.itens.listar_por_comanda(comanda_id))

        # 3. Quita o restante (9.00): sai PRODUÇÃO para a cozinha + RECIBO
        r_quita = cliente.post(
            f"/api/v1/comandas/{comanda_id}/pagamentos",
            headers=cabecalho_atendente,
            json={"forma": "PIX", "valor": "9.00"},
        )
        assert r_quita.status_code == 201
        assert r_quita.json()["comanda_fechada"] is True
        assert len(envios) == 2
        assert any("RELATÓRIO DE PRODUÇÃO" in doc for doc in envios)
        assert any("RECIBO" in doc or "RELATÓRIO DE CONSUMO" in doc for doc in envios)
        assert all(i.impresso_em is not None for i in uow.itens.listar_por_comanda(comanda_id))


def test_comanda_normal_ao_quitar_imprime_somente_recibo(uow, gerente, caixa_aberto, produtos, impressora_padrao):
    """T6: comanda sem origem='TOTEM' continua imprimindo só o recibo ao quitar."""
    from unittest.mock import MagicMock
    from sistema_lanchonete.services.comanda_service import ComandaService
    from sistema_lanchonete.services.impressao_service import ImpressaoService, ResultadoImpressao

    p1, *_ = produtos
    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    comandas = ComandaService(uow, auth)
    comanda = comandas.abrir_balcao()
    comandas.lancar_item(comanda.id, p1.id, 1)

    impressao = ImpressaoService(uow, auth)
    impressao.imprimir_comanda = MagicMock(return_value=[])
    impressao.imprimir_recibo = MagicMock(return_value=ResultadoImpressao("Balcão", 1, True))

    resultados = impressao.imprimir_ao_quitar(comanda.id)

    assert len(resultados) == 1
    impressao.imprimir_comanda.assert_not_called()
    impressao.imprimir_recibo.assert_called_once_with(comanda.id)


def test_totem_sair_aceita_operacional_e_master_recusa_login_e_bloqueia_atendente(
    api, uow, cabecalho_totem, cabecalho_atendente
):
    """T7: nível 1 (login) → 401; nível 2 (operacional) e 3 (master) → 204; atendente → 403."""
    from sistema_lanchonete.services.loja_config_service import (
        LojaConfigService,
        SENHA_MASTER_PADRAO,
        SENHA_OPERACIONAL_PADRAO,
    )

    # Por padrão login e operacional nascem iguais ("26407200"); define login distinta para testar nível 1.
    LojaConfigService(uow).alterar_senha_login(SENHA_OPERACIONAL_PADRAO, "1111")

    assert api.post("/api/v1/totem/sair", json={"senha": SENHA_OPERACIONAL_PADRAO}).status_code == 401
    assert (
        api.post(
            "/api/v1/totem/sair",
            headers=cabecalho_atendente,
            json={"senha": SENHA_OPERACIONAL_PADRAO},
        ).status_code
        == 403
    )

    r_login = api.post(
        "/api/v1/totem/sair", headers=cabecalho_totem, json={"senha": "1111"}
    )
    assert r_login.status_code == 401
    assert r_login.json()["mensagem"] == "Senha inválida."

    r_errada = api.post(
        "/api/v1/totem/sair", headers=cabecalho_totem, json={"senha": "9999"}
    )
    assert r_errada.status_code == 401
    assert r_errada.json()["mensagem"] == "Senha inválida."

    r_oper = api.post(
        "/api/v1/totem/sair", headers=cabecalho_totem, json={"senha": SENHA_OPERACIONAL_PADRAO}
    )
    assert r_oper.status_code == 204

    r_master = api.post(
        "/api/v1/totem/sair", headers=cabecalho_totem, json={"senha": SENHA_MASTER_PADRAO}
    )
    assert r_master.status_code == 204


def test_imprimir_comanda_recusa_totem_aberta_e_aceita_fechada(
    uow, gerente, caixa_aberto, produtos, impressora_padrao
):
    """F2a: trava no ImpressaoService — TOTEM só vai para a cozinha depois de FECHADA."""
    import uuid
    from sistema_lanchonete.domain.enums import FormaPagamento
    from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar
    from sistema_lanchonete.services.exceptions import RegraDeNegocioError
    from sistema_lanchonete.services.funcionario_service import FuncionarioService
    from sistema_lanchonete.services.impressao_service import ImpressaoService
    from sistema_lanchonete.services.pagamento_service import PagamentoService

    p1, *_ = produtos
    auth = AuthService(uow)
    auth.assumir_operador_do_turno(gerente)
    comandas = ComandaService(uow, auth)
    funcionarios = FuncionarioService(uow, auth)
    pagamentos = PagamentoService(uow, auth, comandas, funcionarios)

    envios: list[str] = []

    @contextmanager
    def driver_gravador(_parametros):
        class _Driver:
            def imprimir(self, documento):
                envios.append("\n".join(b.texto for b in documento))

        yield _Driver()

    impressao = ImpressaoService(uow, auth, abrir_driver=driver_gravador)
    criado = comandas.criar_pedido_totem([ItemParaLancar(p1.id, 1)], str(uuid.uuid4()))
    comanda_id = criado.comanda.id

    # ABERTA → recusa
    with pytest.raises(
        RegraDeNegocioError,
        match="Pedido do totem vai para a cozinha quando o pagamento for registrado.",
    ):
        impressao.imprimir_comanda(comanda_id)

    # FECHADA → aceita (e imprimir_ao_quitar segue funcionando)
    pagamentos.registrar(comanda_id, FormaPagamento.PIX, p1.preco)
    resultados = impressao.imprimir_ao_quitar(comanda_id)
    assert len(resultados) == 2
    assert all(r.sucesso for r in resultados)


def test_totem_sair_bloqueia_apos_5_erros_e_libera_apos_5_minutos(api, cabecalho_totem):
    """F3b: 5 senhas erradas seguidas -> 6ª dá 429 mesmo com senha certa; após 5 min dá 204."""
    from sistema_lanchonete.services.loja_config_service import SENHA_OPERACIONAL_PADRAO

    agora = [1000.0]
    api.app.state.relogio_totem_sair = lambda: agora[0]

    for _ in range(5):
        resp = api.post(
            "/api/v1/totem/sair",
            json={"senha": "99999999"},
            headers=cabecalho_totem,
        )
        assert resp.status_code == 401

    # 6ª tentativa com a senha certa ainda durante os 5 minutos -> 429
    resp_bloqueado = api.post(
        "/api/v1/totem/sair",
        json={"senha": SENHA_OPERACIONAL_PADRAO},
        headers=cabecalho_totem,
    )
    assert resp_bloqueado.status_code == 429
    assert resp_bloqueado.json()["mensagem"] == "Muitas tentativas. Aguarde 5 minutos."

    # Depois de 5 minutos (300 s), a senha certa volta a retornar 204
    agora[0] += 300.0
    resp_ok = api.post(
        "/api/v1/totem/sair",
        json={"senha": SENHA_OPERACIONAL_PADRAO},
        headers=cabecalho_totem,
    )
    assert resp_ok.status_code == 204


def test_pedido_totem_persiste_nome_cliente_e_tipo_consumo(
    api, cabecalho_totem, caixa_aberto, produtos, uow
):
    """POST /totem/pedidos aceita nome_cliente e tipo_consumo opcionais e grava na comanda."""
    import uuid

    p1 = produtos[0]
    resp = api.post(
        "/api/v1/totem/pedidos",
        json={
            "chave": str(uuid.uuid4()),
            "nome_cliente": "Vitor",
            "tipo_consumo": "VIAGEM",
            "itens": [{"produto_id": p1.id, "quantidade": 1}],
        },
        headers=cabecalho_totem,
    )
    assert resp.status_code == 201
    comanda = uow.comandas.buscar_por_id(resp.json()["comanda_id"])
    assert comanda is not None
    assert comanda.nome_cliente == "Vitor"
    assert comanda.tipo_consumo == "VIAGEM"
