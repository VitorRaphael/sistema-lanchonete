"""A seção "Atendimento pelo Celular" de Configurações — V2 Fase 1.

Cobre os três estados que o cartão sabe mostrar (sem servidor, sem token,
pareado) e o conteúdo do QR, que é contrato publicado: o texto dentro do código
é o que o app do atendente vai analisar, e mudá-lo sem mexer em
`docs/mobile/contrato-da-api.md` quebra o celular em campo.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sistema_lanchonete.services.pareamento_service import PareamentoService
from sistema_lanchonete.ui.widgets.pareamento_card import (
    TEXTO_PAREADO,
    TEXTO_PAREADO_TOTEM,
    TEXTO_SEM_PAREAMENTO,
    TEXTO_SEM_SERVIDOR,
    CartaoDePareamento,
    url_de_pareamento,
)

URL_DE_TESTE = "http://192.168.0.12:8000"


@pytest.fixture
def pareamento(uow):
    return PareamentoService(uow)


def test_o_qr_carrega_o_endereco_e_o_token_do_contrato():
    conteudo = url_de_pareamento(URL_DE_TESTE, "abc123")

    assert conteudo == "gestorcomercial://parear?v=1&url=http://192.168.0.12:8000&token=abc123"


# A tela do app onde o QR é lido por dentro (`PareamentoTela`, título "Conectar ao caixa").
TELA_DO_QR_NO_APP = (
    Path(__file__).resolve().parents[2] / "mobile" / "src" / "telas" / "PareamentoTela.tsx"
)


@pytest.mark.parametrize("texto", [TEXTO_PAREADO, TEXTO_PAREADO_TOTEM], ids=["atendente", "totem"])
def test_o_texto_de_pareado_diz_as_duas_portas(texto):
    """B2.1: a câmera do próprio aparelho (o link `gestorcomercial://` abre o
    app) **ou** a leitura dentro do app, pelo nome que a tela tem lá."""
    assert "câmera" in texto
    assert "“Conectar ao caixa”" in texto
    assert "Conectar ao caixa" in TELA_DO_QR_NO_APP.read_text(encoding="utf-8")


def test_sem_servidor_a_tela_explica_e_desliga_os_botoes(qapp, pareamento):
    cartao = CartaoDePareamento(pareamento, url_do_servidor=None)

    assert cartao._descricao.text() == TEXTO_SEM_SERVIDOR
    assert not cartao._botao_gerar.isEnabled()
    assert not cartao._botao_revogar.isEnabled()


def test_sem_token_convida_a_gerar_e_nao_deixa_revogar(qapp, pareamento):
    cartao = CartaoDePareamento(pareamento, URL_DE_TESTE)

    assert cartao._descricao.text() == TEXTO_SEM_PAREAMENTO
    assert cartao._botao_gerar.isEnabled()
    assert not cartao._botao_revogar.isEnabled()
    assert cartao._qr.pixmap().isNull()


def test_gerar_desenha_o_qr_e_mostra_o_endereco(qapp, pareamento):
    cartao = CartaoDePareamento(pareamento, URL_DE_TESTE)

    cartao._botao_gerar.click()

    assert cartao._descricao.text() == TEXTO_PAREADO
    assert not cartao._qr.pixmap().isNull()
    # O endereço fica legível e selecionável: quando a câmera não lê, ele é
    # digitado à mão no app.
    assert cartao._endereco.text() == URL_DE_TESTE
    assert pareamento.token_atual() is not None


def test_gerar_de_novo_troca_o_token(qapp, pareamento):
    """A ferramenta de quando um celular some: o QR novo desparea o antigo."""
    cartao = CartaoDePareamento(pareamento, URL_DE_TESTE)
    cartao._botao_gerar.click()
    primeiro = pareamento.token_atual()

    cartao._botao_gerar.click()

    assert pareamento.token_atual() != primeiro


def test_revogar_apaga_o_qr_e_volta_ao_convite(qapp, pareamento):
    cartao = CartaoDePareamento(pareamento, URL_DE_TESTE)
    cartao._botao_gerar.click()

    cartao._botao_revogar.click()

    assert pareamento.token_atual() is None
    assert cartao._descricao.text() == TEXTO_SEM_PAREAMENTO
    assert cartao._qr.pixmap().isNull()


# ----------------------------------------------------------------------
# A segunda porta do pareamento (V2 Fase 2)
# ----------------------------------------------------------------------


def test_o_token_aparece_escrito_para_quem_nao_tem_camera(qapp, uow):
    """Câmera negada ou quebrada não pode deixar o celular sem caminho.

    O endereço já estava na tela; o código não estava em lugar nenhum fora do
    QR, e sem ele digitar à mão não fecha o pareamento.
    """
    from sistema_lanchonete.services.pareamento_service import PareamentoService

    servico = PareamentoService(uow)
    token = servico.gerar()
    cartao = CartaoDePareamento(servico, "http://192.168.0.12:8000")

    assert token in cartao._token.text()


def test_sem_pareamento_nao_sobra_codigo_na_tela(qapp, uow):
    """Revogar apaga o código da tela junto com o QR — senão o dono acharia
    que o que está escrito ali ainda vale."""
    from sistema_lanchonete.services.pareamento_service import PareamentoService

    servico = PareamentoService(uow)
    servico.gerar()
    cartao = CartaoDePareamento(servico, "http://192.168.0.12:8000")
    servico.revogar()

    cartao.atualizar()

    assert cartao._token.text() == ""


def test_qr_do_totem_carrega_papel_totem_sem_alterar_o_do_atendente():
    from sistema_lanchonete.services.pareamento_service import Papel

    qr_totem = url_de_pareamento(URL_DE_TESTE, "tok999", papel=Papel.TOTEM)
    qr_atend = url_de_pareamento(URL_DE_TESTE, "tok111", papel=Papel.ATENDENTE)

    assert qr_totem == "gestorcomercial://parear?v=1&papel=totem&url=http://192.168.0.12:8000&token=tok999"
    assert qr_atend == "gestorcomercial://parear?v=1&url=http://192.168.0.12:8000&token=tok111"


def test_cartao_do_totem_gera_e_revoga_somente_o_token_do_totem(qapp, pareamento):
    from sistema_lanchonete.services.pareamento_service import Papel

    token_atendente = pareamento.gerar(Papel.ATENDENTE)
    cartao = CartaoDePareamento(pareamento, URL_DE_TESTE, papel=Papel.TOTEM)

    cartao._botao_gerar.click()

    token_totem = pareamento.token_atual(Papel.TOTEM)
    assert token_totem is not None
    assert token_totem in cartao._token.text()
    assert pareamento.token_atual(Papel.ATENDENTE) == token_atendente

    cartao._botao_revogar.click()

    assert pareamento.token_atual(Papel.TOTEM) is None
    assert pareamento.token_atual(Papel.ATENDENTE) == token_atendente


def test_o_qr_sai_com_o_ip_de_agora_quando_o_roteador_troca(qapp, pareamento):
    """2026-11-25: o PDV abriu em .233, o roteador passou a máquina para .118 e o
    QR continuava velho. Com o endereço como função, a tela que aparece de novo
    já mostra o IP de agora."""
    endereco = {"url": "http://192.168.100.233:8000"}
    cartao = CartaoDePareamento(pareamento, lambda: endereco["url"])
    cartao._botao_gerar.click()
    assert cartao._endereco.text() == "http://192.168.100.233:8000"

    endereco["url"] = "http://192.168.100.118:8000"
    cartao.show()

    assert cartao._endereco.text() == "http://192.168.100.118:8000"
