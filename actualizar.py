"""Mira en GitHub si hay una versión nueva de Dictado y la instala con un clic."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path

import httpx
from PySide6.QtCore import QObject, QTimer, Signal

VERSION = "1.0.2"  # la única que hay que cambiar para publicar; la etiqueta de GitHub tiene que ser la misma
API = "https://api.github.com/repos/andresyoutubee/dictado/releases/latest"
BAJADAS = "https://github.com/andresyoutubee/dictado/releases/download/"
CARPETA = Path(tempfile.gettempdir()) / "dictado-actualizar"


def numeros(version):
    return tuple(map(int, re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version).groups()))


def buscar():
    """Los datos de la versión nueva, o nada si ya tienes la última."""
    r = httpx.get(API, timeout=15, follow_redirects=True)
    r.raise_for_status()
    dato = r.json()
    if numeros(dato["tag_name"]) <= numeros(VERSION):
        return None
    for a in dato["assets"]:
        huella = a.get("digest") or ""
        if a["name"] == "Instalar-Dictado.exe" and huella.startswith("sha256:") and a["browser_download_url"].startswith(BAJADAS):
            return {"version": dato["tag_name"].lstrip("v"), "enlace": a["browser_download_url"], "bytes": a["size"],
                    "huella": huella[7:]}
    return None


def bajar(nueva, avance):
    """Baja el instalador y comprueba que haya llegado entero y sin cambios."""
    shutil.rmtree(CARPETA, ignore_errors=True)
    CARPETA.mkdir(parents=True, exist_ok=True)
    archivo, suma, van, dicho = CARPETA / "Instalar-Dictado.exe", hashlib.sha256(), 0, -1
    with httpx.stream("GET", nueva["enlace"], timeout=30, follow_redirects=True) as r, open(archivo, "wb") as f:
        r.raise_for_status()
        for parte in r.iter_bytes(1 << 16):
            f.write(parte)
            suma.update(parte)
            van += len(parte)
            if van > nueva["bytes"]:
                break
            if van * 100 // nueva["bytes"] != dicho:
                dicho = van * 100 // nueva["bytes"]
                avance(dicho)
    if van != nueva["bytes"] or suma.hexdigest() != nueva["huella"]:
        archivo.unlink()
        raise ValueError("el instalador llegó incompleto")
    return archivo


class Actualizador(QObject):
    hay = Signal(str)
    avance = Signal(int)
    instalando = Signal()
    fallo = Signal(str)
    _encontrada = Signal(dict)
    _bajado = Signal(str)

    def __init__(self, motor):
        super().__init__()
        self.motor, self.nueva, self.ocupado = motor, None, False
        self._encontrada.connect(self._con_nueva)
        self._bajado.connect(self._instalar)
        self.fallo.connect(lambda _: setattr(self, "ocupado", False))
        self.reloj = QTimer(self, interval=6 * 3600 * 1000, timeout=self.mirar)

    def empezar(self):
        if getattr(sys, "frozen", False):  # corriendo desde el código no hay nada instalado que reemplazar
            self.reloj.start()
            QTimer.singleShot(8000, self.mirar)

    def mirar(self):
        if not self.ocupado:
            threading.Thread(target=self._mirar, daemon=True).start()

    def _mirar(self):
        try:
            nueva = buscar()
        except Exception:  # sin internet o GitHub caído: se vuelve a mirar más tarde
            return
        if nueva:
            self._encontrada.emit(nueva)

    def _con_nueva(self, nueva):
        if not self.ocupado and nueva != self.nueva:
            self.nueva = nueva
            self.hay.emit(nueva["version"])

    def instalar(self):
        if self.ocupado or not self.nueva:
            return
        self.ocupado = True
        self.avance.emit(0)
        threading.Thread(target=self._bajar, daemon=True).start()

    def _bajar(self):
        try:
            self._bajado.emit(str(bajar(self.nueva, self.avance.emit)))
        except Exception:
            traceback.print_exc()
            self.fallo.emit("No se pudo bajar la versión nueva. Prueba otra vez")

    def _instalar(self, archivo):
        if self.motor.ocupado():  # primero termina lo que estás dictando
            QTimer.singleShot(400, lambda: self._instalar(archivo))
            return
        # El instalador no puede heredar lo que el empaquetado dejó en el entorno: el Dictado nuevo abriría mal
        entorno = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI", "PYINSTALLER", "QT_", "QML"))}
        entorno["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        try:
            proceso = subprocess.Popen([archivo, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/ABRIR=1"],
                                       env=entorno, cwd=CARPETA)
        except OSError:
            traceback.print_exc()
            self.fallo.emit("Windows no dejó abrir el instalador")
            return
        self.instalando.emit()
        self._esperar(proceso)

    def _esperar(self, proceso):
        """Si todo va bien, el instalador cierra este Dictado y abre el nuevo: aquí no se llega al final."""
        if proceso.poll() is None:
            QTimer.singleShot(500, lambda: self._esperar(proceso))
        else:
            self.fallo.emit("No se pudo instalar la versión nueva. Prueba otra vez")
