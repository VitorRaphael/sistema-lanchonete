"""O modal "Fechar mesa" (`PagamentoDialog`), que substituiu a tela cheia do §9.25.

O que esta suíte cobra:

1. **o que o operador vê** — valor total, o que já foi recebido e o valor
   restante, que é o motivo de o modal existir: quem cobra R$ 30,00 de uma conta
   de R$ 60,00 precisa ver "restante R$ 30,00" sem fazer conta;
2. **pagamento parcial** — o modal continua aberto, a comanda segue ABERTA e o
   restante é atualizado; **pagamento que quita** — o modal se aceita e a mesa
   fecha;
3. **troco, formas e consumo interno** — o fluxo de sempre, com a assinatura
   manuscrita no lugar do PIN;
4. **o desenho** — nada espremido, nos dois temas.
"""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

import sistema_lanchonete
from sistema_lanchonete.domain.enums import FormaPagamento, StatusComanda
from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.services.assinatura import ler_assinatura
from sistema_lanchonete.ui.theme.controller import ThemeController
from sistema_lanchonete.ui.widgets.modal_assinatura_manuscrita import ModalAssinaturaManuscrita
from sistema_lanchonete.ui.widgets.pagamento_dialog import PagamentoDialog
from sistema_lanchonete.ui.widgets.pin_pad_dialog import PinPadDialog


@pytest.fixture
def garcom(funcionarios, gerente):
    return funcionarios.criar("Lucas Prado", "Garçom")


@pytest.fixture
def conta(uow, comandas, gerente, caixa_aberto, categoria, garcom):
    """A mesa 12 do mockup, aberta: 2 x R$ 30,00 = R$ 60,00 (o exemplo do Vitor:
    paga 30 de 60 e o modal mostra o restante)."""
    lanche = uow.produtos.salvar(Produto(nome="Artesanal", preco=Decimal("30.00"), categoria_id=categoria.id))
    mesa = uow.mesas.salvar(Mesa(numero=12))
    comanda = comandas.abrir_por_mesa(mesa.id)
    comandas.lancar_item(comanda.id, lanche.id, 2)
    comandas.definir_atendente(comanda.id, garcom.id)
    return comanda


@pytest.fixture
def modal(qapp, pagamentos, conta):
    janela = PagamentoDialog(pagamentos, conta.id)
    yield janela
    janela.deleteLater()


def _textos(widget) -> list[str]:
    return [rotulo.text() for rotulo in widget.findChildren(QLabel)]


def _digitar(modal: PagamentoDialog, valor: str, forma: FormaPagamento = FormaPagamento.PIX) -> None:
    modal._escolher_forma(forma)
    modal._campo_valor.definir_valor(Decimal(valor))


# ---------------------------------------------------------------------------
# 1. O que o operador vê
# ---------------------------------------------------------------------------


def test_o_modal_mostra_valor_total_e_valor_restante(modal):
    assert modal._titulo.text() == "Fechar Mesa 12"
    assert modal._valor_total.text() == "R$ 60,00"
    assert modal._valor_restante.text() == "R$ 60,00"
    assert not modal._linha_recebido.isVisibleTo(modal), "sem pagamento não há 'Já recebido'"
    assert "Valor total" in _textos(modal) and "Valor restante" in _textos(modal)


def test_o_campo_ja_vem_com_o_que_falta_receber(modal):
    assert modal._campo_valor.valor() == Decimal("60.00")


def test_o_modal_da_comanda_de_balcao_nao_fala_em_mesa(qapp, comandas, pagamentos, gerente, caixa_aberto, produto):
    balcao = comandas.abrir_balcao()
    comandas.lancar_item(balcao.id, produto.id, 1)
    janela = PagamentoDialog(pagamentos, balcao.id)

    assert janela._titulo.text() == "Fechar Balcão"
    assert not any("Mesa" in texto for texto in _textos(janela))
    janela.deleteLater()


def test_nao_ha_tela_de_pagamento_nem_taxa_de_servico():
    with pytest.raises(ModuleNotFoundError):
        __import__("sistema_lanchonete.ui.views.pagamento_view")


# ---------------------------------------------------------------------------
# 2. Parcial × quitação
# ---------------------------------------------------------------------------


