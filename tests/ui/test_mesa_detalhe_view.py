"""A tela da mesa, no desenho novo (§9.27 + redesenho de 2026-11).

Mockup do Vitor: cabeçalho com "Mesa N" e "← Mesas", o cartão de quem atendeu
(garçom ou "Caixa") com a hora em que a mesa abriu e "+ Adicionar item"; a tela
TEMPORÁRIA de "Aguardando envio" ao lado de "Itens enviados"; e a coluna com o
"Total da mesa" e os botões "Gerar conta", "Fechar mesa" e "Cancelar comanda".

A comanda não tem mais o estado "mesa fechada": "Gerar conta" só imprime (e pode
ser repetida) e "Fechar mesa" abre o recebimento sem trancar nada.

O que esta suíte cobra:

1. **o mockup** — o garçom como aviso (e "Caixa", nunca "ninguém"), o horário de
   abertura, o total sendo o enviado e o pendente em letra pequena;
2. **a tela de "Aguardando envio" é temporária** — só existe com item para
   enviar, e "Itens enviados" ocupa o espaço dela quando some;
3. **cada botão chama o backend certo**, conferido no BANCO e não só na tela;
4. **a saída da mesa** — o aviso de pendências;
5. **quando cada botão liga**;
6. **o ciclo de vida** — linhas recicladas, um clique = uma chamada, consultas
   fixas por recarga;
7. **o desenho** — nada espremido a 1366x738 nos dois temas.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QWidget,
)
from shiboken6 import isValid
from sqlalchemy import event

import sistema_lanchonete
from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda
from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.ui.formatacao import formatar_reais
from sistema_lanchonete.ui.theme.controller import ThemeController
from sistema_lanchonete.ui.theme.qss_app import construir_qss_app
from sistema_lanchonete.ui.theme.tokens import TEMA_CLARO, TEMA_ESCURO
from sistema_lanchonete.ui.views.cancelamento_dialog import CancelamentoDialog
from sistema_lanchonete.ui.views.mesa_detalhe_view import MesaDetalheView
from sistema_lanchonete.ui.widgets.adicionar_item_dialog import AdicionarItemDialog
from sistema_lanchonete.ui.widgets.cardapio_cartoes import (
    GLIFO_ENVIAR,
    GLIFO_PANELA,
    GLIFO_RELOGIO,
    BotaoComGlifo,
    RotuloComReticencias,
    _caminho_do_glifo,
)
from sistema_lanchonete.ui.widgets.cartao_do_garcom import texto_do_horario
from sistema_lanchonete.ui.widgets.itens_da_comanda import CartaoDeEnviados, CartaoDePendentes, LinhaEnviada, LinhaPendente
from sistema_lanchonete.ui.widgets.pagamento_dialog import PagamentoDialog
from tests.conftest import PIN_GERENTE


@pytest.fixture
def cardapio_do_mockup(uow, categoria):
    def produto(nome: str, preco: str) -> Produto:
        return uow.produtos.salvar(Produto(nome=nome, preco=Decimal(preco), categoria_id=categoria.id))

    return {
        "anel": produto("Anel de Cebola", "12.00"),
        "batata": produto("Batata G Cheddar/Bacon", "27.00"),
        "yakisoba": produto("Yakisoba Frango", "32.00"),
        "coca": produto("Coca-Cola 600ml", "9.50"),
    }


@pytest.fixture
def garcom(funcionarios, gerente):
    return funcionarios.criar("Lucas Prado", "Garçom")


@pytest.fixture
def mesa_12(uow, comandas, gerente, caixa_aberto, cardapio_do_mockup, impressao, garcom):
    """A mesa do mockup, aberta faz 42 minutos: três produtos na chapa (6
    unidades, R$ 119,50) e um Anel de Cebola aguardando envio (R$ 12,00)."""
    mesa = uow.mesas.salvar(Mesa(numero=12))
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.definir_atendente(comanda.id, garcom.id)
    comandas.lancar_item(comanda.id, cardapio_do_mockup["batata"].id, 1)
    comandas.lancar_item(comanda.id, cardapio_do_mockup["yakisoba"].id, 2)
    comandas.lancar_item(comanda.id, cardapio_do_mockup["coca"].id, 3)
    impressao.imprimir_comanda(comanda.id)
    comandas.lancar_item(comanda.id, cardapio_do_mockup["anel"].id, 1)
    uow.session.get(Comanda, comanda.id).aberta_em = datetime.now() - timedelta(minutes=42, seconds=10)
    uow.commit()
    return comanda


@pytest.fixture
def tela(qapp, comandas, cardapio, impressao, pagamentos, mesa_12):
    view = MesaDetalheView(comandas, cardapio, impressao, pagamentos)
    view.carregar_comanda(mesa_12)
    yield view
    view.deleteLater()


@contextmanager
def respondendo(tipo: type[QDialog], acao: Callable[[QDialog], None]) -> Iterator[list[QDialog]]:
    """Responde ao primeiro diálogo `tipo` que abrir dentro do bloco.

    Devolve a lista dos diálogos respondidos, para o teste conferir QUAL janela
    o botão abriu. O relógio tem teto (esperar um diálogo que nunca vem TRAVA a
    suíte dentro do `exec()`, a lição do §9.14) e é parado no `finally` (o
    `QTimer` de 0ms esquecido do §9.25 roubava o foco dos testes seguintes).
    """
    relogio = QTimer()
    respondidos: list[QDialog] = []
    voltas = {"n": 0}

    def procurar() -> None:
        voltas["n"] += 1
        modal = QApplication.activeModalWidget()
        if isinstance(modal, tipo):
            relogio.stop()
            respondidos.append(modal)
            acao(modal)
        elif voltas["n"] > 300:
            relogio.stop()
            if modal is not None:  # o diálogo errado ficaria preso no exec(): fecha para o teste reprovar
                modal.reject()

    relogio.timeout.connect(procurar)
    relogio.start(0)
    try:
        yield respondidos
    finally:
        relogio.stop()
        relogio.deleteLater()


def _autorizar(motivo: str = "cliente desistiu", pin: str = PIN_GERENTE) -> Callable[[QDialog], None]:
    def _acao(modal: QDialog) -> None:
        modal._campo_motivo.setText(motivo)
        modal._campo_pin_gerente.setText(pin)
        modal.accept()

    return _acao


def _clicar_na_caixa(texto: str) -> Callable[[QDialog], None]:
    def _acao(caixa: QDialog) -> None:
        next(botao for botao in caixa.buttons() if botao.text() == texto).click()

    return _acao


def _linhas(cartao: CartaoDePendentes | CartaoDeEnviados) -> list[tuple[str, int]]:
    return [(linha.linha.nome, linha.linha.quantidade) for linha in cartao.linhas]


def _textos(tela: QWidget) -> list[str]:
    textos = []
    for rotulo in tela.findChildren(QLabel):
        textos.append(rotulo.texto_completo() if isinstance(rotulo, RotuloComReticencias) else rotulo.text())
    for botao in tela.findChildren(QPushButton):
        textos += [botao.text(), botao.toolTip()]
    return textos


def _sinais(sinal) -> list:
    """O que o sinal emitiu: o valor, ou `()` para sinal sem argumento."""
    recebidos: list = []
    sinal.connect(lambda *valores: recebidos.append(valores[0] if valores else ()))
    return recebidos


def _sem_pendencia(tela, impressao, mesa_12) -> None:
    """Manda o Anel de Cebola para a cozinha: a conta fica só com itens enviados,
    que é o estado em que "Gerar conta" e "Fechar mesa" não perguntam nada."""
    impressao.imprimir_comanda(mesa_12.id)
    tela.atualizar()


def _pagar(valor: str, forma: FormaPagamento = FormaPagamento.PIX, *, fechar: bool = False) -> Callable[[QDialog], None]:
    """Responde ao `PagamentoDialog`: digita o valor, escolhe a forma e registra."""

    def _acao(modal: PagamentoDialog) -> None:
        modal._escolher_forma(forma)
        modal._campo_valor.definir_valor(Decimal(valor))
        modal.processar_pagamento()
        if fechar and modal.isVisible():
            modal.reject()

    return _acao


# ---------------------------------------------------------------------------
# 1. O mockup
# ---------------------------------------------------------------------------


def test_o_cabecalho_mostra_a_mesa_o_garcom_e_a_hora_de_abertura(tela, uow, mesa_12):
    aberta_em = uow.session.get(Comanda, mesa_12.id).aberta_em

    assert tela._titulo.text() == "Mesa 12"
    assert tela._cartao_garcom.texto_rotulo == "GARÇOM"
    assert tela._cartao_garcom.texto_nome == "Lucas Prado"
    assert tela._cartao_garcom.texto_horario == f"Abriu às {aberta_em:%H:%M}"


def test_pedido_do_caixa_diz_caixa_e_nunca_ninguem(qapp, comandas, cardapio, impressao, pagamentos, gerente, caixa_aberto, produto):
    """O caixa não é garçom: sem `atendente` o cartão diz "Caixa", e não "Sem garçom"."""
    balcao = comandas.abrir_balcao()
    comandas.lancar_item(balcao.id, produto.id, 1)
    view = MesaDetalheView(comandas, cardapio, impressao, pagamentos)
    view.carregar_comanda(balcao)

    assert view._titulo.text() == "Balcão"
    assert view._cartao_garcom.texto_nome == "Caixa"
    assert view._cartao_garcom.texto_rotulo != "GARÇOM"
    assert not any("sem garçom" in texto.lower() or "escolher" in texto.lower() for texto in _textos(view))
    view.deleteLater()


def test_o_garcom_e_so_um_aviso_nao_ha_combo_para_trocar(tela):
    assert tela._cartao_garcom.findChildren(QComboBox) == []
    assert not hasattr(tela, "_seletor_garcom")
    assert not hasattr(tela, "_ao_escolher_garcom")


@pytest.mark.parametrize(
    ("aberta_em", "esperado"),
    [
        (datetime(2026, 11, 24, 15, 37), "Abriu às 15:37"),
        (datetime(2026, 11, 23, 22, 5), "Abriu em 23/11 às 22:05"),
    ],
)
def test_o_horario_de_abertura_traz_a_data_so_quando_e_de_outro_dia(aberta_em, esperado):
    assert texto_do_horario(aberta_em, datetime(2026, 11, 24, 18, 0)) == esperado


def test_o_total_e_o_que_foi_enviado_e_o_pendente_fica_em_letra_pequena(tela):
    assert tela._total.texto_total == "R$ 119,50"
    assert tela._total.texto_pendente == "+ R$ 12,00 ainda não enviado"
    assert tela._total.texto_restante == "", "sem pagamento não há 'Já recebido'"


def test_o_total_da_tela_e_o_do_service(tela, comandas, mesa_12):
    painel = comandas.painel_da_comanda(mesa_12.id)

    assert painel.total_enviado == Decimal("119.50")
    assert painel.total == comandas.calcular_total(mesa_12.id) == Decimal("131.50")


def test_a_tela_nao_tem_esteira_relogio_nem_resumo_antigo(tela):
    for nome in ("_esteira", "_relogio", "_subtitulo", "_sobrescrito", "_resumo"):
        assert not hasattr(tela, nome), nome
    textos = " ".join(_textos(tela)).lower()
    assert "conferência" not in textos and "reabrir" not in textos
    assert "aberta há" not in textos


# ---------------------------------------------------------------------------
# 2. A tela de "Aguardando envio" é temporária
# ---------------------------------------------------------------------------


def test_aguardando_envio_aparece_enquanto_ha_item_para_enviar(tela):
    assert tela._rolagem_pendentes.isVisibleTo(tela)
    assert tela._botao_enviar.text() == "Enviar para cozinha · R$ 12,00"


def test_depois_de_enviar_a_tela_some_e_itens_enviados_ocupa_o_espaco(qapp, tela):
    tela.resize(1100, 680)
    tela.show()
    qapp.processEvents()
    largura_antes = tela._cartao_enviados.width()

    tela._botao_enviar.click()
    qapp.processEvents()

    assert not tela._rolagem_pendentes.isVisibleTo(tela)
    assert tela._cartao_enviados.width() > largura_antes, "o cartão de enviados assume o vão"
    assert ("Anel de Cebola", 1) in _linhas(tela._cartao_enviados)


def test_a_tela_volta_quando_o_operador_anota_outro_pedido(tela, impressao, mesa_12, cardapio_do_mockup):
    _sem_pendencia(tela, impressao, mesa_12)
    assert not tela._rolagem_pendentes.isVisibleTo(tela)

    tela._lancar_item_do_modal(cardapio_do_mockup["coca"].id, 1, None)

    assert tela._rolagem_pendentes.isVisibleTo(tela)
    assert tela._botao_enviar.text() == "Enviar para cozinha · R$ 9,50"


def test_remover_o_ultimo_pendente_tambem_fecha_a_tela(tela):
    tela._cartao_pendentes.linhas[0].botao_menos.click()

    assert not tela._rolagem_pendentes.isVisibleTo(tela)


# ---------------------------------------------------------------------------
# 3. Cada botão chama o backend certo
# ---------------------------------------------------------------------------


def test_adicionar_item_abre_o_cartao_de_lancamento(tela):
    with respondendo(AdicionarItemDialog, lambda modal: modal.reject()) as abertos:
        tela._botao_add_item.click()

    assert len(abertos) == 1


def test_o_item_lancado_pelo_cartao_aparece_na_tela(tela, uow, mesa_12, cardapio_do_mockup):
    tela._lancar_item_do_modal(cardapio_do_mockup["coca"].id, 1, None)

    assert ("Coca-Cola 600ml", 1) in _linhas(tela._cartao_pendentes)
    uow.session.rollback()
    assert len(uow.itens.listar_por_comanda(mesa_12.id)) == 5


def test_enviar_a_producao_marca_os_itens(tela, uow, mesa_12):
    tela._botao_enviar.click()

    uow.session.rollback()
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(mesa_12.id))
    assert _linhas(tela._cartao_pendentes) == []
    assert tela._label_erro.property("tom") == "sucesso"
    assert tela._aviso_impressao.text(), "o aviso conta o que saiu (ou não) no papel"
    assert not tela._botao_enviar.isEnabled(), "sem pendência, o envio desliga"


@pytest.mark.parametrize("atalho", ["_atalho_enviar_f5", "_atalho_enviar_ctrl_enter"])
def test_os_atalhos_de_envio_continuam_ligados(tela, uow, mesa_12, atalho):
    getattr(tela, atalho).activated.emit()

    uow.session.rollback()
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(mesa_12.id))


def test_remover_apaga_o_item_pendente_do_banco(tela, uow, mesa_12):
    item_id = tela._cartao_pendentes.linhas[0].linha.item_ids[0]

    tela._cartao_pendentes.linhas[0].botao_menos.click()

    uow.session.rollback()
    assert uow.itens.buscar_por_id(item_id) is None
    assert tela._label_erro.text() == "Anel de Cebola removido com sucesso."
    assert tela._total.texto_total == "R$ 119,50"


def test_cancelar_a_linha_pede_o_pin_e_cancela_o_item(tela, uow, mesa_12):
    linha = next(l for l in tela._cartao_enviados.linhas if l.linha.nome.startswith("Batata"))
    item_id = linha.linha.item_ids[0]

    with respondendo(CancelamentoDialog, _autorizar("saiu errado")) as abertos:
        linha.botao.click()

    assert len(abertos) == 1
    uow.session.rollback()
    assert uow.itens.buscar_por_id(item_id).cancelado is True
    assert tela._total.texto_total == "R$ 92,50"


def test_cancelar_com_pin_errado_nao_cancela(tela, uow):
    linha = tela._cartao_enviados.linhas[0]
    item_id = linha.linha.item_ids[0]

    with respondendo(CancelamentoDialog, _autorizar(pin="000000")):
        linha.botao.click()

    uow.session.rollback()
    assert uow.itens.buscar_por_id(item_id).cancelado is False


def test_gerar_conta_imprime_a_pre_conta_e_nao_muda_a_comanda(tela, uow, impressao, mesa_12, monkeypatch):
    _sem_pendencia(tela, impressao, mesa_12)
    chamadas: list[int] = []
    original = impressao.imprimir_pre_conta

    def espiao(comanda_id: int):
        chamadas.append(comanda_id)
        return original(comanda_id)

    monkeypatch.setattr(impressao, "imprimir_pre_conta", espiao)

    assert tela._acoes.botao_gerar_conta.text() == "Gerar conta"
    tela._acoes.botao_gerar_conta.click()  # um modal aqui travaria o teste no exec()

    assert chamadas == [mesa_12.id]
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(mesa_12.id).status is StatusComanda.ABERTA
    assert tela._aviso_impressao.text()


def test_gerar_conta_pode_ser_repetido_e_o_botao_continua_o_mesmo(tela, impressao, mesa_12, monkeypatch):
    _sem_pendencia(tela, impressao, mesa_12)
    chamadas: list[int] = []
    original = impressao.imprimir_pre_conta
    monkeypatch.setattr(impressao, "imprimir_pre_conta", lambda cid: chamadas.append(cid) or original(cid))

    for _ in range(3):
        tela._acoes.botao_gerar_conta.click()

    assert chamadas == [mesa_12.id] * 3
    assert tela._acoes.botao_gerar_conta.text() == "Gerar conta"
    assert tela._acoes.botao_gerar_conta.isEnabled()
    assert tela._acoes.botao_gerar_conta.isVisibleTo(tela)


def test_gerar_conta_com_pendencia_passa_pelo_aviso(tela, impressao, monkeypatch):
    pre_contas: list[int] = []
    monkeypatch.setattr(impressao, "imprimir_pre_conta", pre_contas.append)

    with respondendo(QMessageBox, _clicar_na_caixa("Continuar Editando")) as abertos:
        tela._acoes.botao_gerar_conta.click()

    assert len(abertos) == 1
    assert pre_contas == []


def test_depois_da_conta_a_mesa_continua_aceitando_itens(tela, impressao, mesa_12, cardapio_do_mockup):
    _sem_pendencia(tela, impressao, mesa_12)
    tela._acoes.botao_gerar_conta.click()

    tela._lancar_item_do_modal(cardapio_do_mockup["coca"].id, 1, None)

    assert tela._botao_add_item.isEnabled()
    assert ("Coca-Cola 600ml", 1) in _linhas(tela._cartao_pendentes)


def test_fechar_mesa_abre_o_recebimento_sem_trancar_a_comanda(tela, uow, impressao, mesa_12):
    _sem_pendencia(tela, impressao, mesa_12)

    assert tela._acoes.botao_fechar_mesa.text() == "Fechar mesa"
    with respondendo(PagamentoDialog, lambda modal: modal.reject()) as abertos:
        tela._acoes.botao_fechar_mesa.click()

    assert len(abertos) == 1
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(mesa_12.id).status is StatusComanda.ABERTA
    assert tela._botao_add_item.isEnabled()


def test_o_recebimento_mostra_valor_total_e_restante(tela, impressao, mesa_12):
    _sem_pendencia(tela, impressao, mesa_12)
    vistos: dict[str, str] = {}

    def olhar(modal: PagamentoDialog) -> None:
        vistos["total"] = modal._valor_total.text()
        vistos["restante"] = modal._valor_restante.text()
        modal.reject()

    with respondendo(PagamentoDialog, olhar):
        tela._acoes.botao_fechar_mesa.click()

    assert vistos == {"total": "R$ 131,50", "restante": "R$ 131,50"}


def test_pagamento_parcial_mostra_o_restante_e_deixa_a_mesa_aberta(tela, uow, impressao, mesa_12):
    _sem_pendencia(tela, impressao, mesa_12)
    vistos: dict[str, str] = {}

    def pagar_e_olhar(modal: PagamentoDialog) -> None:
        _pagar("50.00")(modal)
        vistos["restante"] = modal._valor_restante.text()
        vistos["recebido"] = modal._valor_recebido.text()
        vistos["mensagem"] = modal._mensagem.text()
        modal.reject()

    concluidos = _sinais(tela.pagamento_concluido)
    with respondendo(PagamentoDialog, pagar_e_olhar):
        tela._acoes.botao_fechar_mesa.click()

    assert vistos["restante"] == "R$ 81,50"
    assert vistos["recebido"] == "R$ 50,00"
    assert "Falta R$ 81,50" in vistos["mensagem"]
    assert concluidos == [], "conta não quitada não volta para as Mesas"
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(mesa_12.id).status is StatusComanda.ABERTA
    assert tela._total.texto_restante == "R$ 81,50", "a tela mostra o que falta ao voltar"


def test_pagamento_que_quita_fecha_a_mesa_e_avisa_o_shell(tela, uow, impressao, mesa_12):
    _sem_pendencia(tela, impressao, mesa_12)
    concluidos = _sinais(tela.pagamento_concluido)

    with respondendo(PagamentoDialog, _pagar("131.50", FormaPagamento.PIX)) as abertos:
        tela._acoes.botao_fechar_mesa.click()

    assert len(abertos) == 1 and abertos[0].quitada
    assert concluidos == [mesa_12.id]
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(mesa_12.id).status is StatusComanda.FECHADA


def test_fechar_mesa_com_pendencia_passa_pelo_aviso(tela, uow, mesa_12):
    """O Anel de Cebola ainda não foi à cozinha: cobrar sem perguntar o deixaria
    preso fora da chapa."""
    with respondendo(QMessageBox, _clicar_na_caixa("Continuar Editando")) as abertos:
        tela._acoes.botao_fechar_mesa.click()

    assert len(abertos) == 1
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(mesa_12.id).status is StatusComanda.ABERTA


def test_enviar_e_fechar_mesa_manda_para_a_cozinha_e_abre_o_recebimento(tela, uow, mesa_12):
    with respondendo(QMessageBox, _clicar_na_caixa("Enviar e Fechar mesa")):
        with respondendo(PagamentoDialog, lambda modal: modal.reject()) as recebimentos:
            tela._acoes.botao_fechar_mesa.click()

    uow.session.rollback()
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(mesa_12.id))
    assert len(recebimentos) == 1


def test_cancelar_a_comanda_pede_o_pin_e_avisa_a_navegacao(tela, uow, mesa_12):
    canceladas = _sinais(tela.comanda_cancelada)

    with respondendo(CancelamentoDialog, _autorizar("cliente desistiu")):
        tela._acoes.botao_cancelar.click()

    assert canceladas == [mesa_12.id]
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(mesa_12.id).status is StatusComanda.CANCELADA


# ---------------------------------------------------------------------------
# 4. A saída da mesa
# ---------------------------------------------------------------------------


def test_sem_pendencia_o_voltar_sai_direto(tela):
    tela._cartao_pendentes.linhas[0].botao_menos.click()
    saidas = _sinais(tela.voltar)

    tela._botao_voltar.click()

    assert len(saidas) == 1


def test_enviar_e_sair_envia_e_sai(tela, uow, mesa_12):
    """O defeito que a tela antiga tinha (§9.27): ela decidia sair pela linha
    de mensagem VAZIA, e o envio que dá certo escreve "Pedido enviado… com
    sucesso!" nela — o pedido ia para a cozinha e o operador ficava na mesa."""
    saidas = _sinais(tela.voltar)

    with respondendo(QMessageBox, _clicar_na_caixa("Enviar e Sair")):
        tela._botao_voltar.click()

    assert len(saidas) == 1, "o pedido foi enviado e o operador tem que sair"
    uow.session.rollback()
    assert all(item.impresso_em is not None for item in uow.itens.listar_por_comanda(mesa_12.id))


