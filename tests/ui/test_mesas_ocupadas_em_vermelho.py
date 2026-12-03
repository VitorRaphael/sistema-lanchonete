"""Mesa ocupada é vermelha — e só a mesa ocupada. Ver §9.5.

Até 2026-09-08 a mesa em atendimento era ciano, tratada como "estado normal,
nada a ver aqui". No balcão ela é o contrário disso: é onde está o dinheiro em
aberto do salão, e é o que o pai do Vitor precisa achar de relance numa grade
de sessenta mesas. Virou Vermelho Ferrari (`#DC2626`), o mesmo nos dois temas.

Uma troca de cor não costuma merecer teste. Esta merece por dois motivos que
não são estéticos:

1. **A cor tinha carona.** `mesa_ocupada_borda` era o ciano de três seletores
   que nada têm a ver com mesa — o badge de despesa do Caixa e o link de
   pendências das Impressoras pegavam a cor emprestada. Sem a varredura daqui,
   pintar a mesa de vermelho pintaria de vermelho a despesa do caixa também, e
   ninguém veria até alguém abrir aquela tela.

2. **O fundo tingido mostrou um corte que já existia.** Com o corpo do card na
   cor da superfície, ninguém via que o card ocupado media 110px de conteúdo e
   era desenhado com 96: as duas últimas linhas — o valor em aberto e o nome de
   quem atende — saíam cortadas ao meio pela borda. É o mesmo defeito do §9.1
   ("layout que não corta, espreme"), e cai justamente sobre o dado que a cor
   nova existe para destacar.
"""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import pytest
from PySide6.QtGui import QFontDatabase, QPalette
from PySide6.QtWidgets import QLabel, QWidget

import sistema_lanchonete
from sistema_lanchonete.domain.mesa import Mesa
from sistema_lanchonete.ui.theme import tokens
from sistema_lanchonete.ui.theme.controller import ThemeController
from sistema_lanchonete.ui.theme.qss_app import construir_qss_app
from sistema_lanchonete.ui.views.mesas_view import MesasView, _CartaoMesa

VERMELHO_FERRARI = "#DC2626"
# O ciano e o âmbar que a mesa ocupada usava antes, um por tema. Estão aqui
# escritos à mão de propósito: é o que NÃO pode voltar.
CORES_ANTIGAS = ("#22d3ee", "#f59e0b")
SENTINELA = "#010203"

PALETAS = {"escuro": tokens.TEMA_ESCURO, "claro": tokens.TEMA_CLARO}


@pytest.fixture
def tema(qapp):
    """Controlador com o QSS global aplicado, e o tema escuro de volta no fim."""
    controlador = ThemeController.instancia()
    controlador.aplicar_inicial()
    try:
        yield controlador
    finally:
        controlador.alternar_para(False)


# Mesas suficientes para a grade PASSAR da altura do container e o layout
# precisar decidir o que fazer com a sobra. Com uma mesa só, o card ganha toda
# a folga do painel e o corte não acontece — o teste passaria verde sem ter
# olhado o defeito, que é justamente o que o §9.2 manda conferir. O food truck
# tem sessenta; vinte e quatro (cinco fileiras na largura usada aqui, que é a
# largura que decide as colunas desde o §9.24) já é mais que o dobro do que
# cabe na altura usada aqui.
MESAS_DO_SALAO = 24
ALTURA_DO_PAINEL_PX = 420


@pytest.fixture
def com_metrica_de_texto(qapp):
    """Dá ao Qt uma fonte de verdade antes de a tela ser montada.

    A plataforma `offscreen` sobe com o banco de fontes **vazio**, e sem fonte
    todo texto mede quase nada: um defeito de ALTURA de conteúdo simplesmente
    não acontece aqui, e um teste que o cobrasse passaria verde sem ter olhado
    (o card ocupado mede 93px sem fonte contra 110px com). É o mesmo motivo por
    que `tools/comparar_telas.py` carrega fontes na mão.

    A fonte é a que o **próprio app** registra no boot (`main._registrar_fonte_
    marca`) e que vive no repositório — não uma do sistema, que existiria só
    nesta máquina. Sai do banco no fim para não mudar a medida dos testes
    seguintes.
    """
    caminho = Path(sistema_lanchonete.__file__).resolve().parents[2] / "resources" / "fonts" / "ArchivoBlack-Regular.ttf"
    if not caminho.exists():  # pragma: no cover - só num checkout incompleto
        pytest.skip(f"fonte da marca ausente em {caminho}")
    identificador = QFontDatabase.addApplicationFont(str(caminho))
    assert identificador != -1, "o Qt recusou a fonte da marca"
    try:
        yield
    finally:
        QFontDatabase.removeApplicationFont(identificador)


