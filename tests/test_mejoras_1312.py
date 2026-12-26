# -*- coding: utf-8 -*-
"""1.3.12: seguimiento del capítulo (otro vídeo, guardar al cerrar) y Telegram (tráilers, «Cap.205»)."""
import importlib
import threading
import time
import os
import sys
import types
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(TOP, "plugin.video.topiris")
sys.path.insert(0, os.path.join(ROOT, "resources", "lib", "tg"))
import matcher  # noqa: E402

MB = 1024 * 1024


class CapTests(unittest.TestCase):
    def test_cap_espanol(self):
        self.assertEqual(matcher.episode_of("Silo [HDTV 720p][Cap.205][AC3 5.1 Castellano].mkv"), [(2, 5)])
        self.assertEqual(matcher.episode_of("Silo_Cap.205.mkv"), [(2, 5)])
        self.assertEqual(matcher.episode_of("Los Simpson Capitulo 1012.avi"), [(10, 12)])

    def test_cap_se_acepta_en_la_busqueda(self):
        self.assertGreater(matcher.score("Silo [HDTV][Cap.205].mkv", "", ["Silo"], season=2, episode=5), 0)
        self.assertEqual(matcher.score("Silo [HDTV][Cap.206].mkv", "", ["Silo"], season=2, episode=5), 0)

    def test_temporada_entera_no_es_un_capitulo(self):
        self.assertEqual(matcher.score("Silo Temporada 2 [Cap.201_210].mkv", "", ["Silo"], season=2, episode=1), 0)

    def test_no_confunde_otras_palabras(self):
        for name in ("Capitán América 1080p.mkv", "Cap 1080p.mkv", "Capricornio 2019.mkv"):
            self.assertEqual(matcher.episode_of(name), [], name)

    def test_lo_de_antes_sigue_igual(self):
        for name in ("Silo 2x05.mkv", "Silo S02E05.mkv", "Silo Temporada 2 Capitulo 5.mkv"):
            self.assertEqual(matcher.episode_of(name), [(2, 5)], name)


