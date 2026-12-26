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
    # Volver a ver algo no le quita la marca de visto (solo «Marcar como no visto»).
    entry.setdefault("watched", False)
    entry.pop("manual", None)
    data[key] = entry
    _write(data)
    return entry


def mark(key, watched, extra=None):
    """Marca a mano un episodio o película como visto / no visto."""
    data = _all()
    entry = data.get(key) or {}
    entry.update(extra or {})
    entry.update({"watched": bool(watched), "pos": 0.0, "ts": time.time(), "manual": True})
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
    return bool(entry) and entry.get("pos", 0) >= MIN_SECONDS \
        and entry.get("total", 0) > 0 and entry["pos"] < entry["total"] * WATCHED_RATIO


def left_text(entry):
    """«quedan 35 min», «quedan 1 h 20 min»."""
    minutes = max(1, int((entry["total"] - entry["pos"] + 59) // 60))
    if minutes == 1:
        return "queda 1 min"
    hours, rest = divmod(minutes, 60)
    parts = (["%d h" % hours] if hours else []) + (["%d min" % rest] if rest else [])
    return ("queda " if minutes == 60 else "quedan ") + " ".join(parts)


def last_episode(tmdb_id):
    """(temporada, capítulo, datos) por donde va el usuario en una serie, o None.

    Manda lo último que ha reproducido. Lo marcado a mano solo cuenta si va más adelante y es
    posterior: marcar un capítulo suelto del principio no le hace retroceder."""
    prefix, played, marked = "tv:%s:" % tmdb_id, None, []
    for key, entry in _all().items():
        if not key.startswith(prefix) or not (is_watched(entry) or resumable(entry)):
            continue
        try:
            row = tuple(int(x) for x in key[len(prefix):].split(":")) + (entry,)
        except ValueError:
            continue
        if entry.get("manual") or not entry.get("total"):
            marked.append(row)
        elif played is None or entry.get("ts", 0) > played[2].get("ts", 0):
            played = row
    if played:
        marked = [r for r in marked if r[:2] > played[:2] and r[2].get("ts", 0) > played[2].get("ts", 0)]
    return max(marked, key=lambda r: r[:2]) if marked else played


def clock(seconds):
    seconds = int(seconds)
    return "%d:%02d:%02d" % (seconds // 3600, (seconds % 3600) // 60, seconds % 60)


def start_for(key):
    """Segundo desde el que empezar: siempre donde se dejó, o 0 si no está a medias."""
    entry = get(key)
    return entry["pos"] if resumable(entry) else 0


def set_pending(key, start, info):
    data = {"key": key, "start": float(start or 0), "ts": time.time()}
    data.update(info or {})
    kodiutil.write_json(PENDING, data)


def claim_pending(path, max_age=900):
    """Servicio: recoge el «pendiente» al arrancar el vídeo, sin borrarlo hasta que acabe.

    Antes se borraba al recogerlo: si Kodi actualizaba Iris con el vídeo en marcha, el
    servicio nuevo no sabía qué se estaba viendo y dejaba de guardar por dónde iba, de
    marcarlo como visto y de ofrecer el siguiente capítulo (1.3.11). Ahora se marca como
    recogido junto con el vídeo; el servicio nuevo solo lo vuelve a coger si es ese mismo vídeo."""
    data = kodiutil.read_json(PENDING, {})
    if not isinstance(data, dict) or not data.get("key"):
        return None
    if data.get("claimed"):
        if path and data.get("path") == path:
            return dict(data, resumed=True)
        return None
    if time.time() - data.get("ts", 0) > max_age:
        return None
    data.update({"claimed": True, "path": path})
    kodiutil.write_json(PENDING, data)
    return data


def release_pending(key):
    """El vídeo ha terminado: se borra su «pendiente» (si no lo ha sustituido ya otro)."""
    data = kodiutil.read_json(PENDING, {})
    if isinstance(data, dict) and data.get("claimed") and data.get("key") == key:
        kodiutil.write_json(PENDING, {})


def take_pending(max_age=900):
    data = kodiutil.read_json(PENDING, {})
    if not data or time.time() - data.get("ts", 0) > max_age:
        return None
    kodiutil.write_json(PENDING, {})
    return data
