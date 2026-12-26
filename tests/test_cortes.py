# -*- coding: utf-8 -*-
"""Cortes de conexión (días de partido de LaLiga): Iris no hace esperar y usa lo guardado."""
import os
import time
import unittest
import urllib.error

import test_iris  # noqa: F401  (prepara los módulos falsos de Kodi)
from test_iris import HASH_A, HASH_B, PROFILE, tf
from resources.lib import alldebrid as ad
from resources.lib import net_guard

BASE_T = "https://torrentio.ejemplo.test"
BASE_P = "https://peerflix.ejemplo.test"


class FakeHome(object):
    def __init__(self):
        self.props = {}

    def getProperty(self, key):
        return self.props.get(key, "")

    def setProperty(self, key, value):
        self.props[key] = value


def stream(info_hash, peers, quality="1080p"):
    return {"infoHash": info_hash, "name": "Torrentio %s" % quality, "title": "Peli %s\n👤 %d" % (quality, peers)}


class CutTests(unittest.TestCase):
    def setUp(self):
        self._orig = (tf._get_json, tf.providers, tf.allowed_qualities, net_guard._home)
        self.home = FakeHome()
        net_guard._home = lambda: self.home
        tf.providers = lambda: [("Torrentio", BASE_T), ("Peerflix", BASE_P)]
        tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}
        self.calls = []
        self.cut = set()
        self.status = {}

        def fake(url, timeout=0):
            self.calls.append(url)
            for base in self.cut:
                if url.startswith(base):
                    raise tf.Unreachable(base)
            for base, code in self.status.items():
                if url.startswith(base):
                    raise urllib.error.HTTPError(url, code, "error", {}, None)
            if url.startswith(BASE_T):
                return {"streams": [stream(HASH_A, 9)]}
            return {"streams": [stream(HASH_B, 4, "720p")]}
        tf._get_json = fake
        try:
            os.remove(os.path.join(PROFILE, tf.SAVED_STORE))
        except OSError:
            pass

    def tearDown(self):
        tf._get_json, tf.providers, tf.allowed_qualities, net_guard._home = self._orig

    def asked(self, base):
        return sum(1 for u in self.calls if u.startswith(base))

    def test_sin_corte_todo_igual(self):
        shown, _, errors = tf.find("movie", "tt1")
        self.assertEqual(errors, [])
        self.assertEqual(sorted(x["hash"] for x in shown), [HASH_A, HASH_B])
        self.assertFalse(any(x.get("saved") for x in shown))

    def test_cortado_usa_los_enlaces_guardados(self):
        tf.find("movie", "tt1")
        self.cut.add(BASE_T)
        shown, _, errors = tf.find("movie", "tt1")
        saved = [x for x in shown if x["hash"] == HASH_A]
        self.assertEqual(len(saved), 1)
        self.assertTrue(saved[0]["saved"])
        self.assertEqual(errors, ["Torrentio no responde (enlaces guardados)"])
        self.assertFalse(any(x.get("saved") for x in shown if x["hash"] == HASH_B))

    def test_cortado_no_reintenta_y_se_deja_diez_minutos(self):
        self.cut.add(BASE_T)
        _, _, errors = tf.find("movie", "tt2")
        self.assertEqual(errors, ["Torrentio no responde"])
        self.assertEqual(self.asked(BASE_T), 1)
        self.assertTrue(net_guard.is_down("Torrentio"))
        self.calls = []
        tf.find("movie", "tt3")
        self.assertEqual(self.asked(BASE_T), 0)   # ni se le pregunta
        self.assertEqual(self.asked(BASE_P), 1)

    def test_otro_titulo_no_recibe_enlaces_ajenos(self):
        tf.find("movie", "tt1")
        self.cut.add(BASE_T)
        shown, _, _ = tf.find("movie", "tt9")
        self.assertFalse(any(x["hash"] == HASH_A for x in shown))

    def test_guardados_caducados_no_salen(self):
        tf.find("movie", "tt1")
        store = tf.kodiutil.read_json(tf.SAVED_STORE, {})
        store["movie:tt1:None:None"]["Torrentio"]["ts"] = time.time() - tf.SAVED_FOR - 60
        tf.kodiutil.write_json(tf.SAVED_STORE, store)
        self.cut.add(BASE_T)
        shown, _, errors = tf.find("movie", "tt1")
        self.assertFalse(any(x["hash"] == HASH_A for x in shown))
        self.assertEqual(errors, ["Torrentio no responde"])

    def test_error_del_servidor_se_reintenta_como_antes(self):
        self.status[BASE_T] = 500
        tf.find("movie", "tt4")
        self.assertEqual(self.asked(BASE_T), tf.FIND_ATTEMPTS)
        self.assertFalse(net_guard.is_down("Torrentio"))

    def test_se_guardan_como_mucho_cien_titulos(self):
        for n in range(tf.SAVED_TITLES + 5):
            tf.find("movie", "tt%d" % n)
        self.assertEqual(len(tf.kodiutil.read_json(tf.SAVED_STORE, {})), tf.SAVED_TITLES)

    def test_comprobacion_rapida_respeta_el_corte(self):
        self.home.setProperty("topiris_down_torrentio", str(time.time() + 600))
        with self.assertRaises(tf.RateLimited):
            tf._quick_streams("Torrentio", BASE_T, "movie", "tt1", None, None)
        self.assertEqual(self.asked(BASE_T), 0)