def test_descartar_e_sair_apaga_os_pendentes_e_sai(tela, uow, mesa_12):
    saidas = _sinais(tela.voltar)

    with respondendo(QMessageBox, _clicar_na_caixa("Descartar Pendências e Sair")):
        tela._botao_voltar.click()

    assert len(saidas) == 1
    uow.session.rollback()
    nomes = [item.produto.nome for item in uow.itens.listar_por_comanda(mesa_12.id)]
    assert "Anel de Cebola" not in nomes
    assert len(nomes) == 3, "os enviados ficam"


def test_continuar_editando_fica_na_mesa(tela):
    saidas = _sinais(tela.voltar)

    with respondendo(QMessageBox, _clicar_na_caixa("Continuar Editando")):
        tela._botao_voltar.click()

    assert saidas == []
    assert tela.possui_itens_pendentes()


def test_a_navegacao_de_fora_passa_pelo_mesmo_aviso(tela):
    """Sidebar e logout chamam `tentar_sair`: a pendência não escapa por lá."""
    destinos: list[str] = []

    with respondendo(QMessageBox, _clicar_na_caixa("Continuar Editando")) as abertos:
        tela.tentar_sair(lambda: destinos.append("Caixa"))

    assert len(abertos) == 1
    assert destinos == []


# ---------------------------------------------------------------------------
# 5. Quando cada botão liga
# ---------------------------------------------------------------------------


