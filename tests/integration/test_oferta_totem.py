"""A oferta inteligente do Finalizar do totem (2026-12-01).

Contrato: `docs/app-totem/contrato-da-api-totem.md` §Oferta inteligente do
Finalizar. A escada de regras decide o que oferecer; o histórico de vendas do
PDV decide quais itens sobem primeiro.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from sistema_lanchonete.api.app import criar_app
from sistema_lanchonete.api.contexto import montar
from sistema_lanchonete.domain.categoria import Categoria
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.combo_item import ComboItem
from sistema_lanchonete.domain.enums import StatusComanda
from sistema_lanchonete.domain.item_comanda import ItemComanda
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.domain.subcategoria import Subcategoria
from sistema_lanchonete.domain.vitrine import (
    AdicionalDaSubcategoria,
    VitrineSecao,
    VitrineSecaoSubcategoria,
    VitrineSugestao,
)
from sistema_lanchonete.services.oferta_do_totem_service import (
    BEBIDA,
    LANCHE,
    PORCAO,
    PRATO,
    SOBREMESA,
    OfertaDoTotemService,
    escolher_regra,
)
from sistema_lanchonete.services.pareamento_service import Papel, PareamentoService
from tests.integration.test_vitrine_totem import auth, caixa_aberto, gerente, uow  # noqa: F401

AGORA = datetime(2026, 12, 1, 12, 0)


# ----------------------------------------------------------------------
# A escada, sem banco
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("papeis", "regra"),
    [
        ({LANCHE}, "COMBO_DO_LANCHE"),
        ({PRATO}, "BEBIDA"),
        ({LANCHE, BEBIDA}, "PORCAO"),
        ({PRATO, BEBIDA}, "PORCAO"),
        ({LANCHE, PORCAO}, "BEBIDA"),
        ({LANCHE, BEBIDA, PORCAO}, "SOBREMESA"),
        ({LANCHE, BEBIDA, PORCAO, SOBREMESA}, None),
        ({BEBIDA}, "LANCHE"),
        ({PORCAO}, "BEBIDA"),
        ({SOBREMESA}, None),
        (set(), None),
    ],
)
def test_a_escada_de_regras(papeis, regra):
    assert escolher_regra(papeis) == regra


# ----------------------------------------------------------------------
# Um cardápio com a forma do da loja
# ----------------------------------------------------------------------


class Loja:
    def __init__(self, uow):
        def cat(nome):
            return uow.categorias.salvar(Categoria(nome=nome, ativo=True))

        def sub(nome, categoria):
            return uow.subcategorias.salvar(Subcategoria(nome=nome, categoria_id=categoria.id, ativo=True))

        def prod(nome, preco, categoria, subcategoria, **extra):
            return uow.produtos.salvar(
                Produto(
                    nome=nome,
                    preco=Decimal(preco),
                    categoria_id=categoria.id,
                    subcategoria_id=subcategoria.id,
                    ativo=True,
                    **extra,
                )
            )

        lanches, bebidas, porcoes_cat, doces, churras, extras = (
            cat("Lanches"),
            cat("Bebidas"),
            cat("Porções"),
            cat("Sobremesas"),
            cat("Churrasco"),
            cat("Extras"),
        )
        podrao = sub("Podrão", lanches)
        combos = sub("Combos e Promoções", lanches)
        refri = sub("Refrigerantes", bebidas)
        porcoes = sub("Porções", porcoes_cat)
        malucas = sub("Batatas Malucas", porcoes_cat)
        acai = sub("Açaí", doces)
        shake = sub("Milk-Shake", doces)
        espetos = sub("Espetos", churras)
        adicionais = sub("Adicionais", extras)

        self.x_tudo = prod("X-Tudo", "16.00", lanches, podrao)
        self.x_egg = prod("X-Egg", "15.00", lanches, podrao)
        self.bacon = prod("Adicional - Bacon", "2.50", extras, adicionais)
        self.coca_lata = prod("Coca Cola Lata", "8.00", bebidas, refri)
        self.guarana = prod("Guaraná Lata", "8.00", bebidas, refri)
        self.coca_ks = prod("Coca KS", "7.00", bebidas, refri)
        self.guaracamp = prod("Guaracamp", "4.00", bebidas, refri)
        self.fritas_p = prod("Fritas Simples Pequena", "10.00", porcoes_cat, porcoes)
        self.fritas_g = prod("Fritas Simples Grande", "20.00", porcoes_cat, porcoes)
        self.aipim = prod("Aipim", "20.00", porcoes_cat, porcoes)
        self.cheddar_bacon = prod("Fritas Com Cheddar e Bacon", "27.00", porcoes_cat, porcoes)
        self.mega = prod("Mega - Contra Filé c Fritas", "120.00", porcoes_cat, malucas)
        self.acai_300 = prod("Açaí 300ML", "12.00", doces, acai)
        self.acai_500 = prod("Açaí 500ML", "15.00", doces, acai)
        self.shake = prod("Milk-Shake Morango", "14.00", doces, shake)
        self.espeto = prod("Espeto de Carne", "12.00", churras, espetos)
        self.combo_coca = prod("Combo Fritas + Coca KS", "14.00", lanches, combos, is_combo=True)
        self.combo_guaracamp = prod("Combo Fritas + Guaracamp", "11.00", lanches, combos, is_combo=True)
        self.combo_completo = prod("X-Tudo + Fritas + Coca KS", "30.00", lanches, combos, is_combo=True)
        uow.session.add_all(
            [
                ComboItem(combo_id=self.combo_coca.id, produto_id=self.fritas_p.id, quantidade=1),
                ComboItem(combo_id=self.combo_coca.id, produto_id=self.coca_ks.id, quantidade=1),
                ComboItem(combo_id=self.combo_guaracamp.id, produto_id=self.fritas_p.id, quantidade=1),
                ComboItem(combo_id=self.combo_guaracamp.id, produto_id=self.guaracamp.id, quantidade=1),
                ComboItem(combo_id=self.combo_completo.id, produto_id=self.x_tudo.id, quantidade=1),
                ComboItem(combo_id=self.combo_completo.id, produto_id=self.fritas_p.id, quantidade=1),
                ComboItem(combo_id=self.combo_completo.id, produto_id=self.coca_ks.id, quantidade=1),
            ]
        )
        secoes = [
            ("Lanches", [podrao]),
            ("Churrasco", [espetos]),
            ("Bebidas", [refri]),
            ("Combos", [combos]),
            ("Sobremesas", [acai, shake]),
            ("Batatas e Porções", [porcoes, malucas]),
        ]
        for ordem, (nome, subs) in enumerate(secoes, start=1):
            secao = VitrineSecao(nome=nome, ordem=ordem, ativo=True)
            uow.session.add(secao)
            uow.session.flush()
            for i, s in enumerate(subs, start=1):
                uow.session.add(VitrineSecaoSubcategoria(secao_id=secao.id, subcategoria_id=s.id, ordem=i))
        uow.session.add(AdicionalDaSubcategoria(subcategoria_id=podrao.id, produto_id=self.bacon.id, ordem=1))
        for ordem, bebida in enumerate([self.coca_lata, self.guarana, self.coca_ks, self.guaracamp], start=1):
            uow.session.add(VitrineSugestao(produto_id=bebida.id, ordem=ordem))
        uow.commit()


@pytest.fixture
def loja(uow):
    return Loja(uow)


@pytest.fixture
def servico(uow):
    return OfertaDoTotemService(uow, relogio=lambda: AGORA)


def _venda(uow, gerente, caixa, produtos, *, dias_atras=1, status=StatusComanda.FECHADA, cancelado=False):
    """Uma comanda já fechada no histórico, com estes produtos."""
    quando = AGORA - timedelta(days=dias_atras)
    comanda = Comanda(
        status=status,
        aberta_em=quando,
        fechada_em=quando if status is StatusComanda.FECHADA else None,
        usuario_id=gerente.id,
        caixa_id=caixa.id,
    )
    uow.session.add(comanda)
    uow.session.flush()
    for produto in produtos:
        uow.session.add(
            ItemComanda(
                comanda_id=comanda.id,
                produto_id=produto.id,
                quantidade=1,
                preco_unit_congelado=produto.preco,
                cancelado=cancelado,
            )
        )
    uow.commit()


def _ids(oferta):
    return None if oferta is None else list(oferta.produto_ids)


# ----------------------------------------------------------------------
# O que cada sacola recebe (sem histórico: vale a ordem da vitrine)
# ----------------------------------------------------------------------


def test_so_um_lanche_ganha_os_combos_de_batata_com_bebida(servico, loja):
    oferta = servico.oferta([loja.x_tudo.id])

    assert oferta.regra == "COMBO_DO_LANCHE"
    assert _ids(oferta) == [loja.combo_guaracamp.id, loja.combo_coca.id]
    assert "batata e bebida" in oferta.titulo


def test_lanche_e_bebida_ganha_as_porcoes_simples(servico, loja):
    oferta = servico.oferta([loja.x_tudo.id, loja.coca_lata.id])

    assert oferta.regra == "PORCAO"
    # As 3 mais baratas: a Mega (R$ 120) e a Cheddar e Bacon ficam de fora.
    assert set(_ids(oferta)) == {loja.fritas_p.id, loja.fritas_g.id, loja.aipim.id}


def test_lanche_batata_e_bebida_ganha_um_acai(servico, loja):
    oferta = servico.oferta([loja.x_tudo.id, loja.coca_lata.id, loja.fritas_p.id])

    assert oferta.regra == "SOBREMESA"
    assert _ids(oferta) == [loja.acai_300.id, loja.acai_500.id]
    assert oferta.titulo == "Que tal fechar com um açaí?"


def test_combo_completo_vale_por_lanche_batata_e_bebida(servico, loja):
    oferta = servico.oferta([loja.combo_completo.id])

    assert oferta.regra == "SOBREMESA"


def test_lanche_com_o_combo_de_acompanhamento_ja_ganha_a_sobremesa(servico, loja):
    oferta = servico.oferta([loja.x_tudo.id, loja.combo_coca.id])

    assert oferta.regra == "SOBREMESA"


def test_lanche_e_porcao_ganha_bebida_na_ordem_configurada(servico, loja):
    oferta = servico.oferta([loja.x_tudo.id, loja.fritas_g.id])

    assert oferta.regra == "BEBIDA"
    assert _ids(oferta) == [loja.coca_lata.id, loja.guarana.id, loja.coca_ks.id, loja.guaracamp.id]


def test_espeto_sozinho_ganha_bebida_e_nao_combo_de_lanche(servico, loja):
    assert servico.oferta([loja.espeto.id]).regra == "BEBIDA"


def test_so_bebida_ganha_lanche(servico, loja):
    oferta = servico.oferta([loja.coca_lata.id])

    assert oferta.regra == "LANCHE"
    assert set(_ids(oferta)) == {loja.x_tudo.id, loja.x_egg.id}


def test_pedido_completo_nao_ganha_oferta(servico, loja):
    assert servico.oferta([loja.x_tudo.id, loja.coca_lata.id, loja.fritas_p.id, loja.acai_300.id]) is None


def test_so_sobremesa_nao_ganha_oferta(servico, loja):
    assert servico.oferta([loja.acai_300.id]) is None


def test_nunca_oferece_o_que_ja_esta_na_sacola_nem_adicional(servico, loja):
    oferta = servico.oferta([loja.x_tudo.id, loja.fritas_g.id, loja.coca_lata.id, loja.bacon.id])

    assert loja.coca_lata.id not in _ids(oferta)
    assert loja.bacon.id not in _ids(oferta)


def test_candidatos_esgotados_nao_trocam_de_assunto(servico, loja, uow):
    for combo in (loja.combo_coca, loja.combo_guaracamp):
        combo.ativo = False
    uow.commit()

    assert servico.oferta([loja.x_tudo.id]) is None


# ----------------------------------------------------------------------
# O histórico personaliza a ordem
# ----------------------------------------------------------------------


def test_o_que_mais_sai_junto_com_o_lanche_sobe_primeiro(servico, loja, uow, gerente, caixa_aberto):
    for _ in range(3):
        _venda(uow, gerente, caixa_aberto, [loja.x_tudo, loja.combo_coca])
    _venda(uow, gerente, caixa_aberto, [loja.x_egg, loja.combo_guaracamp])

    assert _ids(servico.oferta([loja.x_tudo.id])) == [loja.combo_coca.id, loja.combo_guaracamp.id]
    # Outro lanche, outra história: com o X-Egg sai mais o de Guaracamp.
    assert _ids(servico.oferta([loja.x_egg.id])) == [loja.combo_guaracamp.id, loja.combo_coca.id]


def test_sem_venda_conjunta_vale_o_mais_vendido(servico, loja, uow, gerente, caixa_aberto):
    for _ in range(2):
        _venda(uow, gerente, caixa_aberto, [loja.guaracamp])

    oferta = servico.oferta([loja.x_tudo.id, loja.fritas_g.id])

    assert _ids(oferta)[0] == loja.guaracamp.id


def test_historico_velho_aberto_ou_cancelado_nao_conta(servico, loja, uow, gerente, caixa_aberto):
    for _ in range(3):
        _venda(uow, gerente, caixa_aberto, [loja.x_tudo, loja.combo_coca], dias_atras=120)
        _venda(uow, gerente, caixa_aberto, [loja.x_tudo, loja.combo_coca], status=StatusComanda.ABERTA)
        _venda(uow, gerente, caixa_aberto, [loja.x_tudo, loja.combo_coca], cancelado=True)

    assert _ids(servico.oferta([loja.x_tudo.id])) == [loja.combo_guaracamp.id, loja.combo_coca.id]


# ----------------------------------------------------------------------
# A rota
# ----------------------------------------------------------------------


@pytest.fixture
def api(uow):
    @contextmanager
    def abrir_contexto():
        yield montar(uow)

    with TestClient(criar_app(abrir_contexto), raise_server_exceptions=False) as cliente:
        yield cliente


@pytest.fixture
def cabecalho_totem(uow):
    return {"X-Token-Atendente": PareamentoService(uow).gerar(Papel.TOTEM)}


def _pedir(api, cabecalho, *produtos):
    return api.post(
        "/api/v1/totem/sugestoes",
        headers=cabecalho,
        json={"itens": [{"produto_id": p.id, "quantidade": 1} for p in produtos]},
    )


def test_rota_devolve_a_oferta(api, loja, caixa_aberto, cabecalho_totem):
    resposta = _pedir(api, cabecalho_totem, loja.x_tudo)

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["versao_contrato"] == 1
    assert corpo["oferta"]["regra"] == "COMBO_DO_LANCHE"
    assert set(corpo["oferta"]["produto_ids"]) == {loja.combo_coca.id, loja.combo_guaracamp.id}
    assert corpo["oferta"]["titulo"] and corpo["oferta"]["subtitulo"]


def test_rota_sem_oferta_devolve_null(api, loja, caixa_aberto, cabecalho_totem):
    resposta = _pedir(api, cabecalho_totem, loja.acai_300)

    assert resposta.status_code == 200
    assert resposta.json()["oferta"] is None


def test_rota_tem_os_erros_da_previa(api, loja, uow, cabecalho_totem):
    assert _pedir(api, cabecalho_totem, loja.x_tudo).status_code == 409, "sem caixa aberto"


def test_rota_so_para_o_totem(api, loja, uow, caixa_aberto):
    atendente = {"X-Token-Atendente": PareamentoService(uow).gerar(Papel.ATENDENTE)}

    assert _pedir(api, atendente, loja.x_tudo).status_code == 403
    assert _pedir(api, {}, loja.x_tudo).status_code == 401
