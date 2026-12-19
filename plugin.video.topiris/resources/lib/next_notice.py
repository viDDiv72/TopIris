# -*- coding: utf-8 -*-
"""Aviso «Siguiente capítulo» a falta de un minuto: «Ver ahora» o «Seguir viendo».

Si no se toca, se cierra solo al acabar el vídeo y todo sigue como siempre."""
import threading

import xbmc
import xbmcgui

from . import kodiutil

XML = "topiris-next.xml"
SHOW_AT = 60       # segundos que faltan
MIN_TOTAL = 300    # en vídeos muy cortos no sale
NOW_ID, KEEP_ID = 201, 202
BACK = (9, 10, 92)


class NoticeWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super(NoticeWindow, self).__init__(*args)
        self.name = kwargs.get("name") or ""
        self.choice = ""

    def onInit(self):
        self.setProperty("next", self.name)
        self.setFocusId(NOW_ID)

    def onClick(self, control_id):
        self.choice = "now" if control_id == NOW_ID else "keep"
        self.close()

    def onAction(self, action):
        if action.getId() in BACK:
            self.choice = "keep"
            self.close()


def _open(name):
    return NoticeWindow(XML, kodiutil.addon().getAddonInfo("path"), "Default", "1080i", name=name)


def _run(task):
    threading.Thread(target=task, daemon=True).start()


class NextNotice(object):
    """`find(key)` da el nombre del siguiente capítulo («2x06») o "" si no hay; `skip(key)` salta a él."""

    def __init__(self, find, skip):
        self.find, self.skip = find, skip
        self.reset(None)

    def reset(self, key):
        self.key, self.name, self.asked, self.done, self.win = key, "", False, False, None

    def tick(self, key, left, total):
        """Una vez por segundo. `key` es None si no se está viendo nada de Iris."""
        if key != self.key:
            self.close()
            self.reset(key)
        if not key or not key.startswith("tv:") or total < MIN_TOTAL:
            return
        if left > SHOW_AT:
            return self.close()  # ha vuelto atrás: ya saldrá otra vez
        if self.done or self.win or left < 3:
            return
        if not self.asked:
            self.asked = True
            return _run(lambda: self._find(key))
        # Solo encima del vídeo a pantalla completa y sin otro menú abierto (subtítulos, audio...).
        if self.name and xbmc.getCondVisibility("Window.IsActive(fullscreenvideo) + !System.HasActiveModalDialog"):
            self.win = _open(self.name)
            _run(lambda: self._show(key, self.win))

    def _find(self, key):
        try:
            name = self.find(key)
        except Exception as exc:
            return kodiutil.log("Aviso del siguiente capítulo: %s" % exc)
        if key == self.key:
            self.name = name

    def _show(self, key, win):
        kodiutil.log("Aviso del siguiente capítulo: %s" % self.name)
        win.doModal()
        if self.win is win:
            self.win = None
            self.done = self.done or bool(win.choice)
        if win.choice == "now":
            self.skip(key)

    def close(self):
        win, self.win = self.win, None
        if win:
            win.close()