def test_pagar_30_de_60_mostra_o_valor_restante_e_deixa_o_modal_aberto(uow, modal, conta):
    modal.show()
    _digitar(modal, "30.00")

    modal.processar_pagamento()

    assert modal.isVisible() and not modal.quitada
    assert modal._valor_restante.text() == "R$ 30,00"
    assert modal._linha_recebido.isVisibleTo(modal)
    assert modal._valor_recebido.text() == "R$ 30,00"
    assert modal._valor_total.text() == "R$ 60,00", "o total da conta não muda"
    assert modal._mensagem.text() == "Recebido R$ 30,00. Falta R$ 30,00."
    assert modal._mensagem.property("tom") == "sucesso"
    assert modal._campo_valor.valor() == Decimal("30.00"), "o campo já vem com o que falta"
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(conta.id).status is StatusComanda.ABERTA


def test_depois_do_parcial_o_restante_pode_ser_pago_e_o_modal_se_aceita(uow, modal, conta):
    modal.show()
    _digitar(modal, "30.00")
    modal.processar_pagamento()

    _digitar(modal, "30.00", FormaPagamento.DINHEIRO)
    modal.processar_pagamento()

    assert modal.quitada
    assert modal.result() == PagamentoDialog.DialogCode.Accepted
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(conta.id).status is StatusComanda.FECHADA
    assert len(uow.pagamentos.listar_por_comanda(conta.id)) == 2


def test_pagar_tudo_de_uma_vez_quita_e_aceita(uow, modal, conta):
    _digitar(modal, "60.00")

    modal.processar_pagamento()

    assert modal.quitada
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(conta.id).status is StatusComanda.FECHADA


def test_fechar_o_modal_sem_quitar_deixa_a_comanda_aberta_com_o_parcial(uow, modal, conta):
    modal.show()
    _digitar(modal, "30.00")
    modal.processar_pagamento()

    modal._botao_voltar.click()

    assert not modal.quitada
    uow.session.rollback()
    assert uow.comandas.buscar_por_id(conta.id).status is StatusComanda.ABERTA
    assert sum(p.valor for p in uow.pagamentos.listar_por_comanda(conta.id)) == Decimal("30.00")


def test_o_erro_do_service_aparece_no_modal(uow, modal, conta):
    modal._escolher_forma(FormaPagamento.PIX)
    modal._campo_valor.definir_valor(Decimal("80.00"))  # PIX não gera troco

    modal.processar_pagamento()

    assert "passa do que falta receber" in modal._mensagem.text()
    assert not modal.quitada
    uow.session.rollback()
    assert uow.pagamentos.listar_por_comanda(conta.id) == []


def test_valor_vazio_pede_o_valor(modal):
    modal._campo_valor.clear()

    modal.processar_pagamento()

    assert modal._mensagem.text() == "Informe o valor recebido."


# ---------------------------------------------------------------------------
# 3. Troco, formas e consumo interno
# ---------------------------------------------------------------------------


def test_o_troco_e_ao_vivo_e_so_em_dinheiro(modal):
    modal._escolher_forma(FormaPagamento.DINHEIRO)
    modal._campo_valor.definir_valor(Decimal("100.00"))
    assert modal._valor_troco.text() == "R$ 40,00"

    modal._escolher_forma(FormaPagamento.PIX)
    assert modal._valor_troco.text() == "R$ 0,00"


def test_a_forma_escolhida_acende_e_as_outras_apagam(modal):
    modal._escolher_forma(FormaPagamento.DEBITO)

    acesas = [forma for forma, card in modal._cartoes_forma.items() if card.property("ativa")]
    assert acesas == [FormaPagamento.DEBITO]


def test_dividir_por_so_mostra_o_valor_por_pessoa(modal):
    modal._dividir_por(3)

    assert modal._valor_por_pessoa.text() == "R$ 20,00 por pessoa"
    assert modal._campo_valor.valor() == Decimal("60.00"), "dividir não mexe no valor recebido"


def test_o_consumo_abre_o_seletor_de_funcionario(modal):
    assert not modal._combo_funcionario.isVisibleTo(modal)

    modal._escolher_forma(FormaPagamento.CONSUMO_INTERNO)

    assert modal._combo_funcionario.isVisibleTo(modal)


TRACO_DE_TESTE = (((20, 100), (60, 80), (100, 120), (140, 90)), ((160, 110), (200, 105)))


