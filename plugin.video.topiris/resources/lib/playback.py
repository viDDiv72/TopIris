# -*- coding: utf-8 -*-
"""¿Ha arrancado el vídeo que se acaba de mandar a reproducir?"""
import time
import uuid

import xbmc
import xbmcgui

# Elementum (0.1.120) deja aquí «failed» si el torrent no arranca o el usuario lo cancela.
ELEMENTUM_STATUS = "plugin.video.elementum.resolution_status."
CANCEL_WAIT = 3  # segundos sin rueda de espera, sin avisos y sin vídeo: el usuario ha cancelado
MAX_WAIT = 900  # Elementum se rinde al doble de su ajuste «buffer_timeout» (2 minutos si no se ha tocado)


class Watcher(xbmc.Player):
    """Se crea justo antes de reproducir; wait() dice cómo ha ido."""

    def __init__(self):
        super(Watcher, self).__init__()
        self.token = uuid.uuid4().hex
        self.opened = False
        self.started = False
        self.failed = False
        self.cancelled = False

    def onPlayBackStarted(self):
        self.opened = True

    def onAVStarted(self):
        self.started = True

    def onPlayBackError(self):
        self.failed = True

    def onPlayBackStopped(self):
        # Antes de abrirse el nuevo, el que se para es el vídeo que ya se estaba viendo.
        self.failed = self.failed or self.opened

    onPlayBackEnded = onPlayBackStopped

    def wait(self):
        """False si el enlace no ha arrancado; True si ya se ve (o si no se sabe).

        Si lo ha cancelado el usuario con Atrás, devuelve False y deja `cancelled` a True: Kodi corta
        entonces el script de Elementum y el aviso «failed» no llega nunca."""
        monitor, home, prop = xbmc.Monitor(), xbmcgui.Window(10000), ELEMENTUM_STATUS + self.token
        end = time.time() + MAX_WAIT
        loading, idle_since = False, None
        while time.time() < end:
            if self.started:
                return True
            if self.failed:
                return False
            if home.getProperty(prop) == "failed":
                home.clearProperty(prop)
                return False
            if _busy():
                loading, idle_since = True, None
            elif not loading or self.opened or xbmc.getCondVisibility("Player.HasMedia") \
                    or xbmc.getCondVisibility("System.HasActiveModalDialog"):
                idle_since = None
            elif idle_since is None:
                idle_since = time.time()
            elif time.time() - idle_since >= CANCEL_WAIT:
                self.cancelled = True
                return False
            if monitor.waitForAbort(0.3):
                return True
        return True


def _busy():
    return xbmc.getCondVisibility("Window.IsActive(busydialog)") \
        or xbmc.getCondVisibility("Window.IsActive(busydialognocancel)")


def kodi_is_free(player_error=False):
    """Espera a que Kodi no tenga ningún aviso ni rueda de espera abiertos (1 segundo seguido).

    Imprescindible: si se manda otro vídeo con el aviso «Reproducción abortada» o la rueda del
    anterior aún abiertos, Kodi se cierra («two concurrent busydialogs»)."""
    monitor, quiet, end = xbmc.Monitor(), 0, time.time() + 120
    while time.time() < end:
        if xbmc.getCondVisibility("System.HasActiveModalDialog"):
            quiet = 0
            if player_error and xbmc.getCondVisibility("Window.IsActive(okdialog)"):
                # La lista ya marca el enlace que ha fallado: el aviso de Kodi sobra.
                xbmc.executebuiltin("Dialog.Close(okdialog)", True)
        else:
            quiet += 1
            if quiet >= 5:
                return True
        if monitor.waitForAbort(0.2):
            return False
    return False


def back_to(window, player_error=False):
    """True si se puede volver a enseñar la lista: Kodi libre y el usuario en la misma pantalla."""
    if not kodi_is_free(player_error):
        return False
    return xbmcgui.getCurrentWindowId() == window \
        and not xbmcgui.Window(10000).getProperty("topiris_dialog")  # y no ha abierto otra ficha
