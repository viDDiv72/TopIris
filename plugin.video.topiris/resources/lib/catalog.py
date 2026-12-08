# -*- coding: utf-8 -*-
"""Listas de Iris ya comprobadas en GitHub (Películas, Estrenos y Series).

GitHub Actions revisa cada día qué títulos tienen enlaces (tools/build_catalog.py)
y deja las listas en la rama «catalogo». Aquí se descargan y se guardan en el
equipo, así las listas salen al momento sin preguntar a Torrentio ni a Peerflix.
"""
import gzip
import json
import os
import time
import urllib.request

from . import kodiutil

BASE = "https://raw.githubusercontent.com/viDDiv72/TopIris/catalogo/"
NAMES = ("movies", "estrenos", "series")
TTL = 6 * 3600   # cada cuánto se mira si GitHub tiene una lista nueva


def _path(name):
    return os.path.join(kodiutil.profile_path(), "catalog_%s.json" % name)


def _download(name):
    req = urllib.request.Request(BASE + name + ".json", headers={
        "User-Agent": "Kodi Iris/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    rows = json.loads(raw.decode("utf-8"))
    if not isinstance(rows, list):
        raise ValueError("lista no válida")
    return rows


def refresh(name, force=False):
    """Baja la lista si la guardada tiene más de TTL. Devuelve True si hay lista en el equipo."""
    path = _path(name)
    try:
        fresh = time.time() - os.path.getmtime(path) < TTL
    except OSError:
        fresh = False
    if fresh and not force:
        return True
    try:
        rows = _download(name)
    except Exception as exc:
        kodiutil.log("Catálogo %s: no se pudo descargar (%s)" % (name, exc))
        return os.path.exists(path)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)
    os.replace(tmp, path)
    kodiutil.log("Catálogo %s: %d títulos" % (name, len(rows)))
    return True


def load(name):
    """Filas de la lista (descargándola si hace falta) o None si no hay forma de tenerla."""
    if not refresh(name):
        return None
    try:
        with open(_path(name), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def refresh_all():
    for name in NAMES:
        refresh(name)


def known_with_links():
    """Claves «movie:123» / «tv:456» de todo lo que GitHub ya sabe que tiene enlaces."""
    out = set()
    for name in NAMES:
        try:
            with open(_path(name), "r", encoding="utf-8") as fh:
                for row in json.load(fh):
                    out.add("%s:%s" % (row.get("media_type"), row.get("id")))
        except (OSError, ValueError):
            pass
    return out
