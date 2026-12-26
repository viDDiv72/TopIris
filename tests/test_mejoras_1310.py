# -*- coding: utf-8 -*-
"""1.3.10: motor de Telegram comprobado e instalado sin quedar a medias, y cola lenta de Peerflix."""
import hashlib
import importlib
import io
import os
import sys
import tarfile
import tempfile
import time
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(TOP, "plugin.video.topiris")


def android_bundle(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class KodiCase(unittest.TestCase):
    def setUp(self):
        self.saved = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "resources"}
        for key in self.saved:
            del sys.modules[key]
        self.mods = {name: mock.MagicMock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}
        self.modules = mock.patch.dict(sys.modules, self.mods)
        self.modules.start()
        sys.path.insert(0, ROOT)
        self.native = importlib.import_module("resources.lib.tg.native")
        self.engine = importlib.import_module("resources.lib.tg.engine")
        self.tmp = tempfile.TemporaryDirectory(prefix="iris_1310_")
        self.native.kodiutil.profile_path = lambda: self.tmp.name
        self.native.kodiutil.log = mock.MagicMock()

    def tearDown(self):
        self.tmp.cleanup()
        sys.path.remove(ROOT)
        self.modules.stop()
        for key in [k for k in sys.modules if k.split(".")[0] == "resources"]:
            del sys.modules[key]
        sys.modules.update(self.saved)


class AndroidInstallTests(KodiCase):
    def setUp(self):
        super().setUp()
        self.native.platform_key = lambda: "android-arm64-v8a"
        self.native._lib_name = lambda: "libtdjson.so"
        self.blob = android_bundle({"jniLibs/arm64-v8a/libtdjson.so": b"LIB" * 100,
                                    "jniLibs/arm64-v8a/libc++_shared.so": b"CPP" * 10,
                                    "jniLibs/x86/libtdjson.so": b"OTRO"})
        self.native._download = lambda url, progress=None, should_stop=None: self.blob

    def files(self):
        return sorted(os.listdir(self.native._store_dir()))

    def test_paquete_cambiado_no_se_instala(self):
        self.native.ANDROID_BUNDLE_SHA = "0" * 64
        with self.assertRaises(self.native.NativeError):
            self.native.install()
        self.assertEqual(self.files(), [])
        self.assertFalse(self.native.installed())

    def test_paquete_bueno_se_instala_sin_restos(self):
        self.native.ANDROID_BUNDLE_SHA = hashlib.sha256(self.blob).hexdigest()
        self.native.install()
        self.assertEqual(self.files(), ["libc++_shared.so", "libtdjson.so"])
        with open(os.path.join(self.native._store_dir(), "libtdjson.so"), "rb") as fh:
            self.assertEqual(fh.read(), b"LIB" * 100)

    def test_la_huella_es_la_de_la_release(self):
        self.assertEqual(self.native.ANDROID_BUNDLE_SHA,
                         "ef93f3ccc17de352ee3510b8a09e0b497908f891fae6a317e0b78b6f0c802022")

    def test_corte_a_medias_no_deja_libreria_dada_por_buena(self):
        folder = self.native._store_dir()

        def cut(fh):
            fh.write(b"MED")
            raise OSError("Kodi cerrado")
        with self.assertRaises(OSError):
            self.native._place([("libc++_shared.so", lambda fh: fh.write(b"x")), ("libtdjson.so", cut)], folder)
        self.assertFalse(self.native.installed())
        self.assertFalse([n for n in os.listdir(folder) if n.endswith(".part")])


class RepairTests(KodiCase):
    def setUp(self):
        super().setUp()
        self.native.platform_key = lambda: "windows-x64"
        self.native._lib_name = lambda: "tdjson.dll"
        folder = self.native._store_dir()
        with open(os.path.join(folder, "tdjson.dll"), "wb") as fh:
            fh.write(b"MEDIA")  # librería a medias
        self.installs = []
        self.native.install = lambda progress=None, should_stop=None: self.installs.append(1) or open(
            os.path.join(folder, "tdjson.dll"), "wb").close()
        self.loads = []

        def load():
            self.loads.append(1)
            if len(self.loads) == 1:
                raise self.native.NativeError("no carga")
            raise RuntimeError("parar aquí")  # tras reparar ya se ha probado bastante
        self.native.load = load
        self.engine.kodiutil.profile_path = lambda: self.tmp.name
        self.engine.kodiutil.setting = lambda name, default="": default

    def boot(self):
        eng = self.engine.TelegramEngine() if hasattr(self.engine, "TelegramEngine") else self.engine.Engine()
        eng._boot(False)
        return eng

    def test_libreria_rota_se_baja_otra_vez(self):
        self.boot()
        self.assertEqual(self.installs, [1])
        self.assertEqual(len(self.loads), 2)

    def test_no_se_repite_en_bucle(self):
        self.boot()
        self.loads.clear()
        self.installs.clear()
        eng = self.boot()
        self.assertEqual(self.installs, [])
        self.assertEqual(eng.phase, "error")

    def test_se_vuelve_a_probar_pasada_una_semana(self):
        self.boot()
        flag = os.path.join(self.native._store_dir(), self.native._REPAIR_FLAG)
        old = time.time() - 8 * 86400
        os.utime(flag, (old, old))
        self.loads.clear()
        self.installs.clear()
        self.boot()
        self.assertEqual(self.installs, [1])


class PeerflixLaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(TOP, "tools"))
        cls.b = importlib.import_module("build_catalog")

    def test_cada_cola_pregunta_solo_a_su_proveedor(self):
        b = self.b
        both = [("Torrentio", "t"), ("Peerflix", "p")]
        seen = []
        with mock.patch.object(b, "_ALL_PROVIDERS", lambda: both), \
                mock.patch.object(b.torrent_finder, "has_links",
                                  lambda kind, imdb, s=None, e=None: (seen.append(b.torrent_finder.providers()), (False, True))[1]):
            b.check("movie", {"id": 1}, {"imdb": "tt1"}, time.time() + 60, only="Torrentio")
            b.check("movie", {"id": 1}, {"imdb": "tt1"}, time.time() + 60, only="Peerflix")
            b.check("movie", {"id": 1}, {"imdb": "tt1"}, time.time() + 60)
        self.assertEqual(seen, [[both[0]], [both[1]], both])


if __name__ == "__main__":
    unittest.main()
