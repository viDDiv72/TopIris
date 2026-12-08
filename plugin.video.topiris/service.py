# -*- coding: utf-8 -*-
"""Servicio de Top Iris: sesión de Telegram, servidor local de streaming y puntos de reanudación."""
import time

import xbmc

from resources.lib import kodiutil, resume
from resources.lib.tg import native
from resources.lib.tg.engine import ENGINE
from resources.lib.tg.server import LocalServer

SAVE_EVERY = 5


class ResumeTracker(object):
    """Sigue el vídeo que lanzó Top Iris: salta al punto guardado y anota la posición."""

    def __init__(self, player):
        self.player = player
        self.active = None
        self.seeked = False
        self.landed = False
        self.last_save = 0
        self.pos = 0.0
        self.total = 0.0

    @staticmethod
    def _ours(path):
        return path.startswith(("http://127.0.0.1", "http://localhost", "plugin://plugin.video.elementum"))

    def tick(self, playing, path):
        if playing and self.active is None and self._ours(path):
            pending = resume.take_pending()
            if pending:
                start = float(pending.get("start") or 0)
                # Hasta que el salto llegue de verdad, la posición buena es la guardada.
                self.active, self.seeked, self.landed, self.pos, self.total = pending, False, start <= 0, start, 0.0
                kodiutil.log("Reanudación: siguiendo %s (inicio %ds)" % (pending["key"], pending.get("start", 0)))
        if self.active is None:
            return
        if not playing:
            self._store()
            kodiutil.log("Reanudación: guardado %s en %ds de %ds" % (self.active["key"], self.pos, self.total))
            self.active = None
            return
        try:
            now, total = self.player.getTime(), self.player.getTotalTime()
        except RuntimeError:
            return
        if total <= 0:
            return
        start = self.active.get("start") or 0
        if not self.seeked:
            if start > 0 and now < start - 5:
                self.player.seekTime(float(start))
                kodiutil.log("Reanudación: salto a %ds" % start)
            self.seeked = True
            return
        if not self.landed:
            # El torrent aún está cargando el salto: no se pisa el punto guardado con 0.
            self.total = total
            if now >= start - 10:
                self.landed = True
            else:
                return
        self.pos, self.total = now, total
        if time.time() - self.last_save >= SAVE_EVERY:
            self._store()

    def _store(self):
        if not self.active or self.total <= 0:
            return
        extra = {k: self.active.get(k) for k in ("title", "poster", "fanart", "target") if self.active.get(k)}
        resume.save(self.active["key"], self.pos, self.total, extra)
        self.last_save = time.time()


def main():
    monitor = xbmc.Monitor()
    player = xbmc.Player()
    server = LocalServer()
    if not server.start():
        return
    if ENGINE.remembered() and native.installed():
        ENGINE.boot(allow_download=False)
    tracker = ResumeTracker(player)
    marker = "127.0.0.1:%d/tg/" % server.port
    playing_tg = False
    idle_since = None
    while not monitor.abortRequested():
        try:
            playing = player.isPlayingVideo()
            current = player.getPlayingFile() if playing else ""
        except RuntimeError:
            playing, current = False, ""
        try:
            tracker.tick(playing, current)
        except Exception as exc:
            kodiutil.log("Reanudación: error %s" % exc)
        if marker in current:
            playing_tg, idle_since = True, None
        elif playing_tg:
            idle_since = idle_since or time.time()
            if time.time() - idle_since > 10:
                kodiutil.log("Fin de reproducción de Telegram: libero caché")
                ENGINE.forget_streamed()
                playing_tg, idle_since = False, None
        if monitor.waitForAbort(1):
            break
    ENGINE.shutdown()
    server.stop()


if __name__ == "__main__":
    main()