def test_a_mesa_aberta_com_itens(tela):
    assert tela._acoes.botao_gerar_conta.isEnabled()
    assert tela._acoes.botao_fechar_mesa.isEnabled()
    assert tela._acoes.botao_cancelar.isEnabled()
    assert tela._botao_add_item.isEnabled()


def test_a_mesa_sem_item_nao_tem_o_que_gerar_nem_cobrar(qapp, uow, comandas, cardapio, impressao, pagamentos, gerente, caixa_aberto):
    vazia = comandas.abrir_por_mesa(uow.mesas.salvar(Mesa(numero=7)).id)
    view = MesaDetalheView(comandas, cardapio, impressao, pagamentos)
    view.carregar_comanda(vazia)

    assert not view._acoes.botao_gerar_conta.isEnabled()
    assert not view._acoes.botao_fechar_mesa.isEnabled()
    assert view._acoes.botao_cancelar.isEnabled()
    assert not view._rolagem_pendentes.isVisibleTo(view)
    view.deleteLater()


def test_nao_existe_botao_de_reabrir_nem_troca_de_nome_do_gerar_conta(tela):
    assert not hasattr(tela._acoes, "botao_reabrir")
    assert not hasattr(tela._acoes, "botao_receber")
    assert "segunda via" not in " ".join(_textos(tela)).lower()


