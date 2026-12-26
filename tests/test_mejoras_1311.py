# -*- coding: utf-8 -*-
"""1.3.11: el servicio se para a tiempo cuando Kodi actualiza Iris (sin que Kodi lo mate)."""
import importlib
import io
import os
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(TOP, "plugin.video.topiris")


class KodiCase(unittest.TestCase):
    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for key in self.saved:
            del sys.modules[key]
        self.mods = {name: mock.MagicMock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs", "xbmcplugin")}
        self.modules = mock.patch.dict(sys.modules, self.mods)
        self.modules.start()
        sys.path.insert(0, ROOT)
        self.kodiutil = importlib.import_module("resources.lib.kodiutil")
        self.tmp = tempfile.TemporaryDirectory(prefix="iris_1311_")
        self.kodiutil.profile_path = lambda: self.tmp.name
        self.kodiutil.log = mock.MagicMock()

    def tearDown(self):
        self.tmp.cleanup()
        sys.path.remove(ROOT)
        self.modules.stop()
        for key in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[key]
        sys.modules.update(self.saved)


class SlowResponse(object):
    """Respuesta que da los datos a trozos."""
    def __init__(self, data, on_read=None):
        self.buf, self.on_read, self.headers = io.BytesIO(data), on_read, {}
        self.reads = 0

    def read(self, n=-1):
        self.reads += 1
        if self.on_read:
            self.on_read(self.reads)
        return self.buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class CatalogTests(KodiCase):
    def setUp(self):
        super().setUp()
        self.catalog = importlib.import_module("resources.lib.catalog")

    def tearDown(self):
        self.catalog.SHOULD_STOP = None
        super().tearDown()

    def test_la_bajada_se_para_si_kodi_lo_pide(self):
        stop = threading.Event()
        self.catalog.SHOULD_STOP = stop.is_set
        resp = SlowResponse(b"x" * (self.catalog.PIECE * 10), on_read=lambda n: n == 2 and stop.set())
        with self.assertRaises(self.catalog.Stopped):
            self.catalog._read_all(resp)
        self.assertLess(resp.reads, 4)

    def test_sin_parada_se_baja_entera(self):
        data = b"y" * (self.catalog.PIECE * 3 + 5)
        self.assertEqual(self.catalog._read_all(SlowResponse(data)), data)

    def _lists(self, names):
        for name in names:
            with open(self.catalog._path(name), "w", encoding="utf-8") as fh:
                fh.write("[]")
            old = time.time() - 5 * 3600
            os.utime(self.catalog._path(name), (old, old))

    def test_al_encender_no_se_baja_dos_veces(self):
        self._lists(self.catalog.NAMES)
        fetched = []
        with mock.patch.object(self.catalog, "_check", return_value=False), \
                mock.patch.object(self.catalog, "_fetch_and_save", side_effect=lambda n: fetched.append(n) or True), \
                mock.patch.object(self.catalog, "refresh_all") as refresh:
            self.catalog.sync()
        self.assertEqual(fetched, [])
        refresh.assert_not_called()
        for name in self.catalog.NAMES:
            self.assertLess(time.time() - os.path.getmtime(self.catalog._path(name)), 60)

    def test_solo_se_baja_la_que_falta(self):
        self._lists(["movies", "series"])
        fetched = []
        with mock.patch.object(self.catalog, "_check", return_value=False), \
                mock.patch.object(self.catalog, "_fetch_and_save", side_effect=lambda n: fetched.append(n) or True):
            self.catalog.sync()
        self.assertEqual(fetched, ["estrenos"])

    def test_si_github_no_contesta_se_hace_como_antes(self):
        with mock.patch.object(self.catalog, "_check", return_value=None), \
                mock.patch.object(self.catalog, "refresh_all") as refresh:
            self.catalog.sync()
        refresh.assert_called_once()

    def test_check_updates_sigue_devolviendo_si_o_no(self):
        for value, expected in ((True, True), (False, False), (None, False)):
            with mock.patch.object(self.catalog, "_check", return_value=value):
                self.assertIs(self.catalog.check_updates(), expected)


class TmdbTests(KodiCase):
    def setUp(self):
        super().setUp()
        self.tmdb = importlib.import_module("resources.lib.catalog_tmdb")

    def test_reintenta_con_esperas_cortas(self):
        self.tmdb.TIMEOUT, self.tmdb.TRIES = 4, 3
        calls = []

        def fail(req, timeout):
            calls.append(timeout)
            raise socket.timeout("lento")
        with mock.patch.object(self.tmdb.urllib.request, "urlopen", side_effect=fail):
            with self.assertRaises(socket.timeout):
                self.tmdb._open_json(object())
        self.assertEqual(calls, [4, 4, 4])

    def test_no_reintenta_si_kodi_para_iris(self):
        self.tmdb.TIMEOUT, self.tmdb.TRIES = 4, 3
        self.tmdb.SHOULD_STOP = lambda: True
        calls = []

        def fail(req, timeout):
            calls.append(timeout)
            raise socket.timeout("lento")
        with mock.patch.object(self.tmdb.urllib.request, "urlopen", side_effect=fail):
            with self.assertRaises(socket.timeout):
                self.tmdb._open_json(object())
        self.assertEqual(len(calls), 1)

    def test_fuera_del_servicio_todo_igual(self):
        self.assertEqual((self.tmdb.TIMEOUT, self.tmdb.TRIES, self.tmdb.SHOULD_STOP), (20, 1, None))


class NativeDownloadTests(KodiCase):
    def test_la_descarga_del_motor_se_para(self):
        native = importlib.import_module("resources.lib.tg.native")
        stop = threading.Event()
        resp = SlowResponse(b"z" * (256 * 1024 * 8), on_read=lambda n: n == 2 and stop.set())
        resp.headers = {"Content-Length": str(256 * 1024 * 8)}
        timeouts = []
        with mock.patch.object(native.urllib.request, "urlopen", side_effect=lambda req, timeout: timeouts.append(timeout) or resp):
            with self.assertRaises(native.NativeError):
                native._download("https://x", should_stop=stop.is_set)
        self.assertEqual(timeouts, [4])
        self.assertLess(resp.reads, 4)


class StreamStopTests(KodiCase):
    def setUp(self):
        super().setUp()
        self.server = importlib.import_module("resources.lib.tg.server")

    def test_el_video_deja_de_enviarse_al_parar(self):
        stopping = threading.Event()
        stopping.set()
        fake = types.SimpleNamespace(ready_bytes=lambda fid, pos: 10 ** 9, download_from=lambda *a, **k: None,
                                     file=lambda fid: {"local": {"path": __file__}})
        handler = types.SimpleNamespace(wfile=io.BytesIO(), server=types.SimpleNamespace(stopping=stopping))
        with mock.patch.object(self.server, "ENGINE", fake):
            started = time.time()
            self.server._Handler._pump(handler, 1, 0, 10 ** 8)
        self.assertEqual(handler.wfile.tell(), 0)
        self.assertLess(time.time() - started, 1)

    def test_cortar_cierra_las_conexiones_abiertas(self):
        srv = self.server._Server(("127.0.0.1", 0), self.server._Handler)
        try:
            conn = mock.MagicMock()
            srv.active.add(conn)
            self.assertEqual(srv.cut_streams(), 1)
            conn.shutdown.assert_called_once_with(socket.SHUT_RDWR)
            self.assertTrue(srv.stopping.is_set())
        finally:
            srv.server_close()

    def test_el_servicio_corta_los_videos_antes_de_cerrar(self):
        with open(os.path.join(ROOT, "service.py"), encoding="utf-8") as fh:
            src = fh.read()
        main = src[src.index("def main():"):]
        cut = main.index("server.stop_streams)")
        self.assertLess(cut, main.index("    finally:\n        close_all(notice.close, ENGINE.shutdown, server.stop)"))


class PendingTests(KodiCase):
    def setUp(self):
        super().setUp()
        self.resume = importlib.import_module("resources.lib.resume")

    def test_el_iris_nuevo_sigue_el_mismo_video(self):
        self.resume.set_pending("tv:1:2:3", 120, {"title": "x"})
        first = self.resume.claim_pending("plugin://plugin.video.elementum/play?a")
        self.assertEqual(first["key"], "tv:1:2:3")
        self.assertFalse(first.get("resumed"))
        again = self.resume.claim_pending("plugin://plugin.video.elementum/play?a")
        self.assertTrue(again["resumed"])
        self.assertEqual(again["key"], "tv:1:2:3")

    def test_otro_video_no_se_confunde(self):
        self.resume.set_pending("movie:9", 0, {})
        self.resume.claim_pending("plugin://plugin.video.elementum/play?a")
        self.assertIsNone(self.resume.claim_pending("plugin://plugin.video.elementum/play?otro"))

    def test_al_acabar_se_borra(self):
        self.resume.set_pending("movie:9", 0, {})
        self.resume.claim_pending("p")
        self.resume.release_pending("movie:9")
        self.assertIsNone(self.resume.claim_pending("p"))

    def test_no_se_borra_el_pendiente_de_otro_video(self):
        self.resume.set_pending("movie:9", 0, {})
        self.resume.claim_pending("p")
        self.resume.set_pending("movie:10", 0, {})  # el usuario ya ha elegido otro
        self.resume.release_pending("movie:9")
        self.assertEqual(self.resume.claim_pending("q")["key"], "movie:10")

    def test_pendiente_viejo_sin_recoger_no_vale(self):
        self.resume.set_pending("movie:9", 0, {})
        data = self.kodiutil.read_json(self.resume.PENDING, {})
        data["ts"] = time.time() - 3600
        self.kodiutil.write_json(self.resume.PENDING, data)
        self.assertIsNone(self.resume.claim_pending("p"))


if __name__ == "__main__":
    unittest.main()
