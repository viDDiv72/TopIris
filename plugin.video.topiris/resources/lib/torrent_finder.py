# -*- coding: utf-8 -*-
"""Búsqueda de torrents en Torrentio y Peerflix (formato de addons Stremio).

Solo devuelve fuentes con peers (mínimo configurable, por defecto 1).
"""
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import kodiutil, net_guard

DEFAULT_TORRENTIO = "https://torrentio.strem.fun/providers=mejortorrent,wolfmax4k|language=spanish"
DEFAULT_PEERFLIX = "https://addon.peerflix.mov/language=es|qualityfilter=threed,vhs,screener,unknown|sort=seed-desc"
USER_AGENT = "Kodi Iris/1.0"

EXTRA_TRACKERS = (
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://open.demonii.com:1337/announce",
)

_PEERS = re.compile(r"\U0001F464\s*(\d+)")
_PEERS_TXT = re.compile(r"(?:seeders?|seeds?|peers?)\s*[:=]?\s*(\d+)", re.I)
_SIZE = re.compile(r"\U0001F4BE\s*([\d.,]+)\s*(TB|GB|MB|KB)", re.I)
_SIZE_TXT = re.compile(r"\b([\d.,]+)\s*(TB|GB|MB)\b", re.I)
_SITE = re.compile(r"(?:⚙️?|\U0001F310)\s*([^\n\U0001F464\U0001F4BE]+)")
_UNITS = {"KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3, "TB": 1024 ** 4}

QUALITY_ORDER = {"4K": 5, "1080p": 4, "720p": 3, "480p": 2, "SD": 1, "?": 0}
FIND_TIMEOUT = 12
FIND_ATTEMPTS = 2
SAVED_STORE = "saved_links.json"
SAVED_FOR = 7 * 86400   # los enlaces guardados de un título valen una semana
SAVED_TITLES = 100      # títulos guardados como mucho (los más antiguos se borran)
SAVED_PER_PROVIDER = 25


class Unreachable(Exception):
    """No se puede conectar con el servidor (por ejemplo, un corte de los días de partido)."""


def _clean_base(url):
    url = (url or "").strip().rstrip("/")
    if url.lower().endswith("/manifest.json"):
        url = url[: -len("/manifest.json")]
    return url


def providers():
    out = []
    if kodiutil.setting_bool("torrentio_on", True):
        out.append(("Torrentio", _clean_base(kodiutil.setting("torrentio_url", DEFAULT_TORRENTIO)) or DEFAULT_TORRENTIO))
    if kodiutil.setting_bool("peerflix_on", True):
        out.append(("Peerflix", _clean_base(kodiutil.setting("peerflix_url", DEFAULT_PEERFLIX)) or DEFAULT_PEERFLIX))
    return out


def _get_json(url, timeout=20):
    if not net_guard.reachable(url):
        raise Unreachable(url.split("/")[2])
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def allowed_qualities():
    """Calidades que el usuario quiere ver. Por debajo de 720p nunca se muestra nada."""
    out = set()
    if kodiutil.setting_bool("q_4k", True):
        out.add("4K")
    if kodiutil.setting_bool("q_1080", True):
        out.add("1080p")
    if kodiutil.setting_bool("q_720", True):
        out.add("720p")
    return out


def _quality(text):
    low = text.lower()
    if re.search(r"2160p?|\b4k\b|uhd", low):
        return "4K"
    if re.search(r"1080[pi]?|fullhd|full hd|\bfhd\b", low):
        return "1080p"
    if re.search(r"720p?\b|\bhdrip\b|\bmicrohd\b", low):
        return "720p"
    if re.search(r"480p|576p|360p|dvdrip|xvid|divx|\bsd\b|screener|\bcam\b|\bts\b|vhs|dvdscr", low):
        return "SD"
    return "?"


# 1.3.8: la resolución se mira primero en el nombre del archivo. Si no la dice y es una copia
# antigua (XviD, .avi, BDrip...), es baja calidad aunque el proveedor la llame «1080p».
_RES_IN_NAME = re.compile(r"2160p?|(?<![a-z0-9])4k\b|\buhd|1080[pi]?|full ?hd|\bfhd\b|720p?\b|microhd", re.I)
_OLD_COPY = re.compile(r"xvid|divx|\.avi\b|\bbd-?rip\b|\bbr-?rip\b|\bhd-?rip\b|dvd-?rip|\[blu-?ray\]|blu-?ray rip", re.I)
_LATINO = re.compile(r"\blatino\b|\blatam\b|\blat\b", re.I)
_CASTELLANO = re.compile(r"castellano|\bcast\b", re.I)


def _quality_of(name, title):
    if not _RES_IN_NAME.search(title) and _OLD_COPY.search(title):
        return "SD"
    return _quality(name + " " + title)


def is_latino(item):
    """True si el nombre dice que es latino (y no dice también castellano)."""
    text = "%s %s" % (item.get("title") or "", item.get("release") or "")
    return bool(_LATINO.search(text)) and not _CASTELLANO.search(text)


def _number(raw):
    raw = raw.replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return 0.0


def _size(text):
    m = _SIZE.search(text) or _SIZE_TXT.search(text)
    if not m:
        return 0
    return int(_number(m.group(1)) * _UNITS[m.group(2).upper()])


def _peers(stream, text):
    for key in ("seeders", "seed", "peers"):
        if stream.get(key) is not None:
            try:
                return int(stream[key])
            except (TypeError, ValueError):
                pass
    m = _PEERS.search(text) or _PEERS_TXT.search(text)
    return int(m.group(1)) if m else 0


def _release_name(stream, lines):
    hints = stream.get("behaviorHints") or {}
    if hints.get("filename"):
        return hints["filename"]
    for line in lines:
        if line and not _PEERS.search(line) and not _SIZE.search(line):
            return line.strip()
    return "Torrent"


def _parse(provider, stream):
    info_hash = (stream.get("infoHash") or "").lower()
    if not info_hash:
        m = re.search(r"btih:([a-fA-F0-9]{40})", stream.get("url") or "")
        info_hash = m.group(1).lower() if m else ""
    if not info_hash:
        return None
    title = stream.get("title") or stream.get("description") or ""
    name = stream.get("name") or ""
    lines = [l for l in title.split("\n") if l.strip()]
    full = name + "\n" + title
    site = _SITE.search(title)
    trackers = [s[len("tracker:"):] for s in (stream.get("sources") or []) if s.startswith("tracker:")]
    return {
        "provider": provider,
        "hash": info_hash,
        "file_index": stream.get("fileIdx"),
        "release": _release_name(stream, lines),
        "title": lines[0].strip() if lines else "",
        "quality": _quality_of(name, title),
        "peers": _peers(stream, full),
        "size": _size(full),
        "site": site.group(1).strip() if site else "",
        "trackers": trackers[:12],
    }


def _timed_out(exc):
    """True si conectó pero no contestó a tiempo (servicio lento, no cortado)."""
    if isinstance(exc, socket.timeout):
        return True
    return isinstance(exc, urllib.error.URLError) and isinstance(getattr(exc, "reason", None), socket.timeout)


def _cut(exc):
    """True solo si no se ha podido conectar con el servidor (corte de los días de partido).

    Si conecta pero tarda en contestar, el servicio va lento, no está cortado: se reintenta
    como siempre y no se deja de preguntarle (1.3.8)."""
    return isinstance(exc, Unreachable)


def _query(provider, base, kind, imdb_id, season, episode, bucket, errors, ok=None):
    if net_guard.is_down(provider):
        errors.append("%s no responde" % provider)
        return
    if kind == "tv":
        path = "/stream/series/%s:%d:%d.json" % (imdb_id, int(season), int(episode))
    else:
        path = "/stream/movie/%s.json" % imdb_id
    url = base + path
    # Dos intentos acotados mantienen cada hilo por debajo de los 30 s que espera
    # find(); antes podía seguir vivo hasta un minuto y acumularse al abrir más fichas.
    # Si va lento, un solo intento corto: se le sigue preguntando sin hacer esperar (1.3.13).
    slow = net_guard.is_slow(provider)
    attempts = 1 if slow else FIND_ATTEMPTS
    for attempt in range(1, attempts + 1):
        try:
            data = _get_json(url, timeout=net_guard.SLOW_WAIT if slow else FIND_TIMEOUT)
            if slow:
                net_guard.clear_slow(provider)
            items = [x for x in (_parse(provider, stream) for stream in data.get("streams") or []) if x]
            bucket.extend(items)
            if ok is not None:
                ok[provider] = items
            kodiutil.log("%s: %d streams" % (provider, len(data.get("streams") or [])))
            return
        except Exception as exc:
            kodiutil.log("%s intento %d falló: %s" % (provider, attempt, exc))
            busy = isinstance(exc, urllib.error.HTTPError) and exc.code == 429
            if _cut(exc):
                # No contesta: reintentar solo haría esperar otro tanto. Se deja 10 minutos.
                net_guard.mark_down(provider)
                errors.append("%s no responde" % provider)
                return
            if _timed_out(exc):
                # Conecta pero no contesta: esta ficha lo reintenta como siempre (1.3.8); las
                # siguientes, durante 10 minutos, le esperan poco y una sola vez.
                net_guard.mark_slow(provider)
            # Saturado («demasiadas peticiones»): un solo reintento corto, para no dejar la ficha esperando.
            if attempt == attempts:
                errors.append("%s %s" % (provider, "está saturado, prueba en un rato" if busy else "no responde"))
                return
            if busy:
                time.sleep(1.5)


def find(kind, imdb_id, season=None, episode=None, with_dead=False):
    """Devuelve (fuentes_con_peers, ocultas_sin_peers, errores).

    with_dead: añade al final los torrents sin peers, marcados con «dead». Solo sirven con
    AllDebrid, que puede tenerlos guardados aunque ya nadie los comparta."""
    if not imdb_id:
        return [], 0, ["El título no tiene ID de IMDb en TMDB"]
    bucket, errors, threads, ok = [], [], [], {}
    asked = providers()
    for provider, base in asked:
        t = threading.Thread(target=_query, args=(provider, base, kind, imdb_id, season, episode, bucket, errors, ok))
        t.daemon = True
        t.start()
        threads.append(t)
    for t in threads:
        t.join(30)
    errors = _use_saved(_saved_key(kind, imdb_id, season, episode), [p for p, _ in asked], dict(ok), bucket, list(errors))

    # Un mismo torrent (mismo infoHash) sale una sola vez, aunque venga de varios proveedores.
    # Se queda la entrada con más peers y se anotan los proveedores que lo tenían.
    by_hash = {}
    for item in bucket:
        current = by_hash.get(item["hash"])
        if current is None:
            item["providers"] = [item["provider"]]
            by_hash[item["hash"]] = item
            continue
        if item["provider"] not in current["providers"]:
            current["providers"].append(item["provider"])
        if item["peers"] > current["peers"]:
            seen_by = current["providers"]
            by_hash[item["hash"]] = item
            item["providers"] = seen_by
    unique = list(by_hash.values())

    minimum = max(1, kodiutil.setting_int("min_peers", 1))
    wanted = allowed_qualities()
    alive = drop_weak([x for x in unique if x["peers"] >= minimum and x["quality"] in wanted and not is_latino(x)])
    hidden = len(unique) - len(alive)

    # De cada proveedor y calidad solo quedan los que más peers tienen (por defecto 2).
    alive.sort(key=lambda x: x["peers"], reverse=True)
    alive = best_per_quality(alive, lambda x: x["provider"])
    alive.sort(key=lambda x: (QUALITY_ORDER.get(x["quality"], 0), x["peers"]), reverse=True)
    if with_dead:
        dead = [dict(x, dead=True) for x in unique
                if x["peers"] < minimum and x["quality"] in wanted and not is_latino(x)]
        dead.sort(key=lambda x: (QUALITY_ORDER.get(x["quality"], 0), x["size"]), reverse=True)
        dead = best_per_quality(dead, lambda x: x["provider"])
        hidden -= len(dead)
        alive += dead
    return alive, hidden, errors


def _saved_key(kind, imdb_id, season, episode):
    return "%s:%s:%s:%s" % (kind, imdb_id, season, episode)


def _use_saved(key, asked, ok, bucket, errors):
    """Guarda lo que han dado los proveedores que han contestado y, de los que no, añade
    los enlaces guardados la última vez (marcados con «saved»). Devuelve los errores."""
    try:
        store = kodiutil.read_json(SAVED_STORE, {})
        store = store if isinstance(store, dict) else {}
        now = time.time()
        entry = store.get(key) if isinstance(store.get(key), dict) else {}
        used = []
        for provider in asked:
            if provider in ok:
                continue
            old = entry.get(provider) or {}
            if old.get("items") and 0 <= now - float(old.get("ts") or 0) < SAVED_FOR:
                bucket.extend(dict(x, saved=True) for x in old["items"])
                used.append(provider)
        if ok:
            for provider, items in ok.items():
                keep = sorted(items, key=lambda x: x["peers"], reverse=True)[:SAVED_PER_PROVIDER]
                entry[provider] = {"ts": now, "items": [dict(x, trackers=x.get("trackers", [])[:5]) for x in keep]}
            entry["ts"] = now
            store[key] = entry
            fresh = [k for k, v in store.items() if isinstance(v, dict) and now - float(v.get("ts") or 0) < SAVED_FOR]
            fresh.sort(key=lambda k: store[k].get("ts") or 0, reverse=True)
            kodiutil.write_json(SAVED_STORE, {k: store[k] for k in fresh[:SAVED_TITLES]})
    except Exception as exc:  # los guardados son una ayuda: nunca deben romper la búsqueda
        kodiutil.log("Enlaces guardados: no se pudieron usar (%s)" % type(exc).__name__)
        return errors
    if used:
        kodiutil.log("Enlaces guardados de %s" % ", ".join(used))
    return [("%s no responde (enlaces guardados)" % e.split(" ", 1)[0]) if e.split(" ", 1)[0] in used else e
            for e in errors]


def per_quality():
    return max(1, kodiutil.setting_int("per_quality", 2))


WEAK_PEERS = 3  # con menos peers un torrent casi nunca arranca (Elementum tarda un minuto en rendirse)


def drop_weak(items):
    """Quita los torrents con menos de WEAK_PEERS peers si su misma fuente tiene alguno con más.

    Si una fuente solo tiene enlaces flojos, se quedan: mejor eso que nada. El orden no cambia."""
    strong = {x["provider"] for x in items if x["peers"] >= WEAK_PEERS}
    return [x for x in items if x["peers"] >= WEAK_PEERS or x["provider"] not in strong]


def best_per_quality(items, group):
    """Deja los primeros `per_quality()` de cada (grupo, calidad), respetando el orden recibido."""
    keep, counts, out = per_quality(), {}, []
    for item in items:
        key = (group(item), item.get("quality"))
        if counts.get(key, 0) < keep:
            counts[key] = counts.get(key, 0) + 1
            out.append(item)
    return out


# --------------------------------------------------------------- comprobación rápida
# Para filtrar listas grandes: pocas consultas a la vez y Peerflix solo si hace falta
# (Peerflix responde «429 Too Many Requests» si se le pregunta demasiado deprisa).
_LIMITS = {"Torrentio": threading.BoundedSemaphore(4), "Peerflix": threading.BoundedSemaphore(1)}
_MIN_GAP = {"Torrentio": 0.0, "Peerflix": 1.0}   # segundos entre consultas
_LAST = {}
_COOLDOWN = {}            # proveedor -> hora hasta la que no se le pregunta (tras un 429)
_BROKEN = {}              # proveedor saturado -> hora hasta la que no se le vuelve a preguntar
BROKEN_FOR = 600          # 10 minutos
_COOL_LOCK = threading.Lock()
PATIENT = set()           # catálogo de GitHub: proveedores a los que se espera lo que haga falta tras un 429


class RateLimited(Exception):
    pass


def _wait_cooldown(provider):
    while True:
        with _COOL_LOCK:
            wait = _COOLDOWN.get(provider, 0) - time.time()
        if wait <= 0:
            return
        time.sleep(min(wait, 1.0))


def _quick_streams(provider, base, kind, imdb_id, season, episode):
    if kind == "tv":
        path = "/stream/series/%s:%d:%d.json" % (imdb_id, int(season), int(episode))
    else:
        path = "/stream/movie/%s.json" % imdb_id
    patient = provider in PATIENT
    for attempt in range(1, 9 if patient else 4):
        if _BROKEN.get(provider, 0) > time.time() or net_guard.is_down(provider):
            raise RateLimited(provider)
        _wait_cooldown(provider)
        with _LIMITS.get(provider, threading.BoundedSemaphore(1)):
            with _COOL_LOCK:
                gap = _LAST.get(provider, 0) + _MIN_GAP.get(provider, 0) - time.time()
            if gap > 0:
                time.sleep(gap)
            with _COOL_LOCK:
                _LAST[provider] = time.time()
            slow = net_guard.is_slow(provider)
            try:
                data = _get_json(base + path, timeout=net_guard.SLOW_WAIT if slow else 12)
                if slow:
                    net_guard.clear_slow(provider)
                return [x for x in (_parse(provider, s) for s in data.get("streams") or []) if x]
            except urllib.error.HTTPError as exc:
                if exc.code != 429:
                    raise
            except Exception as exc:
                if _cut(exc):
                    net_guard.mark_down(provider)
                elif _timed_out(exc):
                    net_guard.mark_slow(provider)
                raise
        # 429: todos los hilos esperan un poco más cada vez antes de volver a preguntar
        wait = min(120.0, 5.0 * 2 ** (attempt - 1)) if patient else 3.0 * attempt
        with _COOL_LOCK:
            _COOLDOWN[provider] = max(_COOLDOWN.get(provider, 0), time.time() + wait)
        if patient:
            kodiutil.log("%s saturado: espera de %ds" % (provider, wait))
    if patient:
        raise RateLimited(provider)
    with _COOL_LOCK:
        first = _BROKEN.get(provider, 0) <= time.time()
        _BROKEN[provider] = time.time() + BROKEN_FOR
    if first:
        kodiutil.log("%s sigue saturado: no se le pregunta en %d minutos" % (provider, BROKEN_FOR // 60))
    raise RateLimited(provider)


def few_titles():
    """Para comprobar solo unos pocos títulos (la búsqueda): Peerflix sin pausas y de tres en tres.
    Cada pantalla de Iris es un proceso aparte, así que no afecta a las listas grandes."""
    _LIMITS["Peerflix"] = threading.BoundedSemaphore(3)
    _MIN_GAP["Peerflix"] = 0.0


def reset_limits():
    """Nueva ronda de comprobaciones: se vuelve a preguntar a los que ya cumplieron su descanso."""
    with _COOL_LOCK:
        now = time.time()
        for provider in [p for p, until in _BROKEN.items() if until <= now]:
            del _BROKEN[provider]


def has_links(kind, imdb_id, season=None, episode=None):
    """Devuelve (resultado, guardable).

    resultado: True / False, o None si Torrentio no respondió (no se sabe nada).
    guardable: False si algún proveedor no respondió y el «no» no es seguro."""
    if not imdb_id:
        return False, True
    minimum = max(1, kodiutil.setting_int("min_peers", 1))
    wanted = allowed_qualities()
    sure = True
    asked = 0
    for provider, base in sorted(providers(), key=lambda pb: pb[0] != "Torrentio"):
        try:
            items = _quick_streams(provider, base, kind, imdb_id, season, episode)
            asked += 1
        except Exception as exc:
            kodiutil.log("Comprobación %s: %s" % (provider, exc))
            sure = False
            continue
        if any(x["peers"] >= minimum and x["quality"] in wanted for x in items):
            return True, True
    if not asked:
        return None, False
    return False, sure


def last_aired(details):
    """(temporada, capítulo) del último capítulo emitido según TMDB, o None."""
    last = (details or {}).get("last_episode_to_air") or {}
    try:
        season, episode = int(last.get("season_number") or 0), int(last.get("episode_number") or 0)
    except (TypeError, ValueError):
        return None
    return (season, episode) if season > 0 and episode > 0 else None


def show_has_links(imdb_id, details_of):
    """Series: mira el 1x01 y, si no tiene, el último capítulo emitido y el primero de su temporada.

    Las primeras temporadas de series largas se quedan sin peers aunque las últimas tengan
    (Anatomía de Grey, Por trece razones), y el último capítulo puede no estar aún en castellano
    (Anatomía de Grey 23x06 no, 23x01 sí). details_of() da la ficha de TMDB; solo se pide si
    hace falta. Devuelve lo mismo que has_links()."""
    first, first_sure = has_links("tv", imdb_id, 1, 1)
    if first:
        return True, True
    try:
        last = last_aired(details_of())
    except Exception as exc:
        kodiutil.log("Último capítulo no disponible: %s" % exc)
        return first, False
    candidates = []
    for chapter in ((last, (last[0], 1)) if last else ()):
        if chapter != (1, 1) and chapter not in candidates:
            candidates.append(chapter)
    answers = [(first, first_sure)]
    for season, episode in candidates:
        ok, sure = has_links("tv", imdb_id, season, episode)
        if ok:
            return True, True
        answers.append((ok, sure))
    if all(ok is None for ok, _ in answers):
        return None, False
    return False, all(ok is not None and sure for ok, sure in answers)


def magnet(item):
    parts = ["magnet:?xt=urn:btih:%s" % item["hash"], "dn=%s" % urllib.parse.quote(item.get("release") or item["hash"])]
    trackers = list(item.get("trackers") or [])
    for tr in EXTRA_TRACKERS:
        if tr not in trackers:
            trackers.append(tr)
    for tr in trackers[:16]:
        parts.append("tr=%s" % urllib.parse.quote(tr, safe=""))
    return "&".join(parts)


def human_size(n):
    if not n:
        return "¿?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.2f %s" % (n, unit))
        n /= 1024.0
    return "¿?"
