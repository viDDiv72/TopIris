# -*- coding: utf-8 -*-
"""Textos de visto y a medias, «Continuar», capítulos sin estrenar y aviso del siguiente (Kodi simulado)."""
import datetime
import importlib
import os
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin.video.topiris"))

TODAY = datetime.date.today()
SOON = (TODAY + datetime.timedelta(days=15)).isoformat()
SHOW = {"id": 7, "name": "Serie", "media_type": "tv", "seasons": [
    {"season_number": 0, "episode_count": 3}, {"season_number": 1, "episode_count": 2},
    {"season_number": 2, "episode_count": 3}]}
DATES = {(2, 3): SOON}


def season(_id, n):
    return {"episodes": [{"episode_number": e, "name": "Cap", "air_date": DATES.get((n, e), "2020-01-01")}
                         for e in (1, 2, 3)]}


def seen(ts, **kw):
    return dict({"watched": True, "pos": 0.0, "total": 3000.0, "ts": ts}, **kw)


def half(ts, pos=1500.0):
    return {"watched": False, "pos": pos, "total": 3000.0, "ts": ts}


class Base(unittest.TestCase):
    def setUp(self):
        self.mods = {n: mock.MagicMock() for n in ("xbmc", "xbmcgui", "xbmcplugin", "xbmcaddon", "xbmcvfs")}
        self.mods["xbmc"].Player = type("Player", (object,), {})
        self.mods["xbmcgui"].WindowXMLDialog = type("WindowXMLDialog", (object,), {})
        self.mods["xbmcgui"].ListItem = lambda label="", *_: mock.MagicMock(label=label)
        patcher = mock.patch.dict(sys.modules, self.mods)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [m for m in sys.modules if m == "service" or m.startswith("resources.lib")]:
            sys.modules.pop(name)
        self.nav = importlib.import_module("resources.lib.navigator")
        self.store = {}
        self.nav.resume._all = lambda: self.store
        self.nav.resume._write = lambda data: None
        self.nav.tmdb.details = lambda *_: SHOW
        self.nav.tmdb.season = season

    def rows(self, func, **params):
        add = self.mods["xbmcplugin"].addDirectoryItem
        add.reset_mock()
        self.nav.Ctx.params = {k: str(v) for k, v in params.items()}
        with mock.patch.object(self.nav, "finish"):
            func()
        return [(c[0][2].label, c[0][1], c[0][3]) for c in add.call_args_list]


class TextTests(Base):
    def title(self, row):
        return self.rows(lambda: self.nav.add_title(row, set()))[0][0]

    def test_tiempo_que_queda(self):
        text = lambda left: self.nav.resume.left_text({"pos": 0, "total": left})
        self.assertEqual([text(x) for x in (40, 60 * 12, 3600, 60 * 95, 7200)],
                         ["queda 1 min", "quedan 12 min", "queda 1 h", "quedan 1 h 35 min", "quedan 2 h"])

    def test_peliculas(self):
        row = {"id": 5, "media_type": "movie", "title": "Peli", "release_date": "2024-01-01"}
        self.assertEqual(self.title(row), "Peli (2024)")
        self.store["movie:5"] = seen(1)
        self.assertEqual(self.title(row), "Peli (2024)  [COLOR limegreen](vista)[/COLOR]")
        self.store["movie:5"] = half(1)
        self.assertEqual(self.title(row), "Peli (2024)  [COLOR gold](a medias · quedan 25 min)[/COLOR]")

    def test_series(self):
        row = {"id": 7, "media_type": "tv", "name": "Serie", "first_air_date": "2020-01-01"}
        self.assertEqual(self.title(row), "Serie (2020)")
        self.store.update({"tv:7:1:2": seen(1), "tv:77:9:9": seen(9)})
        self.assertEqual(self.title(row), "Serie (2020)  [COLOR FF00BFFF]vas por el 1x02[/COLOR]")


class ContinueTests(Base):
    def first(self):
        rows = self.rows(self.nav.show_seasons, id=7)
        return rows[0][0] if len(rows) == 3 else None

    def test_sin_empezar(self):
        self.assertIsNone(self.first())

    def test_a_medias_y_siguiente(self):
        self.store["tv:7:1:1"] = half(1)
        self.assertIn("Continuar: 1x01", self.first())
        self.store["tv:7:1:1"] = seen(1)
        self.assertIn("Continuar: 1x02", self.first())
        self.store["tv:7:1:2"] = seen(2)
        self.assertIn("Continuar: 2x01", self.first())  # cambia de temporada

    def test_sin_mas_estrenados_o_acabada(self):
        self.store["tv:7:2:2"] = seen(1)
        self.assertIsNone(self.first())  # el 2x03 no se ha estrenado
        self.store["tv:7:2:3"] = seen(2)
        self.assertIsNone(self.first())

    def test_marcar_a_mano(self):
        self.store.update({"tv:7:1:2": seen(5), "tv:7:1:1": seen(9, manual=True)})
        self.assertIn("2x01", self.first())  # marcar uno anterior no hace retroceder
        self.store["tv:7:2:1"] = seen(10, manual=True)
        self.assertIn("2x02", self.first())


