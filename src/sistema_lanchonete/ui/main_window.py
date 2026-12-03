"""Janela principal: alterna entre a tela de login e o shell autenticado
(sidebar de navegação + página de conteúdo) — porte da SPA de página única
do front-end web (`GESTOR COMERCIAL/.../desktop/index.html` + `js/app.js`,
onde `mostrarTela()` trocava `.tela-ativa` por CSS) para um `QStackedWidget`
duplo: um para login/shell, outro para as páginas dentro do shell.

As views não se conhecem entre si — cada uma só emite sinais (`autenticado`,
`comanda_aberta`, `voltar`, `pagamento_concluido`, `comanda_cancelada`) e é
esta janela quem decide para onde navegar. Isso é o que permite testar cada
view isolada, como os testes manuais desta sessão já fizeram.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from sistema_lanchonete.domain.comanda import Comanda
from sistema_lanchonete.domain.usuario import Usuario
from sistema_lanchonete.services.auth_service import AuthService
from sistema_lanchonete.services.caixa_service import CaixaService
from sistema_lanchonete.services.cardapio_service import CardapioService
from sistema_lanchonete.services.comanda_service import ComandaService
from sistema_lanchonete.services.exceptions import (
    AcessoNegadoError,
    NaoAutorizadoError,
    RecursoNaoEncontradoError,
    RegraDeNegocioError,
)
from sistema_lanchonete.services.funcionario_service import FuncionarioService
from sistema_lanchonete.services.impressao_service import ImpressaoService
from sistema_lanchonete.services.pagamento_service import PagamentoService
from sistema_lanchonete.ui import atalhos
from sistema_lanchonete.ui.ponte_do_servidor import PonteDoServidor
from sistema_lanchonete.ui.rotulo_identidade import IdentidadeDoTurno
from sistema_lanchonete.ui.widgets.molde_com_sombra import FOLGA_PX, MoldeComSombra
from sistema_lanchonete.ui.theme.logo import carregar_logo_scooby
from sistema_lanchonete.ui.views.caixa_view import CaixaView
from sistema_lanchonete.ui.views.cardapio_view import CardapioView
from sistema_lanchonete.ui.views.mesa_detalhe_view import MesaDetalheView
from sistema_lanchonete.ui.views.configuracoes_view import ConfiguracoesView
from sistema_lanchonete.ui.views.funcionarios_view import FuncionariosView
from sistema_lanchonete.ui.views.impressoras_view import ImpressorasView
from sistema_lanchonete.ui.views.loja_hub_view import LojaHubView
from sistema_lanchonete.ui.views.login_view import LoginView
from sistema_lanchonete.ui.views.mesas_view import MesasView
from sistema_lanchonete.ui.views.relatorios_view import RelatoriosView
from sistema_lanchonete.ui.views.totem_view import TotemView
from sistema_lanchonete.ui.widgets.aviso_impressao import AvisoDeImpressao, executar_impressao
from sistema_lanchonete.ui.widgets.pin_pad_dialog import PinPadDialog
from sistema_lanchonete.ui.widgets.modais import executar_modal
from sistema_lanchonete.ui.widgets.painel_pontilhado import PainelPontilhado
from sistema_lanchonete.ui.widgets.estilo import aplicar_propriedade
from sistema_lanchonete.ui.widgets.troca_senha_padrao_dialog import TrocaSenhaPadraoDialog

# Destinos administrativos atrás do PIN de supervisor da Loja (ver
# _abrir_area_loja): só existem como card dentro do hub "Central de Loja"
# (ver LojaHubView), sem atalho próprio na sidebar. O PIN é exigido a cada
# acesso e tranca de novo assim que qualquer um deles é abandonado por fora
# da área da Loja (ex.: clique direto em "Mesas"). "Configurações" entra aqui
# porque é card do hub: abri-la e voltar não pode trancar a Loja (A1-01).
_ROTULOS_LOJA = {"Loja", "Cardápio", "Impressoras", "Funcionários", "Relatórios", "Configurações"}

# Módulos alcançados só a partir de um card da Central de Loja (todo
# `_ROTULOS_LOJA` menos o próprio hub): mostram a barra "← Central de Loja" (ver
# `_montar_barra_voltar_loja`/`_navegar_agora`) porque não têm outro caminho
# de volta visível dentro da própria tela.
_MODULOS_HUB = _ROTULOS_LOJA - {"Loja"}

_ERROS_SERVICE = (RegraDeNegocioError, RecursoNaoEncontradoError, NaoAutorizadoError, AcessoNegadoError)


LARGURA_SIDEBAR_PX = 252


class MainWindow(QMainWindow):
    """Janela única do PDV: login, depois sidebar + páginas."""

    def __init__(
        self,
        auth_service: AuthService,
        comanda_service: ComandaService,
        cardapio_service: CardapioService,
        caixa_service: CaixaService,
        pagamento_service: PagamentoService,
        impressao_service: ImpressaoService,
        funcionario_service: FuncionarioService,
        url_do_servidor: str | Callable[[], str] | None = None,
        ponte_do_servidor: PonteDoServidor | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Gestor Comercial")
        self.resize(1280, 800)
        self.setMinimumSize(1024, 640)

        self._auth = auth_service
        # O endereço do servidor da rede local (V2 Fase 1), ou `None` se ele não
        # subiu. Guardado no `self` porque quem monta as páginas é
        # `_montar_shell`, e só a tela de Configurações precisa dele.
        self._url_do_servidor = url_do_servidor
        self._caixa_service = caixa_service
        self._pagamentos = pagamento_service
        self._impressao = impressao_service
        self._funcionarios = funcionario_service

        self._pilha_raiz = QStackedWidget()
        self.setCentralWidget(self._pilha_raiz)

        self._login_view = LoginView(auth_service)
        self._login_view.autenticado.connect(self._ao_logar)
        self._pilha_raiz.addWidget(self._login_view)

        self._pilha_raiz.addWidget(
            self._montar_shell(comanda_service, cardapio_service, caixa_service, auth_service)
        )
        self._pilha_raiz.setCurrentIndex(0)

        # A fonte única do rótulo de identidade (o nome do turno aberto). As
        # telas que MUDAM o que ele lê avisam; as que o MOSTRAM recebem por
        # `_mostrar_identidade`. Ver `IdentidadeDoTurno`.
        self._identidade = IdentidadeDoTurno(auth_service, caixa_service, self)
        self._identidade.rotulo_mudou.connect(self._mostrar_identidade)
        self._caixa_view.turno_alterado.connect(self._identidade.recalcular)
        self._funcionarios_view.cadastro_alterado.connect(self._identidade.recalcular)

        # O caminho de volta (V2 Fase 2): o pedido lançado no celular do garçom
        # aparece na tela sem ninguém recarregar nada. `None` quando o servidor
        # da rede local não subiu — e aí não há celular para avisar.
        self._comandas = comanda_service
        if ponte_do_servidor is not None:
            ponte_do_servidor.pedido_recebido.connect(self._ao_pedido_do_celular)

    # ------------------------------------------------------------------
    # Montagem do shell autenticado: sidebar + páginas
    # ------------------------------------------------------------------

    def _montar_shell(
        self,
        comanda_service: ComandaService,
        cardapio_service: CardapioService,
        caixa_service: CaixaService,
        auth_service: AuthService,
    ) -> QWidget:
        shell = QWidget()
        layout_shell = QHBoxLayout(shell)
        layout_shell.setContentsMargins(6, 6, 0, 6)
        layout_shell.setSpacing(0)
        # Guardados porque somem quando o operador ENTRA numa mesa (ver
        # `_mostrar_pagina`): dentro da comanda só existe a comanda.
        self._sidebar = MoldeComSombra(self._montar_sidebar(), raio=18)
        self._sidebar.setFixedWidth(LARGURA_SIDEBAR_PX + 2 * FOLGA_PX)
        layout_shell.addWidget(self._sidebar)

        coluna_direita = QVBoxLayout()
        coluna_direita.setContentsMargins(10, 8, 10, 8)
        self._barra_usuario = QWidget()
        layout_barra = self._montar_barra_usuario()
        layout_barra.setContentsMargins(0, 0, 0, 0)
        self._barra_usuario.setLayout(layout_barra)
        coluna_direita.addWidget(self._barra_usuario)
        coluna_direita.addWidget(self._montar_barra_voltar_loja())

        self._mesas_view = MesasView(comanda_service)
        self._mesas_view.comanda_aberta.connect(self._abrir_comanda)
        self._mesas_view.totem_aberto.connect(self._abrir_totem)

        # A fila dos pedidos do totem (2026-12-01): tela cheia, como a da mesa.
        # Ela mesma cobra e imprime; a janela só leva até ela e traz de volta.
        self._totem_view = TotemView(comanda_service, self._pagamentos, self._impressao)
        self._totem_view.voltar.connect(self._voltar_para_mesas)

        self._mesa_detalhe_view = MesaDetalheView(
            comanda_service, cardapio_service, self._impressao, self._pagamentos
        )
        self._mesa_detalhe_view.voltar.connect(self._voltar_para_mesas)
        self._mesa_detalhe_view.comanda_cancelada.connect(self._ao_comanda_cancelada)
        # O recebimento é um modal pequeno aberto pela própria comanda ("Fechar
        # mesa"): quando a conta é quitada ele avisa aqui, e o shell imprime o
        # recibo e volta para Mesas.
        self._mesa_detalhe_view.pagamento_concluido.connect(self._ao_pagamento_concluido)

        self._caixa_view = CaixaView(caixa_service, self._impressao)
        self._cardapio_view = CardapioView(cardapio_service)
        self._funcionarios_view = FuncionariosView(
            self._funcionarios, self._pagamentos, auth_service
        )
        self._impressoras_view = ImpressorasView(cardapio_service, self._impressao)
        self._relatorios_view = RelatoriosView(
            caixa_service, auth_service, self._impressao, self._funcionarios
        )
        self._configuracoes_view = ConfiguracoesView(auth_service, self._url_do_servidor)

        self._loja_hub_view = LojaHubView()
        self._loja_hub_view.destino_selecionado.connect(self._navegar_agora)
        self._loja_desbloqueada = False
        # Mesmo raciocínio da Loja (ver _abrir_area_loja): a tela de Caixa expõe a
        # gaveta, movimentos e histórico de fechamentos, então também fica
        # atrás de PIN — só que de um gerente de verdade, não do código de
        # supervisor fixo da Loja (ver `PinPadDialog.para_caixa`).
        self._caixa_desbloqueada = False

        self._paginas = QStackedWidget()
        for pagina in (
            self._mesas_view,
            self._mesa_detalhe_view,
            self._totem_view,
            self._caixa_view,
            self._cardapio_view,
            self._funcionarios_view,
            self._impressoras_view,
            self._relatorios_view,
            self._configuracoes_view,
            self._loja_hub_view,
        ):
            self._paginas.addWidget(pagina)
        coluna_direita.addWidget(self._paginas)

        layout_shell.addLayout(coluna_direita)

        # Esc = "Voltar" em qualquer tela do shell (`_voltar_pelo_teclado`).
        # O pai é o shell: na tela de login (outra página da pilha raiz) ele
        # está escondido, e o Esc não faz nada lá.
        atalhos.ligar(shell, atalhos.VOLTAR, self._voltar_pelo_teclado)
        return shell

    def _montar_sidebar(self) -> QWidget:
        sidebar = PainelPontilhado()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(LARGURA_SIDEBAR_PX)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 26, 16, 24)
        layout.setSpacing(6)

        cabecalho_marca = QWidget()
        cabecalho_marca.setObjectName("sidebarCabecalho")
        layout_marca = QHBoxLayout(cabecalho_marca)
        layout_marca.setContentsMargins(4, 0, 4, 0)
        layout_marca.setSpacing(10)

        pixmap_logo = carregar_logo_scooby(54)
        if pixmap_logo is not None:
            logo_label = QLabel()
            logo_label.setObjectName("sidebarLogo")
            logo_label.setPixmap(pixmap_logo)
            logo_label.setFixedSize(54, 54)
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout_marca.addWidget(logo_label, 0, Qt.AlignmentFlag.AlignVCenter)

        textos_marca = QVBoxLayout()
        textos_marca.setContentsMargins(0, 0, 0, 0)
        textos_marca.setSpacing(1)
        selo = QLabel("SCOOBY LANCHES")
        selo.setObjectName("sidebarSelo")
        textos_marca.addWidget(selo)
        marca = QLabel("Ponto de Venda")
        marca.setObjectName("sidebarMarca")
        textos_marca.addWidget(marca)
        layout_marca.addLayout(textos_marca, 1)

        layout.addWidget(cabecalho_marca)
        layout.addSpacing(28)

        # Cada destino recarrega a própria página antes de mostrá-la, para
        # nunca exibir dado velho de quando o app ainda estava no login.
        self._destinos_nav = {
            "Mesas": lambda: (self._mesas_view, self._mesas_view.carregar_mesas),
            "Caixa": lambda: (self._caixa_view, self._caixa_view.atualizar),
            # "Histórico de Fechamentos" foi tirado do menu de propósito: é
            # estrutura interna de auditoria, não deve aparecer navegável no
            # dia a dia (funcionário mal-intencionado ajustando comportamento
            # ao saber que existe é o cenário que essa tela existe pra pegar).
            # Os dados de fechamento continuam sendo gravados normalmente —
            # só não tem UI pra consultar por enquanto. Ver HistoricoCaixaView.
            "Loja": lambda: (self._loja_hub_view, lambda: None),
            "Cardápio": lambda: (self._cardapio_view, self._cardapio_view.atualizar),
            "Funcionários": lambda: (self._funcionarios_view, self._funcionarios_view.atualizar),
            "Impressoras": lambda: (self._impressoras_view, self._impressoras_view.atualizar),
            "Relatórios": lambda: (self._relatorios_view, self._relatorios_view.atualizar),
            "Configurações": lambda: (self._configuracoes_view, lambda: None),
        }
        self._botoes_nav: dict[str, QPushButton] = {}

        layout.addWidget(self._montar_rotulo_grupo("OPERAÇÃO"))
        layout.addSpacing(4)
        for rotulo in ("Mesas", "Caixa"):
            botao = QPushButton(rotulo)
            botao.setProperty("variante", "nav")
            if rotulo == "Caixa":
                # Caixa exige PIN de gerente a cada acesso (ver _abrir_caixa),
                # então não passa pelo _navegar genérico como Mesas.
                botao.clicked.connect(self._abrir_caixa)
                atalhos.atalho_no_botao(botao, atalhos.CAIXA, "Abre o Caixa (pede o PIN de gerente).")
            else:
                botao.clicked.connect(lambda _checked=False, r=rotulo: self._navegar(r))
                atalhos.atalho_no_botao(botao, atalhos.MESAS, "Volta para a grade de mesas.")
            layout.addWidget(botao)
            self._botoes_nav[rotulo] = botao

        layout.addStretch()

        # Cardápio, Funcionários, Impressoras, Relatórios e
        # Configurações vivem só como cards dentro da Central de Loja (ver
        # `LojaHubView`) -- não duplicam entrada aqui na sidebar. Um único
        # atalho, atrás do PIN de supervisor (ver PinPadDialog.para_loja/
        # _abrir_area_loja), no rodapé, logo acima do "Sair".
        botao_loja = QPushButton("Central de Loja")
        botao_loja.setProperty("variante", "nav")
        botao_loja.clicked.connect(lambda _checked=False: self._abrir_area_loja("Loja"))
        atalhos.atalho_no_botao(
            botao_loja, atalhos.CENTRAL_DE_LOJA, "Abre a Central de Loja (pede o PIN de supervisor)."
        )
        layout.addWidget(botao_loja)
        self._botoes_nav["Loja"] = botao_loja
        layout.addSpacing(8)

        divisor = QFrame()
        divisor.setObjectName("sidebarDivisor")
        layout.addWidget(divisor)
        layout.addSpacing(8)

        botao_sair = QPushButton("Sair")
        botao_sair.setObjectName("sidebarSair")
        botao_sair.setCursor(Qt.CursorShape.PointingHandCursor)
        botao_sair.clicked.connect(self._deslogar)
        layout.addWidget(botao_sair)

        return sidebar

    def _montar_rotulo_grupo(self, texto: str) -> QLabel:
        rotulo = QLabel(texto)
        rotulo.setObjectName("sidebarGrupoRotulo")
        return rotulo

    def _montar_barra_usuario(self) -> QHBoxLayout:
        barra = QHBoxLayout()
        self._label_usuario = QLabel("")
        self._label_usuario.setProperty("variante", "fraco")
        # O nome do turno já está no cabeçalho de cada tela (a "pílula" da
        # Central de Loja, o subtítulo de Mesas): a linha solta aqui em cima só
        # repetia. O texto continua sendo escrito, e o teste de identidade o lê.
        self._label_usuario.setVisible(False)
        barra.addWidget(self._label_usuario)
        barra.addStretch()

        # Barra de status do shell. O recibo do cliente sai depois que a comanda
        # fecha, e nesse instante a tela já voltou para Mesas — sem um lugar fixo
        # aqui em cima, o operador nunca saberia se o cupom saiu ou não.
        self._aviso_impressao = AvisoDeImpressao()
        barra.addWidget(self._aviso_impressao)
        return barra

    def _montar_barra_voltar_loja(self) -> QWidget:
        """Único caminho de volta visível dentro de um módulo administrativo
        (Cardápio, Funcionários, Impressoras, Relatórios,
        Configurações): sem isto, sair de um desses exigia lembrar que o
        próprio botão "Central de Loja" da sidebar também serve pra voltar.
        Fica oculta fora desses módulos (ver `_navegar_agora`)."""
        self._barra_voltar_loja = QWidget()
        layout = QHBoxLayout(self._barra_voltar_loja)
        layout.setContentsMargins(0, 0, 0, 12)
        botao = QPushButton("← Central de Loja")
        botao.setProperty("variante", "voltar-pdv")
        botao.setCursor(Qt.CursorShape.PointingHandCursor)
        # Direto pra `_navegar_agora`, sem passar por `_abrir_area_loja`: o
        # PIN já foi pedido pra entrar nesta área (ver sidebar/hub) -- pedir
        # de novo só pra voltar um nível, dentro da mesma área já
        # desbloqueada, não faz sentido nenhum pro usuário.
        botao.clicked.connect(lambda: self._navegar_agora("Loja"))
        botao.setToolTip(atalhos.dica("Volta para a Central de Loja.", atalhos.VOLTAR))
        layout.addWidget(botao)
        layout.addStretch()
        self._barra_voltar_loja.setVisible(False)
        return self._barra_voltar_loja

    # ------------------------------------------------------------------
    # Navegação dentro do shell
    # ------------------------------------------------------------------

    def _navegar(self, rotulo: str) -> None:
        # A sidebar troca de página direto, sem passar pelo botão "← Mesas"
        # da comanda — sem este desvio, o guard de itens pendentes (§
        # MesaDetalheView.tentar_sair) nunca disparava para quem saía por aqui.
        if self._paginas.currentWidget() is self._mesa_detalhe_view:
            self._mesa_detalhe_view.tentar_sair(lambda: self._navegar_agora(rotulo))
            return
        self._navegar_agora(rotulo)

    def _voltar_pelo_teclado(self) -> None:
        """Esc: um passo para trás, de onde quer que se esteja.

        * Mesas — limpa a busca de mesa pelo teclado (ali não há para onde
          voltar);
        * comanda — o mesmo "← Mesas" do botão, com o aviso de itens pendentes;
        * Totem — volta para Mesas;
        * módulo da Central de Loja (Cardápio, Impressoras…) — volta para a
          Central, sem pedir o PIN de novo (o mesmo "← Central de Loja");
        * Central de Loja e Caixa — volta para Mesas (e as duas trancam, como
          em qualquer saída delas).
        """
        pagina = self._paginas.currentWidget()
        if pagina is self._mesas_view:
            self._mesas_view.limpar_busca()
        elif pagina is self._mesa_detalhe_view:
            self._mesa_detalhe_view.voltar_pelo_teclado()
        elif pagina is self._totem_view:
            self._voltar_para_mesas()
        elif pagina is self._loja_hub_view or pagina is self._caixa_view:
            self._navegar("Mesas")
        else:
            self._navegar_agora("Loja")

    def _abrir_area_loja(self, rotulo: str) -> None:
        """Ponto de entrada comum para o botão "Central de Loja" da sidebar
        e para cada card do hub (ver `_ROTULOS_LOJA`) -- todos atrás do
        mesmo PIN de supervisor, exigido a cada acesso."""
        if self._paginas.currentWidget() is self._mesa_detalhe_view:
            self._mesa_detalhe_view.tentar_sair(lambda: self._abrir_area_loja(rotulo))
            return
        if not self._loja_desbloqueada:
            # Reautenticação a cada acesso, não só na primeira vez: um PIN
            # digitado há uma hora não prova quem está com o mouse na mão
            # agora, e a área guarda faturamento/diferença de caixa do mês.
            modal = PinPadDialog.para_loja(self._auth, self)
            if executar_modal(modal) != QDialog.DialogCode.Accepted:
                return
            self._loja_desbloqueada = True
        self._navegar_agora(rotulo)

    def _trancar_loja(self) -> None:
        self._loja_desbloqueada = False

    def _abrir_caixa(self) -> None:
        if self._paginas.currentWidget() is self._mesa_detalhe_view:
            self._mesa_detalhe_view.tentar_sair(self._abrir_caixa)
            return
        if not self._caixa_desbloqueada:
            # Reautenticação a cada acesso, mesmo raciocínio da Loja (ver
            # _abrir_area_loja): gaveta e histórico de fechamentos são dados
            # sensíveis, e um PIN digitado há uma hora não prova quem está
            # com o mouse na mão agora.
            modal = PinPadDialog.para_caixa(self._auth, self)
            if executar_modal(modal) != QDialog.DialogCode.Accepted:
                return
            self._caixa_desbloqueada = True
        self._navegar_agora("Caixa")

    def _trancar_caixa(self) -> None:
        self._caixa_desbloqueada = False

    def _navegar_agora(self, rotulo: str) -> None:
        pagina, recarregar = self._destinos_nav[rotulo]()
        recarregar()
        self._mostrar_pagina(pagina)
        self._barra_voltar_loja.setVisible(rotulo in _MODULOS_HUB)
        # Sair de um dos módulos administrativos sem passar pelo "← Voltar
        # ao PDV" do hub (ex.: clicando direto em "Mesas" na sidebar) também
        # tranca a Loja — o PIN nunca deve valer para a próxima entrada.
        if rotulo in _ROTULOS_LOJA:
            # Só "Central de Loja" tem botão próprio na sidebar (ver
            # _montar_sidebar) -- os demais módulos da área só existem como
            # card dentro do hub, então qualquer um deles mantém o mesmo
            # botão "Central de Loja" aceso.
            self._marcar_nav_ativo("Loja")
        else:
            self._trancar_loja()
            # Mesma lógica pro Caixa: só continua destravado enquanto o
            # próprio Caixa está na tela. Sair pra Mesas (ou qualquer outro
            # destino) exige o PIN de novo na próxima entrada.
            if rotulo != "Caixa":
                self._trancar_caixa()
            self._marcar_nav_ativo(rotulo)

    def _mostrar_pagina(self, pagina: QWidget) -> None:
        # "Entrar" na mesa: a comanda ocupa a janela inteira, sem o menu da
        # esquerda nem a barra de usuário. A saída é o "← Mesas" dela.
        # A tela do Totem segue o mesmo desenho.
        dentro_da_mesa = pagina is self._mesa_detalhe_view or pagina is self._totem_view
        self._sidebar.setVisible(not dentro_da_mesa)
        self._barra_usuario.setVisible(not dentro_da_mesa)
        self._paginas.setCurrentWidget(pagina)

    def _marcar_nav_ativo(self, rotulo: str | None) -> None:
        for nome, botao in self._botoes_nav.items():
            aplicar_propriedade(botao, "ativo", "true" if nome == rotulo else "false")

    def _abrir_comanda(self, comanda: Comanda) -> None:
        self._mesa_detalhe_view.carregar_comanda(comanda)
        self._mostrar_pagina(self._mesa_detalhe_view)
        # Comanda é uma tela de detalhe, alcançada a partir de Mesas — não
        # tem item próprio na sidebar, então nenhum botão de nav fica aceso.
        self._marcar_nav_ativo(None)

    def _abrir_totem(self) -> None:
        self._totem_view.ao_entrar()
        self._mostrar_pagina(self._totem_view)
        self._marcar_nav_ativo(None)

    def _voltar_para_mesas(self) -> None:
        self._navegar("Mesas")

    def _ao_pedido_do_celular(self, comanda_id: int) -> None:
        """Chegou pedido pelo app do atendente: a tela aberta se atualiza sozinha.

        Já roda na thread do Qt: o sinal vem da `PonteDoServidor`, que
        enfileira a entrega e junta rajada (ver o cabeçalho dela).

        Só a página **visível** recarrega. As outras não precisam: toda
        navegação da sidebar já recarrega a tela de destino, então marcar
        pendência aqui seria uma segunda verdade sobre a mesma recarga.

        Quando a Session do PDV não pode ser renovada (o operador está no meio
        de um gesto com gravação pendente), nada é feito: recarregar leria os
        dados velhos e daria a impressão de que o pedido do celular sumiu, que
        é pior do que a tela simplesmente não mexer. Ver `renovar_leitura`.
        """
        if not self._comandas.uow.renovar_leitura():
            return

        pagina = self._paginas.currentWidget()
        if pagina is self._mesas_view:
            self._mesas_view.carregar_mesas()
        elif pagina is self._totem_view:
            # Pedido novo do totem entra na fila sem ninguém recarregar nada.
            self._totem_view.carregar()
        elif pagina is self._mesa_detalhe_view and (
            self._mesa_detalhe_view.comanda_id == comanda_id
        ):
            # Só a comanda que mudou. Recarregar a tela de detalhe de OUTRA
            # mesa por causa de um pedido que não é dela tiraria a seleção e o
            # rolamento de quem está trabalhando nela.
            self._mesa_detalhe_view.atualizar()

    def _ao_comanda_cancelada(self, _comanda_id: int) -> None:
        # Comanda cancelada não tem mais nada a mostrar nesta tela — e a
        # mesa que ela ocupava acabou de ser liberada (ComandaService.cancelar
        # libera a mesa antes de emitir o sinal), então a grade de Mesas
        # precisa recarregar para refletir isso.
        self._voltar_para_mesas()

    def _ao_pagamento_concluido(self, comanda_id: int) -> None:
        """Conta quitada: o comprovante sai, a mesa some do salão e a grade recarrega.

        A impressão é obrigatória. Ela sai daqui, e não do `PagamentoDialog`,
        porque o aviso do shell é o que continua visível depois de voltar para
        Mesas.
        """
        self._imprimir_recibo(comanda_id)
        self._voltar_para_mesas()

    def _imprimir_recibo(self, comanda_id: int) -> None:
        """Recibo do cliente, disparado assim que o pagamento fecha a comanda.

        Roda depois de `PagamentoService.registrar` ter feito commit: o dinheiro
        já entrou. Por isso nada aqui pode escapar como exceção — nem falha de
        impressora (que volta em `ResultadoImpressao`) nem erro de negócio.
        """
        try:
            resultados = executar_impressao(lambda: self._impressao.imprimir_ao_quitar(comanda_id))
        except _ERROS_SERVICE as erro:
            self._aviso_impressao.mostrar_falha(f"Recibo não impresso: {erro}")
            return
        if len(resultados) == 1:
            self._aviso_impressao.mostrar_um(resultados[0], contexto="Recibo do cliente")
        else:
            self._aviso_impressao.mostrar(resultados)

    # ------------------------------------------------------------------
    # Sessão
    # ------------------------------------------------------------------

    def _mostrar_identidade(self, rotulo: str) -> None:
        """Escreve o rótulo de identidade em TODO lugar que o mostra.

        Chamado só por `IdentidadeDoTurno.rotulo_mudou`. Antes o rótulo era
        recalculado a cada navegação, e o que mudava sem navegação — o turno
        abrindo ou fechando na própria tela de Caixa, o operador renomeado em
        Funcionários — ficava com o nome velho no cabeçalho até o próximo
        clique na sidebar. Consumidor novo entra AQUI, não num segundo cálculo.
        """
        self._label_usuario.setText(rotulo)
        self._mesas_view.definir_identidade(rotulo)
        maiusculo = rotulo.upper()
        self._loja_hub_view.definir_usuario(maiusculo)
        self._impressoras_view.definir_usuario(maiusculo)
        self._relatorios_view.definir_usuario(maiusculo)
        self._funcionarios_view.definir_usuario(maiusculo)

    def _ao_logar(self, usuario: Usuario) -> None:
        # Só na loja: no PVD teste as senhas de fábrica valem (ver
        # `LojaConfigService.exige_troca_de_senha_de_fabrica`).
        if self._auth.loja_config.exige_troca_de_senha_de_fabrica():
            dialogo = TrocaSenhaPadraoDialog(self._auth.loja_config, self)
            executar_modal(dialogo)
            self._configuracoes_view._atualizar_secao_senhas()
            if self._auth.loja_config.exige_troca_de_senha_de_fabrica():
                self._auth.logout()
                self._pilha_raiz.setCurrentIndex(0)
                return
        self._identidade.recalcular()
        # Sessão nova: Loja e Caixa não herdam o desbloqueio de quem usou antes.
        self._trancar_loja()
        self._trancar_caixa()
        # Aviso de impressão é da sessão anterior; quem entra agora não tem o que
        # fazer com o cupom de outro turno.
        self._aviso_impressao.limpar()
        self._pilha_raiz.setCurrentIndex(1)
        self._navegar("Mesas")

    def _deslogar(self) -> None:
        if self._paginas.currentWidget() is self._mesa_detalhe_view:
            self._mesa_detalhe_view.tentar_sair(self._deslogar_agora)
            return
        self._deslogar_agora()

    def _deslogar_agora(self) -> None:
        self._trancar_loja()
        self._auth.logout()
        # Sem sessão o rótulo é vazio: o nome de quem saiu não fica esperando
        # nos cabeçalhos pelo próximo operador.
        self._identidade.recalcular()
        self._pilha_raiz.setCurrentIndex(0)
