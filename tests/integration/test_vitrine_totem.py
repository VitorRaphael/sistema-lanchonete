"""Vitrine do totem e adicionais pendurados no item (2026-11-26).

Contrato: `docs/app-totem/contrato-da-api-totem.md` §Vitrine e adicionais.
"""

from __future__ import annotations

import uuid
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
from sistema_lanchonete.domain.combo_item import ComboItem
from sistema_lanchonete.domain.enums import PerfilUsuario, TipoConexaoImpressora
from sistema_lanchonete.domain.impressora import Impressora
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.domain.subcategoria import Subcategoria
from sistema_lanchonete.domain.usuario import Usuario
from sistema_lanchonete.domain.vitrine import (
    AdicionalDaSubcategoria,
    VitrineComplemento,
    VitrineComplementoCaixa,
    VitrineComplementoProduto,
    VitrineComplementoSubcategoria,
    VitrineProdutoForaDaGrade,
    VitrineSecao,
    VitrineSecaoSubcategoria,
    VitrineSugestao,
)
from sistema_lanchonete.repository.base import Base
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.caixa_service import CaixaService
from sistema_lanchonete.services.comanda_service import (
    AdicionalParaLancar,
    ComandaService,
    ItemParaLancar,
)
from sistema_lanchonete.services.exceptions import RegraDeNegocioError
from sistema_lanchonete.services.impressao_service import ImpressaoService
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
def gerente(uow):
    usuario = uow.usuarios.salvar(Usuario(nome="Gerente", perfil=PerfilUsuario.GERENTE, ativo=True))
    uow.commit()
    return usuario


@pytest.fixture
def auth(uow, gerente):
    servico = AuthService(uow)
    servico.assumir_operador_do_turno(gerente)
    return servico


@pytest.fixture
def caixa_aberto(uow, auth):
    return CaixaService(uow, auth).abrir(Decimal("100.00"))


@pytest.fixture
def impressoras(uow):
    balcao = uow.impressoras.salvar(
        Impressora(
            nome="Balcão",
            tipo_conexao=TipoConexaoImpressora.ARQUIVO,
            caminho_arquivo="/tmp/cupom_vitrine_balcao.txt",
            ativa=True,
            padrao=True,
        )
    )
    chapa = uow.impressoras.salvar(
        Impressora(
            nome="Chapa",
            tipo_conexao=TipoConexaoImpressora.ARQUIVO,
            caminho_arquivo="/tmp/cupom_vitrine_chapa.txt",
            ativa=True,
            padrao=False,
        )
    )
    uow.commit()
    return balcao, chapa


