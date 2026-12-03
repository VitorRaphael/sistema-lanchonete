"""Os atalhos de teclado do PDV (`ui/atalhos.py`, pedido do Vitor 2026-11-26).

O que se trava aqui:

* cada botão principal tem a tecla na dica do mouse e um `QShortcut` com ela;
* nenhuma tecla é usada duas vezes no mesmo lugar — atalho repetido vira
  ambiguidade, e o Qt não dispara nenhum dos dois;
* a busca de mesa da grade: dígitos + Enter abre a mesa, Backspace apaga,
  número inexistente avisa, e o filtro não esconde a mesa da busca;
* o Esc volta um passo de cada tela.

Os atalhos chamam os mesmos métodos que os testes chamam aqui
(`digitar_busca`, `confirmar_busca`, `_voltar_pelo_teclado`): disparar a tecla
de verdade exigiria uma janela ativa, que o Qt offscreen não dá.
"""

from __future__ import annotations

import pytest
from PySide6.QtGui import QKeySequence, QShortcut

from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.ui import atalhos
from sistema_lanchonete.ui.main_window import MainWindow
from sistema_lanchonete.ui.views.mesas_view import MesasView


def _teclas(widget) -> list[str]:
    return [
        atalho.key().toString(QKeySequence.SequenceFormat.PortableText)
        for atalho in widget.findChildren(QShortcut)
    ]


# ----------------------------------------------------------------------
# A tabela
# ----------------------------------------------------------------------


def test_nenhuma_tecla_da_tabela_se_repete():
    teclas = [
        valor.sequencia
        for valor in vars(atalhos).values()
        if isinstance(valor, atalhos.Atalho)
    ]
    assert len(teclas) == len(set(teclas)), teclas


def test_a_dica_poe_a_tecla_na_frente():
    assert atalhos.dica("Imprime a pré-conta.", atalhos.GERAR_CONTA) == "F7 · Imprime a pré-conta."


# ----------------------------------------------------------------------
# Busca de mesa pelo teclado
# ----------------------------------------------------------------------


@pytest.fixture
def salao(qapp, comandas, uow, gerente, caixa_aberto):
    for numero in range(1, 61):
        uow.mesas.salvar(Mesa(numero=numero))
    uow.commit()
    view = MesasView(comandas)
    yield view
    view.deleteLater()


def _abertas(view) -> list:
    abertas: list = []
    view.comanda_aberta.connect(abertas.append)
    return abertas


def test_digitar_17_e_enter_abre_a_mesa_17(salao):
    abertas = _abertas(salao)

    salao.digitar_busca("1")
    salao.digitar_busca("7")
    salao.confirmar_busca()

    assert len(abertas) == 1
    assert abertas[0].mesa.numero == 17
    assert salao.busca == ""


def test_enquanto_digita_a_pilula_e_o_cartao_acendem(salao):
    salao.digitar_busca("4")
    salao.digitar_busca("2")

    assert not salao._label_busca.isHidden()
    assert salao._label_busca.text().startswith("Mesa 42")
    assert salao._cartoes_por_numero[42].property("buscada") == "true"

    salao.apagar_busca()

    assert salao.busca == "4"
    assert salao._cartoes_por_numero[42].property("buscada") == "false"
    assert salao._cartoes_por_numero[4].property("buscada") == "true"


def test_mesa_que_nao_existe_avisa_e_nao_abre_nada(salao):
    abertas = _abertas(salao)

    for digito in "75":
        salao.digitar_busca(digito)
    assert "não existe" in salao._label_busca.text()
    salao.confirmar_busca()

    assert abertas == []
    assert "Não existe a mesa 75" in salao._label_erro.text()


def test_a_busca_acha_a_mesa_mesmo_fora_do_filtro(salao):
    """Com "OCUPADAS" marcado e nenhuma ocupada, a 5 não está na grade — e abre."""
    abertas = _abertas(salao)
    salao._selecionar_filtro("ocupadas")

    salao.digitar_busca("5")
    salao.confirmar_busca()

    assert [c.mesa.numero for c in abertas] == [5]