class TrailerTests(unittest.TestCase):
    def test_trailer_no_es_la_pelicula(self):
        for name in ("House_of_the_Dragon_SEASON_2_Preview_Trailer_HBO_Max_2023_1080p.mp4",
                     "Dune Tráiler oficial 2021 1080p.mp4", "Dune teaser 2021.mp4"):
            self.assertEqual(matcher.score(name, "", ["House of the Dragon", "Dune"], year=2023 if "House" in name else 2021), 0, name)

    def test_pelicula_normal_sigue(self):
        self.assertGreater(matcher.score("Dune (2021) 1080p.mkv", "", ["Dune"], year=2021), 0)

    def test_tamano_minimo(self):
        self.assertTrue(matcher.too_small(9 * MB))                  # tráiler de 9 MB como película
        self.assertFalse(matcher.too_small(1900 * MB))
        self.assertFalse(matcher.too_small(70 * MB, season=1))     # capítulo corto de dibujos
        self.assertTrue(matcher.too_small(20 * MB, season=1))
        self.assertFalse(matcher.too_small(0))                     # sin tamaño no se descarta

    def test_la_busqueda_usa_el_tamano(self):
        with open(os.path.join(ROOT, "resources", "lib", "tg", "engine.py"), encoding="utf-8") as fh:
            src = fh.read()
        find = src[src.index("    def find("):src.index("    def file(")]
        self.assertLess(find.index("matcher.too_small(media[\"size\"], season)"), find.index("matcher.score("))


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.mods = {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")}
        self.mods["xbmc"].Player = type("Player", (object,), {})
        self.mods["xbmcgui"].WindowXMLDialog = type("WindowXMLDialog", (object,), {})
        self.mods["xbmcgui"].Window.return_value.getProperty.return_value = ""
        patcher = mock.patch.dict(sys.modules, self.mods)
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.path.insert(0, ROOT)
        self.addCleanup(sys.path.remove, ROOT)
        for name in [m for m in sys.modules if m == "service" or m.startswith("resources.lib")]:
            sys.modules.pop(name)
        for name in ("native", "engine", "server"):
            sys.modules["resources.lib.tg." + name] = mock.MagicMock()
        self.service = importlib.import_module("service")
        self.saved, self.released = [], []
        self.service.resume.save = lambda key, pos, total, extra=None: self.saved.append((key, pos, total))
        self.service.resume.release_pending = self.released.append
        self.tracker = self.service.ResumeTracker(mock.MagicMock())
        self.tracker.active = {"key": "tv:7:1:1"}
        self.tracker.seeked = self.tracker.landed = True
        self.tracker.pos, self.tracker.total = 1500.0, 3000.0

    def test_otro_video_deja_de_seguirse(self):
        self.tracker.tick(True, "/biblioteca/otra_pelicula.mkv")
        self.assertIsNone(self.tracker.active)
        self.assertEqual(self.saved, [("tv:7:1:1", 1500.0, 3000.0)])  # se guarda lo que llevaba, no lo del otro
        self.assertEqual(self.released, ["tv:7:1:1"])
        self.assertIsNone(self.tracker.finished)

    def test_el_mismo_video_sigue(self):
        self.tracker.player.getTime.return_value = 1600.0
        self.tracker.player.getTotalTime.return_value = 3000.0
        self.tracker.tick(True, "http://127.0.0.1:65220/files/Silo.mkv")
        self.assertEqual(self.tracker.active["key"], "tv:7:1:1")
        self.assertEqual(self.tracker.pos, 1600.0)

    def test_al_cerrar_se_guarda(self):
        self.tracker.save_now()
        self.assertEqual(self.saved, [("tv:7:1:1", 1500.0, 3000.0)])

    def test_al_cerrar_sin_haber_llegado_no_pisa(self):
        self.tracker.landed = False  # aún cargando el salto: no se guarda el 0
        self.tracker.save_now()
        self.assertEqual(self.saved, [])

    def test_el_servicio_guarda_al_pararse(self):
        with open(os.path.join(ROOT, "service.py"), encoding="utf-8") as fh:
            main = fh.read().split("def main():", 1)[1]
        self.assertIn("close_all(tracker.save_now,", main)


if __name__ == "__main__":
    unittest.main()


class TdClientCloseTests(unittest.TestCase):
    """Con un vídeo de Telegram en marcha al cerrarse Iris, su hilo no puede quedarse esperando."""

    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for key in self.saved:
            del sys.modules[key]
        self.modules = mock.patch.dict(sys.modules, {n: mock.MagicMock() for n in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")})
        self.modules.start()
        sys.path.insert(0, ROOT)
        self.td = importlib.import_module("resources.lib.tg.tdclient")
        self.td.kodiutil.log = mock.MagicMock()
        self.api = mock.MagicMock()
        self.api.receive.side_effect = lambda handle, wait: (time.sleep(0.05), None)[1]
        self.client = self.td.TdClient(self.api, "db", "files", 1, "hash")
        self.client._handle = object()
        self.client._running = True
        self.reader = self.client._thread = threading.Thread(target=self.client._loop)
        self.reader.start()

    def tearDown(self):
        self.client._running = False
        self.reader.join(2)
        sys.path.remove(ROOT)
        self.modules.stop()
        for key in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[key]
        sys.modules.update(self.saved)

    def test_una_pregunta_pendiente_termina_al_cerrar(self):
        errors = []

        def ask():
            try:
                self.client.call({"@type": "getFileDownloadedPrefixSize"}, timeout=15)
            except self.td.TdError as exc:
                errors.append(exc)
        t = threading.Thread(target=ask)
        t.start()
        time.sleep(0.2)
        started = time.time()
        self.assertTrue(self.client.stop())
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertLess(time.time() - started, 3)
        self.assertEqual(len(errors), 1)

    def test_no_se_envia_nada_a_un_cliente_cerrado(self):
        self.client.stop()
        self.api.send.reset_mock()
        with self.assertRaises(self.td.TdError):
            self.client.call({"@type": "getFile", "file_id": 1}, timeout=15)
        self.api.send.assert_not_called()
        self.api.destroy.assert_called_once()


class SendTests(unittest.TestCase):
    """El vídeo de Telegram se envía en trozos que miran si Iris se está parando."""

    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for key in self.saved:
            del sys.modules[key]
        self.modules = mock.patch.dict(sys.modules, {n: mock.MagicMock() for n in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")})
        self.modules.start()
        sys.path.insert(0, ROOT)
        for name in ("engine", "native"):
            sys.modules["resources.lib.tg." + name] = mock.MagicMock()
        self.server = importlib.import_module("resources.lib.tg.server")

    def tearDown(self):
        sys.path.remove(ROOT)
        self.modules.stop()
        for key in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[key]
        sys.modules.update(self.saved)

    def test_espera_y_no_pierde_datos(self):
        import socket
        out = []
        answers = iter([socket.timeout(), 3, socket.timeout(), 100])

        def send(view):
            a = next(answers)
            if isinstance(a, Exception):
                raise a
            out.append(bytes(view[:a]))
            return min(a, len(view))
        conn = types.SimpleNamespace(send=send)
        self.assertTrue(self.server._send_all(None, conn, b"0123456789", threading.Event()))
        self.assertEqual(b"".join(out), b"0123456789")

    def test_si_iris_para_deja_de_enviar(self):
        import socket
        stopping = threading.Event()
        calls = []

        def send(view):
            calls.append(1)
            if len(calls) == 2:
                stopping.set()
            raise socket.timeout()  # Kodi no lee nada (memoria llena)
        started = time.time()
        self.assertFalse(self.server._send_all(None, types.SimpleNamespace(send=send), b"x" * 10, stopping))
        self.assertLess(time.time() - started, 1)

    def test_el_bucle_usa_el_envio_con_espera(self):
        with open(os.path.join(ROOT, "resources", "lib", "tg", "server.py"), encoding="utf-8") as fh:
            src = fh.read()
        pump = src[src.index("    def _pump("):src.index("class LocalServer(")]
        self.assertIn("conn.settimeout(1.0)", pump)
        self.assertNotIn("self.wfile.write(data)", pump)