class AllDebridCutTests(unittest.TestCase):
    def setUp(self):
        self._orig = (net_guard._home, net_guard.reachable, ad.urllib.request.urlopen, ad._key)
        self.home = FakeHome()
        net_guard._home = lambda: self.home
        ad._key = lambda: "clave-de-prueba"
        self.opened = []

        def no_net(*a, **k):
            self.opened.append(a)
            raise urllib.error.URLError(TimeoutError("timed out"))
        ad.urllib.request.urlopen = no_net

    def tearDown(self):
        net_guard._home, net_guard.reachable, ad.urllib.request.urlopen, ad._key = self._orig

    def test_si_no_conecta_no_se_espera_y_se_deja(self):
        net_guard.reachable = lambda url, wait=0: False
        with self.assertRaises(ad.AllDebridError):
            ad._call("v4/user")
        self.assertEqual(self.opened, [])
        self.assertTrue(net_guard.is_down("AllDebrid"))

    def test_marcado_no_pregunta(self):
        net_guard.reachable = lambda url, wait=0: True
        net_guard.mark_down("AllDebrid")
        with self.assertRaises(ad.AllDebridError):
            ad._call("v4/user")
        self.assertEqual(self.opened, [])

    def test_si_conecta_pero_tarda_no_se_deja(self):
        # 1.3.8 (aprobado por el usuario): conectar y tardar es ir lento, no estar cortado.
        net_guard.reachable = lambda url, wait=0: True
        with self.assertRaises(ad.AllDebridError):
            ad._call("v4/user")
        self.assertEqual(len(self.opened), 1)
        self.assertFalse(net_guard.is_down("AllDebrid"))


class OddAnswerTests(unittest.TestCase):
    def setUp(self):
        self._orig = ad.has

    def tearDown(self):
        ad.has = self._orig

    def test_respuesta_rara_solo_oculta_ese_enlace(self):
        def has(magnet, season=None, episode=None, filename=""):
            if magnet == "raro":
                raise TypeError("respuesta inesperada")
            return True
        ad.has = has
        items = [{"m": "raro", "release": ""}, {"m": "bueno", "release": ""}]
        keep = ad.keep_cached(items, None, None, lambda x: x["m"])
        self.assertEqual([x["m"] for x in keep], ["bueno"])


if __name__ == "__main__":
    unittest.main()