class Cardapio:
    """Um cardápio pequeno com a mesma forma do da loja."""

    def __init__(self, uow, chapa=None):
        def cat(nome, impressora=None):
            return uow.categorias.salvar(
                Categoria(nome=nome, ativo=True, impressora_id=None if impressora is None else impressora.id)
            )

        def sub(nome, categoria):
            return uow.subcategorias.salvar(Subcategoria(nome=nome, categoria_id=categoria.id, ativo=True))

        def prod(nome, preco, categoria, subcategoria=None, **extra):
            return uow.produtos.salvar(
                Produto(
                    nome=nome,
                    preco=Decimal(preco),
                    categoria_id=categoria.id,
                    subcategoria_id=None if subcategoria is None else subcategoria.id,
                    ativo=True,
                    **extra,
                )
            )

        self.lanches = cat("Lanches", chapa)
        self.bebidas = cat("Bebidas")
        # Adicionais numa categoria SEM a impressora da chapa: prova que o
        # "+ Bacon" sai onde o lanche sai.
        self.extras = cat("Extras")
        self.podrao = sub("Podrão", self.lanches)
        self.combos = sub("Combos e Promoções", self.lanches)
        self.adicionais = sub("Adicionais", self.extras)
        self.refri = sub("Refrigerantes", self.bebidas)
        self.novidade = sub("Novidades", self.lanches)

        self.x_tudo = prod("X-Tudo", "16.00", self.lanches, self.podrao)
        self.x_egg = prod("X-Egg", "15.00", self.lanches, self.podrao)
        self.bacon = prod("Adicional - Bacon", "2.50", self.extras, self.adicionais)
        self.ovo = prod("Adicional - Ovo Extra", "3.50", self.extras, self.adicionais)
        self.cheddar = prod("Adicional - Cheddar", "2.00", self.extras, self.adicionais)
        self.coca = prod("Coca Cola Lata", "8.00", self.bebidas, self.refri)
        self.fritas = prod("Fritas", "10.00", self.lanches, self.novidade)
        self.sem_sub = prod("Pastel", "9.00", self.lanches)
        self.combo = prod("X-Tudo + Fritas + Coca", "30.00", self.lanches, self.combos, is_combo=True)
        self.combo_duplo = prod("2 X-Tudo + 2 Coca", "45.00", self.lanches, self.combos, is_combo=True)
        uow.session.add_all(
            [
                ComboItem(combo_id=self.combo.id, produto_id=self.x_tudo.id, quantidade=1),
                ComboItem(combo_id=self.combo.id, produto_id=self.fritas.id, quantidade=1),
                ComboItem(combo_id=self.combo.id, produto_id=self.coca.id, quantidade=1),
                ComboItem(combo_id=self.combo_duplo.id, produto_id=self.x_tudo.id, quantidade=2),
                ComboItem(combo_id=self.combo_duplo.id, produto_id=self.coca.id, quantidade=2),
            ]
        )

        s_combos = VitrineSecao(nome="Combos", ordem=1, ativo=True)
        s_lanches = VitrineSecao(nome="Lanches", ordem=2, ativo=True)
        s_bebidas = VitrineSecao(nome="Bebidas", ordem=3, ativo=True)
        s_extras = VitrineSecao(nome="Extras", ordem=4, ativo=True)
        uow.session.add_all([s_combos, s_lanches, s_bebidas, s_extras])
        uow.session.flush()
        self.secao_bebidas = s_bebidas
        uow.session.add_all(
            [
                VitrineSecaoSubcategoria(secao_id=s_combos.id, subcategoria_id=self.combos.id, ordem=1),
                VitrineSecaoSubcategoria(secao_id=s_lanches.id, subcategoria_id=self.podrao.id, ordem=1),
                VitrineSecaoSubcategoria(secao_id=s_bebidas.id, subcategoria_id=self.refri.id, ordem=1),
                # A subcategoria dos adicionais numa seção: só fica nela o que
                # não é adicional de ninguém (o Cheddar, aqui).
                VitrineSecaoSubcategoria(secao_id=s_extras.id, subcategoria_id=self.adicionais.id, ordem=1),
                AdicionalDaSubcategoria(subcategoria_id=self.podrao.id, produto_id=self.ovo.id, ordem=1),
                AdicionalDaSubcategoria(subcategoria_id=self.podrao.id, produto_id=self.bacon.id, ordem=2),
                VitrineSugestao(produto_id=self.coca.id, ordem=1),
            ]
        )
        uow.commit()


@pytest.fixture
def cardapio(uow, impressoras):
    return Cardapio(uow, chapa=impressoras[1])


@pytest.fixture
def cabecalho_totem(uow):
    return {"X-Token-Atendente": PareamentoService(uow).gerar(Papel.TOTEM)}


@pytest.fixture
def cabecalho_atendente(uow):
    return {"X-Token-Atendente": PareamentoService(uow).gerar(Papel.ATENDENTE)}


@pytest.fixture
def envios():
    return []


@pytest.fixture
def api(uow, envios):
    @contextmanager
    def driver_gravador(parametros):
        class _Driver:
            def imprimir(self, documento):
                envios.append((parametros, "\n".join(b.texto for b in documento)))

        yield _Driver()

    @contextmanager
    def abrir_contexto():
        contexto = montar(uow)
        object.__setattr__(
            contexto, "impressao", ImpressaoService(uow, contexto.auth, abrir_driver=driver_gravador)
        )
        yield contexto

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        yield cliente


def _vitrine(api, cabecalho):
    resposta = api.get("/api/v1/totem/vitrine", headers=cabecalho)
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    return corpo, {p["id"]: p for p in corpo["produtos"]}


# ----------------------------------------------------------------------
# GET /totem/vitrine
# ----------------------------------------------------------------------


