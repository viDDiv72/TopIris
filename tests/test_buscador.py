# -*- coding: utf-8 -*-
"""Pruebas del buscador por palabras y de la memoria de enlaces (sin Kodi ni red)."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugin.video.topiris"))
for _name in ("xbmc", "xbmcgui", "xbmcaddon", "xbmcvfs"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

from resources.lib import link_memory, title_search  # noqa: E402


def movie(title, original="", year="2000"):
    return {"media_type": "movie", "title": title, "original_title": original or title, "release_date": year + "-01-01"}


ROWS = [movie(*x) for x in (
    ("El señor de los anillos: El retorno del rey", "The Lord of the Rings: The Return of the King"),
    ("Harry Potter y la piedra filosofal",), ("Fast & Furious 8", "The Fate of the Furious"),
    ("X-Men: Apocalipsis",), ("WALL·E: Batallón de limpieza", "WALL·E"), ("Spider-Man: No Way Home",),
    ("Spiderman",), ("Regreso al futuro",), ("Regreso al futuro II",), ("Rocky IV",), ("Blade Runner 2049",),
    ("Dune", "Dune", "2021"), ("Dune", "Dune", "1984"), ("La tormenta",), ("It Follows",), ("It (Eso)", "It"),
    ("El Camino: Una película de Breaking Bad",), ("Breaking Bad",), ("Ocean's Eleven",), ("¡Qué bello es vivir!", "It's a Wonderful Life"))]


def found(text):
    return [r["title"] for r in title_search.find(ROWS, text)]


class SearchTests(unittest.TestCase):
    def test_palabras_sueltas(self):
        self.assertEqual(found("señor anillos"), ["El señor de los anillos: El retorno del rey"])
        self.assertEqual(found("anillos retorno"), ["El señor de los anillos: El retorno del rey"])
        self.assertEqual(found("harry potter piedra"), ["Harry Potter y la piedra filosofal"])
        self.assertEqual(found("fast and furious"), ["Fast & Furious 8"])

    def test_guiones_y_signos(self):
        for text in ("x men", "xmen", "X-Men"):
            self.assertEqual(found(text), ["X-Men: Apocalipsis"])
        for text in ("wall e", "walle", "wall-e"):
            self.assertEqual(found(text), ["WALL·E: Batallón de limpieza"])
        for text in ("spiderman", "spider-man", "spider man"):
            self.assertEqual(sorted(found(text)), ["Spider-Man: No Way Home", "Spiderman"])
        self.assertEqual(found("oceans eleven"), ["Ocean's Eleven"])

    def test_numeros(self):
        self.assertEqual(found("regreso al futuro 2"), ["Regreso al futuro II"])
        self.assertEqual(found("rocky 4"), ["Rocky IV"])
        blade = movie("Blade Runner 2049")
        self.assertFalse(title_search.matches(blade, "blade runner 2"))  # «2» no es «2049»...
        self.assertEqual(found("blade runner 2"), ["Blade Runner 2049"])  # ...pero si no hay otra cosa, sale

    def test_el_anio_ayuda_pero_no_manda(self):
        self.assertEqual([r["release_date"][:4] for r in title_search.find(ROWS, "dune 2021")], ["2021"])
        self.assertEqual(found("2021"), [])

    def test_primero_el_titulo_exacto(self):
        self.assertEqual(found("it")[0], "It (Eso)")
        self.assertEqual(found("regreso al futuro"), ["Regreso al futuro", "Regreso al futuro II"])

    def test_reconoce_el_titulo_justo(self):
        self.assertTrue(title_search.is_title(movie("Spider-Man"), "spiderman"))
        self.assertFalse(title_search.is_title(movie("Ocho apellidos catalanes"), "ocho apellidos"))

    def test_nada_escrito(self):
        self.assertEqual(found(""), [])
        self.assertEqual(found("!!"), [])

    def test_erratas(self):
        similar = [r["title"] for r in title_search.find_similar(ROWS, "brekin bad")]
        self.assertEqual(similar[0], "Breaking Bad")
        self.assertEqual(title_search.find_similar(ROWS, "torrente"), [])  # no es «tormenta»
        self.assertEqual(title_search.find_similar(ROWS, "tom hanks"), [])


class LinkMemoryTests(unittest.TestCase):
    def setUp(self):
        self._orig = (link_memory.kodiutil.read_json, link_memory.kodiutil.write_json)
        self.disk = {}
        link_memory.kodiutil.read_json = lambda name, default: self.disk.get(name, default)
        link_memory.kodiutil.write_json = self.disk.__setitem__
        link_memory.save("movie:1", False, [{"hash": "a"}], [])

    def tearDown(self):
        link_memory.kodiutil.read_json, link_memory.kodiutil.write_json = self._orig

    def test_recuerda_enlaces_y_fallos(self):
        link_memory.add_failed("movie:1", "torrent:a")
        link_memory.add_failed("movie:2", "torrent:b")  # otro título: no se mezcla
        data = link_memory.load("movie:1", False)
        self.assertEqual(data["torrents"], [{"hash": "a"}])
        self.assertEqual(data["failed"], ["torrent:a"])

    def test_no_sirve_para_otro_caso(self):
        self.assertIsNone(link_memory.load("movie:2", False))
        self.assertIsNone(link_memory.load("movie:1", True))  # AllDebrid cambia la lista
        self.disk[link_memory.STORE]["ts"] -= link_memory.TTL + 1
        self.assertIsNone(link_memory.load("movie:1", False))


if __name__ == "__main__":
    unittest.main()
