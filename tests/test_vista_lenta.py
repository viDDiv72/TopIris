# -*- coding: utf-8 -*-
"""Vistas en aparatos lentos y título de la ventana del siguiente capítulo (Kodi simulado)."""
import importlib
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin.video.topiris"))

SEASONS = "plugin://plugin.video.topiris/?action=show&id=1396"


class FakeKodi(object):
    """Kodi que tarda `delay` segundos en enseñar la carpeta nueva; antes se ve `before`."""

    def __init__(self, delay, before="plugin://plugin.video.topiris/?action=season&id=1396&s=2"):
        self.now, self.delay, self.before, self.view, self.applied = 0.0, delay, before, 54, []
        kodi = self
        self.mods = {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")}
        x = self.mods["xbmc"]
        x.getSkinDir = lambda: "skin.estuary"
        x.sleep = lambda ms: setattr(kodi, "now", kodi.now + ms / 1000.0)
        x.getInfoLabel = lambda label: kodi.path() if label == "Container.FolderPath" else ""
        x.executebuiltin = kodi.builtin
        x.getCondVisibility = lambda cond: cond == "Control.IsVisible(%d)" % kodi.view

    def path(self):
        return SEASONS if self.now >= self.delay else self.before

    def builtin(self, cmd, *_):
        if cmd.startswith("Container.SetViewMode("):
            self.applied.append((round(self.now, 1), self.path()))
            view = int(cmd[len("Container.SetViewMode("):-1])
            if self.path() == SEASONS:  # solo se queda si la carpeta nueva ya está en pantalla
                self.view = view

    def navigator(self):
        with mock.patch.dict(sys.modules, self.mods):
            for name in [m for m in sys.modules if m.startswith("resources.lib")]:
                sys.modules.pop(name)
            nav = importlib.import_module("resources.lib.navigator")
        return nav


class SlowDeviceTests(unittest.TestCase):
    def finish(self, delay):
        kodi = FakeKodi(delay)
        nav = kodi.navigator()
        with mock.patch.dict(sys.modules, kodi.mods):
            nav.Ctx.handle, nav.Ctx.path = 1, SEASONS
            nav.finish("seasons", view=nav.VIEW_BIG_LIST)
        return kodi

    def test_aparato_rapido(self):
        kodi = self.finish(0)
        self.assertEqual(kodi.view, 55)
        self.assertEqual(len(kodi.applied), 1)

    def test_aparato_lento_al_volver_atras(self):
        kodi = self.finish(1.5)  # la lista de temporadas tarda 1,5 s en salir
        self.assertEqual(kodi.view, 55)
        self.assertTrue(all(p == SEASONS for _, p in kodi.applied), kodi.applied)

    def test_si_kodi_no_la_ensena_se_pone_igual(self):
        kodi = self.finish(60)
        self.assertTrue(kodi.applied)  # como antes: se intenta igualmente


class NextEpisodeTitleTests(unittest.TestCase):
    def heading(self, params):
        kodi = FakeKodi(0)
        nav = kodi.navigator()
        seen = {}
        with mock.patch.dict(sys.modules, kodi.mods):
            nav.Ctx.params = dict(params, kind="tv", id="1396", season="1", episode="5")
            with mock.patch.object(nav.tmdb, "details", return_value={"name": "Breaking Bad"}), \
                 mock.patch.object(nav.tmdb, "title_of", return_value="Breaking Bad"), \
                 mock.patch.object(nav, "_find_links", return_value=([], [], None, None)), \
                 mock.patch.object(nav, "_ordered_choices", return_value=["x"]), \
                 mock.patch.object(nav, "_choose_until_it_plays",
                                   side_effect=lambda c, f, ask, *a, **k: seen.update(h=ask(["x"], 0))):
                kodi.mods["xbmcgui"].Dialog.return_value.select.side_effect = lambda h, *a, **k: h
                nav.pick_and_play()
        return seen["h"]

    def test_al_terminar_un_capitulo(self):
        self.assertIn("Siguiente capítulo", self.heading({"next": "1"}))
        self.assertIn("Breaking Bad 1x05", self.heading({"next": "1"}))

    def test_desde_tmdb_helper_no_cambia(self):
        self.assertNotIn("Siguiente capítulo", self.heading({}))


if __name__ == "__main__":
    unittest.main()
