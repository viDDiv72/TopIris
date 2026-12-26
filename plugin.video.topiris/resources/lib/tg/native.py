# -*- coding: utf-8 -*-
"""Localiza, descarga y carga la librería nativa TDLib (tdjson) para cada plataforma.

Windows: DLL precompilada (x86 / x64) verificada con SHA-256.
Android: paquete oficial de compilaciones por ABI (arm64-v8a, armeabi-v7a, x86, x86_64).
La descarga solo ocurre cuando el usuario pulsa «Conectar Telegram».
"""
import ctypes
import hashlib
import io
import os
import platform
import re
import shutil
import struct
import subprocess
import tarfile
import time
import urllib.request

import xbmc
import xbmcvfs

from .. import kodiutil

WIN_BUILDS = {
    "x64": ("https://github.com/AlexXanderGrib/prebuilt-tdlib/releases/download/0.1.8.52-18f6c78/tdjson-x64.dll",
            "10f78fe90d150a2fdd26ae51c349b8c895eb177b44c41bd85d253f4f779d6f87"),
    "x86": ("https://github.com/AlexXanderGrib/prebuilt-tdlib/releases/download/0.1.8.52-18f6c78/tdjson-x32.dll",
            "a22c36584b04047ce6754501feb62d587acb082a2d131dd394f291b1a934f4eb"),
}
ANDROID_BUNDLE = "https://github.com/up9cloud/android-libtdjson/releases/download/v1.8.52/jniLibs.tar.gz"
# Huella del paquete publicado (GitHub la da en la release). Sin ella, en Android se cargaba
# dentro de Kodi lo que hubiera en esa dirección sin comprobarlo (1.3.10).
ANDROID_BUNDLE_SHA = "ef93f3ccc17de352ee3510b8a09e0b497908f891fae6a317e0b78b6f0c802022"
REPAIR_GAP = 7 * 86400  # si la librería no carga, se vuelve a bajar como mucho una vez por semana
_REPAIR_FLAG = ".reparada"


class NativeError(Exception):
    pass


def is_android():
    return xbmc.getCondVisibility("System.Platform.Android") or os.path.exists("/system/bin/app_process")


def _bits():
    return struct.calcsize("P") * 8


def _getprop(name):
    try:
        out = subprocess.check_output(["getprop", name], stderr=subprocess.DEVNULL, timeout=3)
        return out.decode("utf-8", "ignore").strip().lower()
    except Exception:
        return ""


def android_abi():
    """ABI del proceso Kodi (no del dispositivo): un Kodi de 32 bits en un equipo de 64 necesita armeabi-v7a."""
    machine = (platform.machine() or "").lower()
    abilist = ",".join(_getprop(k) for k in ("ro.product.cpu.abilist", "ro.product.cpu.abi"))
    if "x86" in machine or "x86" in abilist and "arm" not in abilist:
        return "x86_64" if _bits() == 64 else "x86"
    return "arm64-v8a" if _bits() == 64 else "armeabi-v7a"


def platform_key():
    if is_android():
        return "android-" + android_abi()
    if os.name == "nt":
        return "windows-" + ("x64" if _bits() == 64 else "x86")
    return "unsupported-" + (platform.system() or "?").lower()


def _store_dir():
    path = os.path.join(kodiutil.profile_path(), "native", platform_key())
    if not os.path.isdir(path):
        os.makedirs(path)
    return path


def _lib_name():
    return "tdjson.dll" if os.name == "nt" and not is_android() else "libtdjson.so"


def installed():
    return os.path.isfile(os.path.join(_store_dir(), _lib_name()))


def _download(url, progress=None, should_stop=None):
    req = urllib.request.Request(url, headers={"User-Agent": "Kodi Iris/1.0"})
    # Espera corta por lectura y parada entre trozos: si Kodi para Iris (actualización)
    # en mitad de los 39 MB, se deja a tiempo y Kodi no tiene que matarlo (1.3.11).
    with urllib.request.urlopen(req, timeout=4 if should_stop else 60) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        buf = io.BytesIO()
        done = 0
        while True:
            if should_stop and should_stop():
                raise NativeError("Descarga de TDLib cancelada: Kodi está parando Iris.")
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            buf.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(int(done * 100 / total))
        return buf.getvalue()


def _check_sha(blob, sha):
    if hashlib.sha256(blob).hexdigest() != sha:
        raise NativeError("La descarga de TDLib está corrupta (SHA-256 no coincide).")


