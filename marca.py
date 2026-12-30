"""El aspecto de Dictado: azul eléctrico, voz hecha de puntos, triángulos de «play» y letra gruesa."""
import ctypes
import math
import time
from collections import deque
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QCursor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QImage, QPainter, QPen,
                           QPixmap, QPolygonF)
from PySide6.QtWidgets import QWidget

RAIZ = Path(__file__).resolve().parent
AZUL, BLANCO = QColor("#1822E6"), QColor("#FFFFFF")

ESTILO = """
* { font-family: 'Geist'; font-size: 15px; color: #FFFFFF; }
#ventana { background: #1822E6; }
#pagina, #lista, QScrollArea { background: transparent; border: none; }
#nombre { font-family: 'Unbounded ExtraBold'; font-size: 17px; }
#lema { font-family: 'Unbounded ExtraBold'; font-size: 38px; }
#firma { background: transparent; font-family: 'Unbounded ExtraBold'; font-size: 11px; color: rgba(255,255,255,190);
         padding: 4px 9px; border-radius: 8px; }
#firma:hover { background: #FFFFFF; color: #0B0C1C; }
#seccion { font-family: 'Unbounded ExtraBold'; font-size: 20px; }
#suave { color: rgba(255,255,255,205); font-size: 13px; }
#tecla { background: #FFFFFF; color: #0B0C1C; border-radius: 9px; border-bottom: 4px solid #B9BDF8;
         padding: 6px 13px 5px 13px; font-weight: 600; }
#cifras { color: rgba(255,255,255,225); font-size: 14px; }
#fila, #tarjeta { background: rgba(0,0,0,76); border-radius: 16px; }
#fila:hover { background: rgba(0,0,0,102); }
#hora { color: rgba(255,255,255,190); font-size: 12px; }
QPushButton { background: rgba(255,255,255,40); border: 2px solid transparent; border-radius: 12px; padding: 8px 15px; font-weight: 500; }
QPushButton:hover { background: rgba(255,255,255,66); }
QPushButton:focus { border: 2px solid #FFFFFF; }
QPushButton:disabled { color: rgba(255,255,255,150); }
#principal { background: #FFFFFF; color: #0B0C1C; font-weight: 600; }
#principal:hover { background: #DFE1FF; }
#principal:focus { border: 2px solid #0B0C1C; }
#nueva { border: 2px solid #FFFFFF; font-weight: 600; padding: 6px 15px; }
#nav { background: transparent; padding: 7px 15px; }
#nav:hover { background: rgba(255,255,255,34); }
#nav:checked { background: #FFFFFF; color: #0B0C1C; font-weight: 600; }
#chico { background: transparent; color: rgba(255,255,255,215); padding: 3px 9px; font-size: 13px; border-radius: 8px; }
#chico:hover { background: rgba(255,255,255,46); color: #FFFFFF; }
QComboBox, QLineEdit, QPlainTextEdit, QDoubleSpinBox { background: rgba(0,0,0,76); border: 2px solid transparent;
         border-radius: 12px; padding: 8px 12px; selection-background-color: #FFFFFF; selection-color: #0B0C1C; }
QComboBox:hover, QLineEdit:hover, QPlainTextEdit:hover, QDoubleSpinBox:hover { background: rgba(0,0,0,102); }
QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus { border: 2px solid #FFFFFF; }
QComboBox::drop-down { border: none; width: 34px; }
QComboBox::down-arrow { image: url(RAIZ/img/flecha.png); width: 13px; height: 13px; }
QComboBox QAbstractItemView { background: #0E1590; border: none; outline: none; padding: 5px;
         selection-background-color: #FFFFFF; selection-color: #0B0C1C; }
QCheckBox { spacing: 11px; padding: 7px 0; }
QCheckBox::indicator { width: 22px; height: 22px; border-radius: 7px; background: rgba(0,0,0,76); border: 2px solid rgba(255,255,255,120); }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border: 2px solid #FFFFFF; }
QCheckBox::indicator:checked { background: #FFFFFF; border: 2px solid #FFFFFF; image: url(RAIZ/img/tilde.png); }
QScrollBar:vertical { background: transparent; width: 9px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,90); border-radius: 4px; min-height: 34px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; height: 0; }
QMenu { background: #0E1590; border: none; padding: 6px; }
QMenu::item { padding: 8px 24px; border-radius: 8px; }
QMenu::item:selected { background: #FFFFFF; color: #0B0C1C; }
QMessageBox { background: #0E1590; }
QToolTip { background: #0B0C1C; color: #FFFFFF; border: none; padding: 5px; }
"""


