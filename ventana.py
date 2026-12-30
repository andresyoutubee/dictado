"""La ventana de Dictado: bienvenida, dictados y ajustes."""
import sys
import threading
import time
import winreg
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

import nucleo
import teclado
from marca import Relieve

RAIZ = Path(__file__).resolve().parent
X_ANDRESITO = "https://x.com/andresyoutubee"
CLAVES_GROQ = "https://console.groq.com/keys"


def etiqueta(texto, nombre=None, ajustar=False):
    e = QLabel(texto)
    e.setTextFormat(Qt.PlainText)
    if nombre:
        e.setObjectName(nombre)
    e.setWordWrap(ajustar)
    return e


def boton(texto, nombre, accion):
    b = QPushButton(texto)
    b.setObjectName(nombre)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: accion())
    return b


def dolares(v):
    decimales = 2 if v >= 0.1 or v == 0 else 3
    return "US$ " + f"{v:.{decimales}f}".replace(".", ",")


def cuenta(n, uno, varios):
    return f"{n:,}".replace(",", ".") + " " + (uno if n == 1 else varios)


class BotonTecla(QPushButton):
    """Lo aprietas, tocas la tecla o el botón del mouse que quieres y queda elegido."""
    aviso = Signal(str)
    elegida = Signal()
    CON = ((Qt.ControlModifier, teclado.CTRL), (Qt.AltModifier, teclado.ALT), (Qt.ShiftModifier, teclado.SHIFT))
    MOUSE = {Qt.MiddleButton: teclado.RUEDA, Qt.BackButton: teclado.ATRAS, Qt.ForwardButton: teclado.ADELANTE}
    SUELTAS = {Qt.Key_Control: "Ctrl", Qt.Key_Alt: "Alt", Qt.Key_Shift: "Shift", Qt.Key_AltGr: "Alt", Qt.Key_Meta: ""}

    def __init__(self, motor):
        super().__init__()
        self.motor, self.esperando, self.lista, self.ctrl_der = motor, False, None, False
        self.setObjectName("elegirTecla")
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: self._terminar() if self.esperando else self._esperar())
        self.poner_nombre()

    def poner_nombre(self):
        self.setText(teclado.nombre_tecla(*teclado.leer_tecla(self.motor.config["tecla"])))

    def _esperar(self):
        self.esperando, self.lista, self.ctrl_der = True, None, False
        self.motor.esperar_tecla(True)
        self.setText("Aprieta la tecla o el botón…")
        self.aviso.emit("Esc para dejar la de antes. En algunas notebooks, F6 es Fn + F6.")
        self.grabKeyboard()
        QApplication.instance().installEventFilter(self)  # el mouse puede estar en cualquier lugar de la ventana

    def _terminar(self, clave=None):
        if not self.esperando:
            return
        self.esperando = False
        self.releaseKeyboard()
        QApplication.instance().removeEventFilter(self)
        aviso = ""
        if clave is None:
            self.motor.esperar_tecla(False)
        elif not self.motor.elegir_tecla(clave):
            aviso = f"Otro programa ya usa {teclado.nombre_tecla(*teclado.leer_tecla(clave))}. Elige otra."
        self.poner_nombre()
        self.aviso.emit(aviso)
        self.elegida.emit()

    def _elegir(self, con, vk):
        problema = teclado.por_que_no(con, vk)
        if problema:
            return self.aviso.emit(problema)
        self.lista = f"{con}+{vk}"
        self.setText(teclado.nombre_tecla(con, vk))
        QTimer.singleShot(1500, lambda lista=self.lista: self.lista == lista and self._terminar(lista))

    def eventFilter(self, quien, e):
        if not self.esperando or e.type() not in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease):
            return False
        if not quien.isWidgetType() or e.button() not in self.MOUSE:
            return False
        if e.type() != QEvent.MouseButtonRelease:
            if not self.lista:
                self._elegir(sum(m for q, m in self.CON if e.modifiers() & q), self.MOUSE[e.button()])
        elif self.lista:
            self._terminar(self.lista)
        return True

    def event(self, e):
        if self.esperando and e.type() == QEvent.ShortcutOverride:
            e.accept()  # Tab, las flechas y los atajos también se pueden elegir
            return True
        if self.esperando and e.type() == QEvent.KeyPress:
            self.keyPressEvent(e)
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if not self.esperando:
            return super().keyPressEvent(e)
        e.accept()
        if e.isAutoRepeat() or self.lista:
            return
        con = sum(m for q, m in self.CON if e.modifiers() & q)
        if e.key() in self.SUELTAS:
            self.ctrl_der = (e.key() == Qt.Key_Control and not con & ~teclado.CTRL
                             and teclado.apretada(teclado.CTRL_DERECHO))
            return
        self.ctrl_der = False
        vk = e.nativeVirtualKey()
        if vk == teclado.ESC and not con:
            return self._terminar()
        self._elegir(con, vk)

    def keyReleaseEvent(self, e):
        if not self.esperando:
            return super().keyReleaseEvent(e)
        e.accept()
        if e.isAutoRepeat():
            return
        if self.lista:  # recién al soltarla: si no, empezaría a dictar en ese momento
            self._terminar(self.lista)
        elif self.ctrl_der and e.key() == Qt.Key_Control:
            self._terminar("ctrl_der")
        elif e.key() in self.SUELTAS:
            self.aviso.emit("Esa sola no. Combínala con otra, como Ctrl + Alt + D.")

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self._terminar()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._terminar()


