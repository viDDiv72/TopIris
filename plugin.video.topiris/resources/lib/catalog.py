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
from concurrent.futures import ThreadPoolExecutor

from . import kodiutil

BASE = "https://raw.githubusercontent.com/viDDiv72/TopIris/catalogo/"
NAMES = ("movies", "estrenos", "series")
TTL = 2 * 3600   # cada cuánto se mira si GitHub tiene una lista nueva
# El servicio pone aquí monitor.abortRequested y una espera corta: así, si Kodi para Iris
# (actualización) mientras baja las listas, se para a tiempo y Kodi no lo mata (1.3.11).
SHOULD_STOP = None
READ_TIMEOUT = 30
PIECE = 64 * 1024


class Stopped(Exception):
    pass


def _stop_now():
    return bool(SHOULD_STOP and SHOULD_STOP())


def _read_all(resp):
    parts = []
    while True:
        if _stop_now():
            raise Stopped("Kodi está parando Iris")
        piece = resp.read(PIECE)
        if not piece:
            return b"".join(parts)
        parts.append(piece)
_KNOWN_SIGNATURE = None
_KNOWN_LINKS = set()


def _path(name):
    return os.path.join(kodiutil.profile_path(), "catalog_%s.json" % name)


def _download(name):
    req = urllib.request.Request(BASE + name + ".json", headers={
        "User-Agent": "Kodi Iris/1.0", "Accept-Encoding": "gzip"})
    if _stop_now():
        raise Stopped("Kodi está parando Iris")
    with urllib.request.urlopen(req, timeout=READ_TIMEOUT) as resp:
        raw = _read_all(resp)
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
    return _fetch_and_save(name) or os.path.exists(path)


def _fetch_and_save(name):
    """Baja una lista y la guarda. Devuelve True solo si se bajó bien."""
    try:
        rows = _download(name)
    except Exception as exc:
        kodiutil.log("Catálogo %s: no se pudo descargar (%s)" % (name, exc))
        return False
    kodiutil.write_json_path(_path(name), rows)
    global _KNOWN_SIGNATURE
    _KNOWN_SIGNATURE = None
    kodiutil.log("Catálogo %s: %d títulos" % (name, len(rows)))
    return True


def load(name):
    """Filas guardadas, sin parar la interfaz para actualizar una caché ya existente.

    El servicio renueva las listas cada dos horas. La navegación solo descarga cuando
    aún no existe una copia válida; una copia antigua es preferible a bloquear Kodi
    hasta 30 segundos si GitHub está lento o no hay conexión.
    """
    try:
        with open(_path(name), "r", encoding="utf-8") as fh:
            rows = json.load(fh)
        if isinstance(rows, list):
            return rows
    except (OSError, ValueError):
        pass
    if not refresh(name, force=True):
        return None
    try:
        with open(_path(name), "r", encoding="utf-8") as fh:
            rows = json.load(fh)
        return rows if isinstance(rows, list) else None
    except (OSError, ValueError):
        return None


def refresh_all():
    # Son tres ficheros independientes del mismo servidor; en paralelo la espera
    # máxima es la de una descarga, no la suma de las tres.
    with ThreadPoolExecutor(max_workers=len(NAMES)) as pool:
        list(pool.map(refresh, NAMES))


CHECK_GAP = 60   # como mucho una consulta por minuto (volver al menú también lo abre)
RETRY_GAP = 600  # si GitHub no contesta, no se le vuelve a preguntar en 10 minutos


def sync():
    """Servicio: una sola pasada. Antes se bajaban las listas por viejas (refresh_all) y
    justo después otra vez por nuevas (check_updates): el doble de rato en que una
    actualización de Iris podía pillar al servicio a medias (1.3.11)."""
    result = _check(min(6, READ_TIMEOUT), force=True)
    if result is None:
        refresh_all()  # sin respuesta de info.json: se hace como antes
        return
    now = time.time()
    for name in NAMES:
        if _stop_now():
            return
        path = _path(name)
        if not os.path.exists(path):
            _fetch_and_save(name)
        else:
            try:
                os.utime(path, (now, now))  # GitHub no tiene nada más nuevo: la copia vale
            except OSError:
                pass


def check_updates(timeout=6):
    """Mira info.json (unos pocos bytes) y, si GitHub publicó listas nuevas, las baja.

    Se llama al abrir Iris: así las portadas nuevas salen en cuanto GitHub las
    publica, sin esperar a que caduque la copia del equipo."""
    return bool(_check(timeout))


def _check(timeout, force=False):
    """True si había listas nuevas y se han bajado, False si no hacía falta, None si no se pudo mirar."""
    info_path = os.path.join(kodiutil.profile_path(), "catalog_info.json")
    try:
        with open(info_path, "r", encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        saved = {}
    if time.time() < saved.get("retry", 0):
        return None
    if time.time() - saved.get("checked", 0) < CHECK_GAP and not force:
        return False
    try:
        req = urllib.request.Request(BASE + "info.json", headers={"User-Agent": "Kodi Iris/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            updated = json.loads(resp.read().decode("utf-8")).get("updated")
    except Exception as exc:
        kodiutil.log("Catálogo: no se pudo mirar si hay listas nuevas (%s)" % exc)
        # Sin esto, cada vuelta al menú volvía a esperar a GitHub (6 s) mientras no contestara.
        saved["retry"] = int(time.time()) + RETRY_GAP
        try:
            kodiutil.write_json_path(info_path, saved)
        except OSError:
            pass
        return None
    changed = bool(updated) and updated != saved.get("updated")
    if changed:
        with ThreadPoolExecutor(max_workers=len(NAMES)) as pool:
            ok = all(pool.map(_fetch_and_save, NAMES))
        if not ok:
            updated = saved.get("updated")  # se reintenta la próxima vez
            changed = None
        kodiutil.log("Catálogo: listas nuevas de GitHub (%s)" % updated)
    kodiutil.write_json_path(info_path, {"updated": updated, "checked": int(time.time())})
    return changed


def _catalog_signature():
    out = []
    for name in NAMES:
        try:
            stat = os.stat(_path(name))
            out.append((getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1000000000)), stat.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


def known_with_links():
    """Claves «movie:123» / «tv:456» de todo lo que GitHub ya sabe que tiene enlaces."""
    global _KNOWN_SIGNATURE, _KNOWN_LINKS
    signature = _catalog_signature()
    if signature == _KNOWN_SIGNATURE:
        return _KNOWN_LINKS
    out = set()
    for name in NAMES:
        try:
            with open(_path(name), "r", encoding="utf-8") as fh:
                for row in json.load(fh):
                    if isinstance(row, dict):
                        out.add("%s:%s" % (row.get("media_type"), row.get("id")))
        except (OSError, ValueError):
            pass
    _KNOWN_SIGNATURE, _KNOWN_LINKS = signature, out
    return _KNOWN_LINKS
