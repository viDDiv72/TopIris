# -*- coding: utf-8 -*-
"""1.3.8~beta2: Telegram (espacio, restos, sin respuesta), aviso de serie, latino, copias
antiguas y archivo del capítulo en los torrents de temporada."""
import importlib
import io
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

import test_iris  # noqa: F401  (prepara los módulos falsos de Kodi)
from test_iris import ROOT, tf
from resources.lib import elementum_link, episodes
from resources.lib.tg import engine as tg_engine
from resources.lib.tg import server as tg_server
from resources.lib.tg.tdclient import TdError, TdTimeout


def stream(name, title, peers=9):
    return {"infoHash": "a" * 40, "name": name, "title": "%s\n👤 %d 💾 2 GB" % (title, peers)}


class OldCopyTests(unittest.TestCase):
    def q(self, name, title):
        return tf._parse("Peerflix", stream(name, title))["quality"]

    def test_copias_antiguas_son_baja_calidad(self):
        self.assertEqual(self.q("Peerflix 1080p", "Dune Parte dos (2024) [Bluray][Esp]"), "SD")
        self.assertEqual(self.q("Peerflix 1080p", "Deadpool y Lobezno BDrip XviD Castellano"), "SD")
        self.assertEqual(self.q("Peerflix 720p", "Interstellar (HDRip) (Elitetorrent.net).avi"), "SD")
        self.assertEqual(self.q("Torrentio", "Cadena Perpetua[Drama][1994][HDRip-XviD AC3 5.1 Spanish].avi"), "SD")

    def test_con_resolucion_en_el_nombre_no_cambia(self):
        self.assertEqual(self.q("Peerflix 1080p", "Dune Parte Dos (2024) [Bluray 1080p][Esp]"), "1080p")
        self.assertEqual(self.q("Torrentio | 720p", "Silo [HDTV 720p][Cap.205]"), "720p")
        self.assertEqual(self.q("Torrentio | 4k", "Megalodon 2 La Fosa (2023) [4k 2160p][Esp](wolfmax4k.com)"), "4K")
        self.assertEqual(self.q("Peerflix 1080p", "Interstellar (2014) BDrip 1080p"), "1080p")

    def test_sin_resolucion_ni_copia_antigua_se_fia_del_proveedor(self):
        self.assertEqual(self.q("Torrentio | 1080p", "Breaking_Bad_1x05_Gray_Matter.mkv"), "1080p")

    def test_wolfmax4k_no_es_4k(self):
        self.assertEqual(self.q("Torrentio | 720p", "Gladiator II (2024) [Bluray 720p][Esp]\n⚙️ Wolfmax4k"), "720p")


class LatinoTests(unittest.TestCase):
    def test_latino(self):
        self.assertTrue(tf.is_latino({"title": "Top.Gun.Maverick.2022.2160p.ENG.And.ESP.LATINO.TrueHD"}))
        self.assertTrue(tf.is_latino({"release": "Peli (2024) Dual LAT 1080p"}))

    def test_castellano_y_latino_se_queda(self):
        self.assertFalse(tf.is_latino({"title": "Peli [Castellano y Latino][1080p]"}))

    def test_palabras_parecidas_no_cuentan(self):
        self.assertFalse(tf.is_latino({"title": "Platoon (1986) [BluRay 1080p][Castellano]"}))
        self.assertFalse(tf.is_latino({"title": "Silo [HDTV 720p][Cap.205]"}))

    def test_find_oculta_el_latino(self):
        orig = (tf._get_json, tf.providers, tf.allowed_qualities)
        try:
            tf.providers = lambda: [("Peerflix", "https://p.ejemplo.test")]
            tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}
            tf._get_json = lambda url, timeout=0: {"streams": [
                {"infoHash": "b" * 40, "name": "Peerflix 4K", "title": "Peli.2160p.ESP.LATINO\n👤 30"},
                {"infoHash": "c" * 40, "name": "Peerflix 1080p", "title": "Peli [BluRay 1080p][Castellano]\n👤 5"}]}
            shown, _, _ = tf.find("movie", "tt138")
            self.assertEqual([x["hash"] for x in shown], ["c" * 40])
        finally:
            tf._get_json, tf.providers, tf.allowed_qualities = orig