def test_a_conta_quitada_desliga_tudo(tela, uow, impressao, pagamentos, mesa_12):
    _sem_pendencia(tela, impressao, mesa_12)
    pagamentos.registrar(mesa_12.id, FormaPagamento.PIX, Decimal("131.50"))

    tela.atualizar()

    assert not tela._acoes.botao_gerar_conta.isEnabled()
    assert not tela._acoes.botao_fechar_mesa.isEnabled()
    assert not tela._acoes.botao_cancelar.isEnabled()
    assert not tela._botao_add_item.isEnabled()


def test_o_pagamento_parcial_aparece_no_total_da_mesa(tela, impressao, pagamentos, mesa_12):
    _sem_pendencia(tela, impressao, mesa_12)
    pagamentos.registrar(mesa_12.id, FormaPagamento.PIX, Decimal("31.50"))

    tela.atualizar()

    assert tela._total.texto_restante == "R$ 100,00"
    assert tela._total._valor_recebido.text() == "R$ 31,50"
    assert tela._total.texto_total == "R$ 131,50", "o total da conta não desconta o que já foi pago"


def test_a_moldura_de_aguardando_so_acende_com_item(tela):
    assert tela._cartao_pendentes.destacado
    tela._cartao_pendentes.linhas[0].botao_menos.click()
    assert not tela._cartao_pendentes.destacado


