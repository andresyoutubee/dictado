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
    COLUMNAS, FILAS = 96, 27

    def __init__(self, nivel=lambda: 0.0, pie=0):
        super().__init__()
        self.pie = pie  # alto reservado abajo para el texto: ahí no hay puntos
        self.nivel, self.t, self.antes, self.quieto = nivel, 0.0, time.monotonic(), sin_animaciones()
        azar = np.random.default_rng(11)
        self.x = np.linspace(-1, 1, self.COLUMNAS)
        self.voz, self.avance, self.puntos = np.zeros(self.FILAS + 1), 0.0, {}
        # cada renglón de voz tiene su propia silueta, más alta al centro
        crudo = azar.uniform(0, 1, (self.FILAS + 1, self.COLUMNAS))
        filtro = np.hanning(9) / np.hanning(9).sum()
        self.siluetas = np.array([np.convolve(f, filtro, "same") for f in crudo]) ** 1.6 * np.exp(-(self.x / .42) ** 2) * 2.4
        self.reloj = QTimer(self, interval=40, timeout=self._cuadro)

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
        self.voz[0] += (alto - self.voz[0]) * .5
        self.avance += paso * 9
        while self.avance >= 1:
            self.avance -= 1
            self.voz = np.concatenate([self.voz[:1], self.voz[:-1]])
            self.siluetas = np.roll(self.siluetas, 1, axis=0)
        self.update()

    def paintEvent(self, _):
        w, h = self.width(), self.height() - self.pie
        fila = np.arange(self.FILAS + 1)[:, None] + self.avance
        lejos = 1 + fila * .165
        x = self.x[None, :] * 1.25
        calma = np.sin(x * 5 + self.t * .8 + fila * .22) * .055 + np.sin(x * 11 - self.t * 1.1 + fila * .4) * .025
        y = calma + self.siluetas * self.voz[:, None]
        sx, sy = w / 2 + x * w * .78 / lejos, h * .40 + (h * .56 - y * h * .62) / lejos
        luz = np.clip(1.25 / lejos - .12, 0, 1) * np.clip((self.FILAS - fila) / 7, 0, 1)
        p, escala = QPainter(self), self.devicePixelRatioF()
        for i in range(self.FILAS, -1, -1):
            en = (sx[i] > -3) & (sx[i] < w + 3)
            alta = y[i] > .16
            cerca, ancho = lejos[i, 0] < 2.2, float(4.1 / lejos[i, 0] + .7)
            for grupo, brillo in ((en & ~alta, .62), (en & alta, 1.0)):
                fuerza = int(255 * luz[i, 0] * brillo)
                if fuerza <= 5 or not grupo.any():
                    continue
                if cerca:
                    punto, m = self._punto(ancho, escala)
                    p.setOpacity(fuerza / 255)
                    for a, b in zip(sx[i, grupo].tolist(), sy[i, grupo].tolist()):
                        p.drawPixmap(QPointF(a - m, b - m), punto)
                    p.setOpacity(1)
                else:  # de lejos mide 2 píxeles: cuadrado se ve igual y cuesta mucho menos
                    p.setPen(QPen(QColor(255, 255, 255, fuerza), ancho, Qt.SolidLine, Qt.SquareCap))
                    p.drawPointsNp(sx[i, grupo], sy[i, grupo])

    def _punto(self, ancho, escala):
        """Un círculo ya dibujado para cada tamaño: copiarlo cuesta mucho menos que trazarlo."""
        clave = (round(ancho * 4), escala)
        if clave not in self.puntos:
            lado = math.ceil(ancho) + 2
            pix = QPixmap(math.ceil(lado * escala), math.ceil(lado * escala))
            pix.setDevicePixelRatio(escala)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(BLANCO)
            p.drawEllipse(QPointF(lado / 2, lado / 2), clave[0] / 8, clave[0] / 8)
            p.end()
            self.puntos[clave] = (pix, lado / 2)
        return self.puntos[clave]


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