def test_vitrine_so_para_o_totem(api, cardapio, cabecalho_atendente):
    assert api.get("/api/v1/totem/vitrine", headers=cabecalho_atendente).status_code == 403
    assert api.get("/api/v1/totem/vitrine").status_code == 401


def test_secoes_em_ordem_sem_adicional_na_grade_e_sobras_em_mais_opcoes(api, cardapio, cabecalho_totem):
    corpo, _ = _vitrine(api, cabecalho_totem)
    secoes = {s["nome"]: s for s in corpo["secoes"]}

    assert [s["nome"] for s in corpo["secoes"]] == ["Combos", "Lanches", "Bebidas", "Extras", "Mais opções"]
    assert secoes["Lanches"]["produto_ids"] == [cardapio.x_egg.id, cardapio.x_tudo.id]
    assert secoes["Lanches"]["filtros"] == [
        {"id": cardapio.podrao.id, "nome": "Podrão", "produto_ids": [cardapio.x_egg.id, cardapio.x_tudo.id]}
    ]
    # Adicional não aparece em seção nenhuma; o que não é adicional fica.
    assert secoes["Extras"]["produto_ids"] == [cardapio.cheddar.id]
    na_grade = {pid for s in corpo["secoes"] for pid in s["produto_ids"]}
    assert not na_grade & {cardapio.bacon.id, cardapio.ovo.id}
    # Subcategoria sem seção e produto sem subcategoria não somem do totem.
    assert secoes["Mais opções"]["id"] == "outros"
    assert secoes["Mais opções"]["produto_ids"] == [cardapio.fritas.id, cardapio.sem_sub.id]


def test_adicionais_aceitos_e_combo_oferecido_com_economia(api, cardapio, cabecalho_totem):
    _, produtos = _vitrine(api, cabecalho_totem)

    assert produtos[cardapio.x_tudo.id]["adicionais"] == [cardapio.ovo.id, cardapio.bacon.id]
    # 16 + 10 + 8 = 34 avulso, combo a 30: economiza 4. O combo de 2 X-Tudo
    # não é oferecido ao tocar no X-Tudo (o principal vem com quantidade 2).
    assert produtos[cardapio.x_tudo.id]["combos"] == [{"produto_id": cardapio.combo.id, "economia": "4.00"}]
    # Combo herda os adicionais do principal; o adicional vem em `produtos`
    # (o app precisa do nome e do preço) mas não aceita adicional.
    assert produtos[cardapio.combo.id]["adicionais"] == [cardapio.ovo.id, cardapio.bacon.id]
    assert produtos[cardapio.combo_duplo.id]["adicionais"] == [cardapio.ovo.id, cardapio.bacon.id]
    assert produtos[cardapio.bacon.id]["adicionais"] == []
    assert produtos[cardapio.bacon.id]["preco"] == "2.50"
    assert produtos[cardapio.coca.id]["adicionais"] == []


def test_adicional_fora_de_venda_some_da_lista(api, uow, cardapio, cabecalho_totem):
    cardapio.ovo.ativo = False
    uow.commit()
    _, produtos = _vitrine(api, cabecalho_totem)
    assert produtos[cardapio.x_tudo.id]["adicionais"] == [cardapio.bacon.id]


def test_combo_com_componente_fora_de_venda_nao_e_oferecido(api, uow, cardapio, cabecalho_totem):
    cardapio.fritas.ativo = False
    uow.commit()
    _, produtos = _vitrine(api, cabecalho_totem)
    assert produtos[cardapio.x_tudo.id]["combos"] == []


def test_sugestoes_dizem_a_secao_que_dispensa_a_tela(api, cardapio, cabecalho_totem):
    corpo, _ = _vitrine(api, cabecalho_totem)
    assert corpo["sugestoes"] == {"secao_id": str(cardapio.secao_bebidas.id), "produto_ids": [cardapio.coca.id]}


