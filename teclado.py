"""Windows: leer la tecla de dictado y pegar el texto donde está el cursor."""
import ctypes
import ctypes.wintypes as w
import gc
import os
import subprocess
import sys
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

ESPACIO, CTRL_DERECHO = 0x20, 0xA3
ALT, CTRL, SHIFT = 1, 2, 4  # los números que usa Windows para las combinaciones
_CONOCIDAS = {"ctrl_espacio": (CTRL, ESPACIO), "ctrl_der": (0, CTRL_DERECHO), "f8": (0, 0x77), "f9": (0, 0x78),
              "pausa": (0, 0x13)}
RUEDA, ATRAS, ADELANTE = MOUSE = (0x04, 0x05, 0x06)
_NOMBRES = {RUEDA: "Rueda del mouse", ATRAS: "Botón atrás del mouse", ADELANTE: "Botón adelante del mouse",
            0x14: "Bloq Mayús", 0x90: "Bloq Num", 0x5D: "Menú", 0xAD: "Silencio", 0xAE: "Bajar volumen",
            0xAF: "Subir volumen", 0xB0: "Siguiente", 0xB1: "Anterior", 0xB2: "Detener", 0xB3: "Reproducir",
            0x08: "Retroceso", 0x09: "Tab", 0x0D: "Enter", 0x13: "Pausa", 0x20: "Espacio", 0x21: "Re Pág",
            0x22: "Av Pág", 0x23: "Fin", 0x24: "Inicio", 0x25: "Flecha izquierda", 0x26: "Flecha arriba",
            0x27: "Flecha derecha", 0x28: "Flecha abajo", 0x2D: "Insert", 0x2E: "Supr", 0x91: "Bloq Despl",
            0xA3: "Ctrl derecho", 0x6A: "Num *", 0x6B: "Num +", 0x6D: "Num -", 0x6E: "Num .", 0x6F: "Num /"}
ESC = 0x1B
JUEGOS = {"cod.exe"}  # con uno de estos delante, la tecla es del juego
_MODIFICADORES = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, Windows
_NO_CUENTAN = {0x01, 0x02, 0x04, 0x05, 0x06, 0x11, 0xA2, 0xA3}

user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def apretada(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class _UltimaEntrada(ctypes.Structure):
    _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]


def hubo_entrada():
    """Alguien tocó el teclado o el mouse en el último medio segundo. Preguntarlo no cuesta nada."""
    entrada = _UltimaEntrada(ctypes.sizeof(_UltimaEntrada))
    user32.GetLastInputInfo(ctypes.byref(entrada))
    return (kernel32.GetTickCount() - entrada.dwTime) & 0xFFFFFFFF < 500


def otras_apretadas():
    return {vk for vk in range(0x08, 0xFF) if vk not in _NO_CUENTAN and apretada(vk)}


# ---------------------------------------------------------------- qué tecla es

def leer_tecla(clave):
    """De lo guardado en los ajustes («ctrl_espacio», «0+117») a (combinación, tecla)."""
    if clave in _CONOCIDAS:
        return _CONOCIDAS[clave]
    try:
        con, vk = map(int, clave.split("+"))
        if not por_que_no(con, vk):
            return con, vk
    except (AttributeError, ValueError):
        pass
    return _CONOCIDAS["ctrl_espacio"]


def nombre_tecla(con, vk):
    if vk in _NOMBRES:
        nombre = _NOMBRES[vk]
    elif 0x70 <= vk <= 0x87:
        nombre = f"F{vk - 0x6F}"
    elif 0x60 <= vk <= 0x69:
        nombre = f"Num {vk - 0x60}"
    else:
        letra = user32.MapVirtualKeyW(vk, 2) & 0xFFFF
        nombre = chr(letra).upper() if letra > 32 else f"Tecla {vk}"
    return " + ".join([n for n, m in (("Ctrl", CTRL), ("Alt", ALT), ("Shift", SHIFT)) if con & m] + [nombre])


