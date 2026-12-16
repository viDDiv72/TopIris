# -*- coding: utf-8 -*-
"""Watcher.wait(): distingue arrancar, fallar y cancelar con Atrás (Kodi simulado, sin esperas)."""
import importlib
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin.video.topiris"))

BUSY, MODAL, MEDIA = "Window.IsActive(busydialog)", "System.HasActiveModalDialog", "Player.HasMedia"


class FakeKodi(object):
    """`script(segundo)` devuelve las condiciones de Kodi que son ciertas en ese momento."""

    def __init__(self, script):
        self.now, self.script, self.props = 0.0, script, {}
        kodi = self
        self.xbmc = types.ModuleType("xbmc")
        self.xbmc.Player = type("Player", (object,), {})
        self.xbmc.Monitor = type("Monitor", (object,), {"waitForAbort": lambda _, s: kodi.sleep(s)})
        self.xbmc.getCondVisibility = lambda cond: cond in kodi.script(kodi.now)
        self.xbmcgui = types.ModuleType("xbmcgui")
        self.xbmcgui.Window = lambda _id: types.SimpleNamespace(
            getProperty=lambda k: kodi.props.get(k, ""), clearProperty=lambda k: kodi.props.pop(k, None))

    def sleep(self, seconds):
        self.now += seconds
        return False

    def run(self, each=None):
        with mock.patch.dict(sys.modules, {"xbmc": self.xbmc, "xbmcgui": self.xbmcgui}):
            sys.modules.pop("resources.lib.playback", None)
            playback = importlib.import_module("resources.lib.playback")
            watcher = playback.Watcher()
            real = self.sleep
            if each:
                self.sleep = lambda s: (real(s), each(self, watcher, playback), False)[2]
            with mock.patch.object(playback.time, "time", lambda: self.now):
                result = watcher.wait()
            sys.modules.pop("resources.lib.playback", None)
        return result, watcher


class WaitTests(unittest.TestCase):
    def test_cancelado_con_atras(self):
        result, watcher = FakeKodi(lambda t: {BUSY, MODAL} if 1 < t < 12 else set()).run()
        self.assertFalse(result)
        self.assertTrue(watcher.cancelled)

    def test_arranca(self):
        def each(kodi, watcher, _):
            if kodi.now > 10:
                watcher.onAVStarted()
        result, watcher = FakeKodi(lambda t: {BUSY, MODAL} if 1 < t < 8 else set()).run(each)
        self.assertTrue(result)
        self.assertFalse(watcher.cancelled)

    def test_video_lento_no_es_cancelar(self):
        def each(kodi, watcher, _):
            if kodi.now > 40:
                watcher.onAVStarted()
        result, watcher = FakeKodi(lambda t: {BUSY, MODAL} if 1 < t < 8 else ({MEDIA} if t >= 8 else set())).run(each)
        self.assertTrue(result)
        self.assertFalse(watcher.cancelled)

    def test_aviso_abierto_no_es_cancelar(self):
        # Elementum pregunta qué archivo reproducir: hay un aviso delante, no una cancelación.
        def each(kodi, watcher, _):
            if kodi.now > 30:
                watcher.onAVStarted()
        result, _ = FakeKodi(lambda t: {BUSY} if 1 < t < 8 else ({MODAL} if t >= 8 else set())).run(each)
        self.assertTrue(result)

    def test_fallo_de_elementum(self):
        def each(kodi, watcher, playback):
            if kodi.now > 60:
                kodi.props[playback.ELEMENTUM_STATUS + watcher.token] = "failed"
        result, watcher = FakeKodi(lambda t: {BUSY, MODAL} if 1 < t < 62 else set()).run(each)
        self.assertFalse(result)
        self.assertFalse(watcher.cancelled)


if __name__ == "__main__":
    unittest.main()