def test_nao_ha_mais_secao_de_mais_pedidos(uow, auth, caixa_aberto, cardapio):
    """O Vitor tirou "Mais pedidos" (2026-11-26): vender muito não cria seção."""
    from sistema_lanchonete.services.vitrine_service import VitrineService

    servico = ComandaService(uow, auth)
    for produto, quantidade in ((cardapio.x_tudo, 5), (cardapio.coca, 3), (cardapio.x_egg, 2)):
        servico.criar_pedido_totem([ItemParaLancar(produto_id=produto.id, quantidade=quantidade)], str(uuid.uuid4()))

    vitrine = VitrineService(uow).montar()
    assert [s.nome for s in vitrine.secoes] == ["Combos", "Lanches", "Bebidas", "Extras", "Mais opções"]


def test_secao_desligada_tira_as_subcategorias_do_totem(api, uow, cardapio, cabecalho_totem):
    desligada = VitrineSecao(nome="Fora do totem", ordem=9, ativo=False)
    uow.session.add(desligada)
    uow.session.flush()
    uow.session.add(VitrineSecaoSubcategoria(secao_id=desligada.id, subcategoria_id=cardapio.novidade.id, ordem=1))
    uow.commit()

    corpo, produtos = _vitrine(api, cabecalho_totem)
    secoes = {s["nome"]: s for s in corpo["secoes"]}
    assert "Fora do totem" not in secoes
    # As Fritas não caem em "Mais opções": só o Pastel, sem subcategoria.
    assert secoes["Mais opções"]["produto_ids"] == [cardapio.sem_sub.id]
    assert cardapio.fritas.id in produtos


def test_produto_fora_da_grade_continua_na_lista_de_produtos(api, uow, cardapio, cabecalho_totem):
    uow.session.add(VitrineProdutoForaDaGrade(produto_id=cardapio.combo_duplo.id))
    uow.commit()

    corpo, produtos = _vitrine(api, cabecalho_totem)
    secoes = {s["nome"]: s for s in corpo["secoes"]}
    assert secoes["Combos"]["produto_ids"] == [cardapio.combo.id]
    assert cardapio.combo_duplo.id in produtos


def _complemento(uow, titulo, subcategorias, caixas):
    complemento = VitrineComplemento(titulo=titulo)
    uow.session.add(complemento)
    uow.session.flush()
    for sub in subcategorias:
        uow.session.add(VitrineComplementoSubcategoria(complemento_id=complemento.id, subcategoria_id=sub.id))
    for ordem, (titulo_caixa, tipo, itens) in enumerate(caixas, start=1):
        caixa = VitrineComplementoCaixa(complemento_id=complemento.id, titulo=titulo_caixa, tipo=tipo, ordem=ordem)
        uow.session.add(caixa)
        uow.session.flush()
        for posicao, produto in enumerate(itens, start=1):
            uow.session.add(VitrineComplementoProduto(caixa_id=caixa.id, produto_id=produto.id, ordem=posicao))
    uow.commit()
    return complemento


def test_complemento_do_lanche_troca_a_oferta_de_combo_pelas_caixas(api, uow, cardapio, cabecalho_totem):
    complemento = _complemento(
        uow,
        "Turbine seu Lanche",
        [cardapio.podrao],
        [
            # Adicional numa caixa de produtos não entra: sem lanche, não vai à cozinha.
            ("Combos", "PRODUTOS", [cardapio.combo, cardapio.bacon]),
            ("Bebidas", "PRODUTOS", [cardapio.coca]),
            ("Adicionais", "ADICIONAIS", []),
        ],
    )

    corpo, produtos = _vitrine(api, cabecalho_totem)
    assert corpo["complementos"] == [
        {
            "id": complemento.id,
            "titulo": "Turbine seu Lanche",
            "caixas": [
                {"titulo": "Combos", "tipo": "PRODUTOS", "produto_ids": [cardapio.combo.id]},
                {"titulo": "Bebidas", "tipo": "PRODUTOS", "produto_ids": [cardapio.coca.id]},
                {"titulo": "Adicionais", "tipo": "ADICIONAIS", "produto_ids": []},
            ],
        }
    ]
    assert produtos[cardapio.x_tudo.id]["complemento_id"] == complemento.id
    # As caixas já trazem combo e bebida: "Quer virar combo?" sai.
    assert produtos[cardapio.x_tudo.id]["combos"] == []
    assert produtos[cardapio.x_tudo.id]["adicionais"] == [cardapio.ovo.id, cardapio.bacon.id]
    assert produtos[cardapio.coca.id]["complemento_id"] is None