# ---------------------------------------------------------------------------
# 6. O ciclo de vida
# ---------------------------------------------------------------------------


def test_as_linhas_sao_recicladas_a_cada_lancamento(tela, cardapio_do_mockup):
    """Lançar pelo cartão recarrega a tela a cada item: as linhas que já
    existem são as MESMAS, e só a nova nasce."""
    enviadas_antes = tela._cartao_enviados.linhas
    pendente_antes = tela._cartao_pendentes.linhas[0]

    tela._lancar_item_do_modal(cardapio_do_mockup["coca"].id, 1, None)
    tela._lancar_item_do_modal(cardapio_do_mockup["batata"].id, 1, None)

    assert tela._cartao_enviados.linhas == enviadas_antes
    assert tela._cartao_pendentes.linhas[0] is pendente_antes
    assert len(tela._cartao_pendentes.linhas) == 3


def test_trocar_para_uma_mesa_menor_destroi_as_linhas_que_sobram(tela, assentar, uow, comandas, produto):
    enviadas = tela._cartao_enviados.linhas
    assert len(enviadas) == 3
    menor = comandas.abrir_por_mesa(uow.mesas.salvar(Mesa(numero=13)).id)
    comandas.lancar_item(menor.id, produto.id, 1)

    tela.carregar_comanda(menor)
    assentar()

    assert tela._cartao_enviados.linhas == []
    assert not any(isValid(linha) for linha in enviadas), "a linha que sai da tela sai da memória"
    assert len(tela.findChildren(LinhaPendente)) + len(tela.findChildren(LinhaEnviada)) == 1


