# -*- coding: utf-8 -*-
"""Al actualizar Iris, el servicio se cierra entero aunque Kodi ya no reconozca el add-on."""
import importlib
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin.video.topiris")


class Cierre(unittest.TestCase):
    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] in ("resources", "service")}
        for k in self.saved:
            del sys.modules[k]
        self.mods = {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")}
        self.mods["xbmcvfs"].translatePath.side_effect = lambda p: "/kodi/" + p.split("://")[-1]
        self.patch = mock.patch.dict(sys.modules, self.mods)
        self.patch.start()
        sys.path.insert(0, ROOT)
        self.ku = importlib.import_module("resources.lib.kodiutil")
        self.isdir = mock.patch.object(self.ku.os.path, "isdir", return_value=True)
        self.isdir.start()

    def tearDown(self):
        self.isdir.stop()
        sys.path.remove(ROOT)
        self.patch.stop()
        for k in [k for k in sys.modules if k.split(".")[0] in ("resources", "service")]:
            del sys.modules[k]
        sys.modules.update(self.saved)

    def test_la_carpeta_se_sabe_aunque_kodi_ya_no_reconozca_iris(self):
        addon = self.mods["xbmcaddon"].Addon
        addon.return_value.getAddonInfo.side_effect = lambda k: "special://profile/addon_data/plugin.video.topiris/" if k == "profile" else "x"
        first = self.ku.profile_path()
        addon.side_effect = RuntimeError("Unknown addon id 'plugin.video.topiris'.")
        self.assertEqual(self.ku.profile_path(), first)

    def test_sin_apuntar_antes_usa_la_carpeta_normal(self):
        self.mods["xbmcaddon"].Addon.side_effect = RuntimeError("Unknown addon id")
        self.assertEqual(self.ku.profile_path(), "/kodi/profile/addon_data/plugin.video.topiris/")
        self.assertEqual(self.ku.addon_path(), "/kodi/home/addons/plugin.video.topiris/")

    def test_el_cierre_sigue_aunque_un_paso_falle(self):
        service = importlib.import_module("service")
        done = []

        def telegram():
            raise RuntimeError("Unknown addon id 'plugin.video.topiris'.")
        service.close_all(lambda: done.append("aviso"), telegram, lambda: done.append("servidor"))
        self.assertEqual(done, ["aviso", "servidor"])

    def test_main_cierra_con_close_all(self):
        with open(os.path.join(ROOT, "service.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("close_all(notice.close, ENGINE.shutdown, server.stop)", src)


if __name__ == "__main__":
    unittest.main()
