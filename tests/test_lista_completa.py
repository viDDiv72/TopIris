# -*- coding: utf-8 -*-
"""Al parar un vídeo, la lista de detrás no se puede quedar vacía ni a medias."""
import importlib
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin.video.topiris")
PATH = "plugin://plugin.video.topiris/?action=show&id=1396"


class ListaCompleta(unittest.TestCase):
    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for k in self.saved:
            del sys.modules[k]
        self.mods = {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")}
        self.patch = mock.patch.dict(sys.modules, self.mods)
        self.patch.start()
        sys.path.insert(0, ROOT)
        self.guard = importlib.import_module("resources.lib.list_guard")
        self.guard.kodiutil = mock.MagicMock()
        self.props, self.shown, self.here, self.modal = {}, "6", PATH, 0
        self.refreshes, self.after, self.steps, self.play = 0, "6", 0, False
        win = self.mods["xbmcgui"].Window.return_value
        win.setProperty.side_effect = self.props.__setitem__
        win.getProperty.side_effect = lambda k: self.props.get(k, "")
        x = self.mods["xbmc"]
        x.getInfoLabel.side_effect = lambda n: self.here if n.endswith("FolderPath") else self.shown
        x.getCondVisibility.side_effect = lambda c: bool(self.modal) if c == "System.HasActiveModalDialog" else not self.modal
        x.executebuiltin.side_effect = self._builtin
        self.guard.remember(6, PATH)

    def tearDown(self):
        sys.path.remove(ROOT)
        self.patch.stop()
        for k in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[k]
        sys.modules.update(self.saved)

    def _builtin(self, cmd):
        self.assertEqual(cmd, "Container.Refresh")
        self.refreshes += 1
        self.shown = self.after

    def _wait(self, _):
        self.steps += 1
        self.assertLess(self.steps, 5000, "no termina nunca")
        self.modal = max(0, self.modal - 1)
        return False

    def run_guard(self):
        monitor = mock.MagicMock()
        monitor.waitForAbort.side_effect = self._wait
        g = self.guard.ListGuard(monitor, lambda: self.play)
        g.turn = 1
        g._watch(1)
        return self.refreshes

    def test_lista_entera_no_se_toca(self):
        self.assertEqual(self.run_guard(), 0)

    def test_vacia_o_a_medias_se_recarga_una_vez(self):
        for n in ("0", "1", "7"):
            self.shown, self.refreshes = n, 0
            self.assertEqual(self.run_guard(), 1, n)
            self.assertEqual(self.shown, "6")

    def test_si_no_se_arregla_para(self):
        self.shown = self.after = "0"
        self.assertEqual(self.run_guard(), 3)

    def test_espera_a_que_se_cierre_el_menu_de_encima(self):
        self.shown, self.modal = "0", 400  # mucho más de 25 s con la lista del siguiente abierta
        self.assertEqual(self.run_guard(), 1)
        self.assertGreater(self.steps, 400)

    def test_otra_carpeta_u_otro_video_no_se_toca(self):
        self.shown, self.here = "0", "plugin://otro/"
        self.assertEqual(self.run_guard(), 0)
        self.here, self.play = PATH, True
        self.assertEqual(self.run_guard(), 0)

    def test_el_plugin_apunta_las_filas_que_entrega(self):
        nav = importlib.import_module("resources.lib.navigator")
        nav.Ctx.path, nav.Ctx.count = PATH, 0
        nav.add_dir("a", "b")
        nav.add_dir("c", "d")
        nav.finish()
        self.assertEqual(self.props["topiris_list"], "2|" + PATH)


if __name__ == "__main__":
    unittest.main()
