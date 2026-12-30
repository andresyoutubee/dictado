"""Windows: leer la tecla de dictado y pegar el texto donde está el cursor."""
import ctypes
import ctypes.wintypes as w
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

ESPACIO = 0x20
TECLAS = {
    "ctrl_espacio": (ESPACIO, "Ctrl + Espacio"),
    "ctrl_der": (0xA3, "Ctrl derecho"),
    "f8": (0x77, "F8"),
    "f9": (0x78, "F9"),
    "pausa": (0x13, "Pausa"),
}
ESC = 0x1B
JUEGOS = {"cod.exe"}  # con uno de estos delante, Ctrl + Espacio es del juego
_MODIFICADORES = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, Windows
_NO_CUENTAN = {0x01, 0x02, 0x04, 0x05, 0x06, 0x11, 0xA2, 0xA3}

user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def apretada(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def otras_apretadas():
    return {vk for vk in range(0x08, 0xFF) if vk not in _NO_CUENTAN and apretada(vk)}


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


# ---------------------------------------------------------------- Ctrl + Espacio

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


class CtrlEspacio:
    """Reserva Ctrl + Espacio en Windows: así no le llega al programa donde estás escribiendo."""

    def __init__(self):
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

    def _escuchar(self):
        mensaje, puesta, con_esc = w.MSG(), False, False
        while not self._fin:
            jugando = programa_delante() in JUEGOS
            if puesta and jugando:
                user32.UnregisterHotKey(None, 1)
                puesta = False
            elif not puesta and not jugando:
                puesta = bool(user32.RegisterHotKey(None, 1, 0x4002, ESPACIO))  # Ctrl, sin repetir
                self.ocupada = not puesta
            if con_esc != (self.esc and not jugando):
                con_esc = not con_esc
                user32.RegisterHotKey(None, 3, 0x4000, ESC) if con_esc else user32.UnregisterHotKey(None, 3)
            self._listo.set()
            user32.MsgWaitForMultipleObjects(0, None, False, 300, 0x0088)
            while user32.PeekMessageW(ctypes.byref(mensaje), None, 0, 0, 1):
                if mensaje.message == 0x0312 and mensaje.wParam == 1:
                    self._mantener()
        for i in (1, 3):
            user32.UnregisterHotKey(None, i)

    def _mantener(self):
        """Si sueltas Ctrl antes que Espacio, el espacio repetido tampoco se escribe."""
        user32.RegisterHotKey(None, 2, 0, ESPACIO)
        self.abajo, self.sostenida, minimo = True, True, time.monotonic() + 0.045
        while time.monotonic() < minimo or (apretada(ESPACIO) and not self._fin):
            if time.monotonic() >= minimo and not apretada(0x11):
                self.abajo = False
            time.sleep(0.008)
        self.abajo = self.sostenida = False
        user32.UnregisterHotKey(None, 2)
        mensaje = w.MSG()  # los avisos que se juntaron mientras seguía apretada no son toques nuevos
        while user32.PeekMessageW(ctypes.byref(mensaje), None, 0x0312, 0x0312, 1):
            pass


# ---------------------------------------------------------------- estado de la tecla

class Gatillo:
    """Mantener = habla mientras aprieta. Doble toque = manos libres hasta el próximo toque. Esc = cancelar.

    paso() se llama cada pocos milisegundos y devuelve: empezar, terminar, cancelar, libre o None.
    """
    TOQUE = 0.35
    DOBLE = 0.40

    def __init__(self, clave):
        self.vk, self.estado = TECLAS.get(clave, TECLAS["ctrl_espacio"])[0], "quieto"
        self.atajo = CtrlEspacio() if self.vk == ESPACIO else None
        self._desde, self._base, self._antes = 0.0, set(), self._abajo()

    def _abajo(self):
        return self.atajo.abajo if self.atajo else apretada(self.vk)

    def cerrar(self):
        if self.atajo:
            self.atajo.cerrar()

    def cuidar_esc(self):
        if self.atajo and self.atajo.esc != (self.estado != "quieto"):
            self.atajo.reservar_esc(not self.atajo.esc)

    def tocaste_algo(self):
        """Un clic o una tecla que no es la de dictar: el cursor pudo cambiar de lugar."""
        propias = {self.vk}
        if self.atajo and not self.atajo.sostenida and not apretada(0x11):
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
            if self.vk == 0xA3 and otras_apretadas() - self._base:  # era un atajo: Ctrl + algo
                self.estado = "quieto"
                return "cancelar"
            if sube:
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
