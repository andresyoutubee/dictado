# Arma la carpeta del programa con todo adentro (Python incluido).
import re
from pathlib import Path

RAIZ = Path(SPECPATH).parent
version = re.search(r'^VERSION = "([\d.]+)"', (RAIZ / "actualizar.py").read_text(encoding="utf-8"), re.M).group(1)
datos_exe = RAIZ / "armar" / "build" / "version.txt"
datos_exe.parent.mkdir(exist_ok=True)
datos_exe.write_text((RAIZ / "armar" / "version.txt").read_text(encoding="utf-8").replace("PUNTOS", version)
                     .replace("COMAS", str((*map(int, version.split(".")), 0))), encoding="utf-8")
SOBRA = ("opengl32sw", "qt6pdf", "qt6quick", "qt6qml", "qt6virtualkeyboard", "qtuiotouchplugin", "qt6svg", "qsvg",
         "qdirect2d", "qminimal", "qoffscreen", "qgif", "qtga", "qtiff", "qwbmp", "qwebp", "qicns", "qt6opengl",
         "translations")

a = Analysis([str(RAIZ / "dictado.pyw")], pathex=[str(RAIZ)],
             datas=[(str(RAIZ / "img"), "img"), (str(RAIZ / "dictado.ico"), "."), (str(RAIZ / "armar" / "LICENCIAS.txt"), ".")],
             excludes=["tkinter", "PIL", "unittest", "pydoc", "test", "setuptools", "pip", "rich", "pygments", "click"])
quitar = lambda lista: [x for x in lista if not any(s in x[0].lower() for s in SOBRA)]
a.binaries, a.datas = quitar(a.binaries), quitar(a.datas)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Dictado", icon=str(RAIZ / "dictado.ico"),
          console=False, upx=False, version=str(datos_exe))
COLLECT(exe, a.binaries, a.datas, name="Dictado", upx=False)
