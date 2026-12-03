"""Desenha o ícone neutro do programa em `resources/icons/app_icon.ico`.

Roda na máquina de dev, uma vez por troca de ícone:

    .venv/bin/python packaging/gerar_icone.py

O ícone é desenhado aqui, e não convertido de uma arte: enquanto a loja não
tem a marca dela no sistema, ele é neutro (um copo com vapor sobre um quadrado
arredondado cinza-azulado). Quando a marca entrar, troca-se este script por um
que converta a arte da loja. O `.ico` é versionado: o Pillow só é necessário
aqui, nunca na máquina da loja.

Desenha em 1024 px e reduz para cada tamanho do Windows: o anti-aliasing da
redução deixa as bordas suaves, e os cantos fora do quadrado arredondado ficam
transparentes (a barra de tarefas escura não mostra quinas).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "resources" / "icons" / "app_icon.ico"

TAMANHOS = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

LADO = 1024
FUNDO = (51, 65, 85, 255)  # cinza-azulado neutro
TRACO = (248, 250, 252, 255)  # quase branco


def desenhar() -> Image.Image:
    imagem = Image.new("RGBA", (LADO, LADO), (0, 0, 0, 0))
    caneta = ImageDraw.Draw(imagem)
    margem = 40
    caneta.rounded_rectangle((margem, margem, LADO - margem, LADO - margem), radius=210, fill=FUNDO)

    # O copo: corpo, alça e pires.
    caneta.rounded_rectangle((270, 450, 670, 780), radius=70, fill=TRACO)
    caneta.ellipse((610, 500, 790, 700), outline=TRACO, width=56)
    caneta.rounded_rectangle((220, 810, 800, 860), radius=25, fill=TRACO)

    # O vapor: três traços curvos.
    for x in (350, 470, 590):
        caneta.arc((x - 40, 220, x + 40, 330), start=90, end=270, fill=TRACO, width=34)
        caneta.arc((x - 40, 320, x + 40, 420), start=270, end=90, fill=TRACO, width=34)
    return imagem


def main() -> None:
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    desenhar().save(SAIDA, format="ICO", sizes=TAMANHOS)
    print(f"Ícone gravado em {SAIDA}")


if __name__ == "__main__":
    main()
