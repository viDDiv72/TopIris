# -*- coding: utf-8 -*-
"""Pruebas automáticas de Iris (sin Kodi).

Ejecutar desde la carpeta TopIris:
    python -m unittest discover -s tests -v
"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugin.video.topiris"))

PROFILE = tempfile.mkdtemp(prefix="iris_tests_")


def _stub_kodi():
    """Sustituye los módulos de Kodi por versiones mínimas para poder importar el add-on."""
    xbmc = types.ModuleType("xbmc")
    xbmc.LOGINFO = xbmc.LOGWARNING = xbmc.LOGERROR = 1
    xbmc.log = lambda *a, **k: None
    xbmcvfs = types.ModuleType("xbmcvfs")
    xbmcvfs.translatePath = lambda p: p
    xbmcaddon = types.ModuleType("xbmcaddon")

    class Addon(object):
        def __init__(self, *a, **k):
            pass

        def getSetting(self, key):
            return ""

        def getAddonInfo(self, key):
            return PROFILE if key == "profile" else ROOT

    xbmcaddon.Addon = Addon
    xbmcgui = types.ModuleType("xbmcgui")
    for mod in (xbmc, xbmcvfs, xbmcaddon, xbmcgui):
        sys.modules.setdefault(mod.__name__, mod)


_stub_kodi()
tf = importlib.import_module("resources.lib.torrent_finder")
resume = importlib.import_module("resources.lib.resume")
kodi_favs = importlib.import_module("resources.lib.kodi_favs")

HASH_A = "a" * 40
HASH_B = "b" * 40


class ParseTests(unittest.TestCase):
    def test_calidad_detectada(self):
        self.assertEqual(tf._quality("Peli 2160p HDR"), "4K")
        self.assertEqual(tf._quality("Peli 1080p BluRay"), "1080p")
        self.assertEqual(tf._quality("Peli 720p WEB"), "720p")

    def test_peers_desde_el_icono(self):
        self.assertEqual(tf._peers({}, "Peli\n👤 12 💾 2 GB"), 12)

    def test_sin_infohash_se_descarta(self):
        # Un enlace directo (formato de Comet/MediaFusion) no lo entiende Iris todavía.
        self.assertIsNone(tf._parse("Comet", {"url": "https://ejemplo.test/video.mkv", "name": "x"}))

    def test_infohash_se_lee(self):
        item = tf._parse("Torrentio", {"infoHash": HASH_A, "name": "T 1080p", "title": "Peli\n👤 3"})
        self.assertEqual(item["hash"], HASH_A)
        self.assertEqual(item["provider"], "Torrentio")
        self.assertEqual(item["peers"], 3)


class FindTests(unittest.TestCase):
    """Simula las respuestas de Torrentio y Peerflix para probar find() sin red."""

    def setUp(self):
        self._orig = (tf._get_json, tf.providers, tf.allowed_qualities)
        self.responses = {}
        tf._get_json = lambda url, timeout=0: {"streams": self.responses.get(url, [])}
        tf.providers = lambda: [("Torrentio", "https://t.test"), ("Peerflix", "https://p.test")]
        tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}

    def tearDown(self):
        tf._get_json, tf.providers, tf.allowed_qualities = self._orig

    def _run(self):
        return tf.find("movie", "tt0111161")

    def test_torrent_repetido_sale_una_vez(self):
        self.responses = {
            "https://t.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_A, "name": "T 1080p", "title": "Peli\n👤 5"}],
            "https://p.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_A, "name": "P 1080p", "title": "Peli\n👤 12"}],
        }
        alive, hidden, errors = self._run()
        self.assertEqual(errors, [])
        self.assertEqual(len(alive), 1)
        self.assertEqual(alive[0]["peers"], 12)
        self.assertEqual(sorted(alive[0]["providers"]), ["Peerflix", "Torrentio"])

    def test_sin_peers_se_oculta(self):
        self.responses = {
            "https://t.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_B, "name": "T 1080p", "title": "Peli\n👤 0"}],
        }
        alive, hidden, _ = self._run()
        self.assertEqual(alive, [])
        self.assertEqual(hidden, 1)

    def test_orden_por_calidad_y_peers(self):
        self.responses = {
            "https://t.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_A, "name": "T 720p", "title": "Peli\n👤 50"},
                {"infoHash": HASH_B, "name": "T 1080p", "title": "Peli\n👤 4"}],
        }
        alive, _, _ = self._run()
        self.assertEqual([x["quality"] for x in alive], ["1080p", "720p"])

    def test_pocos_peers_se_ocultan_si_la_fuente_tiene_otro_mejor(self):
        # 1.3.7: Silo 1x07, un 4K con 2 peers fallaba siempre teniendo un 720p con 45
        self.responses = {
            "https://p.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_A, "name": "P 4K", "title": "Peli\n👤 2"},
                {"infoHash": HASH_B, "name": "P 720p", "title": "Peli\n👤 45"}],
        }
        alive, hidden, _ = self._run()
        self.assertEqual([(x["quality"], x["peers"]) for x in alive], [("720p", 45)])
        self.assertEqual(hidden, 1)

    def test_pocos_peers_se_quedan_si_la_fuente_no_tiene_otro(self):
        self.responses = {
            "https://t.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_A, "name": "T 1080p", "title": "Peli\n👤 2"}],
            "https://p.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_B, "name": "P 720p", "title": "Peli\n👤 45"}],
        }
        alive, hidden, _ = self._run()
        self.assertEqual(sorted((x["provider"], x["peers"]) for x in alive), [("Peerflix", 45), ("Torrentio", 2)])
        self.assertEqual(hidden, 0)

    def test_con_3_peers_no_se_oculta(self):
        self.responses = {
            "https://t.test/stream/movie/tt0111161.json": [
                {"infoHash": HASH_A, "name": "T 4K", "title": "Peli\n👤 3"},
                {"infoHash": HASH_B, "name": "T 720p", "title": "Peli\n👤 45"}],
        }
        alive, _, _ = self._run()
        self.assertEqual([x["quality"] for x in alive], ["4K", "720p"])


class ResumeTests(unittest.TestCase):
    def setUp(self):
        for name in (resume.STORE, resume.BACKUP):
            path = os.path.join(PROFILE, name)
            if os.path.exists(path):
                os.remove(path)

    def test_clave_de_pelicula_y_episodio(self):
        self.assertEqual(resume.key_for("movie", 278), "movie:278")
        self.assertEqual(resume.key_for("tv", 1396, 1, 2), "tv:1396:1:2")

    def test_guardar_y_recuperar(self):
        resume.save("movie:278", 600, 7200)
        self.assertEqual(resume.get("movie:278")["pos"], 600.0)
        self.assertFalse(resume.is_watched(resume.get("movie:278")))

    def test_visto_al_92_por_ciento(self):
        resume.save("movie:278", 7000, 7200)
        self.assertTrue(resume.is_watched(resume.get("movie:278")))

    def test_siempre_sigue_donde_se_dejo(self):
        self.assertEqual(resume.start_for("movie:278"), 0)
        resume.save("movie:278", 600, 7200)
        self.assertEqual(resume.start_for("movie:278"), 600.0)
        resume.save("movie:278", 7000, 7200)
        self.assertEqual(resume.start_for("movie:278"), 0)

    def test_volver_a_ver_no_quita_la_marca(self):
        resume.save("movie:278", 7000, 7200)
        resume.save("movie:278", 600, 7200)
        self.assertTrue(resume.is_watched(resume.get("movie:278")))
        self.assertEqual(resume.start_for("movie:278"), 600.0)
        resume.mark("movie:278", False)
        self.assertFalse(resume.is_watched(resume.get("movie:278")))

    def test_copia_de_seguridad_si_falta_el_principal(self):
        resume.save("movie:278", 600, 7200)
        os.remove(os.path.join(PROFILE, resume.STORE))
        self.assertEqual(resume.get("movie:278")["pos"], 600.0)

    def test_olvidar_se_guarda_en_la_copia(self):
        resume.save("movie:278", 600, 7200)
        resume.forget("movie:278")
        with open(os.path.join(PROFILE, resume.BACKUP), encoding="utf-8") as fh:
            self.assertNotIn("movie:278", json.load(fh))


class FavouriteTests(unittest.TestCase):
    """Los favoritos del menú de Kodi se guardan sin «fav=1» y hay que reconocerlos igual."""
    BASE = "plugin://plugin.video.topiris/"

    def setUp(self):
        self._orig = kodi_favs.known_paths
        kodi_favs.known_paths = lambda: {
            self.BASE + "?action=show&id=153312",
            self.BASE + "?action=season&id=1396&s=3&fav=1",
            "plugin://otro.addon/?action=show&id=99"}

    def tearDown(self):
        kodi_favs.known_paths = self._orig

    def test_favorito_guardado_por_kodi(self):
        self.assertTrue(kodi_favs.has_params(self.BASE, {"id": "153312", "action": "show"}))

    def test_favorito_guardado_por_iris(self):
        self.assertTrue(kodi_favs.has_params(self.BASE, {"action": "season", "id": "1396", "s": "3"}))

    def test_lo_que_no_es_favorito(self):
        self.assertFalse(kodi_favs.has_params(self.BASE, {"action": "season", "id": "1396", "s": "2"}))
        self.assertFalse(kodi_favs.has_params(self.BASE, {"action": "show", "id": "99"}))


def tearDownModule():
    shutil.rmtree(PROFILE, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
