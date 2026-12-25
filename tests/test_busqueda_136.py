# -*- coding: utf-8 -*-
"""1.3.6: series con enlaces solo en su última temporada, espera a Telegram acotada y
proceso de fondo que no se cae por un fallo."""
import importlib
import os
import sys
import threading
import time
import unittest
from unittest import mock

import test_iris  # noqa: F401  (prepara los módulos falsos de Kodi)
from test_iris import tf

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin.video.topiris")
TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")


class ShowHasLinksTests(unittest.TestCase):
    def setUp(self):
        self._orig = tf.has_links
        self.asked = []
        self.answers = {}

        def has_links(kind, imdb, season=None, episode=None):
            self.asked.append((season, episode))
            return self.answers.get((season, episode), (False, True))
        tf.has_links = has_links

    def tearDown(self):
        tf.has_links = self._orig

    @staticmethod
    def details(season, episode):
        return lambda: {"last_episode_to_air": {"season_number": season, "episode_number": episode}}

    def test_con_el_1x01_basta(self):
        self.answers[(1, 1)] = (True, True)
        self.assertEqual(tf.show_has_links("tt1", self.details(22, 1)), (True, True))
        self.assertEqual(self.asked, [(1, 1)])

    def test_sin_1x01_mira_el_ultimo_capitulo(self):
        self.answers[(22, 1)] = (True, True)   # Anatomía de Grey
        self.assertEqual(tf.show_has_links("tt1", self.details(22, 1)), (True, True))
        self.assertEqual(self.asked, [(1, 1), (22, 1)])

    def test_ninguno_tiene(self):
        self.assertEqual(tf.show_has_links("tt1", self.details(4, 10)), (False, True))
        self.assertEqual(self.asked, [(1, 1), (4, 10), (4, 1)])

    def test_ultimo_aun_sin_castellano_mira_el_primero_de_su_temporada(self):
        self.answers[(23, 1)] = (True, True)   # Anatomía de Grey: 23x06 no, 23x01 sí
        self.assertEqual(tf.show_has_links("tt1", self.details(23, 6)), (True, True))
        self.assertEqual(self.asked, [(1, 1), (23, 6), (23, 1)])

    def test_si_el_ultimo_es_el_1x01_no_se_repite(self):
        tf.show_has_links("tt1", self.details(1, 1))
        self.assertEqual(self.asked, [(1, 1)])

    def test_sin_respuesta_no_se_decide(self):
        self.answers[(1, 1)] = (None, False)
        self.answers[(3, 8)] = (None, False)
        self.answers[(3, 1)] = (None, False)
        self.assertEqual(tf.show_has_links("tt1", self.details(3, 8)), (None, False))

    def test_un_no_dudoso_no_se_guarda_como_seguro(self):
        self.answers[(3, 8)] = (False, False)
        self.assertEqual(tf.show_has_links("tt1", self.details(3, 8)), (False, False))

    def test_si_tmdb_falla_no_se_da_por_seguro(self):
        def broken():
            raise RuntimeError("sin red")
        self.assertEqual(tf.show_has_links("tt1", broken), (False, False))

    def test_sin_capitulos_emitidos(self):
        self.assertEqual(tf.show_has_links("tt1", lambda: {}), (False, True))
        self.assertEqual(self.asked, [(1, 1)])


class CatalogUsesLastEpisodeTests(unittest.TestCase):
    def test_github_mira_el_ultimo_capitulo(self):
        sys.path.insert(0, TOOLS)
        try:
            b = importlib.import_module("build_catalog")
        finally:
            sys.path.remove(TOOLS)
        calls = []
        orig_tmdb, orig_has = b.tmdb, b.torrent_finder.has_links

        def fake_tmdb(path, **params):
            calls.append(path)
            return {"last_episode_to_air": {"season_number": 21, "episode_number": 1}}
        b.tmdb = fake_tmdb
        b.torrent_finder.has_links = lambda kind, imdb, s=None, e=None: ((s, e) == (21, 1), True)
        # 21x01 es a la vez el último emitido y el primero de su temporada: se pregunta una vez
        try:
            res = b.check("tv", {"id": 1416}, {"imdb": "tt0413573"}, time.time() + 60)
        finally:
            b.tmdb, b.torrent_finder.has_links = orig_tmdb, orig_has
        self.assertEqual(res, {"imdb": "tt0413573", "ok": True, "sure": True})
        self.assertEqual(calls, ["/tv/1416"])


class TelegramWaitTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for k in self.saved:
            del sys.modules[k]
        self.mods = {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")}
        self.patch = mock.patch.dict(sys.modules, self.mods)
        self.patch.start()
        sys.path.insert(0, ROOT)
        self.nav = importlib.import_module("resources.lib.navigator")
        self.nav.kodiutil = mock.MagicMock()
        self.nav.alldebrid = mock.MagicMock()
        self.nav.alldebrid.connected.return_value = False
        self.nav.tmdb = mock.MagicMock()
        self.nav.TG_WAIT, self.nav.TG_WAIT_ALONE = 0.3, 1.5
        self.release = threading.Event()

    def tearDown(self):
        self.release.set()
        sys.path.remove(ROOT)
        self.patch.stop()
        for k in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[k]
        sys.modules.update(self.saved)

    def slow_telegram(self, seconds):
        def lookup(row, season, episode, out):
            self.release.wait(seconds)
            out.append({"name": "Peli 1080p", "quality": "1080p", "size": 1})
        self.nav._telegram_lookup = lookup

    def torrents(self, items):
        self.nav.torrent_finder = mock.MagicMock()
        self.nav.torrent_finder.find.return_value = (items, 0, [])
        self.nav.torrent_finder.best_per_quality.side_effect = lambda items, group: items

    def test_con_torrents_no_espera_a_telegram(self):
        self.torrents([{"provider": "Torrentio", "hash": "a", "peers": 5}])
        self.slow_telegram(5)
        t = time.time()
        torrents, tg, errors = self.nav.gather({"media_type": "movie", "id": 1})
        self.assertLess(time.time() - t, 1.5)
        self.assertEqual(tg, [])
        self.assertEqual(len(torrents), 1)
        self.assertTrue(any(e.startswith("Telegram tarda") for e in errors))

    def test_telegram_rapido_sale_como_siempre(self):
        self.torrents([{"provider": "Torrentio", "hash": "a", "peers": 5}])
        self.slow_telegram(0)
        torrents, tg, errors = self.nav.gather({"media_type": "movie", "id": 1})
        self.assertEqual(len(tg), 1)
        self.assertEqual(errors, [])

    def test_sin_torrents_se_espera_mas_a_telegram(self):
        self.torrents([])
        self.slow_telegram(0.8)   # más que TG_WAIT, menos que TG_WAIT_ALONE
        torrents, tg, errors = self.nav.gather({"media_type": "movie", "id": 1})
        self.assertEqual(len(tg), 1)
        self.assertEqual(errors, [])


class ServiceLoopTests(unittest.TestCase):
    def test_un_fallo_no_para_el_servicio_y_siempre_se_cierra(self):
        with open(os.path.join(ROOT, "service.py"), encoding="utf-8") as fh:
            src = fh.read()
        main = src[src.index("def main():"):]
        loop = main[main.index("while not monitor.abortRequested():"):]
        self.assertIn("Servicio: error en una vuelta", loop)
        self.assertIn("finally:\n        close_all(notice.close, ENGINE.shutdown, server.stop)", main)
        self.assertIn("Telegram: no se pudo arrancar", main)


if __name__ == "__main__":
    unittest.main()