def test_caixa_sem_nada_a_oferecer_some_e_complemento_vazio_tambem(api, uow, cardapio, cabecalho_totem):
    # Só um adicional na caixa de produtos: nada a oferecer.
    _complemento(uow, "Escolha sua bebida", [cardapio.podrao], [("Bebidas", "PRODUTOS", [cardapio.bacon])])

    corpo, produtos = _vitrine(api, cabecalho_totem)
    assert corpo["complementos"] == []
    assert produtos[cardapio.x_tudo.id]["complemento_id"] is None
    # Sem complemento, a folha volta a oferecer o combo.
    assert produtos[cardapio.x_tudo.id]["combos"] == [{"produto_id": cardapio.combo.id, "economia": "4.00"}]


# ----------------------------------------------------------------------
# Prévia e pedido com adicionais
# ----------------------------------------------------------------------


def _item(produto, quantidade=1, adicionais=(), observacao=None):
    return {
        "produto_id": produto.id,
        "quantidade": quantidade,
        "observacao": observacao,
        "adicionais": [{"produto_id": p.id, "quantidade": q} for p, q in adicionais],
    }


def test_previa_traz_adicionais_dentro_da_linha_e_soma_no_total(api, cardapio, caixa_aberto, cabecalho_totem):
    resposta = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={"itens": [_item(cardapio.x_tudo, 2, [(cardapio.bacon, 1), (cardapio.ovo, 2)]), _item(cardapio.coca)]},
    )
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    # 2×16 + 2×2,50 + 4×3,50 + 8 = 32 + 5 + 14 + 8 = 59
    assert corpo["total"] == "59.00"
    assert corpo["linhas"][0]["subtotal"] == "32.00"
    assert corpo["linhas"][0]["adicionais"] == [
        {"produto_id": cardapio.bacon.id, "nome": "Adicional - Bacon", "quantidade": 2, "unitario": "2.50", "subtotal": "5.00"},
        {"produto_id": cardapio.ovo.id, "nome": "Adicional - Ovo Extra", "quantidade": 4, "unitario": "3.50", "subtotal": "14.00"},
    ]
    assert corpo["linhas"][1]["adicionais"] == []


def test_pedido_grava_adicional_como_item_filho(api, uow, cardapio, caixa_aberto, cabecalho_totem, envios):
    resposta = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": [_item(cardapio.x_tudo, 2, [(cardapio.bacon, 1)], "sem cebola")]},
    )
    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["total"] == "37.00"

    itens = uow.itens.listar_por_comanda(resposta.json()["comanda_id"])
    pai = next(i for i in itens if i.produto_id == cardapio.x_tudo.id)
    filho = next(i for i in itens if i.produto_id == cardapio.bacon.id)
    assert pai.item_pai_id is None
    assert filho.item_pai_id == pai.id
    assert filho.quantidade == 2
    assert filho.preco_unit_congelado == Decimal("2.50")
    assert filho.observacao is None

    # Via do cliente: o adicional embaixo do lanche, sem o prefixo.
    _, via = envios[-1]
    assert "2x X-Tudo\n  + 2x Bacon\n  obs: sem cebola" in via


def test_combo_aceita_os_adicionais_do_principal(api, cardapio, caixa_aberto, cabecalho_totem):
    resposta = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={"itens": [_item(cardapio.combo, 1, [(cardapio.bacon, 1)])]},
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["total"] == "32.50"


def test_adicional_que_o_item_nao_aceita_e_recusado(api, uow, cardapio, caixa_aberto, cabecalho_totem):
    for item in (_item(cardapio.x_tudo, 1, [(cardapio.cheddar, 1)]), _item(cardapio.coca, 1, [(cardapio.bacon, 1)])):
        resposta = api.post(
            "/api/v1/totem/pedidos",
            headers=cabecalho_totem,
            json={"chave": str(uuid.uuid4()), "itens": [item]},
        )
        assert resposta.status_code == 409, resposta.text
        assert "não pode ser adicionado a" in resposta.text
    assert uow.comandas.listar_todos() == []


