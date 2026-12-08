# -*- coding: utf-8 -*-
"""¿Tiene enlaces este título? (Torrentio, Peerflix o Telegram)

Las listas solo muestran títulos con al menos un enlace válido (con peers y
calidad 4K/1080p/720p). El resultado se guarda unas horas para no repetir
las consultas cada vez que se abre una lista.
"""
import time
from concurrent.futures import ThreadPoolExecutor

from . import catalog_tmdb as tmdb
from . import kodiutil, torrent_finder

STORE = "availability.json"
TTL_YES = 12 * 3600   # con enlaces: se vuelve a comprobar a las 12 h
TTL_NO = 4 * 3600     # sin enlaces: a las 4 h (pueden aparecer)
WORKERS = 8


def enabled():
    return kodiutil.setting_bool("only_with_links", True)


def _key(row):
    return "%s:%s" % (row.get("media_type"), row.get("id"))


def _telegram_has(row, kind):
    try:
        from .tg import remote
        if not kodiutil.setting_bool("tg_on", True) or not remote.is_ready():
            return False
        titles = [tmdb.title_of(row)]
        orig = row.get("original_title") or row.get("original_name")
        if orig and orig not in titles:
            titles.append(orig)
        if kind == "tv":
            return bool(remote.search(titles, None, 1, 1))
        return bool(remote.search(titles, tmdb.year_of(row)))
    except Exception as exc:
        kodiutil.log("Disponibilidad Telegram: %s" % exc)
        return False


def check(row):
    """True si hay al menos un enlace. Para series mira el 1x01."""
    kind = row.get("media_type")
    try:
        full = tmdb.details(kind, row.get("id"))
    except tmdb.TmdbError:
        return None  # sin datos: no se decide (no se guarda)
    imdb = tmdb.imdb_of(full)
    if imdb:
        if kind == "tv":
            alive, _, errors = torrent_finder.find("tv", imdb, 1, 1)
        else:
            alive, _, errors = torrent_finder.find("movie", imdb)
        if alive:
            return True
        if errors and len(errors) >= len(torrent_finder.providers()):
            return None  # los proveedores no responden: no se decide
    return _telegram_has(full, kind)


def filter_rows(rows, progress=None):
    """Devuelve solo las filas con enlaces, en el mismo orden."""
    if not enabled() or not rows:
        return rows
    store = kodiutil.read_json(STORE, {})
    now = time.time()
    verdict, pending = {}, []
    for row in rows:
        k = _key(row)
        hit = store.get(k)
        if hit and now - hit.get("ts", 0) < (TTL_YES if hit.get("ok") else TTL_NO):
            verdict[k] = hit["ok"]
        else:
            pending.append(row)
    if pending:
        if progress:
            progress.update(10, message="Comprobando enlaces de %d títulos..." % len(pending))
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            results = list(pool.map(check, pending))
        for row, ok in zip(pending, results):
            k = _key(row)
            if ok is None:
                verdict[k] = True  # sin respuesta: se muestra y se comprobará al entrar
                continue
            verdict[k] = ok
            store[k] = {"ok": ok, "ts": now}
        # Limpieza: fuera lo caducado hace mucho
        store = {k: v for k, v in store.items() if now - v.get("ts", 0) < 3 * 86400}
        kodiutil.write_json(STORE, store)
    kept = [r for r in rows if verdict.get(_key(r), True)]
    kodiutil.log("Disponibilidad: %d de %d títulos con enlaces (%d comprobados ahora)" % (len(kept), len(rows), len(pending)))
    return kept


def remember(kind, tmdb_id, ok):
    """Al entrar en un título se sabe seguro si tiene enlaces: se guarda."""
    store = kodiutil.read_json(STORE, {})
    store["%s:%s" % (kind, tmdb_id)] = {"ok": bool(ok), "ts": time.time()}
    kodiutil.write_json(STORE, store)