def test_zero_a_esquerda_e_mais_de_tres_digitos_sao_ignorados(salao):
    salao.digitar_busca("0")
    assert salao.busca == ""

    for digito in "1234":
        salao.digitar_busca(digito)
    assert salao.busca == "123"


def test_limpar_busca_diz_se_havia_algo(salao):
    assert salao.limpar_busca() is False
    salao.digitar_busca("9")
    assert salao.limpar_busca() is True
    assert salao._label_busca.isHidden()


def test_a_grade_tem_os_atalhos_da_busca(salao):
    teclas = _teclas(salao)
    for digito in "0123456789":
        assert digito in teclas
    assert {"Return", "Enter", "Backspace", "F2", "F9"} <= set(teclas)


# ----------------------------------------------------------------------
# A janela: menu, comanda e Esc
# ----------------------------------------------------------------------


@pytest.fixture
def janela(qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios):
    return MainWindow(auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios)


def test_os_botoes_do_menu_mostram_a_tecla(janela):
    assert janela._botoes_nav["Mesas"].toolTip().startswith("F1 ·")
    assert janela._botoes_nav["Caixa"].toolTip().startswith("F3 ·")
    assert janela._botoes_nav["Loja"].toolTip().startswith("F4 ·")


def test_os_botoes_da_comanda_mostram_a_tecla(janela):
    detalhe = janela._mesa_detalhe_view
    assert detalhe._botao_voltar.toolTip().startswith("Esc ·")
    assert detalhe._botao_add_item.toolTip().startswith("F6 ·")
    assert detalhe._botao_enviar.toolTip().startswith("F5 ·")
    assert detalhe._acoes.botao_gerar_conta.toolTip().startswith("F7 ·")
    assert detalhe._acoes.botao_fechar_mesa.toolTip().startswith("F8 ·")
    # Cancelar comanda fica sem tecla: é destrutivo.
    assert " · " not in detalhe._acoes.botao_cancelar.toolTip()
    assert not detalhe._acoes.botao_cancelar.findChildren(QShortcut)


def test_cada_tela_tem_cada_tecla_uma_vez_so(janela):
    """Tecla repetida no mesmo lugar = ambiguidade = nenhum dos dois dispara."""
    for tela in (janela._mesas_view, janela._mesa_detalhe_view, janela._sidebar):
        teclas = _teclas(tela)
        assert len(teclas) == len(set(teclas)), (tela.__class__.__name__, teclas)


def test_esc_na_comanda_volta_para_mesas(janela, monkeypatch):
    voltou: list[bool] = []
    monkeypatch.setattr(janela._mesa_detalhe_view, "voltar_pelo_teclado", lambda: voltou.append(True))
    janela._mostrar_pagina(janela._mesa_detalhe_view)

    janela._voltar_pelo_teclado()

    assert voltou == [True]


def test_o_totem_abre_em_tela_cheia_e_o_esc_volta_para_mesas(janela):
    janela._mesas_view._botao_totem.click()

    assert janela._paginas.currentWidget() is janela._totem_view
    assert janela._sidebar.isHidden(), "como a mesa: a tela do Totem ocupa a janela"

    janela._voltar_pelo_teclado()

    assert janela._paginas.currentWidget() is janela._mesas_view
    assert not janela._sidebar.isHidden()


def test_esc_num_modulo_da_loja_volta_para_a_central(janela):
    janela._loja_desbloqueada = True
    janela._navegar_agora("Impressoras")

    janela._voltar_pelo_teclado()

    assert janela._paginas.currentWidget() is janela._loja_hub_view
    assert janela._loja_desbloqueada is True, "voltar à Central não pede o PIN de novo"


def test_esc_na_central_de_loja_volta_para_mesas_e_tranca(janela):
    janela._loja_desbloqueada = True
    janela._navegar_agora("Loja")

    janela._voltar_pelo_teclado()

    assert janela._paginas.currentWidget() is janela._mesas_view
    assert janela._loja_desbloqueada is False


def test_esc_em_mesas_limpa_a_busca(janela):
    janela._navegar_agora("Mesas")
    janela._mesas_view._busca = "1"

    janela._voltar_pelo_teclado()

    assert janela._mesas_view.busca == ""
    assert janela._paginas.currentWidget() is janela._mesas_view