def _hace_falta(vk):
    """Si dictaras con esa tecla sola, te quedarías sin ella para escribir o moverte por el texto."""
    if vk in (0x08, 0x09, 0x0D, ESPACIO, 0x25, 0x26, 0x27, 0x28):
        return True
    if vk in MOUSE or 0x60 <= vk <= 0x6F:  # el teclado numérico está repetido arriba
        return False
    letra = user32.MapVirtualKeyW(vk, 2)
    return bool(letra & 0x80000000) or chr(letra & 0xFFFF).isalnum() or (letra > 32 and chr(letra & 0xFFFF) in ",.-;:'\"")


def por_que_no(con, vk):
    """Por qué no se puede dictar con esa tecla, o nada si se puede."""
    if vk not in MOUSE and not 0x08 <= vk < 0xFF or con & ~7:
        return "Esa no se puede usar. Prueba F6 o un botón del mouse."
    if vk == 0x7B and not con:
        return "Windows se guarda F12. Elige otra."
    if _hace_falta(vk) and not con & (CTRL | ALT):
        return f"{nombre_tecla(0, vk)} sola no, la necesitas para escribir. Prueba F6 o el mouse."
    if (con == CTRL and vk in b"ACVXZ") or (con & ALT and vk in (0x09, 0x73)) or vk == ESC:
        return f"{nombre_tecla(con, vk)} ya tiene otro uso. Elige otra."
    return ""


def ventana_delante():
    return user32.GetForegroundWindow()


# ---------------------------------------------------------------- pegar

class _Tecla(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("ki", _Tecla), ("mi", _Mouse)]


class _Entrada(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _Union)]


user32.SendInput.argtypes = [w.UINT, ctypes.POINTER(_Entrada), ctypes.c_int]
user32.SendInput.restype = w.UINT


def enviar_teclas(*eventos):
    """Cada evento es (vk, soltar)."""
    lista = (_Entrada * len(eventos))()
    for e, (vk, soltar) in zip(lista, eventos):
        e.type = 1
        e.u.ki = _Tecla(vk, user32.MapVirtualKeyW(vk, 0), (2 if soltar else 0) | (1 if vk == 0xA3 else 0), 0, 0)
    return user32.SendInput(len(eventos), lista, ctypes.sizeof(_Entrada)) == len(eventos)


def modificador_apretado():
    return any(apretada(vk) for vk in _MODIFICADORES)


def ctrl_v():
    return enviar_teclas((0x11, False), (0x56, False), (0x56, True), (0x11, True))


user32.GetClipboardSequenceNumber.restype = w.DWORD
user32.OpenClipboard.argtypes = [w.HWND]


def portapapeles_libre():
    """Falso mientras otro programa lo tiene tomado: en ese momento no se puede leer ni escribir."""
    if not user32.OpenClipboard(None):
        return False
    user32.CloseClipboard()
    return True


def version_portapapeles():
    return user32.GetClipboardSequenceNumber()


user32.GetForegroundWindow.restype = w.HWND
user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
kernel32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel32.OpenProcess.restype = w.HANDLE
kernel32.CloseHandle.argtypes = [w.HANDLE]
advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]


def ventana_de_administrador():
    """Windows no deja pegar por programa en ventanas abiertas como administrador."""
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    proceso = kernel32.OpenProcess(0x1000, False, pid.value)
    if not proceso:
        return ctypes.get_last_error() == 5
    ficha = w.HANDLE()
    ok = advapi32.OpenProcessToken(proceso, 0x0008, ctypes.byref(ficha))
    negado = not ok and ctypes.get_last_error() == 5
    if ok:
        kernel32.CloseHandle(ficha)
    kernel32.CloseHandle(proceso)
    return negado


# ---------------------------------------------------------------- reservar la tecla

user32.MsgWaitForMultipleObjects.argtypes = [w.DWORD, ctypes.c_void_p, w.BOOL, w.DWORD, w.DWORD]
user32.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
user32.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
user32.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
user32.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, w.WPARAM, w.LPARAM]
kernel32.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]


def programa_delante():
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    proceso = kernel32.OpenProcess(0x1000, False, pid.value)
    if not proceso:
        return ""
    ruta, largo = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
    kernel32.QueryFullProcessImageNameW(proceso, 0, ruta, ctypes.byref(largo))
    kernel32.CloseHandle(proceso)
    return ruta.value.rsplit("\\", 1)[-1].lower()