def test_trocar_de_mesa_muitas_vezes_nao_acumula_widgets(tela, assentar, uow, comandas, produto, mesa_12):
    outra = comandas.abrir_por_mesa(uow.mesas.salvar(Mesa(numero=13)).id)
    comandas.lancar_item(outra.id, produto.id, 1)

    def ciclos(vezes: int) -> int:
        for _ in range(vezes):
            tela.carregar_comanda(outra)
            tela.carregar_comanda(mesa_12)
        assentar()
        return len(QApplication.allWidgets())

    depois_de_aquecer = ciclos(5)

    assert ciclos(40) == depois_de_aquecer


def test_um_clique_e_uma_chamada_depois_de_muitas_recargas(tela, comandas, monkeypatch):
    """A tela antiga ligava um `lambda` novo a cada recarga; aqui a linha liga
    o botão UMA vez. Vinte recargas depois, um clique continua sendo um só."""
    for _ in range(20):
        tela.atualizar()
    chamadas: list[int] = []
    original = comandas.remover_item
    monkeypatch.setattr(comandas, "remover_item", lambda item_id: chamadas.append(item_id) or original(item_id))

    tela._cartao_pendentes.linhas[0].botao_menos.click()

    assert len(chamadas) == 1


def _consultas(uow, acao: Callable[[], None]) -> int:
    uow.session.expunge_all()
    contagem = {"n": 0}

    def _contar(*_argumentos, **_nomeados) -> None:
        contagem["n"] += 1

    event.listen(uow.session.bind, "before_cursor_execute", _contar)
    try:
        acao()
    finally:
        event.remove(uow.session.bind, "before_cursor_execute", _contar)
    return contagem["n"]


