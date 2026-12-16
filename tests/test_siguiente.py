# -*- coding: utf-8 -*-
"""Enlace del siguiente capítulo y parada de descargas de Elementum (sin Kodi ni red)."""
import json
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugin.video.topiris"))
for _name in ("xbmc", "xbmcgui", "xbmcaddon", "xbmcvfs"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

from resources.lib import elementum_link, next_link  # noqa: E402

A, B, C = "a" * 40, "b" * 40, "c" * 40


def tor(provider, quality, hash_, **kw):
    return ("torrent", dict({"provider": provider, "quality": quality, "hash": hash_}, **kw))


class NextLinkTests(unittest.TestCase):
    LIST = [tor("Torrentio", "4K", A), tor("Torrentio", "1080p", B), tor("Peerflix", "1080p", C),
            ("tg", {"quality": "1080p", "chat_id": 7, "message_id": 1, "file_id": 2})]

    def best(self, last, failed=(), rows=None):
        return next_link.best(rows or self.LIST, lambda t, x: x.get("hash") in failed, last)

    def test_mismo_torrent(self):
        self.assertEqual(self.best({"source": "Torrentio", "quality": "1080p", "hash": C}), 2)

    def test_misma_fuente_y_calidad(self):
        self.assertEqual(self.best({"source": "Peerflix", "quality": "1080p", "hash": "x"}), 2)
        self.assertEqual(self.best({"source": "Telegram", "quality": "1080p", "chat": 9}), 3)

    def test_misma_calidad_antes_que_fuente(self):
        self.assertEqual(self.best({"source": "Torrentio", "quality": "1080p", "hash": "x"}, failed=(B,)), 2)

    def test_sin_dato_previo_el_primero(self):
        self.assertEqual(self.best({}), 0)

    def test_todos_fallidos(self):
        self.assertEqual(self.best({}, failed=(A,), rows=self.LIST[:1]), -1)

    def test_sin_peers_al_final(self):
        rows = [tor("Torrentio", "1080p", A, dead=True), tor("Peerflix", "720p", B)]
        self.assertEqual(self.best({"source": "Torrentio", "quality": "1080p"}, rows=rows), 1)


class StopDownloadTests(unittest.TestCase):
    def setUp(self):
        self.store, self.loaded, self.calls = {}, [], []

        def api(path):
            self.calls.append(path)
            return json.dumps([{"id": x} for x in self.loaded]) if path == "/torrents/list" else ""
        fake = types.SimpleNamespace(read_json=lambda n, d: self.store.get(n, d), log=lambda *_: None,
                                     write_json=lambda n, d: self.store.__setitem__(n, d))
        self.clicks = []
        for target, new in (("kodiutil", fake), ("_api", api), ("_sent", {"hash": A}),
                            ("_cancel_dialog", lambda: self.clicks.append(1))):
            patcher = mock.patch.object(elementum_link, target, new)
            patcher.start()
            self.addCleanup(patcher.stop)

    def deleted(self):
        return [c for c in self.calls if "/delete/" in c]

    def test_para_lo_que_metio_iris(self):
        elementum_link._remember("magnet:?xt=urn:btih:%s&dn=x" % A.upper())
        self.loaded = [A]
        elementum_link.stop_download("magnet:?xt=urn:btih:%s" % A)
        self.assertEqual(self.deleted(), ["/torrents/delete/%s?files=true" % A])

    def test_no_toca_lo_que_ya_tenia_el_usuario(self):
        self.loaded = [A]
        elementum_link._remember("magnet:?xt=urn:btih:%s" % A)
        elementum_link.stop_download("magnet:?xt=urn:btih:%s" % A)
        self.assertEqual(self.deleted(), [])

    def test_con_alldebrid_no_se_toca_elementum(self):
        self.store, self.loaded = {elementum_link.OURS: [B]}, [B]
        elementum_link.stop_download("magnet:?xt=urn:btih:%s" % B)
        self.assertEqual((self.clicks, self.calls), ([], []))

    def test_si_elementum_no_responde_no_se_apunta(self):
        with mock.patch.object(elementum_link, "_api", lambda _: None):
            elementum_link._remember("magnet:?xt=urn:btih:%s" % A)
            elementum_link.stop_download("magnet:?xt=urn:btih:%s" % A)
        self.assertEqual(self.store, {})


if __name__ == "__main__":
    unittest.main()
