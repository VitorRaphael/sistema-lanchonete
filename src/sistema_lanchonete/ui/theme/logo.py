"""Carregamento seguro da logo oficial da Scooby Lanches para a UI desktop.

Funciona tanto rodando direto do repositório quanto empacotado num `.exe` do
PyInstaller (`sys._MEIPASS`, via `core.caminhos.recurso`), sem nunca lançar
exceção: se o PNG estiver ausente, corrompido ou fora de um contexto gráfico,
devolve `None` para que a tela faça fallback gracioso.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPixmap

from sistema_lanchonete.core.caminhos import recurso

CAMINHO_LOGO_RELATIVO = Path("resources") / "icons" / "scooby-logo.png"

_cache_base: tuple[str, QPixmap] | None = None
_cache_escalado: dict[tuple[str, int], QPixmap] = {}


def caminho_logo_scooby() -> Path:
    """Caminho absoluto esperado para `resources/icons/scooby-logo.png`."""
    return recurso(CAMINHO_LOGO_RELATIVO)


def limpar_cache_logo() -> None:
    """Limpa o cache em memória (útil para testes)."""
    global _cache_base
    _cache_base = None
    _cache_escalado.clear()


def carregar_logo_scooby(tamanho: int | None = None) -> QPixmap | None:
    """Carrega a logo oficial como `QPixmap` (opcionalmente escalada).

    Nunca levanta exceção. Devolve `None` se não houver `QGuiApplication`, se o
    arquivo não existir ou se o Qt não conseguir decodificar a imagem.
    """
    global _cache_base
    try:
        if QGuiApplication.instance() is None:
            return None

        caminho = caminho_logo_scooby()
        if not caminho.is_file():
            return None

        chave_caminho = str(caminho)
        if tamanho is not None and tamanho > 0:
            em_cache = _cache_escalado.get((chave_caminho, tamanho))
            if em_cache is not None and not em_cache.isNull():
                return em_cache

        if _cache_base is not None and _cache_base[0] == chave_caminho and not _cache_base[1].isNull():
            base = _cache_base[1]
        else:
            base = QPixmap(chave_caminho)
            if base.isNull():
                return None
            _cache_base = (chave_caminho, base)

        if tamanho is None or tamanho <= 0:
            return base

        escalado = base.scaled(
            tamanho,
            tamanho,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if escalado.isNull():
            return None
        _cache_escalado[(chave_caminho, tamanho)] = escalado
        return escalado
    except Exception:
        return None
