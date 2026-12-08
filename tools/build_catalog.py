#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Catálogo diario de Iris (lo ejecuta GitHub Actions cada día).

Recorre TMDB (películas, estrenos y series), comprueba en Torrentio y Peerflix qué
títulos tienen enlaces y deja tres listas listas para el add-on:

    movies.json    películas con enlaces (por popularidad)
    estrenos.json  películas del último año con enlaces (las más nuevas primero)
    series.json    series con enlaces en el 1x01 (por popularidad)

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


def release_of(row):
    return row.get("release_date") or row.get("first_air_date") or ""


def is_new(row, today):
    date = release_of(row)
    try:
        return (today - datetime.date.fromisoformat(date)).days <= NEW_DAYS
    except ValueError:
        return False


def due(entry, row, now, today):
    if not entry or "ok" not in entry:
        return True
    if entry["ok"]:
        return False  # con enlaces: se recuerda siempre
    wait = RECHECK_NO_NEW if is_new(row, today) else RECHECK_NO
    return now - entry.get("ts", 0) > wait


def check(kind, row, entry, deadline):
    if time.time() > deadline:
        return None
    imdb = (entry or {}).get("imdb") or ""
    if not imdb:
        ext = tmdb("/%s/%s/external_ids" % (kind, row["id"]))
        imdb = ext.get("imdb_id") or ""
    if not imdb:
        return {"imdb": "", "ok": False, "sure": True}
    if kind == "tv":
        ok, sure = torrent_finder.has_links("tv", imdb, 1, 1)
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

    plan = [
        ("estrenos", "movie", {"sort_by": "primary_release_date.desc",
                               "primary_release_date.lte": today.isoformat(),
                               "primary_release_date.gte": (today - datetime.timedelta(days=365)).isoformat(),
                               "vote_count.gte": 5}, args.estreno_pages),
        ("movies", "movie", {"sort_by": "popularity.desc", "vote_count.gte": 40}, args.movie_pages),
        ("series", "tv", {"sort_by": "popularity.desc", "vote_count.gte": 30}, args.series_pages),
    ]
    queues, seen = [], set()
    for name, kind, params, pages in plan:
        rows = discover(kind, params, pages)
        queue = []
        todo = 0
        for row in rows:
            key = "%s:%s" % (kind, row["id"])
            entry = state.get(key)
            if entry and entry.get("ok"):
                entry["row"] = row  # datos al día (popularidad, póster, sinopsis)
            if key in seen:
                continue
            seen.add(key)
            if due(entry, row, started, today):
                queue.append((key, kind, row))
                todo += 1
        print("%s: %d títulos en TMDB, %d por comprobar" % (name, len(rows), todo), flush=True)
        queues.append(queue)

    # Se reparten por turnos (estreno, película, serie...) para que las tres listas crezcan a la vez.
    pending = [item for group in itertools.zip_longest(*queues) for item in group if item]

    torrent_finder.reset_limits()
    # Ritmo suave. Con Torrentio se espera lo que haga falta tras un 429; Peerflix bloquea
    # mucho a GitHub, así que si se satura descansa 10 min y esos títulos se repasan mañana.
    torrent_finder.PATIENT = {"Torrentio"}
    torrent_finder._MIN_GAP.update({"Torrentio": args.gap, "Peerflix": 1.5})
    done = found = unsure = skipped = 0
    last_push = time.time()
    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(check, kind, row, state.get(key), deadline): (key, kind, row) for key, kind, row in pending}
        for fut in as_completed(futures):
            key, kind, row = futures[fut]
            try:
                res = fut.result()
            except Exception as exc:
                print("  %s: error %s" % (key, exc), flush=True)
                res = None
            if res is None:
                skipped += 1  # se acabó el tiempo (o falló TMDB): se hará mañana
                continue
            with lock:
                torrent_finder.reset_limits()  # Peerflix vuelve tras su descanso
                done += 1
                entry = state.get(key) or {}
                if res["imdb"]:
                    entry["imdb"] = res["imdb"]
                if res["ok"] is None or (not res["ok"] and not res["sure"]):
                    unsure += 1  # no se guarda el «no»: se repasa mañana
                    if entry:
                        state[key] = entry
                else:
                    entry.update({"ok": bool(res["ok"]), "ts": int(time.time())})
                    if res["ok"]:
                        entry["row"] = row
                        found += 1
                    else:
                        entry.pop("row", None)
                    state[key] = entry
                if done % 200 == 0:
                    print("  %d/%d comprobados (%d nuevos con enlaces, %d sin respuesta) · %d min" % (
                        done, len(pending), found, unsure, (time.time() - started) // 60), flush=True)
                if args.push and time.time() - last_push > PUSH_EVERY:
                    # Se publica a medias cada 20 min: las listas de Kodi crecen sin esperar al final.
                    save(state_path, state)
                    write_lists(state, args.dir, today, {"partial": True})
                    publish(args.dir)
                    last_push = time.time()

    save(state_path, state)
    info = write_lists(state, args.dir, today, {"checked_now": done, "new_with_links": found,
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
    cutoff = (today - datetime.timedelta(days=365)).isoformat()
    released = sorted((r for r in movies if release_of(r) and release_of(r) <= today.isoformat()),
                      key=release_of, reverse=True)
    estrenos = [r for r in released if release_of(r) >= cutoff]
    if len(estrenos) < MIN_PER_LIST:
        # Pocos estrenos del último año: se completa con las siguientes más recientes.
        estrenos = released[:MIN_PER_LIST]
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