def test_a_recarga_nao_cresce_em_consultas_com_a_conta(tela, uow, comandas, categoria, impressao, mesa_12):
    categoria_id = categoria.id
    antes = _consultas(uow, tela.atualizar)
    for i in range(10):
        novo = uow.produtos.salvar(Produto(nome=f"Extra {i}", preco=Decimal("4.00"), categoria_id=categoria_id))
        comandas.lancar_item(mesa_12.id, novo.id, 1)
    impressao.imprimir_comanda(mesa_12.id)

    depois = _consultas(uow, tela.atualizar)

    assert depois == antes, f"{antes} consultas com 4 itens, {depois} com 14"


# ---------------------------------------------------------------------------
# 7. O desenho
# ---------------------------------------------------------------------------


@pytest.fixture(params=[False, True], ids=["escuro", "claro"])
def com_fonte_e_tema(qapp, request):
    caminho = Path(sistema_lanchonete.__file__).resolve().parents[2] / "resources" / "fonts" / "ArchivoBlack-Regular.ttf"
    if not caminho.exists():  # pragma: no cover - só num checkout incompleto
        pytest.skip(f"fonte da marca ausente em {caminho}")
    identificador = QFontDatabase.addApplicationFont(str(caminho))
    controlador = ThemeController.instancia()
    controlador.aplicar_inicial()
    controlador.alternar_para(request.param)
    try:
        yield
    finally:
        controlador.alternar_para(False)
        QFontDatabase.removeApplicationFont(identificador)


# A página da tela dentro do shell a 1366x738: tira a sidebar (212) e as margens
# da coluna (24 + 24) da largura; as margens (20 + 20) e a barra de usuário da
# altura. Medido na renderização da MainWindow.
PAGINA_1366x738 = (1106, 682)


def test_a_1366x738_nada_e_espremido_e_as_acoes_cabem_sem_rolagem(
    qapp, com_fonte_e_tema, tela, assentar, pagamentos, mesa_12
):
    """O pior caso da coluna direita: pagamento parcial (entram "Já recebido" e
    "Falta receber") com item ainda aguardando envio (entra a nota pequena)."""
    pagamentos.registrar(mesa_12.id, FormaPagamento.PIX, Decimal("10.00"))
    tela.atualizar()

    janela = QWidget()
    janela.resize(*PAGINA_1366x738)
    tela.setParent(janela)
    tela.resize(*PAGINA_1366x738)
    janela.show()
    qapp.processEvents()

    espremidos = {}
    for peca in tela.findChildren(QWidget):
        if not isinstance(peca, (QLabel, QPushButton)) or not peca.isVisible():
            continue
        if isinstance(peca, RotuloComReticencias):
            continue  # encurta com reticências por construção (§9.8)
        if isinstance(peca, QLabel) and peca.wordWrap():
            if peca.height() < peca.heightForWidth(peca.width()):
                espremidos[peca.objectName()] = ("altura", peca.height(), peca.heightForWidth(peca.width()))
            continue
        if peca.width() < peca.sizeHint().width():
            espremidos[peca.objectName()] = ("largura", peca.width(), peca.sizeHint().width())
        if peca.height() < peca.sizeHint().height():
            espremidos[peca.objectName()] = ("altura", peca.height(), peca.sizeHint().height())
    coluna_das_acoes = tela._acoes.parentWidget().parentWidget().parentWidget().parentWidget().parentWidget()
    assert isinstance(coluna_das_acoes, QScrollArea)
    rolagem = coluna_das_acoes.verticalScrollBar().maximum()

    tela.setParent(None)
    janela.close()
    janela.deleteLater()
    assentar()
    assert not espremidos, f"peças espremidas (eixo, tem, pede): {espremidos}"
    assert rolagem == 0, f"a coluna das ações rolou {rolagem}px a 1366x738"


def test_as_pilulas_do_cabecalho_tem_altura_para_o_raio(tela):
    """O Qt ignora raio maior que meia altura e desenha o botão quadrado (§9.15):
    as duas pílulas do cabeçalho têm raio de 18px."""
    for botao in (tela._botao_voltar, tela._botao_add_item):
        assert botao.minimumHeight() >= 2 * 18, botao.text()


def _padding(qss: str, seletor: str) -> tuple[int, int]:
    bloco = re.search(re.escape(seletor) + r"\s*\{([^}]*)\}", qss)
    assert bloco, seletor
    topo, direita, baixo, esquerda = (int(v.rstrip("px")) for v in re.search(r"padding:\s*([^;]+);", bloco.group(1)).group(1).split())
    return esquerda, direita


@pytest.mark.parametrize(
    "seletor",
    [
        "QPushButton#mesaDetBotaoEnviar",
        "QPushButton#mesaDetAcaoItem",
        "QPushButton#mesaDetBotaoNeutro",
        "QPushButton#mesaDetBotaoReceber",
    ],
)
def test_o_botao_de_glifo_centrado_tem_o_padding_do_deslocamento(seletor):
    """O par glifo+texto só fica no meio do botão se o QSS der, na esquerda, o
    `DESLOCAMENTO_CENTRADO_PX` a mais — é o que empurra o texto meia-folga."""
    esquerda, direita = _padding(construir_qss_app(TEMA_ESCURO), seletor)

    assert esquerda - direita == BotaoComGlifo.DESLOCAMENTO_CENTRADO_PX


