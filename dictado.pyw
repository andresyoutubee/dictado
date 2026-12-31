"""Dictado: aprietas una tecla, hablas y el texto corregido aparece donde está el cursor."""
import os
import queue
import sys
import threading
import time
import traceback
from collections import deque
from datetime import datetime
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy abre un hilo por núcleo y aquí no los usa
import teclado

if __name__ == "__main__" and "--mouse" in sys.argv:  # el proceso que cuida el botón del mouse no necesita nada más
    con, vk, senal, padre = sys.argv[sys.argv.index("--mouse") + 1:]
    teclado.vigilar_mouse(int(con), int(vk), senal, int(padre))
    sys.exit()

from PySide6.QtCore import QLocale, QMimeData, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

import actualizar
import marca
import nucleo
from marca import Pastilla
from ventana import Ventana

RAIZ = Path(__file__).resolve().parent
CANAL = "dictado-comunidad" + ("-prueba" if os.environ.get("DICTADO_DATOS") else "")

# ---------------------------------------------------------------- motor

class Motor(QObject):
    """Une la tecla, el micrófono, Groq y el pegado."""
    audio_listo = Signal(object)
    fallo_micro = Signal(object, str)
    texto_listo = Signal(dict)
    vacio = Signal()
    fallo_groq = Signal(str)
    cambio = Signal()
    tecla_abajo = Signal()
    empezo = Signal()

    def __init__(self, config, registro, pastilla):
        super().__init__()
        self.config, self.registro, self.pastilla = config, registro, pastilla
        self.groq = nucleo.Groq(config, registro)
        self.grabacion, self.pausado, self.eligiendo, self.en_cola, self.gatillo = None, False, False, 0, None
        self.cola, self.por_pegar = queue.Queue(), deque()
        self._pegando, self._ultimo_pegado, self.reintentando = False, None, set()
        self.audio_listo.connect(self._encolar)
        self.fallo_micro.connect(self._sin_micro)
        self.texto_listo.connect(self._con_texto)
        self.vacio.connect(lambda: self._cerrar_uno("No oí tu voz. Revisa el micrófono", 3500))
        self.fallo_groq.connect(lambda e: self._cerrar_uno(e, 4500))
        self.reloj = QTimer(self, interval=20, timeout=self._paso)  # solo anda mientras hace falta mirar la tecla
        self.reloj.setTimerType(Qt.PreciseTimer)
        self.tecla_abajo.connect(self.despertar)
        self.cambiar_tecla()
        threading.Thread(target=self._trabajar, daemon=True).start()
        self.cuidador = QTimer(self, interval=2000, timeout=self.cuidar_micro)
        self.cuidador.start()

    def cuidar_micro(self):
        """Con «siempre listo», mantiene abierto el micrófono; apagado o en pausa, lo suelta."""
        if self.config["siempre_listo"] and not self.pausado:
            if not self.grabacion:
                threading.Thread(target=nucleo.LISTO.cuidar, args=(self.config["microfono"],), daemon=True).start()
        elif nucleo.LISTO.canal and not self.grabacion:
            threading.Thread(target=nucleo.LISTO.apagar, daemon=True).start()

    def cambiar_micro(self):
        nucleo.LISTO.firma = None
        self.cuidar_micro()

    def _cortar(self):
        if self.grabacion:
            self.grabacion.cancelar()
            self.grabacion = None
            self._reposo()

    def cambiar_tecla(self):
        self._cortar()  # la tecla que la iba a terminar ya no existe
        if self.gatillo:
            self.gatillo.cerrar()
        if self.pausado or self.eligiendo:  # la tecla queda libre para los demás programas
            return
        self.gatillo = teclado.Gatillo(self.config["tecla"], self.config["al_apretar"] == "toque", self.tecla_abajo.emit)
        self.despertar()
        if self.gatillo.atajo and self.gatillo.atajo.ocupada:
            self.pastilla.mensaje(f"Otro programa ya usa {self.gatillo.nombre}", 5000)

    def elegir_tecla(self, clave):
        """Falso si otro programa ya la tiene reservada: en ese caso queda la de antes."""
        antes, self.eligiendo = self.config["tecla"], False
        self.config.poner("tecla", clave)
        self.cambiar_tecla()
        if self.pausado or not (self.gatillo.atajo and self.gatillo.atajo.ocupada):
            return True
        self.config.poner("tecla", antes)
        self.cambiar_tecla()
        return False

    def esperar_tecla(self, si):
        """Mientras eliges otra tecla, la actual no dicta."""
        self.eligiendo = si
        self.cambiar_tecla()

    def ocupado(self):
        return bool(self.grabacion or self.en_cola or self.por_pegar or self._pegando)

    def pausar(self, si):
        self.pausado = si
        self.cambiar_tecla()
        self.cuidar_micro()

    # -- grabar
    def despertar(self):
        if not self.reloj.isActive():
            self.reloj.start(20)
            self._paso()

    def _paso(self):
        if self.pausado or self.eligiendo:
            self.reloj.stop()
            return
        orden = self.gatillo.paso()
        self.gatillo.cuidar_esc()
        if self._ultimo_pegado and (self.gatillo.tocaste_algo() or time.monotonic() - self._ultimo_pegado[1] > 120):
            self._ultimo_pegado = None
        if orden == "empezar":
            self.grabacion = nucleo.Grabacion(self.config["microfono"], self.audio_listo.emit, self.fallo_micro.emit)
            self.pastilla.grabando(self.grabacion)
            self.empezo.emit()
            self.groq.precalentar()
        elif orden == "libre":
            self.pastilla.manos_libres()
        elif orden == "terminar" and self.grabacion:
            self.grabacion.terminar()
            self.grabacion = None
            self.pastilla.pensando()
        elif orden == "cancelar":
            self._cortar()
        cada = self.gatillo.cada() or (30 if self._ultimo_pegado else 0)
        if not cada:
            self.reloj.stop()
        elif cada != self.reloj.interval():
            self.reloj.setInterval(cada)

    def _reposo(self):
        self.pastilla.pensando() if self.en_cola else self.pastilla.ocultar()

    def _sin_micro(self, grabacion, error):
        if self.grabacion and self.grabacion is not grabacion:
            return  # falló una anterior: la de ahora sigue
        self.grabacion = None
        self.gatillo.estado = "quieto"
        self.pastilla.mensaje(error, 4500)

    # -- transcribir (en orden, uno por vez)
    def _encolar(self, dato):
        grabacion, audio, ogg = dato
        if grabacion is self.grabacion:
            self.grabacion = None  # terminó sola: llegó al máximo de tiempo sin que la soltaras
            self.gatillo.estado = "quieto"
        self.en_cola += 1
        if not self.grabacion:
            self.pastilla.pensando()
        self.cola.put({"grabado": (audio, ogg)})

    def reintentar(self, entrada):
        if not entrada.get("pendiente") or entrada["id"] in self.reintentando:
            return
        self.reintentando.add(entrada["id"])
        self.en_cola += 1
        self.pastilla.pensando()
        self.cola.put({"entrada": entrada})

    def _trabajar(self):
        while True:
            tarea = self.cola.get()
            try:
                self._transcribir(tarea)
            except Exception:  # el hilo no puede morir: sin él no hay más dictados
                traceback.print_exc()
                self.fallo_groq.emit("No se pudo completar el dictado")
            finally:
                self.reintentando.discard(tarea.get("entrada", {}).get("id"))

    def _transcribir(self, tarea):
        previa = tarea.get("entrada")
        if previa:
            archivo = nucleo.PENDIENTES / previa["pendiente"]
            try:
                ogg, segundos = archivo.read_bytes(), previa["segundos"]
            except OSError:
                self.registro.cambiar(previa["id"], pendiente="", texto="(El audio guardado ya no está)")
                self.fallo_groq.emit("El audio guardado ya no está")
                return
        else:
            audio, ogg = tarea["grabado"]
            if not nucleo.hay_voz(audio):
                self.vacio.emit()
                return
            segundos = len(audio) / nucleo.HZ
            nucleo.guardar_audio(ogg, self.config["guardar_audios"])
        try:
            crudo, otra = self.groq.transcribir(ogg, segundos)
        except nucleo.SinTexto:
            if previa:
                archivo.unlink(missing_ok=True)
                self.registro.cambiar(previa["id"], pendiente="", texto="(No se oyó nada)")
            self.vacio.emit()
            return
        except Exception as e:  # sea cual sea la falla, el audio no se pierde
            motivo = str(e)
            if not isinstance(e, nucleo.FallaGroq):
                traceback.print_exc()
                motivo = "Falló la transcripción"
            if not previa:
                nucleo.PENDIENTES.mkdir(parents=True, exist_ok=True)
                nombre = datetime.now().strftime("%Y%m%d-%H%M%S-%f.ogg")
                (nucleo.PENDIENTES / nombre).write_bytes(ogg)
                self.registro.agregar({"texto": "", "crudo": "", "segundos": round(segundos, 1), "pendiente": nombre})
            self.fallo_groq.emit(f"{motivo}. Quedó guardado para reintentar")
            return
        texto = self.groq.corregir(crudo, otra)
        oido = {"crudo": crudo, **({"otra": otra} if otra else {})}
        self.registro.sumar(0, segundos, len(texto.split()), 1)
        if previa:
            self.registro.cambiar(previa["id"], texto=texto, pendiente="", **oido)
            archivo.unlink(missing_ok=True)
            self.texto_listo.emit({"texto": texto, "copiar": True})
        else:
            self.registro.agregar({"texto": texto, **oido, "segundos": round(segundos, 1)})
            self.texto_listo.emit({"texto": texto})

    def _cerrar_uno(self, aviso=None, ms=2200):
        self.en_cola = max(0, self.en_cola - 1)
        self.cambio.emit()
        if self.grabacion:
            return
        self.pastilla.mensaje(aviso, ms) if aviso else self._reposo()

    # -- pegar
    def _con_texto(self, dato):
        if dato.get("copiar"):  # un reintento se pide desde la ventana: no hay dónde pegar
            QGuiApplication.clipboard().setText(dato["texto"])
            self._cerrar_uno("Listo, copiado")
            return
        self.por_pegar.append(dato["texto"])
        self._cerrar_uno()
        self._pegar_siguiente()

    def _pegar_siguiente(self, espera=0):
        if self._pegando and not espera:
            return
        if not self.por_pegar:
            self._pegando = False
            return
        self._pegando = True
        if teclado.modificador_apretado():  # con Ctrl o Shift abajo saldría otro atajo
            QTimer.singleShot(40, lambda: self._pegar_siguiente(espera + 1))
            return
        if not teclado.portapapeles_libre() and espera < 80:
            QTimer.singleShot(40, lambda: self._pegar_siguiente(espera + 1))
            return
        try:
            self._pegar()
        except Exception:  # un pegado que falla no puede frenar a los que siguen
            traceback.print_exc()
            self.pastilla.mensaje("No se pudo pegar. El texto está en el historial", 4500)
            self._pegando = False
            QTimer.singleShot(40, self._pegar_siguiente)

    def _pegar(self):
        tablero = QGuiApplication.clipboard()
        if teclado.ventana_de_administrador():
            tablero.setText(" ".join(self.por_pegar))
            self.por_pegar.clear()
            self._pegando = False
            self.pastilla.mensaje("Copiado: pégalo con Ctrl + V", 4000)
            return
        texto, ventana = self.por_pegar.popleft(), teclado.ventana_delante()
        if self._ultimo_pegado and self._ultimo_pegado[0] == ventana and time.monotonic() - self._ultimo_pegado[1] < 120:
            texto = " " + texto  # sigue justo después del dictado anterior
        antes = self._copiar_tablero(tablero.mimeData())
        nuevo = QMimeData()
        nuevo.setText(texto)
        nuevo.setData('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"', b"\1\0\0\0")
        tablero.setMimeData(nuevo)
        if not tablero.ownsClipboard():  # si no entró, Ctrl + V pegaría otra cosa
            raise RuntimeError("Windows no dejó escribir en el portapapeles")
        version = teclado.version_portapapeles()

        def apretar():
            if teclado.modificador_apretado():
                QTimer.singleShot(40, apretar)
                return
            teclado.ctrl_v()
            self._ultimo_pegado = (ventana, time.monotonic())
            self.despertar()
            QTimer.singleShot(1500, devolver)  # con la PC cargada, el otro programa puede tardar en leerlo

        def devolver():
            if antes is not None and teclado.version_portapapeles() == version:
                tablero.setMimeData(antes)
            self._pegar_siguiente(1)
        QTimer.singleShot(30, apretar)

    @staticmethod
    def _copiar_tablero(viejo):
        """Guarda lo que tenías copiado para devolverlo después de pegar."""
        if viejo is None or not viejo.formats():
            return None
        copia = QMimeData()
        if viejo.hasImage():
            copia.setImageData(viejo.imageData())
        for f in viejo.formats():
            if f != "application/x-qt-image":
                copia.setData(f, viejo.data(f))
        return copia


