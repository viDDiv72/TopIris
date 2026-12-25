# -*- coding: utf-8 -*-
"""¿Tiene enlaces este título? (Torrentio, Peerflix o Telegram)

Las listas solo muestran títulos con al menos un enlace válido (con peers y
calidad 4K/1080p/720p). El resultado se guarda unas horas para no repetir
las consultas cada vez que se abre una lista.
"""
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import catalog_tmdb as tmdb
from . import catalog, kodiutil, torrent_finder

STORE = "availability.json"
TTL_YES = 24 * 3600   # con enlaces: se vuelve a comprobar a las 24 h
TTL_NO = 8 * 3600     # sin enlaces: a las 8 h (pueden aparecer)
WORKERS = 12


def enabled():
    return kodiutil.setting_bool("only_with_links", True)


def _key(row):
    return "%s:%s" % (row.get("media_type"), row.get("id"))


def check(row):
    """(resultado, guardable). resultado True si hay al menos un enlace. Para series mira el 1x01
    y, si no tiene, el último capítulo emitido."""
    kind = row.get("media_type")
    try:
        full = tmdb.details(kind, row.get("id"))
    except tmdb.TmdbError:
        return None, False  # sin datos: no se decide (no se guarda)
    imdb = tmdb.imdb_of(full)
    # Solo Torrentio y Peerflix: buscar cientos de títulos en Telegram de golpe hace que
    # Telegram frene la cuenta (FLOOD_WAIT). Telegram se busca al entrar en cada título,
    # y si allí aparece, remember() lo apunta y el título ya sale en las listas.
    if kind == "tv":
        return torrent_finder.show_has_links(imdb, lambda: full)
    return torrent_finder.has_links(kind, imdb)


def filter_rows(rows, progress=None, found=0, target=0):
    """Devuelve solo las filas con enlaces, en el mismo orden.

    progress: DialogProgressBG opcional; found/target solo sirven para el texto."""
    if not enabled() or not rows:
        return rows
    store = kodiutil.read_json(STORE, {})
    github = catalog.known_with_links()  # lo que GitHub ya comprobó: no se pregunta otra vez
    now = time.time()
    verdict, pending = {}, []
    for row in rows:
        k = _key(row)
        hit = store.get(k)
        if k in github:
            verdict[k] = True
        elif hit and now - hit.get("ts", 0) < (TTL_YES if hit.get("ok") else TTL_NO):
            verdict[k] = hit["ok"]
        else:
            pending.append(row)
    if pending:
        known = sum(1 for v in verdict.values() if v)
        done, hits = 0, 0
        torrent_finder.reset_limits()
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = {pool.submit(check, row): row for row in pending}
            for fut in as_completed(futures):
                row = futures[fut]
                k = _key(row)
                try:
                    ok, sure = fut.result()
                except Exception as exc:
                    kodiutil.log("Disponibilidad: error %s" % exc)
                    ok, sure = None, False
                done += 1
                if ok is None:
                    verdict[k] = True  # sin respuesta: se muestra y se comprobará al entrar
                else:
                    verdict[k] = ok
                    if sure:
                        store[k] = {"ok": ok, "ts": now}
                    elif not ok:
                        # «No» con Peerflix saturado: se recuerda solo 1 hora y luego se repite.
                        store[k] = {"ok": False, "ts": now - TTL_NO + 3600}
                hits += 1 if verdict[k] else 0
                if progress and (done % 4 == 0 or done == len(pending)):
                    have = found + known + hits
                    pct = int(min(have, target) * 100 / target) if target else int(done * 100 / len(pending))
                    progress.update(pct, message="Títulos con enlaces: %d%s · comprobando %d/%d" % (
                        have, (" de %d" % target) if target else "", done, len(pending)))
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