@pytest.mark.parametrize(
    "adicionais",
    [
        [{"produto_id": 1, "quantidade": 0}],
        [{"produto_id": 1, "quantidade": 6}],
        [{"produto_id": 1}, {"produto_id": 1}],
        [{"produto_id": i} for i in range(1, 8)],
    ],
)
def test_limites_dos_adicionais_sao_422(api, cardapio, caixa_aberto, cabecalho_totem, adicionais):
    resposta = api.post(
        "/api/v1/totem/previa",
        headers=cabecalho_totem,
        json={"itens": [{"produto_id": cardapio.x_tudo.id, "quantidade": 1, "adicionais": adicionais}]},
    )
    assert resposta.status_code == 422


def test_item_sem_adicionais_continua_como_antes(api, uow, cardapio, caixa_aberto, cabecalho_totem):
    resposta = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={"chave": str(uuid.uuid4()), "itens": [{"produto_id": cardapio.x_tudo.id, "quantidade": 1}]},
    )
    assert resposta.status_code == 201
    itens = uow.itens.listar_por_comanda(resposta.json()["comanda_id"])
    assert [(i.produto_id, i.item_pai_id) for i in itens] == [(cardapio.x_tudo.id, None)]


# ----------------------------------------------------------------------
# O pai leva os filhos: cancelar, alterar, remover
# ----------------------------------------------------------------------


def _comanda_com_adicional(uow, auth, cardapio, quantidade=2):
    criado = ComandaService(uow, auth).criar_pedido_totem(
        [
            ItemParaLancar(
                produto_id=cardapio.x_tudo.id,
                quantidade=quantidade,
                adicionais=(AdicionalParaLancar(cardapio.bacon.id, 1), AdicionalParaLancar(cardapio.ovo.id, 2)),
            ),
            ItemParaLancar(produto_id=cardapio.coca.id, quantidade=1),
        ],
        str(uuid.uuid4()),
    )
    itens = uow.itens.listar_por_comanda(criado.comanda.id)
    pai = next(i for i in itens if i.produto_id == cardapio.x_tudo.id)
    return criado.comanda, pai, itens


def test_cancelar_o_item_cancela_os_adicionais(uow, auth, caixa_aberto, cardapio, gerente):
    comanda, pai, itens = _comanda_com_adicional(uow, auth, cardapio)
    servico = ComandaService(uow, auth)
    servico.cancelar_item_autorizado(pai.id, "cliente desistiu", gerente)

    situacao = {i.produto_id: (i.cancelado, i.motivo_cancelamento) for i in uow.itens.listar_por_comanda(comanda.id)}
    assert situacao[cardapio.x_tudo.id] == (True, "cliente desistiu")
    assert situacao[cardapio.bacon.id] == (True, "cliente desistiu")
    assert situacao[cardapio.ovo.id] == (True, "cliente desistiu")
    assert situacao[cardapio.coca.id] == (False, None)
    assert servico.calcular_total(comanda.id) == Decimal("8.00")


def test_alterar_quantidade_do_item_acompanha_nos_adicionais(uow, auth, caixa_aberto, cardapio):
    comanda, pai, _ = _comanda_com_adicional(uow, auth, cardapio, quantidade=2)
    ComandaService(uow, auth).alterar_quantidade(pai.id, 3)
    quantidades = {i.produto_id: i.quantidade for i in uow.itens.listar_por_comanda(comanda.id)}
    assert quantidades == {cardapio.x_tudo.id: 3, cardapio.bacon.id: 3, cardapio.ovo.id: 6, cardapio.coca.id: 1}


def test_remover_o_item_remove_os_adicionais(uow, auth, caixa_aberto, cardapio):
    comanda, pai, _ = _comanda_com_adicional(uow, auth, cardapio)
    ComandaService(uow, auth).remover_item(pai.id)
    assert [i.produto_id for i in uow.itens.listar_por_comanda(comanda.id)] == [cardapio.coca.id]


def test_validacao_no_service_tambem_recusa(uow, auth, caixa_aberto, cardapio):
    with pytest.raises(RegraDeNegocioError, match="não pode ser adicionado"):
        ComandaService(uow, auth).previa(
            [ItemParaLancar(cardapio.x_tudo.id, 1, adicionais=(AdicionalParaLancar(cardapio.cheddar.id, 1),))]
        )