def poner_letras():
    for n in ("geist", "unbounded"):
        QFontDatabase.addApplicationFont(str(RAIZ / "img" / f"{n}.ttf"))


def letra(px, peso=QFont.Medium):
    f = QFont("Geist")
    f.setPixelSize(px)
    f.setWeight(peso)
    return f


def sin_animaciones():
    """Respeta «Efectos de animación» apagado en Windows."""
    si = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(si), 0)
    return not si.value


def triangulo(x, y, r):
    return QPolygonF([QPointF(x - r * .7, y - r), QPointF(x + r, y), QPointF(x - r * .7, y + r)])


# ---------------------------------------------------------------- relieve

class Relieve(QWidget):
    """Un terreno de puntos en perspectiva: lo que dices entra por delante como una montaña y se aleja."""
    COLUMNAS, FILAS, VUELTA = 130, 52, 208

    def __init__(self, nivel=lambda: 0.0, pie=0):
        super().__init__()
        self.pie = pie  # alto reservado abajo para el texto: ahí no hay puntos
        self.nivel, self.t, self.antes, self.quieto = nivel, 0.0, time.monotonic(), sin_animaciones()
        self.x = np.linspace(-1, 1, self.COLUMNAS)
        self.voz, self.avance, self.paso, self.sellos = np.zeros(self.FILAS + 1), 0.0, 0, {}
        self.lienzo = np.zeros(0, np.uint32)
        self.montes = self._montes()
        self.reloj = QTimer(self, interval=40, timeout=self._cuadro)

    def _montes(self):
        """Montañas con forma: cada punto se parece a sus vecinos. El terreno da la vuelta y no se nota dónde empieza."""
        z = np.random.default_rng(21).normal(size=(self.VUELTA, self.COLUMNAS + 80))
        for eje, ancho in ((0, 19), (1, 27)):
            filtro = np.zeros(z.shape[eje])
            filtro[:ancho] = np.hanning(ancho)
            onda = np.fft.rfft(filtro / filtro.sum())
            z = np.fft.irfft(np.fft.rfft(z, axis=eje) * (onda[:, None] if eje == 0 else onda), z.shape[eje], axis=eje)
        z = z[:, 40:40 + self.COLUMNAS]
        z = np.clip((z - z.min()) / (z.max() - z.min()), 0, 1) ** 1.7
        centro = .2 + .12 * np.sin(np.arange(self.VUELTA) * 2 * np.pi * 3 / self.VUELTA)[:, None]
        return z * np.exp(-((self.x - centro) / .46) ** 2) * 1.5

    def showEvent(self, e):
        super().showEvent(e)
        self.antes = time.monotonic()
        if not self.quieto:
            self.reloj.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.reloj.stop()

    def _cuadro(self):
        n = self.nivel()
        ahora = time.monotonic()
        paso, self.antes = min(.1, ahora - self.antes), ahora
        if self.window().isMinimized() or not (n or self.window().isActiveWindow() or self.voz.max() > .02):
            return  # con otra ventana delante y sin voz, descansa
        self.t += paso
        self.reloj.setInterval(40 if n or self.voz.max() > .02 else 66)  # en calma, menos cuadros
        alto = min(1.0, max(0.0, (20 * math.log10(max(n, 1e-5)) + 50) / 34)) if n else 0.0
        self.voz[0] += (alto - self.voz[0]) * .4
        self.avance += paso * 18
        while self.avance >= 1:
            self.avance -= 1
            self.paso += 1
            self.voz = np.concatenate([self.voz[:1], self.voz[:-1]])
        self.update()

    def _terreno(self):
        """Dónde cae cada punto, cuánto brilla y qué tamaño tiene, de adelante hacia atrás."""
        w, h = self.width(), self.height() - self.pie
        n = np.arange(self.FILAS + 1)
        fila = n[:, None] + self.avance
        lejos = 1 + fila * .085
        x = self.x * 1.25
        calma = np.sin(x * 5 + self.t * .8 + fila * .115) * .055 + np.sin(x * 11 - self.t * 1.1 + fila * .2) * .025
        filtro = np.hanning(13)
        voz = np.convolve(np.pad(self.voz, 6, "edge"), filtro / filtro.sum(), "valid")
        y = calma + self.montes[(n - self.paso) % self.VUELTA] * voz[:, None]
        sx, sy = w / 2 + x * w * .78 / lejos, h * .40 + (h * .56 - y * h * .62) / lejos
        luz = np.clip(1.25 / lejos - .12, 0, 1) * np.clip((self.FILAS - fila) / 14, 0, 1) * np.where(y > .16, 1, .62)
        return sx, sy, luz

    def _sellos(self, e):
        """Cada tamaño de punto ya dibujado en 16 posiciones dentro del píxel: después solo se copian."""
        if e not in self.sellos:
            radio = (1.45 / (1 + (np.arange(self.FILAS + 1) + .5) * .085) + .28) * e
            medio = (np.arange(4) + .5) / 4 - .5
            grupos, lados = [], np.maximum(1, np.floor(radio + .9)).astype(int)  # hasta dónde llega a pintar
            for m in np.unique(lados):
                dy, dx = (d.ravel() for d in np.mgrid[-m:m + 1, -m:m + 1])
                filas = np.flatnonzero(lados == m)
                lejos = np.sqrt((dy - medio[:, None, None]) ** 2 + (dx - medio[None, :, None]) ** 2)
                tinta = np.clip(radio[filas][:, None, None, None] + .5 - lejos, 0, 1)
                usa = tinta.max(axis=(0, 1, 2)) > .02
                grupos.append((filas, tinta[..., usa].astype(np.float32), dy[usa], dx[usa]))
            self.sellos = {e: (int(lados.max()) + 1, grupos)}
        return self.sellos[e]

    def paintEvent(self, _):
        """Todos los puntos juntos en una sola imagen: dibujarlos de a uno costaba mucho más."""
        e = self.devicePixelRatioF()
        borde, grupos = self._sellos(e)
        ancho, alto = math.ceil(self.width() * e) + 2 * borde, math.ceil((self.height() - self.pie) * e) + 2 * borde
        sx, sy, luz = self._terreno()
        sx, sy = sx * e + borde - .5, sy * e + borde - .5
        ve = (luz > .02) & (sx > borde) & (sx < ancho - borde - 1) & (sy > borde) & (sy < alto - borde - 1)
        if not ve.any():
            return  # la ventana todavía no tiene tamaño
        donde, cuanto = [], []
        for filas, tinta, dy, dx in grupos:
            f, c = np.nonzero(ve[filas])
            x, y = sx[filas[f], c], sy[filas[f], c]
            ix, iy = np.rint(x).astype(np.int64), np.rint(y).astype(np.int64)
            qx, qy = np.minimum((x - ix + .5) * 4, 3).astype(int), np.minimum((y - iy + .5) * 4, 3).astype(int)
            donde.append(((iy * ancho + ix)[:, None] + (dy * ancho + dx)).ravel())
            cuanto.append((tinta[f, qy, qx] * luz[filas[f], c][:, None].astype(np.float32)).ravel())
        donde, cuanto = np.concatenate(donde), np.concatenate(cuanto)
        arriba = int(donde.min()) // ancho  # solo la franja donde hay puntos
        lienzo = np.bincount(donde - arriba * ancho, cuanto)
        filas = -(-len(lienzo) // ancho)
        if len(self.lienzo) < filas * ancho:
            self.lienzo = np.zeros(alto * ancho, np.uint32)
        blanco = self.lienzo[:filas * ancho]
        blanco[len(lienzo):] = 0
        np.multiply(np.minimum(lienzo, 1, out=lienzo), 255.0, out=lienzo)
        blanco[:len(lienzo)] = lienzo
        blanco *= 0x01010101
        img = QImage(blanco.data, ancho, filas, ancho * 4, QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(e)
        p = QPainter(self)
        p.drawImage(QPointF(-borde / e, (arriba - borde) / e), img)
        p.end()


# ---------------------------------------------------------------- pastilla flotante

class Pastilla(QWidget):
    """Indicador al pie de la pantalla. Nunca toma el foco: el cursor queda donde estaba."""
    ALTO, COLUMNAS, FILAS = 54, 26, 7

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.modo, self.texto, self.grabacion = "nada", "", None
        self.niveles = deque([0.0] * self.COLUMNAS, maxlen=self.COLUMNAS)
        self.reloj = QTimer(self, interval=33, timeout=self._cuadro)
        self.ocultar_en = QTimer(self, singleShot=True, timeout=self.ocultar)
        self.fundido = QPropertyAnimation(self, b"windowOpacity", self, duration=140)
        self.fundido.setEasingCurve(QEasingCurve.OutCubic)
        self.fundido.finished.connect(lambda: self.hide() if self.modo == "nada" else None)

    def _mostrar(self, modo, ancho):
        self.modo = modo
        self.ocultar_en.stop()
        pantalla = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        ancho = min(int(ancho), pantalla.width() - 40)
        self.setGeometry(pantalla.center().x() - ancho // 2, pantalla.bottom() - self.ALTO - 22, ancho, self.ALTO)
        self.fundido.stop()
        if not self.isVisible():
            self.setWindowOpacity(0)
            self.show()
        self.fundido.setStartValue(self.windowOpacity())
        self.fundido.setEndValue(1.0)
        self.fundido.start()
        self.reloj.start()
        self.update()

    def grabando(self, grabacion):
        self.grabacion, self.texto = grabacion, ""
        self.niveles.extend([0.0] * self.COLUMNAS)
        self._mostrar("grabando", 232)

    def manos_libres(self):
        self.texto = "Toca para terminar"
        self._mostrar("grabando", 246 + QFontMetrics(letra(14)).horizontalAdvance(self.texto))

    def pensando(self):
        self.grabacion, self.texto = None, ""
        self._mostrar("pensando", 142)

    def mensaje(self, texto, ms=2600):
        self.grabacion, self.texto = None, texto
        self._mostrar("mensaje", QFontMetrics(letra(14)).horizontalAdvance(texto) + 86)
        self.ocultar_en.start(ms)

    def ocultar(self):
        self.modo, self.grabacion = "nada", None
        self.fundido.stop()
        self.fundido.setStartValue(self.windowOpacity())
        self.fundido.setEndValue(0.0)
        self.fundido.start()

    def _cuadro(self):
        if not self.isVisible():
            self.reloj.stop()
            return
        if self.modo == "grabando" and self.grabacion:
            db = 20 * math.log10(max(self.grabacion.nivel, 1e-5))
            self.niveles.append(min(1.0, max(0.0, (db + 50) / 36)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        medio = self.height() / 2
        p.setBrush(AZUL)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), medio - 1, medio - 1)
        oyendo = bool(self.grabacion and self.grabacion.oyendo)
        nivel = max(list(self.niveles)[-3:]) if self.modo == "grabando" and oyendo else 0.0
        centro = QPointF(medio, medio)
        p.setBrush(QColor(255, 255, 255, int(40 + 90 * nivel)))
        p.drawEllipse(centro, 19 + nivel * 6, 19 + nivel * 6)
        p.setBrush(QColor(255, 255, 255, 255 if oyendo or self.modo != "grabando" else 120))
        p.drawEllipse(centro, 17, 17)
        p.setBrush(AZUL)
        for i, alto in enumerate((15, 11, 7, 3.2)):
            p.drawRoundedRect(QRectF(medio - 7.4 + i * 4.3, medio - alto / 2, 2.9, alto), 1.4, 1.4)
        if self.modo == "grabando":
            for c, n in enumerate(self.niveles):
                encendidos = n * self.FILAS / 2 + .5
                for f in range(self.FILAS):
                    lejos = abs(f - self.FILAS // 2)
                    si = oyendo and lejos <= encendidos
                    p.setBrush(QColor(255, 255, 255, 255 if si else 56))
                    r = 1.9 if si else 1.2
                    p.drawEllipse(QPointF(62 + c * 6, medio + (f - self.FILAS // 2) * 5.4), r, r)
            if self.texto:
                p.setFont(letra(14))
                p.setPen(BLANCO)
                p.drawText(QRectF(228, 0, self.width() - 236, self.height()), Qt.AlignVCenter, self.texto)
        elif self.modo == "pensando":
            t = time.monotonic() * 2.2
            for i in range(4):
                brillo = max(0.0, 1 - abs(((t - i * .25) % 1) - .25) * 3)
                p.setBrush(QColor(255, 255, 255, int(70 + 185 * brillo)))
                p.drawPolygon(triangulo(68 + i * 17, medio, 6 + brillo * 1.6))
        elif self.modo == "mensaje":
            p.setFont(letra(14))
            p.setPen(BLANCO)
            p.drawText(QRectF(62, 0, self.width() - 78, self.height()), Qt.AlignVCenter, self.texto)


# ---------------------------------------------------------------- ícono

def icono(lado):
    """Una onda de voz que forma un «play»."""
    img = QImage(lado, lado, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(AZUL)
    p.drawRoundedRect(QRectF(0, 0, lado, lado), lado * .23, lado * .23)
    p.setBrush(BLANCO)
    u = lado / 16
    for i, alto in enumerate((10, 7.4, 4.8, 2.2)):
        ancho = 1.9 * u
        p.drawRoundedRect(QRectF((3.3 + i * 2.75) * u, (8 - alto / 2) * u, ancho, alto * u), ancho / 2, ancho / 2)
    p.end()
    return img
