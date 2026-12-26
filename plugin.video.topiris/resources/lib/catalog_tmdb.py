# -*- coding: utf-8 -*-
"""Cliente de TMDB para Iris (catálogos, búsqueda y fichas en español)."""
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from . import kodiutil, net_guard

API_ROOT = "https://api.themoviedb.org/3"
POSTER = "https://image.tmdb.org/t/p/w500"
BACKDROP = "https://image.tmdb.org/t/p/w1280"
STILL = "https://image.tmdb.org/t/p/w300"
try:
    from .keys import TMDB_KEY as FALLBACK_KEY
except ImportError:  # copia sin claves (código fuente de GitHub)
    FALLBACK_KEY = ""
USER_AGENT = "Kodi Iris/1.0"
# El servicio los cambia (1.3.11): esperas cortas, reintentos y SHOULD_STOP, para que una
# pregunta a TMDB al acabar un capítulo no impida que Kodi pare Iris al actualizarlo.
TIMEOUT = 20
TRIES = 1
SHOULD_STOP = None


class TmdbError(Exception):
    pass


def _api_key():
    return kodiutil.setting("tmdb_key", FALLBACK_KEY).strip() or FALLBACK_KEY


def _cache_dir():
    path = os.path.join(kodiutil.profile_path(), "cache")
    if not os.path.isdir(path):
        os.makedirs(path)
    return path


def _cache_file(url):
    return os.path.join(_cache_dir(), hashlib.md5(url.encode("utf-8")).hexdigest() + ".json")


def _fetch(path, params=None, ttl=3600):
    query = {"api_key": _api_key(), "language": "es-ES", "include_adult": "false"}
    query.update(params or {})
    url = "%s%s?%s" % (API_ROOT, path, urllib.parse.urlencode(query))
    cache = _cache_file(url)
    cached = None
    if ttl:
        try:
            age = time.time() - os.path.getmtime(cache)
            with open(cache, "r", encoding="utf-8") as fh:
                cached = json.load(fh)
            if age < ttl:
                return cached
        except (OSError, ValueError):
            cached = None
    # Si TMDB no contesta, se usa la copia guardada sin esperar 20 s en cada consulta (1.3.8).
    if cached is not None and net_guard.is_down("TMDB"):
        return cached
    if not net_guard.reachable(url, wait=min(net_guard.PROBE_WAIT, TIMEOUT)):
        net_guard.mark_down("TMDB")
        if cached is not None:
            kodiutil.log("TMDB sin conexión; se usa la caché anterior")
            return cached
        raise TmdbError("No se pudo conectar con TMDB.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        data = _open_json(req)
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise TmdbError("La clave de TMDB no es válida. Revísala en Ajustes.")
        if exc.code == 404:
            raise TmdbError("TMDB no tiene ese título.")
        if cached is not None:
            kodiutil.log("TMDB respondió %d; se usa la caché anterior" % exc.code)
            return cached
        raise TmdbError("TMDB respondió con error %d." % exc.code)
    except Exception as exc:  # red caída, timeout, DNS...
        if cached is not None:
            kodiutil.log("TMDB sin conexión; se usa la caché anterior (%s)" % exc)
            return cached
        raise TmdbError("No se pudo conectar con TMDB (%s)." % exc)
    if ttl:
        try:
            kodiutil.write_json_path(cache, data)
        except OSError:
            pass
    return data


def _open_json(req):
    for attempt in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError:
            raise
        except Exception:
            if attempt >= TRIES or (SHOULD_STOP and SHOULD_STOP()):
                raise


def purge_cache(max_age=7 * 86400):
    folder = _cache_dir()
    now = time.time()
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(full) > max_age:
                os.remove(full)
        except OSError:
            pass


def clear_cache():
    folder = _cache_dir()
    for name in os.listdir(folder):
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass


LISTS = {
    "movie_popular": ("/movie/popular", "movie"),
    "movie_now": ("/movie/now_playing", "movie"),
    "movie_top": ("/movie/top_rated", "movie"),
    "movie_upcoming": ("/movie/upcoming", "movie"),
    "tv_popular": ("/tv/popular", "tv"),
    "tv_onair": ("/tv/on_the_air", "tv"),
    "tv_top": ("/tv/top_rated", "tv"),
    "trending": ("/trending/all/week", None),
    "trending_movie": ("/trending/movie/week", "movie"),
    "trending_tv": ("/trending/tv/week", "tv"),
}


def _tag(rows, kind):
    out = []
    for row in rows or []:
        media = kind or row.get("media_type")
        if media not in ("movie", "tv"):
            continue
        row["media_type"] = media
        out.append(row)
    return out


def listing(name, page=1):
    path, kind = LISTS[name]
    data = _fetch(path, {"page": page, "region": "ES"}, ttl=3 * 3600)
    return _tag(data.get("results"), kind), int(data.get("total_pages") or 1)


def genres(kind):
    data = _fetch("/genre/%s/list" % kind, ttl=7 * 86400)
    return data.get("genres") or []


def by_genre(kind, genre_id, page=1):
    data = _fetch("/discover/%s" % kind, {
        "with_genres": genre_id, "page": page, "sort_by": "popularity.desc",
        "vote_count.gte": 20,
    }, ttl=6 * 3600)
    return _tag(data.get("results"), kind), int(data.get("total_pages") or 1)


def search(kind, text, page=1):
    """Busca en TMDB juntando dos páginas de TMDB (40 resultados) por página de Kodi."""
    rows, total = [], 1
    first = (page - 1) * 2 + 1
    for tmdb_page in (first, first + 1):
        data = _fetch("/search/%s" % kind, {"query": text, "page": tmdb_page}, ttl=1800)
        total = int(data.get("total_pages") or 1)
        rows.extend(_tag(data.get("results"), kind))
        if tmdb_page >= total:
            break
    return rows, max(1, (total + 1) // 2)


def details(kind, tmdb_id):
    data = _fetch("/%s/%s" % (kind, tmdb_id), {"append_to_response": "external_ids,credits"}, ttl=12 * 3600)
    data["media_type"] = kind
    return data


def season(tmdb_id, number):
    return _fetch("/tv/%s/season/%s" % (tmdb_id, number), ttl=6 * 3600)


def find_by_imdb(imdb_id):
    data = _fetch("/find/%s" % imdb_id, {"external_source": "imdb_id"}, ttl=86400)
    for key, kind in (("movie_results", "movie"), ("tv_results", "tv")):
        if data.get(key):
            row = data[key][0]
            row["media_type"] = kind
            return row
    return None


def poster_url(path):
    return POSTER + path if path else ""


def backdrop_url(path):
    return BACKDROP + path if path else ""


def still_url(path):
    return STILL + path if path else ""


def title_of(row):
    return row.get("title") or row.get("name") or row.get("original_title") or row.get("original_name") or ""


def year_of(row):
    date = row.get("release_date") or row.get("first_air_date") or ""
    return int(date[:4]) if date[:4].isdigit() else 0


def imdb_of(row):
    return row.get("imdb_id") or (row.get("external_ids") or {}).get("imdb_id") or ""