class Atajo:
    """Reserva la tecla en Windows: así no le llega al programa donde estás escribiendo."""

    def __init__(self, con, vk, avisar=lambda: None):
        self.con, self.vk, self.avisar = con, vk, avisar
        self.piden = [v for v, m in ((0x11, CTRL), (0x12, ALT), (0x10, SHIFT)) if con & m]
        self.abajo, self.sostenida, self.ocupada, self.esc, self._fin = False, False, False, False, False
        self._listo = threading.Event()
        self._hilo = threading.Thread(target=self._escuchar, daemon=True)
        self._hilo.start()
        self._listo.wait(1)

    def cerrar(self):
        self._fin = True
        self._hilo.join(1)

    def reservar_esc(self, si):
        """Mientras grabas, Esc cancela el dictado y no le llega al programa que tienes delante."""
        self.esc = si
        user32.PostThreadMessageW(self._hilo.native_id, 0, 0, 0)

    def _reservar(self):
        return bool(user32.RegisterHotKey(None, 1, 0x4000 | self.con, self.vk))  # sin repetir

    def _escuchar(self):
        mensaje, puesta, con_esc = w.MSG(), False, False
        while not self._fin:
            jugando = programa_delante() in JUEGOS
            if puesta and jugando:
                user32.UnregisterHotKey(None, 1)
                puesta = False
            elif not puesta and not jugando:
                puesta = self._reservar()
                self.ocupada = not puesta
            if con_esc != (self.esc and not jugando):
                con_esc = not con_esc
                user32.RegisterHotKey(None, 3, 0x4000, ESC) if con_esc else user32.UnregisterHotKey(None, 3)
            self._listo.set()
            self._esperar()
            while user32.PeekMessageW(ctypes.byref(mensaje), None, 0, 0, 1):
                if mensaje.message == 0x0312 and mensaje.wParam == 1:
                    self._mantener()
        for i in (1, 3):
            user32.UnregisterHotKey(None, i)

    def _esperar(self):
        user32.MsgWaitForMultipleObjects(0, None, False, 300, 0x0088)

    def _mantener(self):
        """Si sueltas Ctrl antes que Espacio, el espacio repetido tampoco se escribe."""
        restos = [m for m in range(self.con) if m & self.con == m]
        for m in restos:
            user32.RegisterHotKey(None, 10 + m, m, self.vk)
        if self.con & ALT:  # sin otra tecla en medio, soltar Alt abre el menú del programa de delante
            enviar_teclas((0xE8, False), (0xE8, True))
        self.abajo, self.sostenida, minimo = True, True, time.monotonic() + 0.045
        self.avisar()
        while time.monotonic() < minimo or (apretada(self.vk) and not self._fin):
            if time.monotonic() >= minimo and not all(map(apretada, self.piden)):
                self.abajo = False
            time.sleep(0.008)
        self.abajo = self.sostenida = False
        for m in restos:
            user32.UnregisterHotKey(None, 10 + m)
        if self.vk in (0x14, 0x90, 0x91):  # Bloq Mayús y sus hermanas cambian igual: se dejan como estaban
            user32.UnregisterHotKey(None, 1)
            enviar_teclas((self.vk, False), (self.vk, True))
            time.sleep(0.03)
            self._reservar()
        mensaje = w.MSG()  # los avisos que se juntaron mientras seguía apretada no son toques nuevos
        while user32.PeekMessageW(ctypes.byref(mensaje), None, 0x0312, 0x0312, 1):
            pass


# ---------------------------------------------------------------- reservar un botón del mouse

