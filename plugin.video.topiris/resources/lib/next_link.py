# -*- coding: utf-8 -*-
"""Elige el enlace del siguiente capítulo: lo más parecido a lo que se estaba viendo."""
import json

import xbmcgui

PROP = "topiris_last_link"


def _traits(source, item):
    return {"source": "Telegram" if source == "tg" else item.get("provider"), "quality": item.get("quality"),
            "hash": item.get("hash"), "chat": item.get("chat_id")}


def remember(source, item):
    xbmcgui.Window(10000).setProperty(PROP, json.dumps(_traits(source, item)))


def best(choices, failed_at, last):
    """Posición del mejor enlace, o -1. A igualdad manda el orden de la lista.

    Primero el mismo torrent (temporadas completas) o canal, luego la misma fuente y calidad, luego
    la misma calidad y por último la misma fuente."""
    top, top_score = -1, None
    for i, (source, item) in enumerate(choices):
        if failed_at(source, item):
            continue
        x = _traits(source, item)
        same_source, same_quality = x["source"] == last.get("source"), x["quality"] == last.get("quality")
        same_pack = bool(x["hash"] and x["hash"] == last.get("hash")) \
            or bool(x["chat"] and x["chat"] == last.get("chat") and same_quality)
        score = (same_pack, not item.get("dead"), same_source and same_quality, same_quality, same_source)
        if top_score is None or score > top_score:
            top, top_score = i, score
    return top


def pick(choices, failed):
    from . import link_memory
    try:
        last = json.loads(xbmcgui.Window(10000).getProperty(PROP) or "{}")
    except ValueError:
        last = {}
    return best(choices, lambda source, item: link_memory.link_id(source, item) in failed, last)
