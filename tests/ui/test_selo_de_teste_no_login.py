"""O selo do login diz `-TESTE-` só quando o PDV roda numa pasta de teste.

É o jeito de o Vitor saber, olhando a tela, se abriu o "PVD teste"
(`~/.sistema_lanchonete_apresentacao_teste`) ou outro PDV — e a garantia de que a
máquina do pai nunca mostra a marca.
"""

from pathlib import Path

from sistema_lanchonete.ui.views.login_view import SELO_DA_MARCA, texto_do_selo


def test_pvd_teste_mostra_a_marca():
    pasta = Path.home() / ".sistema_lanchonete_apresentacao_teste"
    assert texto_do_selo(pasta) == "●  PONTO DE VENDA  ·  AUTOATENDIMENTO   -TESTE-"


def test_teste_antigo_tambem_e_teste():
    assert texto_do_selo(Path.home() / ".sistema_lanchonete_teste").endswith("-TESTE-")


def test_maquina_do_pai_e_desenvolvimento_seguem_sem_marca():
    for pasta in (
        Path("C:/Users/pai/AppData/Roaming/SistemaLanchonete"),
        Path("D:/SistemaLanchonete"),
        Path.home() / ".sistema_lanchonete",
    ):
        assert texto_do_selo(pasta) == SELO_DA_MARCA


def test_so_o_final_do_nome_conta():
    # "teste" no meio do caminho não basta: a trava é o NOME da pasta terminar em `_teste`.
    assert texto_do_selo(Path("/home/teste_x/.sistema_lanchonete")) == SELO_DA_MARCA


def _selo_da_tela(auth):
    from PySide6.QtWidgets import QLabel

    from sistema_lanchonete.ui.views.login_view import LoginView

    return LoginView(auth).findChild(QLabel, "loginMarcaSelo").text()


def test_a_tela_de_login_mostra_a_marca_na_pasta_de_teste(qapp, auth, monkeypatch, tmp_path):
    from sistema_lanchonete.ui.views import login_view

    monkeypatch.setattr(login_view, "pasta_de_dados", lambda: tmp_path / "x_teste")
    assert _selo_da_tela(auth).endswith("-TESTE-")


def test_a_tela_de_login_nao_mostra_a_marca_fora_do_teste(qapp, auth, monkeypatch, tmp_path):
    from sistema_lanchonete.ui.views import login_view

    monkeypatch.setattr(login_view, "pasta_de_dados", lambda: tmp_path / "SistemaLanchonete")
    assert _selo_da_tela(auth) == SELO_DA_MARCA