# ----------------------------------------------------------------------
# Cozinha
# ----------------------------------------------------------------------


def test_cozinha_imprime_o_adicional_embaixo_do_lanche_na_impressora_dele(
    api, uow, cardapio, caixa_aberto, impressoras, cabecalho_totem, cabecalho_atendente, envios
):
    _, chapa = impressoras
    cria = api.post(
        "/api/v1/totem/pedidos",
        headers=cabecalho_totem,
        json={
            "chave": str(uuid.uuid4()),
            "itens": [
                _item(cardapio.x_tudo, 2, [(cardapio.bacon, 1)]),
                _item(cardapio.x_tudo, 1),
            ],
        },
    )
    assert cria.status_code == 201, cria.text
    comanda_id = cria.json()["comanda_id"]
    envios.clear()
    assert api.post(f"/api/v1/comandas/{comanda_id}/fechar-conta", headers=cabecalho_atendente).status_code == 200
    paga = api.post(
        f"/api/v1/comandas/{comanda_id}/pagamentos",
        headers=cabecalho_atendente,
        json={"forma": "PIX", "valor": "53.00"},
    )
    assert paga.status_code == 201, paga.text

    producao = [texto for _parametros, texto in envios if "RELATÓRIO DE PRODUÇÃO" in texto]
    assert len(producao) == 1, "o adicional não pode abrir um cupom em outra impressora"
    cupom = producao[0]
    assert "CHAPA" in cupom
    linhas = [linha.rstrip() for linha in cupom.splitlines()]
    i = next(n for n, linha in enumerate(linhas) if linha.startswith("X-Tudo") and linha.endswith("2"))
    assert linhas[i + 1].strip().startswith("+ Bacon") and linhas[i + 1].endswith("2")
    # O X-Tudo puro não se funde com o que leva bacon.
    assert any(linha.startswith("X-Tudo") and linha.endswith("1") for linha in linhas)
    assert "Adicional - Bacon" not in cupom
    total = next(linha for linha in linhas if linha.startswith("TOTAL DE ITENS"))
    assert total.endswith("3")


# ----------------------------------------------------------------------
# Fotos
# ----------------------------------------------------------------------


def test_foto_com_etag_e_304(api, uow, cardapio, cabecalho_totem):
    from sistema_lanchonete.services.imagem_service import pasta_thumbnails, pasta_vitrine

    nome = f"{uuid.uuid4().hex}.jpg"
    (pasta_thumbnails() / nome).write_bytes(b"\xff\xd8miniatura")
    cardapio.x_tudo.imagem_path = nome
    uow.commit()

    _, produtos = _vitrine(api, cabecalho_totem)
    versao = produtos[cardapio.x_tudo.id]["foto"]
    assert versao == nome.removesuffix(".jpg")
    assert produtos[cardapio.x_egg.id]["foto"] is None

    resposta = api.get(f"/api/v1/totem/fotos/{cardapio.x_tudo.id}", headers=cabecalho_totem)
    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "image/jpeg"
    assert resposta.content == b"\xff\xd8miniatura"
    assert resposta.headers["etag"] == f'"{versao}"'

    igual = api.get(
        f"/api/v1/totem/fotos/{cardapio.x_tudo.id}",
        headers={**cabecalho_totem, "If-None-Match": f'"{versao}"'},
    )
    assert igual.status_code == 304
    assert igual.content == b""

    # Com a versão grande, ela é servida e a versão muda (o tablet baixa de novo).
    (pasta_vitrine() / nome).write_bytes(b"\xff\xd8grande")
    _, produtos = _vitrine(api, cabecalho_totem)
    assert produtos[cardapio.x_tudo.id]["foto"] == f"{versao}-g"
    grande = api.get(f"/api/v1/totem/fotos/{cardapio.x_tudo.id}", headers=cabecalho_totem)
    assert grande.content == b"\xff\xd8grande"

    assert api.get(f"/api/v1/totem/fotos/{cardapio.x_egg.id}", headers=cabecalho_totem).status_code == 404
