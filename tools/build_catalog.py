#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Catálogo diario de Iris (lo ejecuta GitHub Actions cada día).

Recorre TMDB (películas, estrenos y series), comprueba en Torrentio y Peerflix qué
títulos tienen enlaces y deja tres listas listas para el add-on:

    movies.json    películas con enlaces (por popularidad)
    estrenos.json  películas con enlaces, por su última llegada a España (cine o plataformas)
    series.json    series con enlaces en el 1x01; primero las nuevas disponibles en España

Es incremental: state.json recuerda todo lo comprobado.
  - Un título con enlaces se recuerda siempre (no se vuelve a preguntar).
  - Uno sin enlaces se vuelve a mirar a los 7 días (al día siguiente si es un estreno).
  - Si un proveedor no respondió, no se apunta nada y se repite al día siguiente.

Uso:  python tools/build_catalog.py --dir cat [--movie-pages 250] [--minutes 300]
"""
import argparse
import datetime
import itertools
import json
import os
import queue as queue_mod
import shutil
import subprocess
import sys
import threading
import time
import types
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugin.video.topiris")
API = "https://api.themoviedb.org/3"
UA = {"User-Agent": "Iris-catalogo/1.0", "Accept": "application/json"}
FIELDS = ("id", "title", "name", "original_title", "original_name", "release_date", "first_air_date",
          "poster_path", "backdrop_path", "overview", "vote_average", "vote_count", "genre_ids", "popularity")
RECHECK_NO = 7 * 86400
RECHECK_NO_NEW = 20 * 3600
NEW_DAYS = 120
SPAIN_PAGES = 8      # páginas de estrenos en España (cines por un lado y plataformas por otro)
MAX_AGE = 730        # un estreno en España no puede ser de una película de hace más de 2 años (reposiciones)
MIN_PER_LIST = 800   # 4 páginas de 200 pósters en cada lista de Iris
PUSH_EVERY = 20 * 60


def _stub_kodi():
    """torrent_finder es código del add-on: aquí se le da un Kodi de mentira (ajustes por defecto)."""
    xbmc = types.ModuleType("xbmc")
    xbmc.LOGDEBUG, xbmc.LOGINFO, xbmc.LOGWARNING, xbmc.LOGERROR = 0, 1, 2, 3

    def log(msg, level=1):
        if "saturado" in msg:
            print("  " + msg, flush=True)
    xbmc.log = log

    class Addon(object):
        def __init__(self, *args):
            pass

        def getSetting(self, key):
            return ""

        def getAddonInfo(self, key):
            return ""
    xbmcaddon = types.ModuleType("xbmcaddon")
    xbmcaddon.Addon = Addon
    xbmcgui = types.ModuleType("xbmcgui")
    xbmcvfs = types.ModuleType("xbmcvfs")
    xbmcvfs.translatePath = lambda p: p
    for mod in (xbmc, xbmcaddon, xbmcgui, xbmcvfs):
        sys.modules[mod.__name__] = mod


_stub_kodi()
sys.path.insert(0, PLUGIN)
from resources.lib import torrent_finder  # noqa: E402
from resources.lib.keys import TMDB_KEY  # noqa: E402

# Cada hilo puede limitarse a un proveedor (1.3.10). Peerflix bloquea mucho a GitHub: si se
# le pregunta a la vez que a Torrentio, casi nunca contesta y el título se queda «sin saber»
# para siempre (unos 4.000 en diciembre de 2026, ~1 de cada 3 películas con enlaces solo
# en Peerflix). Ahora Torrentio va por la cola principal y lo que Torrentio no tiene pasa
# a una cola aparte, solo para Peerflix, que va despacio y espera cuando se satura.
_LANE = threading.local()
_ALL_PROVIDERS = torrent_finder.providers


def _lane_providers():
    only = getattr(_LANE, "only", None)
    return [p for p in _ALL_PROVIDERS() if only is None or p[0] == only]


torrent_finder.providers = _lane_providers
PEER_REST = 300   # si Peerflix sigue saturado, la cola lenta descansa 5 minutos y repite el título
PEER_TRIES = 3
# 26/12/2026: Torrentio deja de contestar a GitHub tras unos 3.000 títulos y Peerflix casi no
# contesta nunca; la ejecución se pasaba horas esperando y lo que Torrentio no tenía se le
# volvía a preguntar al día siguiente. Ahora:
#  - el «no» de Torrentio se apunta (TIO_NO) y, mientras valga, el título va directo a Peerflix;
#  - si un proveedor no contesta en un rato seguido, se deja de esperarle y se publica.
TIO_NO = "tno"
TIO_GIVEUP = 10 * 60
PEER_GIVEUP = 20 * 60


def tmdb(path, **params):
    query = {"api_key": TMDB_KEY, "language": "es-ES", "include_adult": "false"}
    query.update(params)
    url = "%s%s?%s" % (API, path, urllib.parse.urlencode(query))
    for attempt in range(1, 5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {}
            if attempt == 4:
                raise
            time.sleep(2 * attempt)
        except Exception:
            if attempt == 4:
                raise
            time.sleep(2 * attempt)
    return {}


def compact(row, kind):
    out = {k: row[k] for k in FIELDS if row.get(k) not in (None, "", [])}
    out["media_type"] = kind
    if isinstance(out.get("popularity"), float):
        out["popularity"] = round(out["popularity"], 2)
    return out


def discover(kind, params, pages):
    """Pide `pages` páginas de /discover a la vez. Devuelve filas en orden, sin repetidos."""
    def one(n):
        try:
            return tmdb("/discover/%s" % kind, page=n, **params).get("results") or []
        except Exception as exc:
            print("  TMDB página %d falló: %s" % (n, exc), flush=True)
            return []
    rows, seen = [], set()
    with ThreadPoolExecutor(max_workers=8) as pool:
        for found in pool.map(one, range(1, min(pages, 500) + 1)):
            for row in found:
                if row.get("id") in seen or not row.get("poster_path"):
                    continue
                seen.add(row["id"])
                rows.append(compact(row, kind))
    return rows


def days_ago(today, days):
    return (today - datetime.timedelta(days=days)).isoformat()


def spain_date(info, today):
    """Última llegada a España: la más reciente entre su estreno en cines y en plataformas.

    Sin fecha española en TMDB pero disponible en una plataforma de España (los originales de
    Netflix, Prime Video...), vale la mundial. Si nunca ha llegado a España, "".
    """
    dates = [d for group in (info.get("release_dates") or {}).get("results") or [] if group.get("iso_3166_1") == "ES"
             for d in group.get("release_dates") or []]
    arrivals = []
    for types in ((2, 3), (4,)):  # cines / plataformas: cuenta la primera vez en cada uno
        found = sorted(d["release_date"][:10] for d in dates if d.get("type") in types and d.get("release_date"))
        if found and found[0] <= today.isoformat():
            arrivals.append(found[0])
    if arrivals:
        return max(arrivals)
    providers = ((info.get("watch/providers") or {}).get("results") or {}).get("ES") or {}
    if not dates and providers.get("flatrate") and release_of(info) <= today.isoformat():
        return release_of(info)
    return ""


def movie_info(movie_id):
    """Fechas por país y plataformas de una película (None si TMDB falla)."""
    try:
        return tmdb("/movie/%s" % movie_id, append_to_response="release_dates,watch/providers")
    except Exception as exc:
        print("  TMDB película %s falló: %s" % (movie_id, exc), flush=True)
        return None


def series_info(series_id):
    """Ficha y plataformas por país de una serie (None si TMDB falla)."""
    try:
        return tmdb("/tv/%s" % series_id, append_to_response="watch/providers")
    except Exception as exc:
        print("  TMDB serie %s falló: %s" % (series_id, exc), flush=True)
        return None


def spain_series_date(info, today):
    """Estreno de una serie que ya está disponible por streaming en España.

    TMDB/JustWatch indica la disponibilidad actual por país, pero no la fecha en la
    que llegó al catálogo español. Por eso se usa su fecha de estreno únicamente
    después de confirmar que hoy está disponible en España, y nunca una fecha futura.
    """
    providers = ((info.get("watch/providers") or {}).get("results") or {}).get("ES") or {}
    available = any(providers.get(kind) for kind in ("flatrate", "free", "ads"))
    date = release_of(info)
    return date if available and date and date <= today.isoformat() else ""


def spain_releases(today):
    """Estrenos de los últimos meses en España, en cines y en plataformas."""
    rows, seen = [], set()
    for types in ("2|3", "4"):
        for row in discover("movie", {"region": "ES", "with_release_type": types, "sort_by": "popularity.desc",
                                      "release_date.gte": days_ago(today, NEW_DAYS),
                                      "release_date.lte": today.isoformat()}, SPAIN_PAGES):
            if row["id"] not in seen:
                seen.add(row["id"])
                rows.append(row)
    with ThreadPoolExecutor(max_workers=8) as pool:
        infos = list(pool.map(lambda row: movie_info(row["id"]), rows))
    out = []
    for row, info in zip(rows, infos):
        if not info or release_of(info) < days_ago(today, MAX_AGE):
            continue  # reposición de una película antigua
        # Con region=ES, /discover da la fecha española: en la ficha se deja la de la película.
        row["release_date"] = release_of(info)
        out.append((row, spain_date(info, today)))
    return out


def spain_series_releases(today):
    """Series nuevas que ya se pueden ver en plataformas de España."""
    rows = discover("tv", {"watch_region": "ES", "with_watch_monetization_types": "flatrate|free|ads",
                           "sort_by": "first_air_date.desc",
                           "first_air_date.gte": days_ago(today, NEW_DAYS),
                           "first_air_date.lte": today.isoformat()}, SPAIN_PAGES)
    return [(row, release_of(row)) for row in rows
            if release_of(row) and release_of(row) <= today.isoformat()]


def refresh_spain(state, today):
    """Pone al día la fecha de España de las películas recientes que ya tienen enlaces."""
    recent = [v for v in state.values() if v.get("ok") and (v.get("row") or {}).get("media_type") == "movie"
              and release_of(v["row"]) >= days_ago(today, MAX_AGE)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for entry, info in zip(recent, pool.map(lambda v: movie_info(v["row"]["id"]), recent)):
            if info:
                entry["es"] = spain_date(info, today)
    print("Fechas de España: %d películas revisadas" % len(recent), flush=True)


def refresh_spain_series(state, today):
    """Confirma que las series recientes guardadas siguen disponibles en España."""
    recent = [v for v in state.values() if v.get("ok") and (v.get("row") or {}).get("media_type") == "tv"
              and release_of(v["row"]) >= days_ago(today, MAX_AGE)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for entry, info in zip(recent, pool.map(lambda v: series_info(v["row"]["id"]), recent)):
            if info is None:
                continue  # si TMDB falla, se conserva la última comprobación válida
            date = spain_series_date(info, today)
            if date:
                entry["es"] = date
            else:
                entry.pop("es", None)
    print("Disponibilidad en España: %d series revisadas" % len(recent), flush=True)


def release_of(row):
    return row.get("release_date") or row.get("first_air_date") or ""


def is_new(row, today):
    date = release_of(row)
    try:
        return (today - datetime.date.fromisoformat(date)).days <= NEW_DAYS
    except ValueError:
        return False


def due(entry, row, now, today, fresh=False):
    if not entry or "ok" not in entry:
        return True
    if entry["ok"]:
        return False  # con enlaces: se recuerda siempre
    wait = RECHECK_NO_NEW if fresh or is_new(row, today) else RECHECK_NO
    return now - entry.get("ts", 0) > wait


def tio_no_fresh(entry, row, now, today, fresh=False):
    """True si Torrentio ya dijo que no hace poco: no se le vuelve a preguntar (va a Peerflix)."""
    when = (entry or {}).get(TIO_NO)
    if not when or not (entry or {}).get("imdb"):
        return False
    wait = RECHECK_NO_NEW if fresh or is_new(row, today) else RECHECK_NO
    return now - when <= wait


def check(kind, row, entry, deadline, only=None, stop=None):
    if time.time() > deadline or (stop is not None and stop.is_set()):
        return None
    _LANE.only = only
    imdb = (entry or {}).get("imdb") or ""
    if not imdb:
        ext = tmdb("/%s/%s/external_ids" % (kind, row["id"]))
        imdb = ext.get("imdb_id") or ""
    if not imdb:
        return {"imdb": "", "ok": False, "sure": True}
    if kind == "tv":
        ok, sure = torrent_finder.show_has_links(imdb, lambda: tmdb("/tv/%s" % row["id"]))
    else:
        ok, sure = torrent_finder.has_links("movie", imdb)
    return {"imdb": imdb, "ok": ok, "sure": sure}


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="carpeta del catálogo (se lee state.json y se escriben las listas)")
    ap.add_argument("--movie-pages", type=int, default=250)
    ap.add_argument("--estreno-pages", type=int, default=40)
    ap.add_argument("--series-pages", type=int, default=250)
    ap.add_argument("--minutes", type=float, default=300, help="tiempo máximo comprobando enlaces")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--gap", type=float, default=0.5, help="segundos entre consultas a Torrentio")
    ap.add_argument("--peer-gap", type=float, default=3.0, help="segundos entre consultas a Peerflix (cola lenta)")
    ap.add_argument("--push", action="store_true", help="publicar en la rama catalogo (también a medias)")
    args = ap.parse_args()

    os.makedirs(args.dir, exist_ok=True)
    state_path = os.path.join(args.dir, "state.json")
    try:
        with open(state_path, "r", encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {}
    started = time.time()
    deadline = started + args.minutes * 60
    today = datetime.date.today()
    print("Estado anterior: %d títulos (%d con enlaces)" % (len(state), sum(1 for v in state.values() if v.get("ok"))), flush=True)

    spain = spain_releases(today)
    spain_series = spain_series_releases(today)
    spain_dates = {"movie:%s" % row["id"]: date for row, date in spain}
    spain_dates.update({"tv:%s" % row["id"]: date for row, date in spain_series})
    plan = [
        ("estrenos", "movie", {"sort_by": "primary_release_date.desc",
                               "primary_release_date.lte": today.isoformat(),
                               "primary_release_date.gte": (today - datetime.timedelta(days=365)).isoformat(),
                               "vote_count.gte": 5}, args.estreno_pages),
        ("movies", "movie", {"sort_by": "popularity.desc", "vote_count.gte": 40}, args.movie_pages),
        ("series", "tv", {"sort_by": "popularity.desc", "vote_count.gte": 30}, args.series_pages),
    ]
    queues, seen = [], set()
    regional = [("estrenos en España", "movie", [row for row, _ in spain]),
                ("series disponibles en España", "tv", [row for row, _ in spain_series])]
    sources = regional + [(name, kind, None) for name, kind, _params, _pages in plan]
    plan_by_name = {name: (params, pages) for name, _kind, params, pages in plan}
    for name, kind, ready_rows in sources:
        params, pages = plan_by_name.get(name, (None, 0))
        rows = ready_rows if ready_rows is not None else discover(kind, params, pages)
        queue = []
        todo = 0
        for row in rows:
            key = "%s:%s" % (kind, row["id"])
            entry = state.get(key)
            if entry and entry.get("ok"):
                entry["row"] = row  # datos al día (popularidad, póster, sinopsis)
                if key in spain_dates:
                    entry["es"] = spain_dates[key]
            if key in seen:
                continue
            seen.add(key)
            if due(entry, row, started, today, fresh=key in spain_dates):
                queue.append((key, kind, row))
                todo += 1
        print("%s: %d títulos en TMDB, %d por comprobar" % (name, len(rows), todo), flush=True)
        queues.append(queue)
    refresh_spain(state, today)
    refresh_spain_series(state, today)

    # Se reparten por turnos (estreno, película, serie...) para que las tres listas crezcan a la vez.
    pending = [item for group in itertools.zip_longest(*queues) for item in group if item]

    torrent_finder.reset_limits()
    # Ritmo suave. Con Torrentio se espera lo que haga falta tras un 429. Peerflix va en su
    # propia cola, de uno en uno y despacio, y si se satura se espera en vez de rendirse.
    torrent_finder.PATIENT = {"Torrentio", "Peerflix"}
    torrent_finder._MIN_GAP.update({"Torrentio": args.gap, "Peerflix": args.peer_gap})
    count = {"done": 0, "found": 0, "unsure": 0, "skipped": 0, "peer_found": 0}
    last_push = [time.time()]
    lock = threading.Lock()
    peer_queue = queue_mod.Queue()
    main_done = threading.Event()

    def record(key, row, res):
        """Guarda la respuesta. Devuelve False si no se sabe (se repasa mañana)."""
        entry = state.get(key) or {}
        if res["imdb"]:
            entry["imdb"] = res["imdb"]
        if res["ok"] is None or (not res["ok"] and not res["sure"]):
            count["unsure"] += 1  # no se guarda el «no»: se repasa mañana
            if entry:
                state[key] = entry
            return False
        entry.update({"ok": bool(res["ok"]), "ts": int(time.time())})
        entry.pop(TIO_NO, None)  # ya hay respuesta completa
        if res["ok"]:
            entry["row"] = row
            if key in spain_dates:
                entry["es"] = spain_dates[key]
            count["found"] += 1
        else:
            entry.pop("row", None)
        state[key] = entry
        return True

    def maybe_push():
        if args.push and time.time() - last_push[0] > PUSH_EVERY:
            # Se publica a medias cada 20 min: las listas de Kodi crecen sin esperar al final.
            save(state_path, state)
            write_lists(state, args.dir, today, {"partial": True})
            publish(args.dir)
            last_push[0] = time.time()

    def peer_lane():
        """Cola lenta: solo Peerflix, para lo que Torrentio no tiene."""
        while True:
            if time.time() - last_ok["Peerflix"] > PEER_GIVEUP:
                print("  Peerflix no ha contestado en %d min: la cola lenta se deja para la próxima vez" % (PEER_GIVEUP // 60), flush=True)
                return
            try:
                key, kind, row = peer_queue.get(timeout=5)
            except queue_mod.Empty:
                if main_done.is_set() or time.time() > deadline:
                    return
                continue
            res = None
            for attempt in range(PEER_TRIES):
                if time.time() > deadline:
                    break
                try:
                    res = check(kind, row, state.get(key), deadline, only="Peerflix")
                except Exception as exc:
                    print("  %s (Peerflix): error %s" % (key, exc), flush=True)
                    res = None
                if res is not None and (res["ok"] or res["sure"]):
                    last_ok["Peerflix"] = time.time()
                    break
                if time.time() - last_ok["Peerflix"] > PEER_GIVEUP:
                    break
                if attempt + 1 < PEER_TRIES and time.time() + PEER_REST < deadline:
                    print("  Peerflix no contesta: la cola lenta descansa %d min" % (PEER_REST // 60), flush=True)
                    time.sleep(PEER_REST)
                    with lock:
                        torrent_finder.reset_limits()
            with lock:
                if res is None or not (res["ok"] or res["sure"]):
                    count["skipped"] += 1  # conserva el «no» de Torrentio: la próxima vez, directo a Peerflix
                elif record(key, row, res) and res["ok"]:
                    count["peer_found"] += 1
                maybe_push()

    # Lo que Torrentio ya dijo que no hace poco va directo a la cola de Peerflix.
    direct = [(key, kind, row) for key, kind, row in pending
              if tio_no_fresh(state.get(key), row, started, today, fresh=key in spain_dates)]
    direct_keys = {key for key, _kind, _row in direct}
    pending_tio = [item for item in pending if item[0] not in direct_keys]
    for item in direct:
        peer_queue.put(item)
    print("Para Torrentio: %d · directos a Peerflix (Torrentio ya dijo que no): %d" % (len(pending_tio), len(direct)), flush=True)
    last_ok = {"Torrentio": time.time(), "Peerflix": time.time()}
    tio_stop = threading.Event()

    lane = threading.Thread(target=peer_lane, name="Peerflix-lento", daemon=True)
    lane.start()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(check, kind, row, state.get(key), deadline, "Torrentio", tio_stop): (key, kind, row)
                   for key, kind, row in pending_tio}
        for fut in as_completed(futures):
            key, kind, row = futures[fut]
            try:
                res = fut.result()
            except Exception as exc:
                print("  %s: error %s" % (key, exc), flush=True)
                res = None
            with lock:
                if res is not None and (res["ok"] or res["sure"]):
                    last_ok["Torrentio"] = time.time()  # Torrentio ha contestado de verdad
                elif not tio_stop.is_set() and time.time() - last_ok["Torrentio"] > TIO_GIVEUP:
                    tio_stop.set()
                    print("  Torrentio no ha contestado en %d min: se deja para la próxima vez" % (TIO_GIVEUP // 60), flush=True)
                if res is None:
                    count["skipped"] += 1  # se acabó el tiempo (o falló TMDB): se hará mañana
                    continue
                torrent_finder.reset_limits()
                count["done"] += 1
                if res["imdb"] and not res["ok"] and res["sure"]:
                    # Torrentio no tiene nada: le toca a Peerflix, en su cola lenta.
                    entry = state.get(key) or {}
                    entry["imdb"] = res["imdb"]
                    entry[TIO_NO] = int(time.time())
                    state[key] = entry
                    peer_queue.put((key, kind, row))
                else:
                    record(key, row, res)
                if count["done"] % 200 == 0:
                    print("  %d/%d comprobados en Torrentio (%d nuevos con enlaces, %d sin respuesta, %d esperando a Peerflix) · %d min" % (
                        count["done"], len(pending_tio), count["found"], count["unsure"], peer_queue.qsize(),
                        (time.time() - started) // 60), flush=True)
                maybe_push()
    main_done.set()
    while lane.is_alive():
        lane.join(timeout=60)
        with lock:
            maybe_push()
            print("  Peerflix: quedan %d por mirar (%d nuevos con enlaces gracias a Peerflix) · %d min" % (
                peer_queue.qsize(), count["peer_found"], (time.time() - started) // 60), flush=True)
    left = peer_queue.qsize()
    done, found, unsure, skipped = count["done"], count["found"], count["unsure"], count["skipped"] + left

    save(state_path, state)
    info = write_lists(state, args.dir, today, {"checked_now": done, "new_with_links": found,
                                                "found_by_peerflix": count["peer_found"],
                                                "no_answer": unsure, "left_for_tomorrow": skipped})
    print("Listo: %s" % json.dumps(info, ensure_ascii=False), flush=True)
    for name in ("movies", "estrenos", "series"):
        if info[name] < MIN_PER_LIST:
            print("AVISO: %s tiene %d títulos (mínimo %d). Sube sus páginas de TMDB." % (name, info[name], MIN_PER_LIST), flush=True)
    if args.push:
        publish(args.dir)


def write_lists(state, folder, today, extra=None):
    rows_ok = [v["row"] for v in state.values() if v.get("ok") and v.get("row")]
    movies = sorted((r for r in rows_ok if r["media_type"] == "movie"), key=lambda r: -float(r.get("popularity") or 0))
    series = sorted((r for r in rows_ok if r["media_type"] == "tv"), key=lambda r: -float(r.get("popularity") or 0))
    # Estrenos: primero lo último que ha llegado a España (cine o plataformas) en el último año.
    # El mismo día, primero lo más popular («movies» ya viene por popularidad).
    spain = {v["row"]["id"]: v.get("es") or "" for v in state.values()
             if v.get("ok") and (v.get("row") or {}).get("media_type") == "movie"}
    estrenos = sorted((r for r in movies if spain[r["id"]] >= days_ago(today, 365)
                       and release_of(r) >= days_ago(today, MAX_AGE)),
                      key=lambda r: spain[r["id"]], reverse=True)
    if len(estrenos) < MIN_PER_LIST:
        # Se completa con las siguientes más recientes, sin mezclarlas con las de arriba.
        listed = {r["id"] for r in estrenos}
        rest = sorted((r for r in movies if r["id"] not in listed and release_of(r)
                       and release_of(r) <= today.isoformat()), key=release_of, reverse=True)
        estrenos += rest[:MIN_PER_LIST - len(estrenos)]
    # Series: las nuevas que ya están disponibles en España van delante, de más
    # reciente a más antigua. El resto conserva el orden por popularidad.
    series_spain = {v["row"]["id"]: v.get("es") or "" for v in state.values()
                    if v.get("ok") and (v.get("row") or {}).get("media_type") == "tv"}
    available = sorted((r for r in series if days_ago(today, 365) <= series_spain.get(r["id"], "")
                        <= today.isoformat()), key=lambda r: series_spain[r["id"]], reverse=True)
    available_ids = {r["id"] for r in available}
    series = available + [r for r in series if r["id"] not in available_ids]
    for name, rows in (("movies", movies), ("estrenos", estrenos), ("series", series)):
        save(os.path.join(folder, name + ".json"), rows)
    info = {"updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "movies": len(movies), "estrenos": len(estrenos), "series": len(series)}
    info.update(extra or {})
    save(os.path.join(folder, "info.json"), info)
    return info


def publish(folder):
    """Sube la carpeta a la rama «catalogo» (un solo commit; la rama no crece)."""
    token, repo = os.environ.get("GH_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("  (sin GH_TOKEN/GITHUB_REPOSITORY: no se publica)", flush=True)
        return
    env = dict(os.environ, GIT_AUTHOR_NAME="github-actions[bot]", GIT_COMMITTER_NAME="github-actions[bot]",
               GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com",
               GIT_COMMITTER_EMAIL="41898282+github-actions[bot]@users.noreply.github.com")
    remote = "https://x-access-token:%s@github.com/%s.git" % (token, repo)
    steps = (["git", "init", "-q", "-b", "catalogo"], ["git", "add", "-A"],
             ["git", "commit", "-q", "--allow-empty", "-m", "Catálogo %s" % datetime.date.today().isoformat()],
             ["git", "push", "-q", "-f", remote, "catalogo"])
    for cmd in steps:
        res = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, text=True)
        if res.returncode != 0:
            print("  publicar falló en %s: %s" % (cmd[1], (res.stderr or "").replace(token, "***")[:300]), flush=True)
            return
    shutil.rmtree(os.path.join(folder, ".git"), ignore_errors=True)
    print("  publicado en la rama catalogo", flush=True)

if __name__ == "__main__":
    main()