class _DatoMouse(ctypes.Structure):
    _fields_ = [("pt", w.POINT), ("mouseData", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


_GANCHO = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _GANCHO, w.HINSTANCE, w.DWORD]
user32.SetWindowsHookExW.restype = w.HANDLE
user32.UnhookWindowsHookEx.argtypes = [w.HANDLE]
user32.CallNextHookEx.argtypes = [w.HANDLE, ctypes.c_int, w.WPARAM, w.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
user32.SetTimer.argtypes = [w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [w.HWND, ctypes.c_size_t]
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
kernel32.CreateEventW.restype = w.HANDLE
kernel32.OpenEventW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
kernel32.OpenEventW.restype = w.HANDLE
kernel32.SetEvent.argtypes = kernel32.ResetEvent.argtypes = [w.HANDLE]
kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
kernel32.GetCurrentProcess.restype = w.HANDLE
kernel32.SetProcessInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
kernel32.SetPriorityClass.argtypes = [w.HANDLE, w.DWORD]


class AtajoMouse(Atajo):
    """Lo mismo con un botón del mouse: mientras dicta, no hace «atrás» ni «adelante» en el navegador.

    Lo cuida un proceso aparte: el mouse de todo Windows espera a quien lo vigila, y este está ocupado dibujando.
    """

    def __init__(self, con, vk, avisar=lambda: None):
        nombre = f"Local\\Dictado-{os.getpid()}-{time.monotonic_ns()}"
        self._senal = kernel32.CreateEventW(None, True, False, nombre)
        programa = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, sys.modules["__main__"].__file__]
        self._vigia = subprocess.Popen([*programa, "--mouse", str(con), str(vk), nombre, str(os.getpid())],
                                       creationflags=subprocess.CREATE_NO_WINDOW)
        super().__init__(con, vk, avisar)

    def _esperar(self):
        if self.abajo:
            self.avisar()
            user32.MsgWaitForMultipleObjects(0, None, False, 30, 0x0088)
        else:
            user32.MsgWaitForMultipleObjects(1, ctypes.byref(w.HANDLE(self._senal)), False, 300, 0x0088)

    @property
    def abajo(self):
        return kernel32.WaitForSingleObject(self._senal, 0) == 0

    @abajo.setter
    def abajo(self, _):
        """Lo dice el otro proceso."""

    sostenida = abajo

    def _reservar(self):
        return True

    def cerrar(self):
        self._vigia.terminate()
        super().cerrar()
        kernel32.ResetEvent(self._senal)


def vigilar_mouse(con, vk, nombre, padre):
    """El proceso aparte: avisa cuándo está apretado el botón y no se lo deja ver a los demás programas."""
    gc.disable()
    a_fondo = (w.ULONG * 3)(1, 1, 0)  # sin esto Windows lo manda a los núcleos lentos y se nota en el puntero
    kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), 4, a_fondo, ctypes.sizeof(a_fondo))
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x80)
    senal, padre = kernel32.OpenEventW(2, False, nombre), kernel32.OpenProcess(0x100000, False, padre)
    if not senal or not padre:
        return
    piden = [v for v, m in ((0x11, CTRL), (0x12, ALT), (0x10, SHIFT)) if con & m]
    lateral, tomado, desde = vk != RUEDA, False, 0.0
    baja, sube = (0x020B, 0x020C) if lateral else (0x0207, 0x0208)

    def gancho(codigo, aviso, dato):
        nonlocal tomado, desde
        if (aviso == baja or aviso == sube) and codigo == 0:
            if not lateral or _DatoMouse.from_address(dato).mouseData >> 16 == vk - 4:
                if aviso == baja and all(apretada(v) == (v in piden) for v in (0x10, 0x11, 0x12)):
                    tomado, desde = True, time.monotonic()
                    kernel32.SetEvent(senal)
                    return 1
                if aviso == sube and tomado:
                    tomado, falta = False, desde + 0.045 - time.monotonic()
                    if falta > 0:  # un clic muy corto también se tiene que ver
                        user32.SetTimer(None, 0, int(falta * 1000) + 1, None)
                    else:
                        kernel32.ResetEvent(senal)
                    return 1
        return user32.CallNextHookEx(None, codigo, aviso, dato)

    gancho = _GANCHO(gancho)
    mensaje, puesto = w.MSG(), None
    reloj = user32.SetTimer(None, 0, 300, None)
    while kernel32.WaitForSingleObject(padre, 0):  # hasta que se cierre Dictado
        jugando = programa_delante() in JUEGOS
        # Si Windows lo sacó por tardar, el botón se ve apretado sin haber pasado por aquí: se vuelve a poner
        if puesto and (jugando or (apretada(vk) and not tomado)):
            user32.UnhookWindowsHookEx(puesto)
            puesto = None
        if not puesto and not jugando:
            puesto = user32.SetWindowsHookExW(14, gancho, None, 0)
        user32.GetMessageW(ctypes.byref(mensaje), None, 0, 0)
        if mensaje.message == 0x0113 and mensaje.wParam != reloj:
            user32.KillTimer(None, mensaje.wParam)
            if not tomado:
                kernel32.ResetEvent(senal)


