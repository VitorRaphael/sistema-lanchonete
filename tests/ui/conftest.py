"""Rede de segurança da camada `ui/` — ver `REMASTERIZACAO-V1.md` §6, Fase 0.

Até esta pasta existir, os 621 testes do projeto cobriam services, repository e
hardware, e **nenhum** instanciava um widget: quase metade do código (~8.000
linhas em `ui/`) não tinha teste nenhum. A Remasterização mexe justamente nessa
metade, então ela precisa de rede antes de qualquer refatoração de tela.

Roda sem servidor gráfico e **sem dependência nova** (nada de `pytest-qt`): o
próprio Qt tem a plataforma `offscreen`, que renderiza num buffer de memória.
Por isso a variável de ambiente é definida aqui em cima, ANTES de qualquer
import de PySide6 — depois que o Qt escolhe a plataforma, não dá mais pra
trocar.
"""

from __future__ import annotations

import gc
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from sistema_lanchonete.services.caixa_service import CaixaService
from sistema_lanchonete.services.cardapio_service import CardapioService
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.pagamento_service import PagamentoService
from sistema_lanchonete.ui.views.caixa_view import CaixaView
from sistema_lanchonete.ui.views.cardapio_view import CardapioView
from sistema_lanchonete.ui.views.configuracoes_view import ConfiguracoesView
from sistema_lanchonete.ui.views.dashboard_mensal_view import DashboardMensalView
from sistema_lanchonete.ui.views.funcionarios_view import FuncionariosView
from sistema_lanchonete.ui.views.historico_caixa_view import HistoricoCaixaView
from sistema_lanchonete.ui.views.impressoras_view import ImpressorasView
from sistema_lanchonete.ui.views.loja_hub_view import LojaHubView
from sistema_lanchonete.ui.views.login_view import LoginView
from sistema_lanchonete.ui.views.mesa_detalhe_view import MesaDetalheView
from sistema_lanchonete.ui.views.mesas_view import MesasView
from sistema_lanchonete.ui.views.relatorios_view import RelatoriosView
from sistema_lanchonete.ui.views.totem_view import TotemView


@pytest.fixture(scope="session")
def qapp():
    """A única `QApplication` do processo de teste.

    Escopo de sessão porque o Qt não aceita duas — e `QApplication.instance()`
    cobre o caso de outro teste já ter criado a dele.
    """
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()


@pytest.fixture(autouse=True)
def _limpar_widgets_ao_fim_do_teste(qapp):
    """Destrói widgets órfãos pelo lado Qt antes do GC cíclico do Python.

    No PySide6 6.12 / shiboken6 sob Python 3.14, deixar top-level `QWidget`
    com ciclos de referência cair no `gc.collect()` sem `deleteLater()` +
    `DeferredDelete` dispara segfault em `QtWidgets.abi3.so` durante
    `_Py_Dealloc`. Limpar aqui isola os testes sem tocar em código de produção.
    """
    yield
    for widget in list(qapp.topLevelWidgets()):
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


@pytest.fixture
def assentar(qapp):
    """Dá ao Qt e ao Python toda chance de liberar o que puder ser liberado.

    Todo teste de vazamento precisa disto antes de contar objetos: sem
    assentar, um `deleteLater()` legítimo ainda estaria pendente na fila e o
    teste acusaria vazamento onde não há. Com isso, o que sobrar sobrou de
    verdade.

    O `sendPostedEvents(DeferredDelete)` explícito não é redundante com o
    `processEvents()`: o Qt segura os eventos de destruição adiada até o laço
    de eventos em que foram agendados terminar, e num teste **não existe** laço
    de eventos rodando — sem o empurrão, `deleteLater()` nunca sairia do papel.
    """

    def _assentar() -> None:
        gc.collect()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qapp.processEvents()
        gc.collect()
        qapp.processEvents()

    return _assentar


@pytest.fixture
def comandas(uow, auth):
    return ComandaService(uow, auth)


@pytest.fixture
def cardapio(uow, auth):
    return CardapioService(uow, auth)


@pytest.fixture
def caixas_service(uow, auth):
    return CaixaService(uow, auth)


@pytest.fixture
def pagamentos(uow, auth, comandas, funcionarios):
    return PagamentoService(uow, auth, comandas, funcionarios)


@pytest.fixture
def impressao(uow, auth):
    return ImpressaoService(uow, auth)


@pytest.fixture
def todas_as_telas(
    qapp, auth, comandas, cardapio, caixas_service, pagamentos, impressao, funcionarios
):
    """Uma instância de cada tela do app, montada com os services reais.

    Devolve dicionário `nome -> widget` para o erro de um teste dizer QUAL tela
    quebrou, em vez de só apontar o índice de um parametrize.

    Mora aqui, e não no arquivo de smoke, porque o teste de vazamento das telas
    precisa exatamente da mesma lista: o que garante que a rede é completa é as
    duas varreduras saírem da mesma fonte. Tela nova entra num lugar só e passa
    a ser coberta pelas duas.
    """
    telas = {
        "Login": LoginView(auth),
        "Mesas": MesasView(comandas),
        "Detalhe da Mesa": MesaDetalheView(comandas, cardapio, impressao, pagamentos),
        "Totem": TotemView(comandas, pagamentos, impressao),
        "Caixa": CaixaView(caixas_service, impressao),
        "Histórico de Caixa": HistoricoCaixaView(caixas_service, auth, impressao, funcionarios),
        "Dashboard Mensal": DashboardMensalView(caixas_service, funcionarios),
        "Relatórios": RelatoriosView(caixas_service, auth, impressao, funcionarios),
        "Cardápio": CardapioView(cardapio),
        "Funcionários": FuncionariosView(funcionarios, pagamentos, auth),
        "Impressoras": ImpressorasView(cardapio, impressao),
        "Configurações": ConfiguracoesView(auth),
        "Central de Loja": LojaHubView(),
    }
    yield telas
    for tela in telas.values():
        tela.deleteLater()
    telas.clear()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
