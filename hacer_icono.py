"""Genera dictado.ico y las dos imágenes chicas de la ventana."""
import io
import os

from PIL import Image, ImageDraw
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

import marca

app = QGuiApplication([])


def pil(img):
    b = QBuffer()
    b.open(QIODevice.WriteOnly)
    img.save(b, "PNG")
    return Image.open(io.BytesIO(bytes(b.data()))).convert("RGBA")


lados = (16, 20, 24, 32, 40, 48, 64, 128, 256)
capas = [pil(marca.icono(n)) for n in lados]
capas[-1].save(marca.RAIZ / "dictado.ico", sizes=[(n, n) for n in lados], append_images=capas[:-1])
for nombre, puntos, color in (("flecha", [(14, 26), (32, 44), (50, 26)], "white"), ("tilde", [(15, 33), (28, 46), (50, 20)], "#1822E6")):
    i = Image.new("RGBA", (64, 64))
    d = ImageDraw.Draw(i)
    d.line(puntos, fill=color, width=8, joint="curve")
    for x, y in puntos:
        d.ellipse((x - 4, y - 4, x + 3, y + 3), fill=color)
    i.save(marca.RAIZ / "img" / f"{nombre}.png")
os._exit(0)
