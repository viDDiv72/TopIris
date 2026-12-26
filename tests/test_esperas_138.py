# -*- coding: utf-8 -*-
"""1.3.8: un servicio lento no es un servicio cortado, y no se espera de más a GitHub ni a TMDB."""
import json
import os
import socket
import time
import unittest

import test_iris  # noqa: F401  (prepara los módulos falsos de Kodi)
from test_iris import PROFILE, tf
from test_cortes import FakeHome, BASE_T, BASE_P, stream
from test_iris import HASH_B
from resources.lib import catalog, catalog_tmdb, kodiutil, net_guard


class SlowTorrentioTests(unittest.TestCase):
    def setUp(self):
        self._orig = (tf._get_json, tf.providers, tf.allowed_qualities, net_guard._home)
        self.home = FakeHome()
        net_guard._home = lambda: self.home
        tf.providers = lambda: [("Torrentio", BASE_T), ("Peerflix", BASE_P)]
        tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}
        self.calls = []

        def fake(url, timeout=0):
            self.calls.append(url)
            if url.startswith(BASE_T):
                raise socket.timeout("timed out")   # conecta, pero no contesta a tiempo
            return {"streams": [stream(HASH_B, 4, "720p")]}
        tf._get_json = fake

    def tearDown(self):
        tf._get_json, tf.providers, tf.allowed_qualities, net_guard._home = self._orig

    def test_lento_se_reintenta_y_no_se_deja(self):
        _, _, errors = tf.find("movie", "tt50")
        self.assertEqual(sum(1 for u in self.calls if u.startswith(BASE_T)), tf.FIND_ATTEMPTS)
        self.assertFalse(net_guard.is_down("Torrentio"))
        self.assertEqual(errors, ["Torrentio no responde"])

    def test_la_siguiente_ficha_vuelve_a_preguntar(self):
        tf.find("movie", "tt51")
        self.calls = []
        tf.find("movie", "tt52")
        self.assertTrue(any(u.startswith(BASE_T) for u in self.calls))


class GithubWaitTests(unittest.TestCase):
    def setUp(self):
        self._orig = catalog.urllib.request.urlopen
        self.info = os.path.join(PROFILE, "catalog_info.json")
        kodiutil.write_json_path(self.info, {"updated": "ayer", "checked": 0})
        self.opened = 0

        def no_net(*a, **k):
            self.opened += 1
            raise OSError("no contesta")
        catalog.urllib.request.urlopen = no_net

    def tearDown(self):
        catalog.urllib.request.urlopen = self._orig

    def test_si_github_no_contesta_no_se_le_pregunta_en_cada_vuelta(self):
        self.assertFalse(catalog.check_updates())
        self.assertFalse(catalog.check_updates())
        self.assertFalse(catalog.check_updates())
        self.assertEqual(self.opened, 1)
        with open(self.info, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["updated"], "ayer")   # las listas que hay no se tocan

    def test_pasados_diez_minutos_se_vuelve_a_preguntar(self):
        catalog.check_updates()
        with open(self.info, encoding="utf-8") as fh:
            saved = json.load(fh)
        saved["retry"] = time.time() - 1
        kodiutil.write_json_path(self.info, saved)
        catalog.check_updates()
        self.assertEqual(self.opened, 2)


class TmdbWaitTests(unittest.TestCase):
    def setUp(self):
        self._orig = (net_guard._home, net_guard.reachable, catalog_tmdb.urllib.request.urlopen)
        self.home = FakeHome()
        net_guard._home = lambda: self.home
        self.probes, self.opened = 0, 0

        def probe(url, wait=0):
            self.probes += 1
            return False
        net_guard.reachable = probe

        def opened(*a, **k):
            self.opened += 1
            raise OSError("no contesta")
        catalog_tmdb.urllib.request.urlopen = opened

    def tearDown(self):
        net_guard._home, net_guard.reachable, catalog_tmdb.urllib.request.urlopen = self._orig

    def _old_copy(self, path, data):
        query = {"api_key": catalog_tmdb._api_key(), "language": "es-ES", "include_adult": "false"}
        url = "%s%s?%s" % (catalog_tmdb.API_ROOT, path, catalog_tmdb.urllib.parse.urlencode(query))
        cache = catalog_tmdb._cache_file(url)
        kodiutil.write_json_path(cache, data)
        os.utime(cache, (time.time() - 7200,) * 2)

    def test_sin_conexion_usa_la_copia_sin_esperar(self):
        self._old_copy("/movie/77", {"id": 77})
        self.assertEqual(catalog_tmdb._fetch("/movie/77"), {"id": 77})
        self.assertEqual(self.opened, 0)
        self.assertTrue(net_guard.is_down("TMDB"))
        self.assertEqual(catalog_tmdb._fetch("/movie/77"), {"id": 77})
        self.assertEqual(self.probes, 1)   # la segunda ni comprueba

    def test_sin_copia_avisa_del_error(self):
        with self.assertRaises(catalog_tmdb.TmdbError):
            catalog_tmdb._fetch("/movie/78")
        self.assertEqual(self.opened, 0)

    def test_copia_reciente_no_pregunta(self):
        self._old_copy("/movie/79", {"id": 79})
        os.utime(catalog_tmdb._cache_file(
            "%s/movie/79?%s" % (catalog_tmdb.API_ROOT, catalog_tmdb.urllib.parse.urlencode(
                {"api_key": catalog_tmdb._api_key(), "language": "es-ES", "include_adult": "false"}))), None)
        self.assertEqual(catalog_tmdb._fetch("/movie/79"), {"id": 79})
        self.assertEqual(self.probes, 0)


if __name__ == "__main__":
    unittest.main()