class NavTestCase(unittest.TestCase):
    """Carga navigator con módulos de Kodi falsos completos (como test_busqueda_136)."""

    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for k in self.saved:
            del sys.modules[k]
        self.patch = mock.patch.dict(sys.modules, {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")})
        self.patch.start()
        sys.path.insert(0, ROOT)
        self.nav = importlib.import_module("resources.lib.navigator")

    def tearDown(self):
        sys.path.remove(ROOT)
        self.patch.stop()
        for k in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[k]
        sys.modules.update(self.saved)


class PlayIndexTests(NavTestCase):
    def test_la_lista_lo_manda_al_reproducir(self):
        nav, sent = self.nav, {}

        def fake_play(magnet, kind, tmdb_id, li, season, episode, token, file_index=None):
            sent["idx"] = file_index
            return True
        with mock.patch.object(nav, "_from_alldebrid", return_value=None), \
                mock.patch.object(nav, "_play_item", return_value=(mock.MagicMock(), {}, "x")), \
                mock.patch.object(nav, "_start_point"), \
                mock.patch.object(nav.elementum_link, "play", fake_play):
            nav._play_magnet("magnet:?xt=urn:btih:" + "a" * 40, "tv", 1, 1, 1, file_index=4)
        self.assertEqual(sent["idx"], 4)


class LatinoDeadTests(unittest.TestCase):
    def test_con_alldebrid_tampoco_sale_el_latino(self):
        orig = (tf._get_json, tf.providers, tf.allowed_qualities)
        try:
            tf.providers = lambda: [("Peerflix", "https://p.ejemplo.test")]
            tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}
            tf._get_json = lambda url, timeout=0: {"streams": [
                {"infoHash": "d" * 40, "name": "Peerflix 4K", "title": "Peli.2160p.ESP.LATINO\n👤 0"},
                {"infoHash": "e" * 40, "name": "Peerflix 1080p", "title": "Peli [BluRay 1080p][Castellano]\n👤 0"}]}
            shown, _, _ = tf.find("movie", "tt139", with_dead=True)
            self.assertEqual([x["hash"] for x in shown], ["e" * 40])
        finally:
            tf._get_json, tf.providers, tf.allowed_qualities = orig


class FileIndexTests(unittest.TestCase):
    def test_se_pasa_el_archivo_del_capitulo(self):
        url = elementum_link.build_url("magnet:?xt=urn:btih:" + "a" * 40, "tv", 84958, 1, 1, "tok", 9)
        self.assertIn("oindex=9", url)

    def test_sin_archivo_no_se_pasa(self):
        for idx in (None, -1, "3"):
            url = elementum_link.build_url("magnet:?xt=urn:btih:" + "a" * 40, "movie", 1, token="tok", file_index=idx)
            self.assertNotIn("oindex", url)


class EndTextTests(unittest.TestCase):
    def test_serie_que_sigue(self):
        self.assertEqual(episodes.end_text({"name": "The Last of Us", "status": "Returning Series"}),
                         "No hay más capítulos por ahora: The Last of Us continúa")

    def test_serie_terminada(self):
        self.assertEqual(episodes.end_text({"name": "Breaking Bad", "status": "Ended"}), "Serie finalizada: Breaking Bad")
        self.assertEqual(episodes.end_text({"name": "X", "status": "Canceled"}), "Serie finalizada: X")


class FakeTgClient(object):
    pass


class TelegramSearchTests(unittest.TestCase):
    def setUp(self):
        self.eng = tg_engine.Engine()
        self.eng.ready = lambda: True
        self.calls = []

    def test_si_no_contesta_no_hace_las_demas_busquedas(self):
        def raw(text):
            self.calls.append(text)
            raise TdTimeout("TDLib no respondió a searchMessages")
        self.eng._search_raw = raw
        self.assertEqual(self.eng.find(["Silo"], season=2, episode=5), [])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.eng.find(["Silo"], season=2, episode=6), [])   # en 10 min ni se busca
        self.assertEqual(len(self.calls), 1)

    def test_otros_errores_siguen_con_la_siguiente(self):
        def raw(text):
            self.calls.append(text)
            raise TdError("otro error")
        self.eng._search_raw = raw
        self.eng.find(["Silo"], season=2, episode=5)
        self.assertEqual(len(self.calls), 3)   # «Silo S02E05», «Silo 2x05» y «Silo»


class LeftoverTests(unittest.TestCase):
    def test_borra_los_videos_que_quedaron_y_nada_mas(self):
        base = tempfile.mkdtemp(prefix="iris_tg_files_")
        try:
            for rel in ("videos/a.mp4", "documents/b.mkv", "temp/c.part", "photos/d.jpg"):
                path = os.path.join(base, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as fh:
                    fh.write("x" * 10)
            tg_engine.Engine._drop_leftovers(base)
            left = sorted(os.path.relpath(os.path.join(r, f), base).replace("\\", "/")
                          for r, _, fs in os.walk(base) for f in fs)
            self.assertEqual(left, ["photos/d.jpg"])
        finally:
            shutil.rmtree(base, ignore_errors=True)


class SpaceTests(NavTestCase):
    def free(self, gb):
        return mock.patch.object(shutil, "disk_usage", return_value=types.SimpleNamespace(free=int(gb * 1024 ** 3)))

    def test_si_no_cabe_avisa(self):
        with self.free(1.5):
            text = self.nav._tg_space_short({"size": 2 * 1024 ** 3})
        self.assertIn("No hay sitio", text)
        self.assertIn("2.0 GB", text)

    def test_si_cabe_no_avisa(self):
        with self.free(10):
            self.assertEqual(self.nav._tg_space_short({"size": 2 * 1024 ** 3}), "")

    def test_sin_tamano_no_se_bloquea(self):
        with self.free(0.1):
            self.assertEqual(self.nav._tg_space_short({"size": 0}), "")


class ReadAheadTests(unittest.TestCase):
    def test_solo_se_pide_un_tramo_por_delante(self):
        size = 2 * tg_server.READ_AHEAD
        path = tempfile.mktemp(prefix="iris_tg_video_")
        with open(path, "wb") as fh:
            fh.truncate(size)
        asked = []
        fake = types.SimpleNamespace(
            ready_bytes=lambda fid, pos: size - pos,
            download_from=lambda fid, pos, limit=0: asked.append((pos, limit)),
            file=lambda fid: {"local": {"path": path}})
        handler = types.SimpleNamespace(wfile=io.BytesIO())
        try:
            with mock.patch.object(tg_server, "ENGINE", fake), mock.patch.object(tg_server, "CHUNK", 64 * 1024 * 1024):
                tg_server._Handler._pump(handler, 1, 0, size - 1)
        finally:
            os.remove(path)
        self.assertEqual(handler.wfile.tell(), size)
        self.assertTrue(asked)
        self.assertTrue(all(limit == tg_server.READ_AHEAD for _, limit in asked))   # nunca «hasta el final»
        self.assertGreater(len(asked), 2)   # se va pidiendo el siguiente tramo según avanza


if __name__ == "__main__":
    unittest.main()