@contextmanager
def _respondendo_a_assinatura(*, assinar: bool, vistos: list | None = None):
    """Responde ao modal que abrir dentro do bloco: assina e confirma, ou desiste.

    O relógio tem teto (um teste que espera um diálogo que nunca vem TRAVA a
    suíte dentro do `exec()`, a lição do §9.14) e é **sempre parado no fim do
    bloco**. Um cartão de PIN que apareça é anotado e recusado: não pode existir.
    """
    relogio = QTimer()
    voltas = {"n": 0}

    def procurar() -> None:
        voltas["n"] += 1
        aberto = QApplication.activeModalWidget()
        if aberto is not None and vistos is not None:
            vistos.append(type(aberto))
        if isinstance(aberto, ModalAssinaturaManuscrita):
            relogio.stop()
            if not assinar:
                aberto.reject()
                return
            aberto.pad._tracos = [list(traco) for traco in TRACO_DE_TESTE]
            aberto.pad.assinatura_alterada.emit(True)
            aberto.botao_confirmar.click()
        elif isinstance(aberto, PinPadDialog):
            relogio.stop()
            aberto.reject()
        elif voltas["n"] > 200:
            relogio.stop()

    relogio.timeout.connect(procurar)
    relogio.start(0)
    try:
        yield
    finally:
        relogio.stop()
        relogio.deleteLater()


def test_o_consumo_pede_a_assinatura_sem_pin_e_entra_no_saldo(qapp, modal, garcom, pagamentos):
    modal._escolher_forma(FormaPagamento.CONSUMO_INTERNO)
    modal._combo_funcionario.setCurrentIndex(modal._combo_funcionario.findData(garcom.id))

    vistos: list = []
    with _respondendo_a_assinatura(assinar=True, vistos=vistos):
        modal.processar_pagamento()

    assert ModalAssinaturaManuscrita in vistos and PinPadDialog not in vistos
    assert modal.quitada
    assert pagamentos.calcular_saldo_devedor(garcom.id) == Decimal("60.00")
    (sessao,) = pagamentos.sessoes_de_retirada(garcom.id)
    assert ler_assinatura(sessao.traco_json).tracos == TRACO_DE_TESTE


def test_o_consumo_sem_assinatura_nao_registra(uow, modal, garcom, conta):
    modal._escolher_forma(FormaPagamento.CONSUMO_INTERNO)
    modal._combo_funcionario.setCurrentIndex(modal._combo_funcionario.findData(garcom.id))

    with _respondendo_a_assinatura(assinar=False):
        modal.processar_pagamento()

    assert not modal.quitada
    uow.session.rollback()
    assert uow.pagamentos.listar_por_comanda(conta.id) == []
    assert uow.comandas.buscar_por_id(conta.id).status is StatusComanda.ABERTA


def test_receber_nao_mexe_na_gaveta_alem_do_pagamento(uow, modal, conta, caixa_aberto):
    """§9.26: o recebimento não gera movimento de caixa nenhum."""
    _digitar(modal, "60.00", FormaPagamento.DINHEIRO)

    modal.processar_pagamento()

    uow.session.rollback()
    assert uow.movimentos.listar_por_caixa(caixa_aberto.id) == []


# ---------------------------------------------------------------------------
# 4. O desenho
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


def test_nada_do_modal_e_espremido_nem_cortado(qapp, com_fonte_e_tema, modal, assentar):
    """O pior caso: com "Já recebido" visível e a mensagem de parcial no ar."""
    modal.show()
    _digitar(modal, "30.00")
    modal.processar_pagamento()
    qapp.processEvents()

    espremidos = {}
    for peca in modal.findChildren(QLabel) + modal.findChildren(QPushButton):
        if not peca.isVisible():
            continue
        # O "R$" do campo de dinheiro não é posicionado por layout: o próprio
        # `CampoMoeda` mede a fonte e o coloca na margem do texto (§9.20).
        if peca.objectName() == "campoMoedaPrefixo":
            continue
        if isinstance(peca, QLabel) and peca.wordWrap():
            if peca.height() < peca.heightForWidth(peca.width()):
                espremidos[peca.objectName()] = ("altura", peca.height(), peca.heightForWidth(peca.width()))
            continue
        if peca.width() < peca.sizeHint().width():
            espremidos[peca.objectName()] = ("largura", peca.width(), peca.sizeHint().width())
        if peca.height() < peca.sizeHint().height():
            espremidos[peca.objectName()] = ("altura", peca.height(), peca.sizeHint().height())

    modal.close()
    assentar()
    assert not espremidos, f"peças espremidas (eixo, tem, pede): {espremidos}"
    assert modal.sizeHint().height() <= 738, "o modal tem que caber numa tela de 1366x768"
