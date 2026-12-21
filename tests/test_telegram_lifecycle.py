# -*- coding: utf-8 -*-
"""Arranque, parada y copia de Telegram sin dejar TDLib viva al cerrar Kodi."""
import importlib
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin.video.topiris")


class FakeClient(object):
    def __init__(self, state="starting"):
        self.state = state
        self.started = threading.Event()
        self.stopped = threading.Event()

    def start(self):
        self.started.set()

    def stop(self):
        self.stopped.set()
        self.state = "closed"
        return True


class TelegramLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for key in self.saved:
            del sys.modules[key]
        self.mods = {name: mock.MagicMock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}
        self.modules = mock.patch.dict(sys.modules, self.mods)
        self.modules.start()
        sys.path.insert(0, ROOT)
        self.engine = importlib.import_module("resources.lib.tg.engine")
        self.tdclient = importlib.import_module("resources.lib.tg.tdclient")
        self.tmp = tempfile.TemporaryDirectory(prefix="iris_tg_tests_")
        self.engine.kodiutil.profile_path = lambda: self.tmp.name
        self.engine.kodiutil.setting = lambda name, default="": "1" if name == "tg_api_id" else "hash"
        self.engine.kodiutil.log = mock.MagicMock()

    def tearDown(self):
        self.tmp.cleanup()
        sys.path.remove(ROOT)
        self.modules.stop()
        for key in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[key]
        sys.modules.update(self.saved)

    @staticmethod
    def _write(path, text="x"):
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    @staticmethod
    def _read(path):
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()

    def test_la_copia_solo_guarda_la_sesion_con_tdlib_parada(self):
        active = os.path.join(self.tmp.name, "telegram")
        backup = os.path.join(self.tmp.name, "telegram_backup")
        self._write(os.path.join(active, "authorized.flag"))
        self._write(os.path.join(active, "db", "session.bin"), "session")
        self._write(os.path.join(active, "files", "video.mkv"), "cache")
        self._write(os.path.join(backup, "files", "viejo.mkv"), "old-cache")

        instance = self.engine.Engine()
        instance._save_backup()

        self.assertTrue(os.path.isfile(os.path.join(backup, "authorized.flag")))
        self.assertEqual(self._read(os.path.join(backup, "db", "session.bin")), "session")
        self.assertFalse(os.path.exists(os.path.join(backup, "files")))

    def test_restaurar_no_devuelve_la_cache_multimedia(self):
        backup = os.path.join(self.tmp.name, "telegram_backup")
        self._write(os.path.join(backup, "authorized.flag"))
        self._write(os.path.join(backup, "db", "session.bin"), "session")
        self._write(os.path.join(backup, "files", "video.mkv"), "cache")

        instance = self.engine.Engine()
        instance._restore_if_lost()

        active = os.path.join(self.tmp.name, "telegram")
        self.assertTrue(os.path.isfile(os.path.join(active, "authorized.flag")))
        self.assertTrue(os.path.isfile(os.path.join(active, "db", "session.bin")))
        self.assertFalse(os.path.exists(os.path.join(active, "files")))
        self.assertFalse(os.path.exists(os.path.join(backup, "files")))

    def test_una_copia_fallida_conserva_la_anterior(self):
        active = os.path.join(self.tmp.name, "telegram")
        backup = os.path.join(self.tmp.name, "telegram_backup")
        self._write(os.path.join(active, "authorized.flag"))
        self._write(os.path.join(active, "db", "session.bin"), "new-session")
        self._write(os.path.join(backup, "authorized.flag"))
        self._write(os.path.join(backup, "db", "session.bin"), "old-session")

        instance = self.engine.Engine()
        with mock.patch.object(self.engine.shutil, "copytree", side_effect=OSError("sin espacio")):
            instance._save_backup()

        self.assertEqual(self._read(os.path.join(backup, "db", "session.bin")), "old-session")
        self.assertTrue(os.path.isfile(os.path.join(backup, "authorized.flag")))
        self.assertFalse(os.path.exists(backup + ".new"))

    def test_recupera_una_copia_si_el_intercambio_se_interrumpe(self):
        previous = os.path.join(self.tmp.name, "telegram_backup.old")
        self._write(os.path.join(previous, "authorized.flag"))
        self._write(os.path.join(previous, "db", "session.bin"), "old-session")

        instance = self.engine.Engine()
        instance._restore_if_lost()

        active = os.path.join(self.tmp.name, "telegram")
        backup = os.path.join(self.tmp.name, "telegram_backup")
        self.assertEqual(self._read(os.path.join(active, "db", "session.bin")), "old-session")
        self.assertTrue(os.path.isfile(os.path.join(backup, "authorized.flag")))
        self.assertFalse(os.path.exists(previous))

    def test_cerrar_cancela_un_arranque_a_medias(self):
        client = FakeClient()
        instance = self.engine.Engine()
        with mock.patch.object(self.engine.native, "installed", return_value=True), \
             mock.patch.object(self.engine.native, "load", return_value=object()), \
             mock.patch.object(self.engine, "TdClient", return_value=client):
            instance.boot(allow_download=False)
            self.assertTrue(client.started.wait(2), "TDLib no llegó a iniciar la prueba")
            self.assertTrue(instance.shutdown())

        self.assertTrue(client.stopped.is_set())
        self.assertIsNone(instance.client)
        self.assertFalse(instance._boot_thread and instance._boot_thread.is_alive())
        self.assertEqual(instance.phase, "off")

    def test_la_copia_se_hace_despues_de_detener_el_cliente(self):
        client = FakeClient("ready")
        instance = self.engine.Engine()
        instance.client = client
        order = []
        client.stop = lambda: (order.append("stop"), True)[1]
        instance._save_backup = lambda: order.append("backup")

        self.assertTrue(instance.shutdown())
        self.assertEqual(order, ["stop", "backup"])

    def test_no_destruye_el_puntero_si_el_hilo_lector_sigue_vivo(self):
        api = mock.MagicMock()
        client = self.tdclient.TdClient(api, "db", "files", 1, "hash")
        client._handle = object()
        client._thread = mock.MagicMock()
        client._thread.is_alive.return_value = True

        self.assertFalse(client.stop())
        api.destroy.assert_not_called()
        self.assertIsNotNone(client._handle)

    def test_limpiar_cache_no_olvida_una_descarga_nueva(self):
        instance = self.engine.Engine()
        instance.streamed.add(1)

        class Client(object):
            def __init__(self):
                self.calls = []

            def call(self, payload, timeout=0):
                self.calls.append(payload)
                if payload["@type"] == "cancelDownloadFile":
                    with instance._streamed_lock:
                        instance.streamed.add(2)

        client = Client()
        instance.client = client
        instance.forget_streamed()

        self.assertEqual(instance.streamed, {2})
        self.assertEqual({call["file_id"] for call in client.calls}, {1})


if __name__ == "__main__":
    unittest.main()
