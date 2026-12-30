"""Imágenes del instalador, con el mismo relieve de la ventana."""
import os
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from PySide6.QtCore import QPoint, QPointF, QRectF
from PySide6.QtGui import QFont, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

import marca

app = QApplication([])
marca.poner_letras()
r = marca.Relieve()
r.resize(492, 560)
r.voz[:] = .5
r.t = 3
img = QImage(492, 942, QImage.Format_RGB32)
img.fill(marca.AZUL)
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing)
r.render(p, QPoint(0, 330), QRegion(), QWidget.RenderFlag.DrawChildren)
p.fillRect(QRectF(0, 0, 492, 330), marca.AZUL)
f = QFont("Unbounded ExtraBold")
f.setPixelSize(74)
p.setFont(f)
p.setPen(marca.BLANCO)
p.drawText(QPointF(36, 150), "Dictado")
p.end()
img.save(str(AQUI / "lateral.bmp"))
chico = QImage(165, 165, QImage.Format_RGB32)
chico.fill(marca.BLANCO)
p = QPainter(chico)
p.drawImage(0, 0, marca.icono(165))
p.end()
chico.save(str(AQUI / "chico.bmp"))
os._exit(0)
