# -*- coding: utf-8 -*-
"""Pruebas de AllDebrid sin red: se simulan las respuestas de su API."""
import time
import unittest

import test_iris  # prepara el Kodi de mentira
from resources.lib import alldebrid as ad
from resources.lib import kodiutil

tf = test_iris.tf


def video(name, size=100):
    return {"n": name, "s": size, "l": "https://alldebrid.com/f/" + name}


class PickTests(unittest.TestCase):
    def pick(self, nodes, *args, **kwargs):
        found = ad.pick_file(list(ad._flatten(nodes)), *args, **kwargs)
        return found and found["name"]

    def test_pelicula_el_mas_grande_sin_muestras(self):
        nodes = [{"n": "Peli", "e": [video("sample.mkv", 999), video("peli.mkv", 500), video("leeme.txt", 5000)]}]
        self.assertEqual(self.pick(nodes), "peli.mkv")

    def test_pack_de_peliculas_usa_el_nombre(self):
        nodes = [video("Saga 1.mkv", 900), video("Saga 2.mkv", 100)]
        self.assertEqual(self.pick(nodes, filename="Saga/saga 2.mkv"), "Saga 2.mkv")

    def test_capitulo_en_una_temporada(self):
        nodes = [{"n": "T5", "e": [video("Serie S05E07.mkv", 900), video("Serie 5x08.mkv"), video("Serie [Cap.509].mkv")]}]
        self.assertEqual(self.pick(nodes, 5, 8), "Serie 5x08.mkv")
        self.assertEqual(self.pick(nodes, 5, 9), "Serie [Cap.509].mkv")

    def test_nunca_otro_capitulo(self):
        self.assertIsNone(self.pick([video("a.mkv"), video("b.mkv")], 1, 1))
        self.assertIsNone(self.pick([video("Serie 1x02.mkv")], 1, 1))
        self.assertEqual(self.pick([video("capitulo.mkv")], 1, 1), "capitulo.mkv")


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self._orig = ad._call, ad.READY_WAIT
        ad.READY_WAIT = 0
        self.calls, self.answers = [], {}

        def fake(path, data=None, auth=None):
            self.calls.append(path)
            answer = self.answers[path]
            if isinstance(answer, Exception):
                raise answer
            return answer
        ad._call = fake

    def tearDown(self):
        ad._call, ad.READY_WAIT = self._orig

    def test_guardado_da_enlace_directo(self):
        self.answers = {"v4/magnet/upload": {"magnets": [{"id": 7, "ready": True}]},
                        "v4/magnet/files": {"magnets": [{"id": 7, "files": [video("peli.mkv")]}]},
                        "v4/link/unlock": {"link": "https://x.debrid.it/dl/peli.mkv"}}
        self.assertEqual(ad.resolve("magnet:?x"), "https://x.debrid.it/dl/peli.mkv")
        self.assertNotIn("v4/magnet/delete", self.calls)

    def _pending(self, uploaded):
        self.answers = {"v4/magnet/upload": {"magnets": [{"id": 7, "ready": False}]},
                        "v4.1/magnet/status": {"magnets": {"id": 7, "statusCode": 1, "uploadDate": uploaded}},
                        "v4/magnet/delete": {}}
        with self.assertRaises(ad.NotCached):
            ad.resolve("magnet:?x")

    def test_no_guardado_se_quita_de_la_cuenta(self):
        self._pending(time.time())
        self.assertIn("v4/magnet/delete", self.calls)

    def test_no_borra_descargas_del_usuario(self):
        self._pending(time.time() - 86400)
        self.assertNotIn("v4/magnet/delete", self.calls)

    def test_licencia_caducada(self):
        self.answers = {"v4/magnet/upload": {"magnets": [{"error": {"code": "MAGNET_MUST_BE_PREMIUM"}}]}}
        with self.assertRaisesRegex(ad.AllDebridError, "caducado"):
            ad.resolve("magnet:?x")


class DeadTorrentTests(unittest.TestCase):
    def setUp(self):
        self._orig = (tf._get_json, tf.providers, tf.allowed_qualities)
        tf._get_json = lambda url, timeout=0: {"streams": [
            {"infoHash": "a" * 40, "name": "T 1080p", "title": "Viva\n👤 5"},
            {"infoHash": "b" * 40, "name": "T 4K", "title": "Muerta\n👤 0"}]}
        tf.providers = lambda: [("Torrentio", "https://t.test")]
        tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}

    def tearDown(self):
        tf._get_json, tf.providers, tf.allowed_qualities = self._orig

    def test_sin_alldebrid_todo_igual(self):
        found, hidden, _ = tf.find("movie", "tt1")
        self.assertEqual(([x["peers"] for x in found], hidden), ([5], 1))

    def test_con_alldebrid_al_final_y_marcados(self):
        found, hidden, _ = tf.find("movie", "tt1", with_dead=True)
        self.assertEqual([bool(x.get("dead")) for x in found], [False, True])
        self.assertEqual(hidden, 0)


if __name__ == "__main__":
    unittest.main()
