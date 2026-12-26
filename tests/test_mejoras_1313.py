# -*- coding: utf-8 -*-
"""1.3.13: si Peerflix (o Torrentio) conecta pero no contesta, las fichas siguientes no le esperan 25 s."""
import socket
import unittest

import test_iris  # noqa: F401  (prepara los módulos falsos de Kodi)
from test_iris import tf, HASH_B
from test_cortes import FakeHome, BASE_T, BASE_P, stream
from resources.lib import net_guard


class Home(FakeHome):
    def clearProperty(self, key):
        self.props.pop(key, None)


class SlowPeerflixTests(unittest.TestCase):
    def setUp(self):
        self._orig = (tf._get_json, tf.providers, tf.allowed_qualities, net_guard._home)
        self.home = Home()
        net_guard._home = lambda: self.home
        tf.providers = lambda: [("Torrentio", BASE_T), ("Peerflix", BASE_P)]
        tf.allowed_qualities = lambda: {"4K", "1080p", "720p"}
        self.calls = []
        self.peer_ok = False

        def fake(url, timeout=0):
            self.calls.append((url, timeout))
            if url.startswith(BASE_P) and not self.peer_ok:
                raise socket.timeout("timed out")
            return {"streams": [stream(HASH_B, 4, "720p")]}
        tf._get_json = fake

    def tearDown(self):
        tf._get_json, tf.providers, tf.allowed_qualities, net_guard._home = self._orig

    def peer_calls(self):
        return [t for u, t in self.calls if u.startswith(BASE_P)]

    def test_primera_ficha_como_siempre_y_las_siguientes_esperan_poco(self):
        tf.find("movie", "tt60")
        self.assertEqual(self.peer_calls(), [tf.FIND_TIMEOUT] * tf.FIND_ATTEMPTS)
        self.assertTrue(net_guard.is_slow("Peerflix"))
        self.assertFalse(net_guard.is_down("Peerflix"))
        self.calls = []
        good, _, errors = tf.find("movie", "tt61")
        self.assertEqual(self.peer_calls(), [net_guard.SLOW_WAIT])   # un intento corto
        self.assertEqual(errors, ["Peerflix no responde"])
        self.assertTrue(good)                                       # Torrentio sigue dando enlaces

    def test_cuando_vuelve_a_contestar_se_le_espera_como_siempre(self):
        tf.find("movie", "tt62")
        self.peer_ok = True
        tf.find("movie", "tt63")
        self.assertFalse(net_guard.is_slow("Peerflix"))
        self.calls = []
        tf.find("movie", "tt64")
        self.assertEqual(self.peer_calls(), [tf.FIND_TIMEOUT])

    def test_torrentio_no_se_marca_por_culpa_de_peerflix(self):
        tf.find("movie", "tt65")
        self.assertFalse(net_guard.is_slow("Torrentio"))

    def test_fuera_de_kodi_no_cambia_nada(self):
        net_guard._home = lambda: None
        tf.find("movie", "tt66")
        self.assertFalse(net_guard.is_slow("Peerflix"))


if __name__ == "__main__":
    unittest.main()