def _place(parts, target):
    """Escribe cada archivo como «.part» y solo al final le pone su nombre.

    Antes se escribía directamente con el nombre final: si Kodi se cerraba en ese
    momento quedaba una librería a medias que installed() daba por buena (1.3.10).
    La principal (la que mira installed()) se coloca la última."""
    main = _lib_name()
    ordered = sorted(parts, key=lambda item: item[0] == main)
    staged = []
    try:
        for name, write in ordered:
            tmp = os.path.join(target, name + ".part")
            staged.append((tmp, os.path.join(target, name)))
            with open(tmp, "wb") as fh:
                write(fh)
        for tmp, final in staged:
            os.replace(tmp, final)
    finally:
        for tmp, _final in staged:
            try:
                os.remove(tmp)
            except OSError:
                pass


def install(progress=None, should_stop=None):
    key = platform_key()
    target = _store_dir()
    if key.startswith("windows-"):
        url, sha = WIN_BUILDS[key.split("-", 1)[1]]
        blob = _download(url, progress, should_stop)
        _check_sha(blob, sha)
        _place([("tdjson.dll", lambda fh: fh.write(blob))], target)
        return
    if key.startswith("android-"):
        abi = key.split("-", 1)[1]
        blob = _download(ANDROID_BUNDLE, progress, should_stop)
        _check_sha(blob, ANDROID_BUNDLE_SHA)
        parts = []
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
            for member in tar.getmembers():
                bits = member.name.replace("\\", "/").split("/")
                if member.isfile() and abi in bits and bits[-1].endswith(".so"):
                    data = tar.extractfile(member).read()
                    parts.append((bits[-1], lambda fh, data=data: fh.write(data)))
        if not any(name == "libtdjson.so" for name, _w in parts):
            raise NativeError("El paquete TDLib no trae libtdjson.so para %s." % abi)
        _place(parts, target)
        return
    raise NativeError("Telegram no está disponible en esta plataforma (%s)." % key)


def repair_due():
    """¿Se puede volver a bajar la librería porque no carga? (como mucho una vez por semana)."""
    try:
        return time.time() - os.path.getmtime(os.path.join(_store_dir(), _REPAIR_FLAG)) > REPAIR_GAP
    except OSError:
        return True


def remove_for_repair():
    """Borra la librería que no carga y apunta cuándo, para no repetirlo en bucle."""
    folder = _store_dir()
    with open(os.path.join(folder, _REPAIR_FLAG), "w") as fh:
        fh.write(str(int(time.time())))
    for name in os.listdir(folder):
        if name.endswith((".so", ".dll", ".part")):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass


# --------------------------------------------------------------------------- carga

def _internal_android_dir():
    """Carpeta privada de la app Kodi en /data (permite cargar librerías)."""
    candidates = []
    binpath = xbmcvfs.translatePath("special://xbmcbin") or ""
    m = re.search(r"/data/app/(?:[^/]*~~[^/]+/)?([A-Za-z0-9_.]+)-", binpath)
    pkg = m.group(1) if m else "org.xbmc.kodi"
    for root in ("/data/user/0/%s" % pkg, "/data/data/%s" % pkg):
        candidates.append(os.path.join(root, "files", "topiris_native"))
    home = os.environ.get("HOME", "")
    if home.startswith("/data/"):
        candidates.insert(0, os.path.join(home, "topiris_native"))
    for path in candidates:
        try:
            if not os.path.isdir(path):
                os.makedirs(path)
            test = os.path.join(path, ".w")
            with open(test, "w") as fh:
                fh.write("1")
            os.remove(test)
            return path
        except OSError:
            continue
    return ""


def _load_android():
    src_dir = _store_dir()
    errors = []
    internal = _internal_android_dir()
    if internal:
        try:
            for name in os.listdir(src_dir):
                if name.endswith(".so"):
                    shutil.copyfile(os.path.join(src_dir, name), os.path.join(internal, name))
            shared = os.path.join(internal, "libc++_shared.so")
            if os.path.isfile(shared):
                ctypes.CDLL(shared, mode=ctypes.RTLD_GLOBAL)
            lib = ctypes.CDLL(os.path.join(internal, "libtdjson.so"))
            kodiutil.log("TDLib cargada desde %s" % internal)
            return _Api.from_cdll(lib)
        except OSError as exc:
            errors.append("interna: %s" % exc)
    try:
        api = _MemfdLoader(os.path.join(src_dir, "libtdjson.so")).load()
        kodiutil.log("TDLib cargada mediante memfd")
        return api
    except Exception as exc:
        errors.append("memfd: %s" % exc)
    raise NativeError("No se pudo cargar TDLib en Android: " + " | ".join(errors))


def load():
    if not installed():
        raise NativeError("TDLib no está instalada.")
    if is_android():
        return _load_android()
    path = os.path.join(_store_dir(), _lib_name())
    try:
        return _Api.from_cdll(ctypes.CDLL(path))
    except OSError as exc:
        raise NativeError("No se pudo cargar TDLib: %s" % exc)


