# -*- coding: utf-8 -*-
"""Servicios que se han quedado sin conexión.

En España, los días de partido de LaLiga las compañías cortan direcciones de Cloudflare
(sábados y domingos por la tarde y noche). Torrentio y AllDebrid van por Cloudflare: si no
contestan, la conexión se queda esperando hasta agotar el tiempo. Para no hacer esperar en
cada ficha, se comprueba antes si se puede conectar (5 s como mucho) y, si no, se deja de
preguntar a ese servicio durante 10 minutos.

La marca se guarda en la ventana principal de Kodi, que comparten todas las pantallas de Iris
(cada una es un proceso aparte)."""
import socket
import time
import urllib.parse

from . import kodiutil

DOWN_FOR = 600          # 10 minutos sin preguntar a un servicio que no contesta
PROBE_WAIT = 5          # segundos para conectar antes de darlo por cortado
PROBE_OK_FOR = 60       # tras una conexión buena no se vuelve a comprobar en un minuto
_PREFIX = "topiris_down_"
# Lento (conecta pero no contesta): se le sigue preguntando, pero esperando poco (1.3.13).
# El 26/12/2026 Peerflix no contestaba a ninguna búsqueda y cada ficha esperaba 25 s por él
# aunque Torrentio ya hubiera dado los enlaces en un segundo.
SLOW_FOR = 600
SLOW_WAIT = 4
_SLOW_PREFIX = "topiris_slow_"
_OK = {}                # host -> hora de la última conexión buena (en este proceso)


def _home():
    try:
        import xbmcgui
        return xbmcgui.Window(10000)
    except Exception:  # fuera de Kodi (pruebas)
        return None


def is_down(name):
    home = _home()
    if home is None:
        return False
    try:
        return float(home.getProperty(_PREFIX + name.lower()) or 0) > time.time()
    except (ValueError, RuntimeError):
        return False


def mark_down(name):
    home = _home()
    if home is not None:
        try:
            home.setProperty(_PREFIX + name.lower(), "%.0f" % (time.time() + DOWN_FOR))
        except RuntimeError:
            pass
    kodiutil.log("%s no contesta: no se le pregunta en %d minutos" % (name, DOWN_FOR // 60))


def is_slow(name):
    home = _home()
    if home is None:
        return False  # fuera de Kodi (catálogo de GitHub): no cambia nada
    try:
        return float(home.getProperty(_SLOW_PREFIX + name.lower()) or 0) > time.time()
    except (ValueError, RuntimeError):
        return False


def mark_slow(name):
    home = _home()
    if home is None:
        return
    already = is_slow(name)
    try:
        home.setProperty(_SLOW_PREFIX + name.lower(), "%.0f" % (time.time() + SLOW_FOR))
    except RuntimeError:
        return
    if not already:
        kodiutil.log("%s va lento: en %d minutos solo se le espera %d s" % (name, SLOW_FOR // 60, SLOW_WAIT))


def clear_slow(name):
    home = _home()
    if home is None:
        return
    try:
        if home.getProperty(_SLOW_PREFIX + name.lower()):
            home.clearProperty(_SLOW_PREFIX + name.lower())
            kodiutil.log("%s vuelve a contestar bien" % name)
    except RuntimeError:
        pass


def reachable(url, wait=PROBE_WAIT):
    """True si se puede abrir conexión con el servidor de esa dirección."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname
    if not host:
        return True
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if time.time() - _OK.get(host, 0) < PROBE_OK_FOR:
        return True
    try:
        socket.create_connection((host, port), timeout=wait).close()
    except OSError:
        return False
    _OK[host] = time.time()
    return True