# ---------------------------------------------------------------- arranque

def main():
    if sys.stderr is None:  # con pythonw no hay consola: los errores van a un archivo
        nucleo.DATOS.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(nucleo.DATOS / "errores.log", "a", encoding="utf-8", buffering=1)
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Dictado.Comunidad")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    otro = QLocalSocket()
    otro.connectToServer(CANAL)
    if otro.waitForConnected(300):  # ya está abierto: solo se muestra su ventana
        otro.write(b"mostrar")
        otro.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(CANAL)
    servidor = QLocalServer()
    servidor.listen(CANAL)
    icono = QIcon(str(RAIZ / "dictado.ico"))
    app.setWindowIcon(icono)
    app.setStyle("Fusion")
    marca.poner_letras()
    app.setStyleSheet(marca.ESTILO.replace("RAIZ", RAIZ.as_posix()))
    QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.Argentina))

    config, registro = nucleo.Config(), nucleo.Registro()
    pastilla = Pastilla()
    motor = Motor(config, registro, pastilla)
    ventana = Ventana(config, registro, motor)
    servidor.newConnection.connect(lambda: (servidor.nextPendingConnection(), ventana.traer()))

    bandeja = QSystemTrayIcon(icono, toolTip=f"Dictado {actualizar.VERSION}")
    menu = QMenu()
    menu.addAction("Abrir", ventana.traer)
    menu.addAction("Copiar último dictado", lambda: next(
        (QGuiApplication.clipboard().setText(e["texto"]) for e in registro.entradas if e.get("crudo")), None))
    pausa = QAction("Pausar", menu, checkable=True)
    pausa.toggled.connect(motor.pausar)
    menu.addAction(pausa)
    menu.addSeparator()
    menu.addAction("Salir", app.quit)
    bandeja.setContextMenu(menu)
    bandeja.activated.connect(lambda r: r == QSystemTrayIcon.Trigger and ventana.traer())
    bandeja.show()
    motor.cuidar_micro()

    def avisar_version(version):
        if config.get("avisada") != version and not ventana.isActiveWindow():  # una sola vez por versión
            config.poner("avisada", version)
            bandeja.showMessage("Hay una versión nueva de Dictado", "Ábrelo y aprieta Actualizar.", icono)
    nuevas = actualizar.Actualizador(motor)
    ventana.con_actualizador(nuevas)
    nuevas.hay.connect(avisar_version)
    nuevas.instalando.connect(bandeja.hide)
    nuevas.fallo.connect(lambda e: (bandeja.show(), pastilla.mensaje(e, 4500)))
    bandeja.messageClicked.connect(ventana.traer)
    nuevas.empezar()
    if "--actualizado" in sys.argv:
        pastilla.mensaje(f"Listo, ya tienes la {actualizar.VERSION}", 4500)
    if "--oculto" not in sys.argv:
        ventana.traer()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
