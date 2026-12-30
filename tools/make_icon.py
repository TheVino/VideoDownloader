"""Gera os ícones do app (assets/icon.ico), do overlay (assets/overlay.ico) e da extensão do navegador
(browser-extension/icons/*.png): um "play" apontando para baixo (vídeo + download) num quadrado chanfrado com o
degradê dos botões; o overlay usa o mesmo quadrado com uma tela e uma janelinha no canto (picture-in-picture). Só para quando quiser mudar o ícone; precisa do Pillow, que o app não usa:

    .venv\\Scripts\\pip install pillow
    .venv\\Scripts\\python tools\\make_icon.py

Depois rode a task "Gerar .exe" para o lançador pegar o ícone novo. A versão SVG (web/img/icon.svg, usada na
barra de título e nas abas) é o mesmo desenho escrito à mão: se mudar o desenho aqui, mude lá também."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icon.ico"
OVERLAY_OUT = ROOT / "assets" / "overlay.ico"
EXTENSION_ICONS = ROOT / "browser-extension" / "icons"
N = 1024  # desenha grande e reduz: bordas suaves
COLORS = [(255, 174, 0), (126, 3, 170), (0, 255, 251)]  # mesmo degradê de web/css/theme.css (--grad)
INK = (8, 3, 18, 255)                                     # --ink
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def gradient(n):
    """linear-gradient(-45deg): 1ª cor no canto inferior direito, última no superior esquerdo."""
    strip = Image.new("RGB", (2 * n, 1))
    for i in range(2 * n):
        t = (1 - i / (2 * n - 1)) * 2
        s = min(int(t), 1)
        strip.putpixel((i, 0), tuple(round(a + (b - a) * (t - s)) for a, b in zip(COLORS[s], COLORS[s + 1])))
    img = Image.new("RGB", (n, n))
    for y in range(n):
        img.paste(strip.crop((y, 0, y + n, 1)), (0, y))
    return img


def tile(n, overlay=False):
    m, c = round(n * .04), round(n * .2)  # margem e chanfro
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).polygon([(m, m + c), (m + c, m), (n - m, m), (n - m, n - m - c), (n - m - c, n - m), (m, n - m)], fill=255)
    img = gradient(n).convert("RGBA")
    img.putalpha(mask)
    d = ImageDraw.Draw(img)
    if overlay:  # tela (contorno) com a janelinha cheia no canto inferior direito
        line = round(n * .07)
        d.rectangle([n * .19, n * .25, n * .81, n * .75], outline=INK, width=line)
        d.rectangle([n * .45, n * .47, n * .70, n * .64], fill=INK)
        return img
    cx, top, w, h = n / 2, n * .24, n * .50, n * .36       # triângulo ("play" para baixo)
    d.polygon([(cx - w / 2, top), (cx + w / 2, top), (cx, top + h)], fill=INK)
    bw, bh, by = n * .50, n * .085, n * .70                # base
    d.rectangle([cx - bw / 2, by, cx + bw / 2, by + bh], fill=INK)
    return img


if __name__ == "__main__":
    big = tile(N)
    big.save(OUT, sizes=[(s, s) for s in SIZES])
    tile(N, overlay=True).save(OVERLAY_OUT, sizes=[(s, s) for s in SIZES])
    EXTENSION_ICONS.mkdir(parents=True, exist_ok=True)
    for size in (16, 32, 48, 128):
        big.resize((size, size), Image.LANCZOS).save(EXTENSION_ICONS / f"{size}.png")
    print("gerado:", OUT, OVERLAY_OUT, "e", EXTENSION_ICONS)
