# -*- coding: utf-8 -*-
"""Pruebas del orden de Estrenos (tools/build_catalog.py), sin red."""
import datetime
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = datetime.date(2026, 12, 15)


def info(world, spain=(), flatrate=False):
    out = {"release_date": world, "release_dates": {"results": [
        {"iso_3166_1": "ES", "release_dates": [{"type": t, "release_date": d + "T00:00:00.000Z"} for t, d in spain]}]}}
    if flatrate:
        out["watch/providers"] = {"results": {"ES": {"flatrate": [{"provider_name": "Netflix"}]}}}
    return out


class EstrenosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        cls.b = importlib.import_module("build_catalog")

    def date(self, *args, **kwargs):
        return self.b.spain_date(info(*args, **kwargs), TODAY)

    def test_cuenta_la_llegada_a_plataformas_tras_el_cine(self):
        self.assertEqual(self.date("2026-05-16", [(3, "2026-08-26"), (4, "2026-12-04")]), "2026-12-04")

    def test_plataforma_futura_no_cuenta(self):
        self.assertEqual(self.date("2026-11-10", [(3, "2026-11-13"), (4, "2027-01-20")]), "2026-11-13")

    def test_reposicion_en_cines_no_cuenta(self):
        self.assertEqual(self.date("1984-12-14", [(3, "1985-01-10"), (3, "2026-11-20")]), "1985-01-10")

    def test_original_de_plataforma_sin_fecha_espanola(self):
        self.assertEqual(self.date("2026-12-10", flatrate=True), "2026-12-10")
        self.assertEqual(self.date("2026-12-10"), "")

    def test_orden_de_la_lista(self):
        def entry(i, world, spain, pop):
            return {"ok": True, "es": spain, "row": {"id": i, "media_type": "movie", "release_date": world, "popularity": pop}}
        state = {str(i): entry(i, *rest) for i, *rest in (
            (1, "2026-12-01", "", 99), (2, "2026-05-21", "2026-12-04", 5),
            (3, "2026-12-10", "2026-12-10", 1), (4, "2026-12-04", "2026-12-04", 50),
            (5, "1984-12-14", "2026-12-12", 80))}
        folder = tempfile.mkdtemp()
        try:
            self.b.write_lists(state, folder, TODAY)
            with open(os.path.join(folder, "estrenos.json"), encoding="utf-8") as fh:
                ids = [r["id"] for r in json.load(fh)]
        finally:
            shutil.rmtree(folder)
        self.assertEqual(ids, [3, 4, 2, 1, 5])


if __name__ == "__main__":
    unittest.main()