class Fila(QFrame):
    def __init__(self, entrada, motor):
        super().__init__()
        self.setObjectName("fila")
        self.entrada, self.motor, self.viendo_crudo, self.preguntado = entrada, motor, False, 0.0
        caja = QVBoxLayout(self)
        caja.setContentsMargins(18, 13, 12, 9)
        caja.setSpacing(5)
        pendiente = bool(entrada.get("pendiente"))
        self.cuerpo = etiqueta(entrada["texto"] or "No se pudo transcribir. El audio está guardado.", None, True)
        self.cuerpo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.cuerpo.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        caja.addWidget(self.cuerpo)
        pie = QHBoxLayout()
        pie.setSpacing(2)
        cuando = datetime.fromisoformat(entrada["fecha"])
        hoy = cuando.date() == datetime.now().date()
        pie.addWidget(etiqueta(cuando.strftime("%H:%M" if hoy else "%d-%m, %H:%M"), "hora"))
        pie.addStretch()
        if pendiente:
            b = boton("Reintentar", "chico", lambda: (b.setEnabled(False), motor.reintentar(entrada)))
            b.setEnabled(entrada["id"] not in motor.reintentando)
            pie.addWidget(b)
        else:
            if entrada.get("crudo") and entrada["crudo"] != entrada["texto"]:
                self.ver = boton("Ver sin corregir", "chico", self._alternar)
                pie.addWidget(self.ver)
            self.copiar = boton("Copiar", "chico", self._copiar)
            pie.addWidget(self.copiar)
        self.borrar = boton("Borrar", "chico", self._borrar)
        self.borrar.setEnabled(entrada["id"] not in motor.reintentando)
        pie.addWidget(self.borrar)
        caja.addLayout(pie)

    def _alternar(self):
        self.viendo_crudo = not self.viendo_crudo
        self.cuerpo.setText(self.entrada["crudo" if self.viendo_crudo else "texto"])
        self.ver.setText("Ver corregido" if self.viendo_crudo else "Ver sin corregir")

    def _copiar(self):
        QGuiApplication.clipboard().setText(self.cuerpo.text())
        self.copiar.setText("Copiado")
        QTimer.singleShot(1400, self.copiar, lambda: self.copiar.setText("Copiar"))

    def _borrar(self):
        """El primer clic pregunta y el segundo borra. Un doble clic sin querer no alcanza."""
        ahora = time.monotonic()
        if not self.preguntado:
            self.preguntado = ahora
            self.borrar.setText("Sí, borrar")
            QTimer.singleShot(3000, self.borrar, self._no_borrar)
        elif ahora - self.preguntado > 0.5 and self.entrada["id"] not in self.motor.reintentando:
            self.motor.registro.borrar(self.entrada["id"])
            QTimer.singleShot(0, self.motor.cambio.emit)  # la lista se rehace cuando este clic ya terminó

    def _no_borrar(self):
        self.preguntado = 0.0
        self.borrar.setText("Borrar")


