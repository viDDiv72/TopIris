# -*- coding: utf-8 -*-
"""Recuerda unos minutos los enlaces del último título abierto y cuáles no arrancaron.

Así, si un enlace falla o se para el vídeo, la lista vuelve a salir al momento."""
import time

from . import kodiutil

STORE = "last_links.json"
TTL = 15 * 60


def link_id(source, item):
    """Identifica un enlace aunque cambie de sitio en la lista."""
    if source == "tg":
        return "tg:%s:%s:%s" % (item.get("chat_id") or 0, item.get("message_id") or 0, item.get("file_id"))
    return "torrent:%s" % item.get("hash")


def _read():
    data = kodiutil.read_json(STORE, {})
    return data if isinstance(data, dict) else {}


def load(key, with_debrid):
    """Lo guardado de ese título, o None si es de otro, ha caducado o se buscó sin (o con) AllDebrid."""
    data = _read()
    age = time.time() - data.get("ts", 0)
    if data.get("key") != key or data.get("debrid") != bool(with_debrid) or not 0 <= age < TTL:
        return None
    return data


def save(key, with_debrid, torrents, telegram):
    kodiutil.write_json(STORE, {"key": key, "debrid": bool(with_debrid), "ts": time.time(),
                                "torrents": torrents, "telegram": telegram, "failed": []})


def add_failed(key, link):
    data = _read()
    if data.get("key") == key and link not in data.get("failed", []):
        data.setdefault("failed", []).append(link)
        kodiutil.write_json(STORE, data)
