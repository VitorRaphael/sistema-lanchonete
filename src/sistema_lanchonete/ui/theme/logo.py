"""A logo da loja na UI desktop, vinda da configuração e não do código.

A logo mora na pasta de dados (`marca/logo.png`), ao lado do banco: trocar de
loja é trocar um arquivo, sem gerar outro `.exe`. Sem logo cadastrada, as telas
pequenas (barra lateral, Central de Loja) mostram o ícone neutro do programa, e
o login desenha o próprio logotipo geométrico.

Nunca lança exceção: arquivo ausente, corrompido ou fora de um contexto gráfico
devolve `None`, e a tela segue sem a imagem.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPixmap

from sistema_lanchonete.core.caminhos import pasta_de_dados, recurso

PASTA_DA_MARCA = "marca"
ARQUIVO_DA_LOGO = "logo.png"
ICONE_NEUTRO = Path("resources") / "icons" / "app_icon.ico"
# O maior tamanho guardado no `.ico`: acima dele o ícone ficaria borrado.
LADO_MAXIMO_DO_ICONE = 256

_cache: dict[tuple[str, int], QPixmap] = {}


def caminho_da_logo(pasta: Path | None = None) -> Path:
    """Onde a logo da loja é procurada: `<pasta de dados>/marca/logo.png`."""
    base = pasta if pasta is not None else pasta_de_dados()
    return base / PASTA_DA_MARCA / ARQUIVO_DA_LOGO


def limpar_cache_logo() -> None:
    """Esquece as imagens já carregadas (para os testes e para a troca de logo)."""
    _cache.clear()


def carregar_logo_da_loja(tamanho: int, *, com_icone_neutro: bool = True) -> QPixmap | None:
    """A logo da loja em `tamanho` px; sem logo, o ícone neutro (se couber).

    `com_icone_neutro=False` devolve `None` quando a loja não tem logo, para a
    tela desenhar o próprio substituto (é o caso do login, grande demais para o
    ícone).
    """
    try:
        if QGuiApplication.instance() is None or tamanho <= 0:
            return None
        logo = caminho_da_logo()
        if logo.is_file():
            return _escalado(str(logo), tamanho, lambda: QPixmap(str(logo)))
        if not com_icone_neutro or tamanho > LADO_MAXIMO_DO_ICONE:
            return None
        icone = recurso(ICONE_NEUTRO)
        if not icone.is_file():
            return None
        return _escalado(str(icone), tamanho, lambda: QIcon(str(icone)).pixmap(LADO_MAXIMO_DO_ICONE))
    except Exception:  # noqa: BLE001 — a logo é enfeite: nunca derruba uma tela
        return None


def _escalado(chave: str, tamanho: int, abrir) -> QPixmap | None:
    em_cache = _cache.get((chave, tamanho))
    if em_cache is not None:
        return em_cache
    base = abrir()
    if base is None or base.isNull():
        return None
    escalado = base.scaled(
        tamanho,
        tamanho,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    _cache[(chave, tamanho)] = escalado
    return escalado