class Ventana(QWidget):
    clave_probada = Signal(str, str)

    def __init__(self, config, registro, motor):
        super().__init__()
        self.config, self.registro, self.motor = config, registro, motor
        self.setObjectName("ventana")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("Dictado")
        self.resize(860, 740)
        self.setMinimumSize(740, 580)
        todo = QVBoxLayout(self)
        todo.setContentsMargins(0, 0, 0, 0)
        todo.setSpacing(0)
        self.barra = QWidget()
        arriba = QHBoxLayout(self.barra)
        arriba.setContentsMargins(30, 18, 26, 8)
        arriba.addWidget(etiqueta("Dictado", "nombre"))
        arriba.addStretch()
        self.nueva = boton("", "nueva", lambda: self.actualizador.instalar())
        self.nueva.hide()
        arriba.addWidget(self.nueva)
        self.paginas = QStackedWidget()
        self.grupo = grupo = QButtonGroup(self)
        self.nav = []
        for i, nombre in enumerate(("Dictados", "Ajustes")):
            b = QPushButton(nombre, checkable=True, checked=i == 0)
            b.setObjectName("nav")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=i: self.ir(n))
            grupo.addButton(b)
            arriba.addWidget(b)
            self.nav.append(b)
        todo.addWidget(self.barra)
        todo.addWidget(self.paginas, 1)
        pie = QHBoxLayout()
        pie.setContentsMargins(30, 6, 22, 10)
        self.cifras = etiqueta("", "cifras")
        pie.addWidget(self.cifras)
        pie.addStretch()
        firma = boton("Andresito", "firma", lambda: QDesktopServices.openUrl(QUrl(X_ANDRESITO)))
        firma.setToolTip("Abrir @andresyoutubee en X")
        firma.setAccessibleName("Andresito en X")
        pie.addWidget(firma)
        todo.addLayout(pie)
        for pagina in (self._dictados(), self._ajustes(), self._bienvenida()):
            self.paginas.addWidget(pagina)
        motor.cambio.connect(self.refrescar)
        self.clave_probada.connect(self._con_clave)
        self.refrescar()
        self.ir(0 if nucleo.claves() else 2)

    def con_actualizador(self, a):
        """El botón «Actualizar» aparece solo cuando hay una versión nueva."""
        self.actualizador = a

        def decir(texto, se_puede):
            self.nueva.setText(texto)
            self.nueva.setEnabled(se_puede)
            self.nueva.show()
        a.hay.connect(lambda v: decir(f"Actualizar a la {v}", True))
        a.avance.connect(lambda n: decir(f"Bajando… {n} %", False))
        a.instalando.connect(lambda: decir("Instalando…", False))
        a.fallo.connect(lambda _: decir("Actualizar otra vez", True))

    def ir(self, pagina):
        if pagina == 1 and not self.motor.grabacion:
            self._listar_micros()  # puede haber uno recién enchufado
        con_clave = bool(nucleo.claves())
        for b in self.nav:
            b.setVisible(con_clave)
        self.pide_clave.setText("Cambia tu clave de Groq" if con_clave else "Falta un paso: tu clave de Groq")
        self.empezar.setText("Guardar" if con_clave else "Empezar")
        self.grupo.setExclusive(pagina != 2)
        if pagina == 2:
            for b in self.nav:
                b.setChecked(False)
        self.cifras.setVisible(pagina != 2)
        self.paginas.setCurrentIndex(pagina)
        if pagina < 2:
            self.nav[pagina].setChecked(True)

    def _portada(self, lema, pie=0):
        """El relieve de lado a lado, con el lema en el cielo y lo demás al pie."""
        portada = Relieve(lambda: self.motor.grabacion.nivel if self.motor.grabacion else 0.0, pie)
        self.motor.empezo.connect(portada.despertar)
        t = QVBoxLayout(portada)
        t.setContentsMargins(30, 10, 30, 4)
        t.addWidget(etiqueta(lema, "lema"))
        t.addStretch()
        return portada, t

    # -- bienvenida
    def _bienvenida(self):
        pagina = QWidget(objectName="pagina")
        caja = QVBoxLayout(pagina)
        caja.setContentsMargins(0, 0, 0, 0)
        portada, _ = self._portada("Habla.\nSe escribe solo.")
        caja.addWidget(portada, 1)
        tarjeta = QFrame(objectName="tarjeta")
        c = QVBoxLayout(tarjeta)
        c.setContentsMargins(24, 20, 24, 22)
        c.setSpacing(12)
        self.pide_clave = etiqueta("", "seccion")
        c.addWidget(self.pide_clave)
        c.addWidget(etiqueta("Groq es quien convierte tu voz en texto. Entra con tu cuenta, crea una clave y pégala aquí. "
                             "Se guarda solo en esta PC.", None, True))
        r = QHBoxLayout()
        r.setSpacing(10)
        r.addWidget(boton("Crear mi clave", "", lambda: QDesktopServices.openUrl(QUrl(CLAVES_GROQ))))
        self.clave_nueva = QLineEdit(placeholderText="gsk_…", echoMode=QLineEdit.Password)
        self.clave_nueva.returnPressed.connect(self._probar)
        r.addWidget(self.clave_nueva, 1)
        self.empezar = boton("Empezar", "principal", self._probar)
        r.addWidget(self.empezar)
        c.addLayout(r)
        self.aviso = etiqueta("", None, True)
        self.aviso.hide()
        c.addWidget(self.aviso)
        margen = QVBoxLayout()
        margen.setContentsMargins(30, 0, 30, 12)
        margen.addWidget(tarjeta)
        caja.addLayout(margen)
        return pagina

    def _probar(self):
        clave = self.clave_nueva.text().strip()
        if not clave or not self.empezar.isEnabled():
            return
        self.empezar.setEnabled(False)
        self.empezar.setText("Probando…")
        threading.Thread(target=lambda: self.clave_probada.emit(clave, self.motor.groq.probar_clave(clave)),
                         daemon=True).start()

    def _con_clave(self, clave, error):
        self.empezar.setEnabled(True)
        self.empezar.setText("Guardar" if nucleo.claves() else "Empezar")
        self.aviso.setText(error)
        self.aviso.setVisible(bool(error))
        if not error:
            nucleo.guardar_clave(clave)
            self.clave_nueva.clear()
            self.ir(0)

    # -- dictados
    def _dictados(self):
        pagina = QWidget(objectName="pagina")
        caja = QVBoxLayout(pagina)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(12)
        portada, t = self._portada("Habla.\nSe escribe solo.", 58)
        portada.setFixedHeight(316)
        r = QHBoxLayout()
        r.setSpacing(14)
        self.tecla = etiqueta("", "tecla")
        r.addWidget(self.tecla)
        self.como = etiqueta("")
        r.addWidget(self.como, 1)
        t.addLayout(r)
        caja.addWidget(portada)
        self.scroll = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        margen = QVBoxLayout()
        margen.setContentsMargins(30, 0, 22, 0)
        margen.addWidget(self.scroll)
        caja.addLayout(margen, 1)
        return pagina

    def refrescar(self):
        mes = self.registro.mes()
        self.cifras.setText("Este mes: " + ", ".join((cuenta(mes["dictados"], "dictado", "dictados"),
                                                      cuenta(mes["palabras"], "palabra", "palabras"),
                                                      dolares(mes["usd"]))))
        self.tecla.setText(teclado.nombre_tecla(*teclado.leer_tecla(self.config["tecla"])))
        un_toque = self.config["al_apretar"] == "toque"
        self.como.setText("Un toque para empezar y otro para terminar.\nEsc: cancelar." if un_toque else
                          "Mantenla, habla y suéltala.\nDos toques: manos libres. Esc: cancelar.")
        if not self.isVisible():
            return
        lista = QWidget(objectName="lista")
        caja = QVBoxLayout(lista)
        caja.setContentsMargins(0, 0, 6, 0)
        caja.setSpacing(8)
        for e in self.registro.entradas[:60]:
            caja.addWidget(Fila(e, self.motor))
        if not self.registro.entradas:
            caja.addSpacing(26)
            vacio = etiqueta(f"Haz la prueba: abre un chat, {'toca' if un_toque else 'mantén'} la tecla y di algo.\nTus dictados quedan guardados aquí.", None, True)
            vacio.setAlignment(Qt.AlignCenter)
            caja.addWidget(vacio)
        caja.addStretch()
        barra = self.scroll.verticalScrollBar()
        donde = barra.value()
        self.scroll.setWidget(lista)
        QTimer.singleShot(0, barra, lambda: barra.setValue(donde))

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.refrescar)

    # -- ajustes
    def _ajustes(self):
        scroll = QScrollArea(widgetResizable=True, horizontalScrollBarPolicy=Qt.ScrollBarAlwaysOff)
        pagina = QWidget(objectName="pagina")
        scroll.setWidget(pagina)
        g = QGridLayout(pagina)
        g.setContentsMargins(30, 14, 28, 12)
        g.setHorizontalSpacing(30)
        g.setVerticalSpacing(20)
        g.setColumnStretch(0, 5)
        g.setColumnStretch(1, 6)
        self.n = 0

        def poner(titulo, ayuda, campo):
            t = QVBoxLayout()
            t.setSpacing(3)
            t.addWidget(etiqueta(titulo))
            if ayuda:
                t.addWidget(etiqueta(ayuda, "suave", True))
            t.addStretch()
            g.addLayout(t, self.n, 0)
            g.addWidget(campo, self.n, 1, Qt.AlignTop)
            self.n += 1

        def lista(opciones, clave, despues=None):
            c = QComboBox()
            c.wheelEvent = lambda e: e.ignore()
            for valor, nombre in opciones:
                c.addItem(nombre, valor)
            c.setCurrentIndex(max(0, c.findData(self.config[clave])))
            c.activated.connect(lambda: (self.config.poner(clave, c.currentData()), despues and despues()))
            return c

        tecla, aviso = BotonTecla(self.motor), etiqueta("", "suave", True)
        tecla.aviso.connect(lambda t: (aviso.setText(t), aviso.setVisible(bool(t))))
        tecla.elegida.connect(self.refrescar)
        aviso.hide()
        campo = QWidget()
        c = QVBoxLayout(campo)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(6)
        c.addWidget(tecla)
        c.addWidget(aviso)
        poner("Tecla para dictar", "Aprieta aquí al lado y después la tecla que quieras, o un botón del mouse.", campo)
        poner("Cómo usarla", None, lista([("mantener", "Mantenerla apretada mientras hablo"),
                                          ("toque", "Un toque para empezar y otro para terminar")], "al_apretar",
                                         lambda: (self.motor.cambiar_tecla(), self.refrescar())))
        self.micros = lista([("", "El que usa Windows")], "microfono", self.motor.cambiar_micro)
        self._listar_micros()
        poner("Micrófono", None, self.micros)
        listo = QCheckBox("Siempre listo")
        listo.setChecked(self.config["siempre_listo"])
        listo.toggled.connect(lambda si: (self.config.poner("siempre_listo", si), self.motor.cuidar_micro()))
        poner("Empezar a hablar enseguida", "El micrófono tarda hasta medio segundo en abrir. Siempre listo no pierde la "
              "primera palabra, pero Windows lo muestra en uso todo el tiempo.", listo)
        poner("Idioma", None, lista([("es", "Español"), ("en", "Inglés"), ("pt", "Portugués"),
                                     ("auto", "Detectar solo")], "idioma"))
        poner("Corrección con IA", "Arregla puntuación, muletillas y palabras mal oídas. La precisa respeta mejor "
              "tu forma de hablar.",
              lista([("precisa", "Precisa"), ("economica", "Económica"), ("no", "Apagada")], "correccion"))
        tope = QDoubleSpinBox(prefix="US$ ", decimals=2, singleStep=0.1, minimum=0, maximum=50,
                              value=float(self.config["tope_usd"]))
        tope.setButtonSymbols(QDoubleSpinBox.NoButtons)
        tope.wheelEvent = lambda e: e.ignore()
        tope.valueChanged.connect(lambda v: self.config.poner("tope_usd", v))
        poner("Tope de la corrección precisa", "Si el mes llega a este gasto, sigue con la económica.", tope)
        voc = QPlainTextEdit(self.config["vocabulario"])
        voc.setFixedHeight(92)
        voc.setTabChangesFocus(True)
        voc.textChanged.connect(lambda: self.config.poner("vocabulario", voc.toPlainText()))
        poner("Tus palabras", "Nombres y marcas que suele oír mal, separados por comas.", voc)
        arranque = QCheckBox("Abrir al prender la PC")
        arranque.setChecked(inicio_activo())
        arranque.toggled.connect(poner_inicio)
        poner("Inicio", None, arranque)
        poner("Clave de Groq", "Se guarda solo en esta PC.",
              boton("Cambiar la clave", "", lambda: self.ir(2)))
        poner("Historial", "Se guarda solo en esta PC.", boton("Borrar historial", "", self._borrar))
        g.setRowStretch(self.n, 1)
        return scroll

    def _listar_micros(self):
        elegido, hay = self.config["microfono"], nucleo.microfonos()
        self.micros.clear()
        self.micros.addItem("El que usa Windows", "")
        for m in hay:
            self.micros.addItem(m, m)
        if elegido and elegido not in hay:
            self.micros.addItem(f"{elegido} (desconectado)", elegido)
        self.micros.setCurrentIndex(max(0, self.micros.findData(elegido)))

    def _borrar(self):
        caja = QMessageBox(QMessageBox.NoIcon, "Borrar historial",
                           "Se borran todos los textos guardados. No se puede deshacer.", parent=self)
        si = caja.addButton("Borrar historial", QMessageBox.DestructiveRole)
        caja.addButton("Cancelar", QMessageBox.RejectRole)
        caja.exec()
        if caja.clickedButton() is si:
            self.registro.vaciar()
            self.refrescar()

    def closeEvent(self, e):
        e.ignore()
        self.hide()

    def traer(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()


# ---------------------------------------------------------------- inicio con Windows

RUTA_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def inicio_activo():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUTA_RUN) as k:
            return bool(winreg.QueryValueEx(k, "Dictado")[0])
    except OSError:
        return False


def poner_inicio(si):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUTA_RUN) as k:
        if si:
            if getattr(sys, "frozen", False):
                orden = f'"{sys.executable}" --oculto'
            else:
                orden = f'"{Path(sys.executable).with_name("pythonw.exe")}" "{RAIZ / "dictado.pyw"}" --oculto'
            winreg.SetValueEx(k, "Dictado", 0, winreg.REG_SZ, orden)
        else:
            try:
                winreg.DeleteValue(k, "Dictado")
            except OSError:
                pass