class UnairedTests(Base):
    def test_lista_de_capitulos(self):
        rows = self.rows(self.nav.show_episodes, id=7, s=2)
        self.assertEqual(rows[0][0], "2x01 · Cap")
        self.assertIn("action=episode", rows[0][1])
        self.assertIn("[COLOR FFA0A0A0]2x03 · Cap  (se estrena el ", rows[2][0])
        self.assertIn("action=unaired", rows[2][1])
        self.assertFalse(rows[2][2])

    def test_si_ya_se_ha_visto_no_se_bloquea(self):
        self.store["tv:7:2:3"] = seen(1)
        self.assertIn("action=episode", self.rows(self.nav.show_episodes, id=7, s=2)[2][1])

    def test_fechas(self):
        premiere, day = self.nav.episodes.premiere, datetime.date(2026, 12, 19)
        self.assertEqual(premiere({"air_date": "2027-01-03"}, day), "3 de enero")
        self.assertEqual(premiere({"air_date": "2028-01-03"}, day), "3 de enero de 2028")
        for text in ("2026-12-19", "2020-01-01", "", None, "mal"):
            self.assertEqual(premiere({"air_date": text}, day), "")


class ServiceTests(Base):
    def setUp(self):
        super(ServiceTests, self).setUp()
        for name in ("native", "engine", "server"):
            sys.modules["resources.lib.tg." + name] = mock.MagicMock()
        self.service = importlib.import_module("service")

    def play(self, key, ended_ago=0, now=False):
        built = self.mods["xbmc"].executebuiltin
        built.reset_mock()
        player = types.SimpleNamespace(ended_at=time.time() - ended_ago)
        with mock.patch.object(self.service.kodiutil, "notify") as notify:
            self.service.play_next(key, player, now)
        return (built.call_args[0][0] if built.called else ""), (notify.call_args[0][0] if notify.called else "")

    def test_siguiente(self):
        run, _ = self.play("tv:7:1:2")
        self.assertIn("season=2&episode=1&next=1&auto=1", run)
        self.assertNotIn("auto=1", self.play("tv:7:1:2", ended_ago=99)[0])  # parado en los créditos
        self.assertIn("auto=1", self.play("tv:7:1:2", ended_ago=99, now=True)[0])  # «Ver ahora»

    def test_sin_estrenar_y_final(self):
        run, text = self.play("tv:7:2:2")
        self.assertEqual(run, "")
        self.assertIn("2x03, se estrena el", text)
        self.assertEqual(self.play("tv:7:2:3"), ("", "Serie finalizada: Serie"))

    def test_nombre_del_aviso(self):
        self.assertEqual([self.service.next_name("tv:7:" + x) for x in ("1:1", "1:2", "2:2", "2:3")],
                         ["1x02", "2x01", "", ""])

    def test_ver_ahora_deja_visto_el_capitulo(self):
        player = mock.MagicMock()
        tracker = self.service.ResumeTracker(player)
        tracker.active, tracker.pos, tracker.total = {"key": "tv:7:1:1"}, 540.0, 600.0  # 90 %
        tracker.skip_to_next("tv:7:1:1")
        player.stop.assert_called_once_with()
        tracker.tick(False, "")
        self.assertEqual(tracker.finished, "tv:7:1:1")
        self.assertTrue(self.store["tv:7:1:1"]["watched"])


class NoticeTests(Base):
    def setUp(self):
        super(NoticeTests, self).setUp()
        self.mod = importlib.import_module("resources.lib.next_notice")
        self.mod._run = lambda task: task()
        self.opened, self.skipped, self.answer = [], [], "keep"
        case = self

        class Win(object):
            choice = ""

            def doModal(self):
                self.choice = case.answer

            def close(self):
                case.opened.append("cerrado")
        self.mod._open = lambda name: self.opened.append(name) or Win()
        self.notice = self.mod.NextNotice(lambda key: "" if key == "tv:7:2:3" else "1x02", self.skipped.append)
        self.mods["xbmc"].getCondVisibility.return_value = True

    def ticks(self, key, *lefts):
        for left in lefts:
            self.notice.tick(key, left, 3000)
        return self.opened

    def test_sale_una_vez_en_el_ultimo_minuto(self):
        self.assertEqual(self.ticks("tv:7:1:1", 500, 61), [])
        self.assertEqual(self.ticks("tv:7:1:1", 60, 59, 58, 57), ["1x02"])
        self.assertEqual(self.skipped, [])

    def test_ver_ahora(self):
        self.answer = "now"
        self.ticks("tv:7:1:1", 60, 59, 58)
        self.assertEqual(self.skipped, ["tv:7:1:1"])

    def test_no_sale(self):
        self.assertEqual(self.ticks("movie:5", 60, 59, 58), [])
        self.assertEqual(self.ticks("tv:7:2:3", 60, 59, 58), [])  # último capítulo
        self.mods["xbmc"].getCondVisibility.return_value = False  # menú de subtítulos abierto
        self.assertEqual(self.ticks("tv:7:1:1", 60, 59, 58), [])

    def test_se_cierra_al_acabar_o_volver_atras(self):
        for end in ((None, 0), ("tv:7:1:1", 300)):
            win = mock.MagicMock()
            self.notice.reset("tv:7:1:1")
            self.notice.win = win
            self.notice.tick(end[0], end[1], 3000)
            win.close.assert_called_once_with()
            self.assertIsNone(self.notice.win)


if __name__ == "__main__":
    unittest.main()
