# -*- coding: utf-8 -*-
"""Pruebas del orden regional del catálogo (tools/build_catalog.py), sin red."""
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

    def test_series_disponibles_en_espana_primero(self):
        def entry(i, date, spain, pop):
            out = {"ok": True, "row": {"id": i, "media_type": "tv", "first_air_date": date,
                                        "popularity": pop}}
            if spain:
                out["es"] = spain
            return out
        state = {str(i): entry(i, *rest) for i, *rest in (
            (1, "2020-01-01", "", 100),
            (2, "2026-11-20", "2026-11-20", 5),
            (3, "2026-12-10", "2026-12-10", 1),
            (4, "2027-01-02", "2027-01-02", 90),
            (5, "2025-01-01", "2025-01-01", 80))}
        folder = tempfile.mkdtemp()
        try:
            self.b.write_lists(state, folder, TODAY)
            with open(os.path.join(folder, "series.json"), encoding="utf-8") as fh:
                ids = [r["id"] for r in json.load(fh)]
        finally:
            shutil.rmtree(folder)
        self.assertEqual(ids, [3, 2, 1, 4, 5])

    def test_serie_solo_cuenta_si_esta_disponible_y_estrenada(self):
        def tv(date, available):
            out = {"first_air_date": date, "watch/providers": {"results": {"ES": {}}}}
            if available:
                out["watch/providers"]["results"]["ES"]["flatrate"] = [{"provider_name": "Netflix"}]
            return out
        self.assertEqual(self.b.spain_series_date(tv("2026-12-10", True), TODAY), "2026-12-10")
        self.assertEqual(self.b.spain_series_date(tv("2027-01-10", True), TODAY), "")
        self.assertEqual(self.b.spain_series_date(tv("2026-12-10", False), TODAY), "")

    def test_busqueda_de_series_usa_region_espana_y_no_futuras(self):
        calls = []
        original = self.b.discover
        try:
            self.b.discover = lambda kind, params, pages: calls.append((kind, params, pages)) or []
            self.b.spain_series_releases(TODAY)
        finally:
            self.b.discover = original
        kind, params, _pages = calls[0]
        self.assertEqual(kind, "tv")
        self.assertEqual(params["watch_region"], "ES")
        self.assertEqual(params["with_watch_monetization_types"], "flatrate|free|ads")
        self.assertEqual(params["first_air_date.lte"], TODAY.isoformat())

    def test_revision_quita_solo_disponibilidad_confirmada(self):
        def entry(i, spain):
            return {"ok": True, "es": spain,
                    "row": {"id": i, "media_type": "tv", "first_air_date": "2026-10-01"}}
        state = {"tv:1": entry(1, "2026-10-01"), "tv:2": entry(2, "2026-10-01")}
        original = self.b.series_info
        try:
            # La 1 ya no está disponible; la consulta de la 2 falla y debe conservarse.
            self.b.series_info = lambda series_id: (
                {"first_air_date": "2026-10-01", "watch/providers": {"results": {"ES": {}}}}
                if series_id == 1 else None)
            self.b.refresh_spain_series(state, TODAY)
        finally:
            self.b.series_info = original
        self.assertNotIn("es", state["tv:1"])
        self.assertEqual(state["tv:2"]["es"], "2026-10-01")


if __name__ == "__main__":
    unittest.main()
