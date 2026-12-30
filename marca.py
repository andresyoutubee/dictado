"""El aspecto de Dictado: azul eléctrico, voz hecha de puntos, triángulos de «play» y letra gruesa."""
import ctypes
import ctypes.wintypes as w
import math
import time
from collections import deque
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QCursor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QImage, QPainter, QPen,
                           QPixmap, QPolygonF)
from PySide6.QtWidgets import QWidget

user32 = ctypes.WinDLL("user32")
user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [w.POINT], w.HWND
user32.GetAncestor.argtypes, user32.GetAncestor.restype = [w.HWND, w.UINT], w.HWND
user32.GetWindowRect.argtypes = [w.HWND, ctypes.c_void_p]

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
    CALMA = 9  # segundos que se mueve sin que le hables

    def __init__(self, nivel=lambda: 0.0, pie=0):
        super().__init__()
        self.pie = pie  # alto reservado abajo para el texto: ahí no hay puntos
        self.nivel, self.t, self.antes, self.quieto = nivel, 0.0, time.monotonic(), sin_animaciones()
        self.x = np.linspace(-1, 1, self.COLUMNAS)
        self.voz, self.avance, self.paso, self.sellos = np.zeros(self.FILAS + 1), 0.0, 0, {}
        self.lienzo = np.zeros(0, np.uint32)
        self.montes = self._montes()
        self.ondas = [f(self.x * 1.25 * k) for k in (5, 11) for f in (np.sin, np.cos)]
        self.filtro = np.hanning(13) / np.hanning(13).sum()
        self.sello_de = np.repeat(np.arange(self.FILAS + 1) * 16, self.COLUMNAS)
        self.movido, self.mirado, self.tapado = 0.0, 0.0, False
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
        self.despertar()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.reloj.stop()

    def enterEvent(self, e):
        super().enterEvent(e)
        self.despertar()

    def event(self, e):
        if e.type() == QEvent.WindowActivate:
            self.despertar()
        return super().event(e)

    def despertar(self):
        """Se mueve si le hablas o recién miraste la ventana. Después se detiene del todo y no gasta nada."""
        self.antes = self.movido = time.monotonic()
        self.tapado = False
        if not self.quieto and self.isVisible():
            self.reloj.start(40)

    def _tapado(self):
        """Con otras ventanas encima no se ve: dibujarlo sería gastar de más."""
        ventana, r = int(self.window().winId()), w.RECT()
        user32.GetWindowRect(ventana, ctypes.byref(r))
        ancho, alto = r.right - r.left, (r.bottom - r.top) // 2  # el relieve ocupa la mitad de arriba
        return not any(user32.GetAncestor(user32.WindowFromPoint(w.POINT(r.left + ancho * x // 10, r.top + alto * y // 8)), 2)
                       == ventana for x in (1, 3, 5, 7, 9) for y in (1, 3, 5, 7))

    def _cuadro(self):
        n = self.nivel()
        ahora = time.monotonic()
        paso, self.antes = min(.1, ahora - self.antes), ahora
        voz, activa = n or self.voz.max() > .02, self.window().isActiveWindow()
        if n:
            self.movido = ahora
        calma = min(1.0, (self.movido + self.CALMA - ahora) / 2)  # al final va frenando
        if voz and not activa and ahora - self.mirado > .5:
            self.mirado, self.tapado = ahora, self._tapado()
        if self.window().isMinimized() or (self.tapado and not activa) or not (voz or activa and calma > 0):
            if n:
                self.reloj.setInterval(500)  # por si vuelves a verla mientras hablas
                return
            self.reloj.stop()
            if voz:
                self.voz[:] = 0
                self.update()
            return
        if not voz:
            paso *= max(0.0, calma)
        self.t += paso
        self.reloj.setInterval(40 if voz and activa else 66)  # en calma o con otra ventana delante, menos cuadros
        alto = min(1.0, max(0.0, (20 * math.log10(max(n, 1e-5)) + 50) / 34)) if n else 0.0
        self.voz[0] += (alto - self.voz[0]) * .4
        self.avance += paso * 18
        while self.avance >= 1:
            self.avance -= 1
            self.paso += 1
            self.voz = np.concatenate([self.voz[:1], self.voz[:-1]])
        self.update(0, 0, self.width(), self.height() - self.pie + 4)  # sin los textos de abajo; 4: medio punto

    def _terreno(self):
        """Dónde cae cada punto, cuánto brilla y qué tamaño tiene, de adelante hacia atrás."""
        w, h = self.width(), self.height() - self.pie
        n = np.arange(self.FILAS + 1)
        fila = n[:, None] + self.avance
        lejos = 1 + fila * .085
        a, b = self.t * .8 + fila * .115, fila * .2 - self.t * 1.1
        s5, c5, s11, c11 = self.ondas
        calma = (s5 * np.cos(a) + c5 * np.sin(a)) * .055 + (s11 * np.cos(b) + c11 * np.sin(b)) * .025
        voz = np.convolve(np.pad(self.voz, 6, "edge"), self.filtro, "valid")
        y = calma + self.montes[(n - self.paso) % self.VUELTA] * voz[:, None]
        sx, sy = w / 2 + self.x * (1.25 * w * .78 / lejos), h * .40 + (h * .56 - y * (h * .62)) / lejos
        luz = np.clip(1.25 / lejos - .12, 0, 1) * np.clip((self.FILAS - fila) / 14, 0, 1) * np.where(y > .16, 1, .62)
        return sx, sy, luz

    def _sellos(self, e, ancho):
        """Cada tamaño de punto ya dibujado en 16 posiciones dentro del píxel: después solo se copian."""
        if (e, ancho) not in self.sellos:
            radio = (1.45 / (1 + (np.arange(self.FILAS + 1) + .5) * .085) + .28) * e
            medio = (np.arange(4) + .5) / 4 - .5
            grupos, lados = [], np.maximum(1, np.floor(radio + .9)).astype(int)  # hasta dónde llega a pintar
            borde = int(lados.max()) + 1
            ancho_total = ancho + 2 * borde
            for m in np.unique(lados)[::-1]:  # de adelante hacia atrás: cada tamaño son filas seguidas
                dy, dx = (d.ravel() for d in np.mgrid[-m:m + 1, -m:m + 1])
                filas = np.flatnonzero(lados == m)
                lejos = np.sqrt((dy - medio[:, None, None]) ** 2 + (dx - medio[None, :, None]) ** 2)
                tinta = np.clip(radio[filas][:, None, None, None] + .5 - lejos, 0, 1)
                usa = tinta.max(axis=(0, 1, 2)) > .02
                grupos.append((int(filas[0]), int(filas[-1]) + 1, tinta[..., usa].reshape(-1, usa.sum()),
                               dy[usa] * ancho_total + dx[usa]))
            self.sellos = {(e, ancho): (borde, grupos)}
            total = sum((hasta - desde) * len(vecinos) for desde, hasta, _, vecinos in grupos) * self.COLUMNAS
            self.donde, self.cuanto = np.empty(total, np.int64), np.empty(total)  # se usan en cada cuadro sin pedir memoria
        return self.sellos[e, ancho]

    def paintEvent(self, _):
        """Todos los puntos juntos en una sola imagen: dibujarlos de a uno costaba mucho más."""
        e = self.devicePixelRatioF()
        ancho = math.ceil(self.width() * e)
        borde, grupos = self._sellos(e, ancho)
        ancho, alto = ancho + 2 * borde, math.ceil((self.height() - self.pie) * e) + 2 * borde
        sx, sy, luz = self._terreno()
        sx, sy = sx * e + borde - .5, sy * e + borde - .5
        ve = ((luz > .02) & (sx > borde) & (sx < ancho - borde - 1) & (sy > borde) & (sy < alto - borde - 1)).ravel()
        if not ve.any():
            return  # la ventana todavía no tiene tamaño
        x, y = ((d.ravel() * 4 + 2).astype(np.int64) for d in (sx, sy))  # en cuartos de píxel
        sitio, luz = (y >> 2) * ancho + (x >> 2), luz.ravel()
        cual = ((y & 3) << 2 | (x & 3)) + self.sello_de
        hay = 0
        for desde, hasta, tinta, vecinos in grupos:
            i = np.flatnonzero(ve[desde * self.COLUMNAS:hasta * self.COLUMNAS]) + desde * self.COLUMNAS
            antes, hay, forma = hay, hay + len(i) * len(vecinos), (len(i), len(vecinos))
            np.add(sitio[i, None], vecinos, out=self.donde[antes:hay].reshape(forma))
            brillo = self.cuanto[antes:hay].reshape(forma)
            tinta.take(cual[i] - desde * 16, axis=0, out=brillo, mode="clip")
            brillo *= luz[i, None]
        donde, cuanto = self.donde[:hay], self.cuanto[:hay]
        arriba = int(donde.min()) // ancho  # solo la franja donde hay puntos
        donde -= arriba * ancho
        lienzo = np.bincount(donde, cuanto)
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
        self.modo, self.texto, self.grabacion, self.puntos = "nada", "", None, {}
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

    def _puntos(self, e):
        """Los puntos ya dibujados para cada altura de la voz: después solo se copia el trozo de cada columna."""
        if e not in self.puntos:
            dibujos, alto = [], math.ceil(self.ALTO * e)
            for altura in range(self.FILAS // 2 + 2):
                dibujo = QPixmap(math.ceil(220 * e), alto)
                dibujo.setDevicePixelRatio(e)
                dibujo.fill(Qt.transparent)
                p = QPainter(dibujo)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                for f in range(self.FILAS):
                    lejos = abs(f - self.FILAS // 2)
                    p.setBrush(QColor(255, 255, 255, 255 if lejos < altura else 56))
                    r = 1.9 if lejos < altura else 1.2
                    for c in range(self.COLUMNAS):
                        p.drawEllipse(QPointF(62 + c * 6, self.ALTO / 2 + (f - self.FILAS // 2) * 5.4), r, r)
                p.end()
                dibujos.append(dibujo)
            cortes = [round((59 + c * 6) * e) for c in range(self.COLUMNAS + 1)]  # en píxeles enteros: se copia igual
            trozos = [(QRectF(a / e, 0, (b - a) / e, alto / e), QRectF(a, 0, b - a, alto)) for a, b in zip(cortes, cortes[1:])]
            self.puntos = {e: (dibujos, trozos)}
        return self.puntos[e]

    def _cuadro(self):
        if not self.isVisible():
            self.reloj.stop()
            return
        if self.modo == "mensaje":
            self.reloj.stop()  # un texto quieto no se vuelve a dibujar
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
            dibujos, trozos = self._puntos(self.devicePixelRatioF())
            for n, (donde, trozo) in zip(self.niveles, trozos):
                p.drawPixmap(donde, dibujos[min(self.FILAS // 2 + 1, int(n * self.FILAS / 2 + 1.5)) if oyendo else 0], trozo)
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