def test_o_glifo_centrado_fica_colado_ao_texto(qapp):
    botao = BotaoComGlifo("Fechar mesa", GLIFO_ENVIAR, "texto", "texto", centrado=True)
    botao.resize(300, 40)
    # Mede DEPOIS de polido, como o botão: o QSS troca a fonte (§9.8), e medir
    # antes dá a largura de outra letra.
    botao.ensurePolished()
    largura_texto = botao.fontMetrics().horizontalAdvance(botao.text())

    assert botao._x_do_glifo() == (300 - largura_texto - BotaoComGlifo.DESLOCAMENTO_CENTRADO_PX) / 2
    assert BotaoComGlifo("x", GLIFO_ENVIAR, "texto", "texto")._x_do_glifo() == BotaoComGlifo.X_GLIFO_PX


@pytest.mark.parametrize("glifo", [GLIFO_RELOGIO, GLIFO_ENVIAR, GLIFO_PANELA])
def test_os_glifos_novos_tem_desenho(glifo):
    """Nome de glifo sem ramo no `_caminho_do_glifo` desenha NADA, calado."""
    assert _caminho_do_glifo(glifo).elementCount() > 0


def test_os_tokens_da_tela_existem_nos_dois_temas():
    familia = {chave for chave in TEMA_ESCURO if chave.startswith("mesa_detalhe_")}

    assert len(familia) > 20
    assert familia == {chave for chave in TEMA_CLARO if chave.startswith("mesa_detalhe_")}
    assert not any("etapa" in chave for chave in familia), "a esteira saiu"


def test_a_tela_antiga_saiu_por_inteiro():
    """Nem o módulo, nem os seletores que só ela usava, nem as cores deles."""
    with pytest.raises(ModuleNotFoundError):
        __import__("sistema_lanchonete.ui.views.comanda_view")
    qss = construir_qss_app(TEMA_ESCURO)
    for seletor in ("tabela-comanda", "secao-pendentes", "secao-lancados", "barra-total", "combo-atendente",
                    "comandaTitulo", "comandaHorario", "remover-tabela", "perigo-tabela",
                    "mesaDetEtapaRotulo", "mesaDetEsteira"):
        assert seletor not in qss, seletor
    for chave in ("tabela_comanda_texto", "secao_pendentes_bg", "combo_atendente_bg", "remover_tabela_bg"):
        assert chave not in TEMA_ESCURO, chave


# ---------------------------------------------------------------------------
# 8. O `− 1 +` de "Aguardando envio" e a lista única de enviados
# ---------------------------------------------------------------------------


def test_o_stepper_aumenta_a_quantidade_do_pendente(tela, uow, mesa_12):
    linha = tela._cartao_pendentes.linhas[0]

    linha.botao_mais.click()
    linha.botao_mais.click()

    assert tela._cartao_pendentes.linhas[0].linha.quantidade == 3
    assert tela._botao_enviar.text() == "Enviar para cozinha · R$ 36,00"
    uow.session.rollback()
    assert uow.itens.buscar_por_id(linha.linha.item_ids[0]).quantidade == 3


def test_o_stepper_diminui_e_no_um_o_menos_remove_o_item(tela, uow, mesa_12):
    tela._cartao_pendentes.linhas[0].botao_mais.click()
    assert tela._cartao_pendentes.linhas[0].linha.quantidade == 2

    tela._cartao_pendentes.linhas[0].botao_menos.click()
    assert tela._cartao_pendentes.linhas[0].linha.quantidade == 1
    item_id = tela._cartao_pendentes.linhas[0].linha.item_ids[0]

    tela._cartao_pendentes.linhas[0].botao_menos.click()

    uow.session.rollback()
    assert uow.itens.buscar_por_id(item_id) is None
    assert not tela._rolagem_pendentes.isVisibleTo(tela), "sem pendência a tela temporária some"


def test_o_contador_laranja_conta_as_linhas_pendentes(tela, cardapio_do_mockup):
    assert tela._cartao_pendentes.texto_contador == "1"

    tela._lancar_item_do_modal(cardapio_do_mockup["coca"].id, 1, None)

    assert tela._cartao_pendentes.texto_contador == "2"


def test_os_titulos_sao_numerados_como_no_mockup(tela):
    assert tela._cartao_pendentes._cabecalho.titulo.text() == "1. Aguardando envio"
    textos = " ".join(_textos(tela))
    assert "2. Itens enviados" in textos
    assert "ENVIO DAS" not in textos, "os itens enviados não são separados por horário"


def test_os_itens_enviados_sao_uma_lista_so_somada_por_produto(tela, uow, comandas, impressao, mesa_12, cardapio_do_mockup):
    impressao.imprimir_comanda(mesa_12.id)
    comandas.lancar_item(mesa_12.id, cardapio_do_mockup["coca"].id, 1)
    impressao.imprimir_comanda(mesa_12.id)
    tela.atualizar()

    nomes = [(l.linha.nome, l.linha.quantidade) for l in tela._cartao_enviados.linhas]

    assert nomes.count(("Coca-Cola 600ml", 4)) == 1, "dois envios do mesmo produto viram uma linha só"