@pytest.fixture
def salao(qapp, com_metrica_de_texto, comandas, gerente, produto, caixa_aberto, uow):
    """A tela de Mesas com uma mesa ocupada de verdade — comanda aberta e item
    lançado, para o card ter as quatro linhas (número, tag, valor, atendente)."""
    mesas = [uow.mesas.salvar(Mesa(numero=numero)) for numero in range(1, MESAS_DO_SALAO + 1)]
    comanda = comandas.abrir_por_mesa(mesas[0].id)
    comandas.lancar_item(comanda.id, produto.id, 2)
    view = MesasView(comandas)
    view.resize(1030, ALTURA_DO_PAINEL_PX)
    view.show()
    view.carregar_mesas()
    # Várias voltas: a grade mora numa `QScrollArea`, e a área só decide entre
    # esticar o conteúdo e mostrar a barra de rolagem depois de o layout de
    # dentro se acomodar. Com uma volta só, a medida sai de um estado
    # intermediário — e é dela que sairia um teste que acusa aperto onde não há.
    for _ in range(10):
        qapp.processEvents()
    return view


def _cor(widget: QWidget) -> str:
    """A cor com que o widget vai desenhar o texto, depois do QSS aplicado."""
    return widget.palette().color(QPalette.ColorRole.WindowText).name()


def _por_nome(raiz: QWidget, nome: str) -> QLabel:
    achados = [w for w in raiz.findChildren(QLabel) if w.objectName() == nome]
    assert achados, f"nenhum QLabel #{nome} na tela"
    return achados[0]


def _cartao_ocupado(view: MesasView) -> _CartaoMesa:
    ocupados = [c for c in view.findChildren(_CartaoMesa) if c.property("ocupada") == "true"]
    assert ocupados, "o teste precisa de uma mesa ocupada na grade para valer"
    return ocupados[0]


def _regras(qss: str) -> list[tuple[str, str]]:
    """(seletor, corpo) de cada regra do QSS já interpolado."""
    sem_comentarios = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    regras = []
    for bloco in sem_comentarios.split("}"):
        cabeca, chave, corpo = bloco.partition("{")
        if chave:
            regras.append((" ".join(cabeca.split()), corpo))
    return regras


def _seletores_que_leem(chave: str) -> list[str]:
    """Quais regras do QSS consomem um token — descoberto trocando o valor dele
    por uma sentinela e procurando a sentinela no resultado.

    Mais confiável que ler o template de `qss_app.py` com expressão regular: o
    que se quer saber é o que o QSS **montado** faz, e é exatamente isso que a
    sentinela responde.
    """
    paleta = dict(tokens.TEMA_ESCURO)
    paleta[chave] = SENTINELA
    return [seletor for seletor, corpo in _regras(construir_qss_app(paleta)) if SENTINELA in corpo]


# ---------------------------------------------------------------------------
# A cor
# ---------------------------------------------------------------------------


# O tema claro teve a mesa ocupada laranja Scooby (2026-11-24); voltou ao
# vermelho em 2026-11-26, a pedido do Vitor. Os dois temas pintam de vermelho.
LARANJA_SCOOBY = "#EA7E1E"


def test_a_mesa_ocupada_escura_segue_no_vermelho_ferrari():
    assert PALETAS["escuro"]["mesa_ocupada_borda"] == VERMELHO_FERRARI


def test_o_tema_claro_pinta_ocupada_de_vermelho():
    claro = PALETAS["claro"]
    assert claro["mesa_ocupada_borda"] == VERMELHO_FERRARI
    assert LARANJA_SCOOBY.lower() not in {
        valor.lower() for chave, valor in claro.items() if chave.startswith("mesa_ocupada_")
    }


@pytest.mark.parametrize("nome", sorted(PALETAS))
def test_a_mesa_nao_tem_mais_o_estado_fechando_na_paleta(nome):
    assert not [chave for chave in PALETAS[nome] if chave.startswith("mesa_fechando_")]


@pytest.mark.parametrize("nome", sorted(PALETAS))
def test_nenhum_token_de_mesa_ocupada_guarda_a_cor_antiga(nome):
    paleta = PALETAS[nome]
    antigas = {
        chave: valor
        for chave, valor in paleta.items()
        if chave.startswith("mesa_ocupada_") and valor.lower() in CORES_ANTIGAS
    }
    assert antigas == {}, f"tema {nome} ainda tem o ciano/âmbar de antes: {antigas}"


