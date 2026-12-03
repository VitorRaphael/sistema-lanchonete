"""Carregamento seguro da logo oficial Scooby Lanches e fallback das telas."""

from __future__ import annotations

from pathlib import Path

from sistema_lanchonete.ui.theme import logo
from sistema_lanchonete.ui.views.login_view import LoginView, _LogoIsometrico
from sistema_lanchonete.ui.views.loja_hub_view import LojaHubView


def test_carregar_logo_scooby_devolve_pixmap_escalado(qapp):
    logo.limpar_cache_logo()

    pixmap = logo.carregar_logo_scooby(44)

    assert pixmap is not None
    assert not pixmap.isNull()
    assert pixmap.width() <= 44
    assert pixmap.height() <= 44


def test_carregar_logo_scooby_ausente_devolve_none_sem_lancar(qapp, monkeypatch, tmp_path):
    logo.limpar_cache_logo()
    monkeypatch.setattr(logo, "caminho_logo_scooby", lambda: tmp_path / "nao-existe.png")

    assert logo.carregar_logo_scooby(44) is None


def test_carregar_logo_scooby_corrompido_devolve_none_sem_lancar(qapp, monkeypatch, tmp_path):
    logo.limpar_cache_logo()
    falso = tmp_path / "scooby-logo.png"
    falso.write_bytes(b"nao e um png valido")
    monkeypatch.setattr(logo, "caminho_logo_scooby", lambda: falso)

    assert logo.carregar_logo_scooby(64) is None


def test_login_usa_logo_isometrico_como_fallback_quando_png_falta(qapp, auth, monkeypatch):
    monkeypatch.setattr("sistema_lanchonete.ui.views.login_view.carregar_logo_scooby", lambda *_a, **_kw: None)

    tela = LoginView(auth)

    assert isinstance(tela._logo, _LogoIsometrico)


def test_loja_hub_monta_sem_erro_quando_png_falta(qapp, monkeypatch):
    monkeypatch.setattr("sistema_lanchonete.ui.views.loja_hub_view.carregar_logo_scooby", lambda *_a, **_kw: None)

    tela = LojaHubView()

    assert tela.findChild(type(tela._breadcrumb), "centralLojaBreadcrumb") is not None
    assert Path(logo.CAMINHO_LOGO_RELATIVO) == Path("resources") / "icons" / "scooby-logo.png"
