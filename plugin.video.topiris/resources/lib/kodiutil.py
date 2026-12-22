# -*- coding: utf-8 -*-
"""Utilidades comunes de Kodi para Iris."""
import itertools
import json
import os
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON_ID = "plugin.video.topiris"
NAME = "Iris"
_WRITE_COUNTER = itertools.count()


def addon():
    return xbmcaddon.Addon(ADDON_ID)


# Carpetas del add-on, apuntadas la primera vez. Mientras Kodi actualiza o desactiva Iris,
# xbmcaddon.Addon() falla («Unknown addon id») y el servicio, al cerrarse, aún necesita la
# carpeta de datos (copia de Telegram). Si fallaba, el cierre se quedaba a medias y Kodi
# tenía que matar el servicio, lo que en Android puede cerrar Kodi entero.
_PATHS = {}
_FALLBACK = {"path": "special://home/addons/%s/" % ADDON_ID,
             "profile": "special://profile/addon_data/%s/" % ADDON_ID}


def _folder(kind):
    if kind not in _PATHS:
        try:
            raw = addon().getAddonInfo(kind)
        except RuntimeError:
            raw = _FALLBACK[kind]
        _PATHS[kind] = xbmcvfs.translatePath(raw)
    return _PATHS[kind]


def addon_path():
    return _folder("path")


def profile_path():
    path = _folder("profile")
    if not os.path.isdir(path):
        try:
            os.makedirs(path)
        except OSError:
            pass
    return path


def media(name):
    return os.path.join(addon_path(), "resources", "media", name + ".png")


def fanart():
    return os.path.join(addon_path(), "iris_fanart.jpg")


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[Iris] %s" % msg, level)


def setting(key, default=""):
    try:
        value = addon().getSetting(key)
    except Exception:
        value = ""
    return value if value != "" else default


def setting_bool(key, default=True):
    value = setting(key, "")
    if value == "":
        return default
    return value.lower() in ("true", "1", "yes")


def setting_int(key, default=0):
    try:
        return int(float(setting(key, str(default))))
    except (TypeError, ValueError):
        return default


def notify(msg, error=False, ms=3500):
    icon = xbmcgui.NOTIFICATION_ERROR if error else os.path.join(addon_path(), "iris_logo2.png")
    xbmcgui.Dialog().notification(NAME, msg, icon, ms)


def ok(msg, title=NAME):
    xbmcgui.Dialog().ok(title, msg)


def jsonrpc(method, params=None):
    request = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        request["params"] = params
    raw = xbmc.executeJSONRPC(json.dumps(request))
    try:
        return json.loads(raw)
    except ValueError:
        return {}


def has_addon(addon_id):
    return bool(xbmc.getCondVisibility("System.HasAddon(%s)" % addon_id))


def read_json(name, default):
    path = os.path.join(profile_path(), name)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json_path(path, data):
    """Guarda JSON de forma atómica incluso si hay dos procesos de Kodi a la vez.

    El servicio y el plugin se ejecutan en intérpretes distintos. Un nombre temporal
    fijo (`archivo.tmp`) hacía que ambos pudieran escribir o reemplazar el mismo
    fichero a la vez. El temporal único se crea en la misma carpeta para conservar
    la atomicidad de ``os.replace`` también en Windows y Android.
    """
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        try:
            os.makedirs(folder)
        except OSError:
            if not os.path.isdir(folder):
                raise
    # No depende de entropía aleatoria (algunos Android TV pueden tardar al arrancar)
    # y sigue siendo único entre procesos, hilos y escrituras del mismo hilo.
    while True:
        tmp = "%s.%s.%s.%s.tmp" % (path, os.getpid(), threading.get_ident(), next(_WRITE_COUNTER))
        try:
            fh = open(tmp, "x", encoding="utf-8")
            break
        except FileExistsError:
            continue
    try:
        with fh:
            json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        # Windows puede negar durante unos milisegundos dos reemplazos simultáneos
        # sobre el mismo destino. Se reintenta solo ese error transitorio.
        for attempt in range(8):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(min(0.2, 0.01 * (2 ** attempt)))
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def write_json(name, data):
    write_json_path(os.path.join(profile_path(), name), data)