# ---------------------------------------------------------------------------
# A propagação nas telas
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("claro", [False, True], ids=["escuro", "claro"])
def test_o_card_da_mesa_ocupada_pinta_numero_e_tag(qapp, tema, salao, claro):
    """O número da mesa deixa de usar `texto` e passa a usar a cor própria do
    card ocupado — sem isso, no tema claro ele sairia quase preto sobre o
    pastel. O valor em aberto NÃO aparece mais no card (decisão do Vitor): a
    grade só diz quem está livre e quem está ocupado."""
    tema.alternar_para(claro)
    qapp.processEvents()
    paleta = tema.tokens_atuais
    cartao = _cartao_ocupado(salao)

    assert _cor(_por_nome(cartao, "mesaCartaoNumero")) == paleta["mesa_ocupada_texto"].lower()
    assert _cor(_por_nome(cartao, "mesaCartaoTag")) == paleta["mesa_ocupada_tag"].lower()


def test_a_grade_nao_tem_mais_filtro_nem_cartao_fechando(qapp, salao):
    assert "fechando" not in salao._botoes_filtro
    assert not hasattr(salao, "_mini_stats")


# ---------------------------------------------------------------------------
# A carona — o que NÃO podia virar vermelho junto
# ---------------------------------------------------------------------------


def test_a_cor_da_mesa_ocupada_so_e_lida_por_seletor_de_mesa():
    """A varredura que separa "a cor da mesa ocupada" de "aquele ciano ali".

    O badge de despesa do Caixa e o link de pendências das Impressoras liam
    `mesa_ocupada_borda` porque queriam o ciano, não porque falam de mesa. Hoje
    leem `ciano_metrica`. Se alguém recolar o empréstimo, a próxima mudança de
    cor de mesa arrasta junto uma tela que não tem nada com isso — e é este
    teste que reprova antes.
    """
    fora_do_assunto = [
        seletor
        for seletor in _seletores_que_leem("mesa_ocupada_borda")
        if not re.search(r"mesa|ocupada", seletor, re.IGNORECASE)
    ]

    assert fora_do_assunto == [], (
        "seletores que não falam de mesa lendo a cor da mesa ocupada:\n  "
        + "\n  ".join(fora_do_assunto)
    )


def test_o_badge_de_despesa_e_o_link_de_pendencias_continuam_cianos():
    """O outro lado do teste acima, nomeando os dois que tinham a carona: eles
    não podem ter ficado sem cor nenhuma no caminho."""
    cianos = _seletores_que_leem("ciano_metrica")

    assert any("despesa" in seletor for seletor in cianos), cianos
    assert any("impressorasPendentesLink" in seletor for seletor in cianos), cianos


# ---------------------------------------------------------------------------
# O corte que o fundo tingido revelou
# ---------------------------------------------------------------------------


def test_nenhum_card_de_mesa_e_desenhado_menor_que_o_proprio_conteudo(qapp, salao):
    """O invariável, e não o número: o card ocupado tem quatro linhas contra as
    duas da mesa livre, e enquanto o piso de altura era 96px ele era desenhado
    com 96 medindo 110 — o valor em aberto saía cortado ao meio.

    Medir contra `sizeHint()` em vez de contra `ALTURA_PX` é o que faz este
    teste continuar valendo se a fonte do sistema ou um `font-size` do QSS
    mudar: quem avisa passa a ser a suíte, e não o balcão.
    """
    apertados = [
        f"mesa {c.findChildren(QLabel)[0].text()}: {c.height()}px < {c.sizeHint().height()}px"
        for c in salao.findChildren(_CartaoMesa)
        if c.height() < c.sizeHint().height()
    ]

    assert apertados == [], "card de mesa menor que o conteúdo:\n  " + "\n  ".join(apertados)


def test_o_card_da_mesa_ocupada_nao_mostra_o_valor(qapp, salao):
    """Decisão do Vitor: a mesa não mostra mais o "Valor" — só o número e se está
    livre ou ocupada, para a grade ficar limpa. O valor segue no painel da direita."""
    cartao = _cartao_ocupado(salao)

    assert cartao.findChildren(QLabel, "mesaCartaoValor") == []
    assert all("R$" not in rotulo.text() for rotulo in cartao.findChildren(QLabel))


def test_o_cartao_ocupado_nao_mostra_quem_atende(qapp, salao, gerente):
    """O nome de quem abriu a mesa (ou do turno) saiu do cartão: ele só diz
    o número e que a mesa está ocupada. Quem atende aparece dentro da comanda."""
    cartao = _cartao_ocupado(salao)
    textos = [rotulo.text() for rotulo in cartao.findChildren(QLabel)]
    assert gerente.nome not in textos
    assert len(textos) == 2