# ---------------------------------------------------------------- estado de la tecla

class Gatillo:
    """Mantener = habla mientras aprieta. Doble toque = manos libres hasta el próximo toque. Esc = cancelar.
    Con un_toque, el primero empieza y el siguiente termina, dure lo que dure cada uno.

    paso() devuelve: empezar, terminar, cancelar, libre o None. Hay que llamarlo cada() tantos milisegundos;
    si cada() es 0, no hace falta hasta que avise que apretaste la tecla.
    """
    TOQUE = 0.35
    DOBLE = 0.40

    def __init__(self, clave, un_toque=False, avisar=lambda: None):
        (self.con, self.vk), self.estado, self.un_toque = leer_tecla(clave), "quieto", un_toque
        self.nombre = nombre_tecla(self.con, self.vk)
        self.atajo = None if self.vk == CTRL_DERECHO else (AtajoMouse if self.vk in MOUSE else Atajo)(
            self.con, self.vk, avisar)
        self._desde, self._base, self._antes = 0.0, set(), self._abajo()

    def _abajo(self):
        return self.atajo.abajo if self.atajo else apretada(self.vk)

    def cerrar(self):
        if self.atajo:
            self.atajo.cerrar()

    def cada(self):
        return 20 if self.estado != "quieto" or self._antes else 0 if self.atajo else 30

    def cuidar_esc(self):
        if self.atajo and self.atajo.esc != (self.estado != "quieto"):
            self.atajo.reservar_esc(not self.atajo.esc)

    def tocaste_algo(self):
        """Un clic o una tecla que no es la de dictar: el cursor pudo cambiar de lugar."""
        if not hubo_entrada():
            return False
        piden = self.atajo.piden if self.atajo else []
        propias = {self.vk, *piden, *(v for p in piden for v in (0xA0 + (p - 0x10) * 2, 0xA1 + (p - 0x10) * 2))}
        if piden and not self.atajo.sostenida and not all(map(apretada, piden)):
            propias = set()  # un espacio escrito a mano
        return any(map(apretada, (0x01, 0x02, 0x04))) or bool(otras_apretadas() - propias)

    def paso(self, ahora=None):
        ahora = ahora or time.monotonic()
        abajo, antes = self._abajo(), self._antes
        self._antes = abajo
        baja, sube = abajo and not antes, antes and not abajo

        if self.estado == "quieto":
            if baja:
                self.estado, self._desde, self._base = "apretada", ahora, otras_apretadas()
                return "empezar"
            return None

        if apretada(ESC):
            self.estado = "quieto"
            return "cancelar"

        if self.estado == "apretada":
            if self.vk == CTRL_DERECHO and otras_apretadas() - self._base:  # era un atajo: Ctrl + algo
                self.estado = "quieto"
                return "cancelar"
            if sube:
                if self.un_toque:
                    self.estado = "libre"
                    return "libre"
                if ahora - self._desde >= self.TOQUE:
                    self.estado = "quieto"
                    return "terminar"
                self.estado, self._desde = "toque", ahora
        elif self.estado == "toque":
            if baja:
                self.estado = "entrando"
                return "libre"
            if ahora - self._desde > self.DOBLE:
                self.estado = "quieto"
                return "cancelar"
        elif self.estado == "entrando":
            if sube:
                self.estado = "libre"
        elif self.estado == "libre":
            if baja:
                self.estado = "saliendo"
        elif self.estado == "saliendo":
            if sube:
                self.estado = "quieto"
                return "terminar"
        return None
