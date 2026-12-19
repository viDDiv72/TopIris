# -*- coding: utf-8 -*-
"""LAS VISTAS ESTÁN BLOQUEADAS. Solo se cambian si el usuario lo pide explícitamente.

Si esta prueba falla, has cambiado una vista: deshaz el cambio. No edites VISTAS para que pase,
salvo que el usuario haya pedido ese cambio de vista con sus palabras (apúntalo en AGENT_SYNC.md)."""
import ast
import hashlib
import io
import os
import re
import unittest

LIB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plugin.video.topiris", "resources")

NUMEROS = {"VIEW_LIST": 50, "VIEW_BIG_LIST": 55, "VIEW_INFO_WALL": 54, "VIEW_ICON_WALL": 52}

# pantalla (función de navigator.py) -> [(contenido, vista)] de cada lista que enseña
VISTAS = {
    "main_menu": [("", "VIEW_BIG_LIST")],
    "show_catalog": [("content", 'VIEW_LIST if name in ("movies", "series") else VIEW_BIG_LIST'),
                     ("content", 'VIEW_LIST if name in ("movies", "series") else VIEW_BIG_LIST')],
    "catalog_menu": [("", "VIEW_BIG_LIST")],
    "byyear_menu": [('"files"', "VIEW_ICON_WALL")],
    "bygenre_menu": [('"files"', "VIEW_ICON_WALL")],
    "show_filtered": [('"files"', "VIEW_BIG_LIST")],
    "menu_movies": [("", "VIEW_BIG_LIST")],
    "menu_tv": [("", "VIEW_BIG_LIST")],
    "show_list": [('"movies" if name.startswith("movie") else "tvshows" if name.startswith("tv") else "movies"', "VIEW_BIG_LIST")],
    "show_genres": [("", "VIEW_BIG_LIST")],
    "show_genre": [('"movies" if kind == "movie" else "tvshows"', "VIEW_BIG_LIST")],
    "continue_watching": [('"movies"', "VIEW_BIG_LIST")],
    "search_menu": [("", "VIEW_BIG_LIST")],
    "search_results": [('"files"', "VIEW_BIG_LIST"),
                       ('"files"', "VIEW_BIG_LIST")],
    "search_kind": [('"movies" if kind == "movie" else "tvshows"', "VIEW_BIG_LIST")],
    "show_seasons": [('"seasons"', "VIEW_BIG_LIST")],
    "show_episodes": [('"episodes"', "VIEW_INFO_WALL")],
}

VENTANAS = {
    "topiris-next.xml": "100ffa9441027ea4",  # aviso del siguiente capítulo, aprobado el 19/12/2026
    "topiris-sources.xml": "2f4e41a71d8f513f",
}


def read(*parts):
    with io.open(os.path.join(LIB, *parts), encoding="utf-8") as fh:
        return fh.read()  # en modo texto: da igual el fin de línea de Windows o Linux


def current_views():
    source = read("lib", "navigator.py")
    text = lambda node: re.sub(r"\s+", " ", ast.get_source_segment(source, node)).replace("'", '"')
    found = {}
    for func in ast.parse(source).body:
        if not isinstance(func, ast.FunctionDef):
            continue
        calls = [n for n in ast.walk(func) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "finish"]
        for call in sorted(calls, key=lambda n: n.lineno):
            named = {k.arg: text(k.value) for k in call.keywords}
            content = text(call.args[0]) if call.args else named.get("content", "")
            found.setdefault(func.name, []).append((content, named.get("view", "")))
    return found


def current_windows():
    folder = os.path.join("skins", "Default", "1080i")
    return {name: hashlib.sha256(read(folder, name).encode("utf-8")).hexdigest()[:16]
            for name in sorted(os.listdir(os.path.join(LIB, folder)))}


class LockedViewsTests(unittest.TestCase):
    maxDiff = None

    def test_numeros_de_vista(self):
        line = re.search(r"^(VIEW_LIST.*?) = (.*)$", read("lib", "navigator.py"), re.M)
        numbers = dict(zip(line.group(1).split(", "), map(int, line.group(2).split(", "))))
        self.assertEqual(numbers, NUMEROS, __doc__)

    def test_cada_pantalla_conserva_su_vista(self):
        self.assertEqual(current_views(), VISTAS, __doc__)

    def test_se_aplica_la_vista(self):
        self.assertIn('xbmc.executebuiltin("Container.SetViewMode(%d)" % view)', read("lib", "navigator.py"), __doc__)

    def test_ventanas_propias(self):
        self.assertEqual(current_windows(), VENTANAS, __doc__)


if __name__ == "__main__":
    unittest.main()
