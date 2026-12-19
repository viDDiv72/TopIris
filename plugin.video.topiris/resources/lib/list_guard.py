# -*- coding: utf-8 -*-
"""Repasa la lista al parar un vídeo y la vuelve a cargar si ha quedado vacía o a medias.

Al parar un torrent, Kodi carga dos veces seguidas la lista de detrás (al volver del vídeo y,
medio segundo después, otra vez). Si las dos cargas se pisan, la lista se queda con menos
filas de las que Iris le dio. Iris no pide la segunda carga, así que no puede evitarla: aquí
se espera a que todo esté quieto y, solo si faltan filas, se pide una carga más."""
import threading
import urllib.parse

import xbmc
import xbmcgui

from . import kodiutil

LIST_PROP = "topiris_list"   # «filas|ruta» de la última lista que ha entregado Iris
STEP = 0.3                   # cada cuánto se mira, en segundos
BAD = 3                      # veces seguidas mal antes de recargar: así no se pisa otra carga
GOOD = 10                    # veces seguidas bien para darla por buena (3 s)
MAX_TRIES = 3
MAX_WAIT = 25                # segundos mirando, sin contar los menús que haya encima


def remember(count, path):
    """La apunta el plugin justo antes de entregar la lista a Kodi."""
    xbmcgui.Window(10000).setProperty(LIST_PROP, "%d|%s" % (count, path))


def missing():
    """True si faltan (o sobran) filas, False si está entera, None si ahora no se puede saber."""
    if not xbmc.getCondVisibility(
            "Window.IsActive(videos) + !System.HasActiveModalDialog"
            " + !Window.IsActive(busydialog) + !Window.IsActive(busydialognocancel)"):
        return None
    count, _, path = xbmcgui.Window(10000).getProperty(LIST_PROP).partition("|")
    here = xbmc.getInfoLabel("Container.FolderPath")
    if not path or urllib.parse.unquote(here) != urllib.parse.unquote(path):
        return None
    shown = xbmc.getInfoLabel("Container.NumItems")
    return shown != count if shown else None


class ListGuard(object):
    def __init__(self, monitor, playing):
        self.monitor, self.playing = monitor, playing
        self.turn = 0

    def video_stopped(self):
        self.turn += 1
        threading.Thread(target=self._watch, args=(self.turn,), daemon=True).start()

    def _watch(self, turn):
        good = bad = tries = 0
        waited = 0.0
        while waited < MAX_WAIT and not self.monitor.waitForAbort(STEP):
            if turn != self.turn or self.playing():
                return
            if not xbmc.getCondVisibility("System.HasActiveModalDialog"):
                waited += STEP
            state = missing()
            if state is None:
                good = bad = 0
            elif not state:
                good, bad = good + 1, 0
                if good >= GOOD:
                    return
            else:
                good, bad = 0, bad + 1
                if bad >= BAD:
                    if tries >= MAX_TRIES:
                        kodiutil.log("Lista: sigue incompleta tras %d intentos" % tries)
                        return
                    tries, bad = tries + 1, 0
                    kodiutil.log("Lista incompleta al parar el vídeo (%s filas): la vuelvo a cargar"
                                 % xbmc.getInfoLabel("Container.NumItems"))
                    xbmc.executebuiltin("Container.Refresh")
                    if self.monitor.waitForAbort(1):
                        return
