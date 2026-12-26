# -*- coding: utf-8 -*-
"""Catálogo de GitHub (26/12/2026): el «no» de Torrentio se recuerda y no se espera horas a quien no contesta."""
import importlib
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CatalogBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(TOP, "tools"))
        cls.b = importlib.import_module("build_catalog")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="iris_cat_")
        self.asked = []
        self.rows = [{"id": i, "title": "Peli %d" % i, "release_date": "2010-01-01", "popularity": 100 - i, "media_type": "movie"}
                     for i in range(1, 9)]
        self.answers = {}   # (proveedor, imdb) -> (ok, sure); por defecto, «no» seguro

    def tearDown(self):
        self.tmp.cleanup()

    def has_links(self, kind, imdb, season=None, episode=None):
        lane = [p for p, _ in self.b.torrent_finder.providers()]
        provider = lane[0] if len(lane) == 1 else "ambos"
        self.asked.append((provider, imdb))
        answer = self.answers.get((provider, imdb), self.answers.get((provider, "*"), (False, True)))
        if answer == "lento":
            time.sleep(0.3)
            return None, False
        return answer

    def run_main(self, minutes=1):
        b = self.b
        both = [("Torrentio", "t"), ("Peerflix", "p")]
        argv = ["build_catalog.py", "--dir", self.tmp.name, "--minutes", str(minutes),
                "--movie-pages", "1", "--estreno-pages", "0", "--series-pages", "0", "--workers", "2",
                "--gap", "0", "--peer-gap", "0"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(b, "_ALL_PROVIDERS", lambda: both), \
                mock.patch.object(b, "spain_releases", lambda today: []), \
                mock.patch.object(b, "spain_series_releases", lambda today: []), \
                mock.patch.object(b, "refresh_spain", lambda state, today: None), \
                mock.patch.object(b, "refresh_spain_series", lambda state, today: None), \
                mock.patch.object(b, "discover", lambda kind, params, pages: list(self.rows) if kind == "movie" and pages else []), \
                mock.patch.object(b, "tmdb", lambda path, **kw: {"imdb_id": "tt%s" % path.split("/")[2]}), \
                mock.patch.object(b.torrent_finder, "has_links", self.has_links), \
                mock.patch.object(b, "PEER_REST", 0), \
                mock.patch.object(b, "PEER_GIVEUP", 1.0), \
                mock.patch.object(b, "TIO_GIVEUP", 0.5), \
                mock.patch.object(b, "MIN_PER_LIST", 0), \
                mock.patch("builtins.print"):
            b.main()
        with open(os.path.join(self.tmp.name, "state.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_el_no_de_torrentio_se_recuerda_y_no_se_repite(self):
        self.answers[("Peerflix", "*")] = (None, False)       # Peerflix no contesta a GitHub
        self.answers[("Torrentio", "tt1")] = (True, True)
        state = self.run_main()
        self.assertTrue(state["movie:1"]["ok"])
        self.assertIn(self.b.TIO_NO, state["movie:2"])         # Torrentio dijo que no: apuntado
        self.assertNotIn("ok", state["movie:2"])                # aún no se sabe (falta Peerflix)
        first_tio = sum(1 for p, _ in self.asked if p == "Torrentio")
        self.asked.clear()
        self.run_main()
        # Segunda vez: a Torrentio no se le pregunta otra vez por lo que ya dijo que no
        self.assertEqual([i for p, i in self.asked if p == "Torrentio"], [])
        self.assertTrue(any(p == "Peerflix" for p, _ in self.asked))
        self.assertEqual(first_tio, 8)

    def test_peerflix_contesta_mas_tarde_y_se_guarda(self):
        self.answers[("Peerflix", "*")] = (None, False)
        self.run_main()
        self.answers[("Peerflix", "*")] = (False, True)
        self.answers[("Peerflix", "tt3")] = (True, True)
        state = self.run_main()
        self.assertTrue(state["movie:3"]["ok"])
        self.assertNotIn(self.b.TIO_NO, state["movie:3"])
        self.assertIs(state["movie:4"]["ok"], False)
        self.assertNotIn(self.b.TIO_NO, state["movie:4"])

    def test_si_torrentio_no_contesta_no_se_espera_horas(self):
        self.answers[("Torrentio", "*")] = "lento"
        started = time.time()
        self.run_main(minutes=5)
        self.assertLess(time.time() - started, 30)
        # se deja de preguntar tras el rato sin respuesta: no se pregunta por los 8
        self.assertLess(sum(1 for p, _ in self.asked if p == "Torrentio"), 8)

    def test_si_peerflix_no_contesta_la_cola_se_deja(self):
        self.answers[("Peerflix", "*")] = "lento"
        started = time.time()
        state = self.run_main(minutes=5)
        self.assertLess(time.time() - started, 30)
        self.assertTrue(all(self.b.TIO_NO in state["movie:%d" % i] for i in range(1, 9)))


if __name__ == "__main__":
    unittest.main()