class _Api(object):
    """Las 4 funciones de td_json_client con sus firmas ctypes."""

    def __init__(self, create, send, receive, destroy):
        self.create, self.send, self.receive, self.destroy = create, send, receive, destroy

    @classmethod
    def from_cdll(cls, lib):
        create = lib.td_json_client_create
        create.restype = ctypes.c_void_p
        create.argtypes = []
        send = lib.td_json_client_send
        send.restype = None
        send.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        receive = lib.td_json_client_receive
        receive.restype = ctypes.c_char_p
        receive.argtypes = [ctypes.c_void_p, ctypes.c_double]
        destroy = lib.td_json_client_destroy
        destroy.restype = None
        destroy.argtypes = [ctypes.c_void_p]
        return cls(create, send, receive, destroy)

    @classmethod
    def from_addresses(cls, addr):
        return cls(
            ctypes.CFUNCTYPE(ctypes.c_void_p)(addr["td_json_client_create"]),
            ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_char_p)(addr["td_json_client_send"]),
            ctypes.CFUNCTYPE(ctypes.c_char_p, ctypes.c_void_p, ctypes.c_double)(addr["td_json_client_receive"]),
            ctypes.CFUNCTYPE(None, ctypes.c_void_p)(addr["td_json_client_destroy"]),
        )


class _DlExtInfo(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint64),
        ("reserved_addr", ctypes.c_void_p),
        ("reserved_size", ctypes.c_size_t),
        ("relro_fd", ctypes.c_int),
        ("library_fd", ctypes.c_int),
        ("library_fd_offset", ctypes.c_int64),
        ("library_namespace", ctypes.c_void_p),
    ]


class _MemfdLoader(object):
    """Carga un .so desde un descriptor de memoria anónimo (memfd) con android_dlopen_ext.

    Sirve cuando Android no permite mapear como ejecutable un fichero que está en el
    almacenamiento externo donde Kodi guarda los datos de los add-ons.
    """
    ANDROID_DLEXT_USE_LIBRARY_FD = 0x10
    RTLD_NOW = 2
    SYMBOLS = ("td_json_client_create", "td_json_client_send", "td_json_client_receive", "td_json_client_destroy")

    def __init__(self, path):
        self.path = path
        self.fd = -1

    def _memfd(self):
        libc = ctypes.CDLL(None, use_errno=True)
        fn = getattr(libc, "memfd_create", None)
        if fn is not None:
            fn.restype = ctypes.c_int
            fn.argtypes = [ctypes.c_char_p, ctypes.c_uint]
            fd = fn(b"topiris-tdjson", 1)
            if fd >= 0:
                return fd
        machine = (platform.machine() or "").lower()
        numbers = {"aarch64": 279, "arm64": 279, "x86_64": 319, "i686": 356, "x86": 356}
        nr = numbers.get(machine, 385)  # 385 = ARM EABI 32 bits
        if _bits() == 32 and machine.startswith(("arm", "aarch")):
            nr = 385
        syscall = libc.syscall
        syscall.restype = ctypes.c_long
        fd = int(syscall(ctypes.c_long(nr), ctypes.c_char_p(b"topiris-tdjson"), ctypes.c_uint(1)))
        if fd < 0:
            raise OSError("memfd_create no disponible (errno %d)" % ctypes.get_errno())
        return fd

    def load(self):
        libdl = None
        for name in (None, "libdl.so"):
            try:
                libdl = ctypes.CDLL(name)
                if getattr(libdl, "android_dlopen_ext", None):
                    break
            except OSError:
                libdl = None
        if libdl is None or not getattr(libdl, "android_dlopen_ext", None):
            raise OSError("android_dlopen_ext no disponible")
        dlopen_ext = libdl.android_dlopen_ext
        dlopen_ext.restype = ctypes.c_void_p
        dlopen_ext.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(_DlExtInfo)]
        dlsym = libdl.dlsym
        dlsym.restype = ctypes.c_void_p
        dlsym.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        dlerror = libdl.dlerror
        dlerror.restype = ctypes.c_char_p

        self.fd = self._memfd()
        with open(self.path, "rb") as fh:
            while True:
                block = fh.read(1 << 20)
                if not block:
                    break
                os.write(self.fd, block)
        info = _DlExtInfo()
        info.flags = self.ANDROID_DLEXT_USE_LIBRARY_FD
        info.relro_fd = -1
        info.library_fd = self.fd
        handle = dlopen_ext(b"libtdjson.so", self.RTLD_NOW, ctypes.byref(info))
        if not handle:
            msg = dlerror()
            raise OSError(msg.decode("utf-8", "replace") if msg else "dlopen fallo")
        addr = {}
        for sym in self.SYMBOLS:
            ptr = dlsym(ctypes.c_void_p(handle), sym.encode("ascii"))
            if not ptr:
                raise OSError("falta el símbolo %s" % sym)
            addr[sym] = ptr
        return _Api.from_addresses(addr)
