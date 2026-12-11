# -*- coding: utf-8 -*-
"""Puntos de reanudación propios de Iris (sirven para torrents y Telegram).

El plugin deja un «pendiente» justo antes de reproducir; el servicio lo recoge cuando
arranca el vídeo, salta al punto guardado y va anotando la posición cada pocos segundos.
"""
import time

from . import kodiutil

STORE = "resume.json"
PENDING = "pending_play.json"
WATCHED_RATIO = 0.92
MIN_SECONDS = 60


def key_for(kind, tmdb_id, season=None, episode=None):
    if kind == "tv" and season is not None and episode is not None:
        return "tv:%s:%d:%d" % (tmdb_id, int(season), int(episode))
    return "movie:%s" % tmdb_id


BACKUP = "resume_backup.json"


def _all():
    data = kodiutil.read_json(STORE, {})
    if isinstance(data, dict) and data:
        return data
    # Si resume.json falta o está vacío, se usa la copia de seguridad (se guarda en cada cambio).
    backup = kodiutil.read_json(BACKUP, {})
    return backup if isinstance(backup, dict) else {}


def _write(data):
    kodiutil.write_json(STORE, data)
    kodiutil.write_json(BACKUP, data)


def get(key):
    return _all().get(key)


def save(key, pos, total, extra=None):
    data = _all()
    entry = data.get(key) or {}
    entry.update(extra or {})
    entry.update({"pos": float(pos), "total": float(total), "ts": time.time()})
    if total and pos / total >= WATCHED_RATIO:
        entry.update({"pos": 0.0, "watched": True})
    elif pos >= MIN_SECONDS:
        entry["watched"] = False
    data[key] = entry
    _write(data)
    return entry


def mark(key, watched, extra=None):
    """Marca a mano un episodio o película como visto / no visto."""
    data = _all()
    entry = data.get(key) or {}
    entry.update(extra or {})
    entry.update({"watched": bool(watched), "pos": 0.0, "ts": time.time()})
    entry.setdefault("total", 0.0)
    data[key] = entry
    _write(data)


def is_watched(entry):
    return bool(entry) and bool(entry.get("watched"))


def forget(key):
    data = _all()
    if key in data:
        data.pop(key)
        _write(data)


def in_progress():
    rows = [dict(v, key=k) for k, v in _all().items() if resumable(v)]
    rows.sort(key=lambda r: r.get("ts", 0), reverse=True)
    return rows


def resumable(entry):
    return bool(entry) and not entry.get("watched") and entry.get("pos", 0) >= MIN_SECONDS \
        and entry.get("total", 0) > 0 and entry["pos"] < entry["total"] * WATCHED_RATIO


def clock(seconds):
    seconds = int(seconds)
    return "%d:%02d:%02d" % (seconds // 3600, (seconds % 3600) // 60, seconds % 60)


def ask_start(key, title):
    """Devuelve el segundo desde el que empezar, o None si el usuario cancela."""
    entry = get(key)
    if not resumable(entry):
        return 0
    mode = kodiutil.setting_int("resume_mode", 0)
    if mode == 1:
        return entry["pos"]
    if mode == 2:
        return 0
    import xbmcgui
    pct = int(entry["pos"] * 100 / entry["total"])
    choice = xbmcgui.Dialog().select(title, [
        "Continuar desde %s (%d %%)" % (clock(entry["pos"]), pct),
        "Empezar desde el principio",
    ])
    if choice < 0:
        return None
    return entry["pos"] if choice == 0 else 0


def set_pending(key, start, info):
    data = {"key": key, "start": float(start or 0), "ts": time.time()}
    data.update(info or {})
    kodiutil.write_json(PENDING, data)


def take_pending(max_age=900):
    data = kodiutil.read_json(PENDING, {})
    if not data or time.time() - data.get("ts", 0) > max_age:
        return None
    kodiutil.write_json(PENDING, {})
    return data
