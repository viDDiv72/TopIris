# -*- coding: utf-8 -*-
"""Pantallas y rutas de Iris."""
import os
import threading
import time
import urllib.parse

import xbmc
import xbmcgui
import xbmcplugin

from . import catalog, catalog_tmdb as tmdb
from . import alldebrid, elementum_link, episodes, kodi_favs, kodiutil, link_memory, list_guard, next_link, playback, resume, title_search, torrent_finder
from .catalog_tmdb import TmdbError

BASE = "plugin://%s/" % kodiutil.ADDON_ID
SEEN_MARK = ""  # la marca la pone Kodi (✓ de visto); el texto «(visto)» va al final
HISTORY_FILE = "search_history.json"


class Ctx(object):
    handle = -1
    params = {}
    path = ""  # ruta de esta carpeta, tal como la enseña Kodi
    count = 0  # filas entregadas a Kodi (ver list_guard)


def url(**kw):
    return BASE + "?" + urllib.parse.urlencode({k: v for k, v in kw.items() if v is not None})


def p(name, default=None):
    return Ctx.params.get(name, default)


def p_int(name, default=0):
    try:
        return int(Ctx.params.get(name, default))
    except (TypeError, ValueError):
        return default


# =============================================================== construcción de listas
def _add_item(target, li, folder):
    xbmcplugin.addDirectoryItem(Ctx.handle, target, li, folder)
    Ctx.count += 1


def add_dir(label, target, icon=None, folder=True, plot="", context=None):
    li = xbmcgui.ListItem(label)
    art = {"fanart": kodiutil.fanart()}
    if icon:
        art.update({"icon": icon, "thumb": icon, "poster": icon})
    li.setArt(art)
    if plot:
        _info(li, {"plot": plot, "title": label})
    if context:
        li.addContextMenuItems(context)
    _add_item(target, li, folder)


# Vistas fijas de Estuary (no se pueden cambiar desde Ajustes):
#   50 = Lista · 55 = Lista ampliada · 54 = Muro de información
VIEW_LIST, VIEW_BIG_LIST, VIEW_INFO_WALL, VIEW_ICON_WALL = 50, 55, 54, 52
CAT_TITLE = {"movies": "Películas", "estrenos": "Estrenos", "series": "Series"}


def finish(content="", cache=False, view=None, title=None):
    if title:
        xbmcplugin.setPluginCategory(Ctx.handle, title)  # texto de arriba a la izquierda
    if content:
        xbmcplugin.setContent(Ctx.handle, content)
    list_guard.remember(Ctx.count, Ctx.path)
    xbmcplugin.endOfDirectory(Ctx.handle, succeeded=True, cacheToDisc=cache)
    if view and xbmc.getSkinDir() == "skin.estuary":
        _set_view(view)


def _shown():
    """True cuando Kodi ya enseña esta carpeta y no está cargando."""
    here = urllib.parse.unquote(xbmc.getInfoLabel("Container.FolderPath"))
    busy = xbmc.getCondVisibility("Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)")
    return here == urllib.parse.unquote(Ctx.path) and not busy


def _set_view(view):
    """Pone la vista fija cuando la lista ya está en pantalla y comprueba que se ha puesto.

    Antes se ponía al instante: en aparatos lentos (Mibox) la orden llegaba a la pantalla
    anterior, sobre todo al volver atrás, y la lista salía en la vista que Kodi tuviera guardada.
    No cambia qué vista lleva cada pantalla, solo cuándo se pone."""
    for _ in range(50):  # hasta 5 s; si no llega, se pone igual que antes
        if _shown():
            break
        xbmc.sleep(100)
    for _ in range(3):
        xbmc.executebuiltin("Container.SetViewMode(%d)" % view)
        xbmc.sleep(250)
        if xbmc.getCondVisibility("Control.IsVisible(%d)" % view):
            return
    kodiutil.log("La vista %d no se pudo poner en %s" % (view, Ctx.path))


def fail_dir(msg):
    kodiutil.notify(msg, error=True, ms=5000)
    xbmcplugin.endOfDirectory(Ctx.handle, succeeded=False)


def _info(li, data):
    """Rellena la ficha de vídeo con InfoTagVideo (Kodi 20+) y cae a setInfo en versiones antiguas."""
    try:
        tag = li.getVideoInfoTag()
    except AttributeError:
        li.setInfo("video", {k: v for k, v in data.items() if k not in ("uniqueids", "cast")})
        return
    if data.get("title"):
        tag.setTitle(data["title"])
    if data.get("originaltitle"):
        tag.setOriginalTitle(data["originaltitle"])
    if data.get("plot"):
        tag.setPlot(data["plot"])
        tag.setPlotOutline(data["plot"][:240])
    if data.get("year"):
        tag.setYear(int(data["year"]))
    if data.get("premiered"):
        tag.setPremiered(data["premiered"])
    if data.get("rating"):
        tag.setRating(float(data["rating"]), int(data.get("votes") or 0), "tmdb", True)
    if data.get("genres"):
        tag.setGenres(data["genres"])
    if data.get("mediatype"):
        tag.setMediaType(data["mediatype"])
    if data.get("tvshowtitle"):
        tag.setTvShowTitle(data["tvshowtitle"])
    if data.get("season") is not None:
        tag.setSeason(int(data["season"]))
    if data.get("episode") is not None:
        tag.setEpisode(int(data["episode"]))
    if data.get("duration"):
        tag.setDuration(int(data["duration"]))
    if data.get("studio"):
        tag.setStudios(data["studio"])
    if data.get("uniqueids"):
        tag.setUniqueIDs(data["uniqueids"], "tmdb")
    progress = data.get("progress")
    if progress:
        if progress.get("watched"):
            tag.setPlaycount(1)
        elif resume.resumable(progress):
            tag.setResumePoint(progress["pos"], progress["total"])
    if data.get("cast"):
        try:
            tag.setCast([xbmc.Actor(c["name"], c.get("character", ""), i, c.get("thumb", "")) for i, c in enumerate(data["cast"])])
        except Exception:
            pass


_GENRES = {}


def _genre_names(kind):
    if kind not in _GENRES:
        try:
            _GENRES[kind] = {g["id"]: g["name"] for g in tmdb.genres(kind)}
        except Exception:
            _GENRES[kind] = {}
    return _GENRES[kind]


def _meta(row):
    kind = row.get("media_type")
    genre_names = [g.get("name") for g in row.get("genres") or [] if g.get("name")]
    if not genre_names and row.get("genre_ids"):
        names = _genre_names(kind)
        genre_names = [names[g] for g in row["genre_ids"] if g in names]
    cast = [{"name": c.get("name"), "character": c.get("character", ""), "thumb": tmdb.still_url(c.get("profile_path"))}
            for c in ((row.get("credits") or {}).get("cast") or [])[:12]]
    ids = {"tmdb": str(row.get("id"))}
    if tmdb.imdb_of(row):
        ids["imdb"] = tmdb.imdb_of(row)
    runtime = row.get("runtime") or (row.get("episode_run_time") or [0])[0] if (row.get("runtime") or row.get("episode_run_time")) else 0
    return {
        "title": tmdb.title_of(row),
        "originaltitle": row.get("original_title") or row.get("original_name") or "",
        "plot": row.get("overview") or "Sin sinopsis disponible en español.",
        "year": tmdb.year_of(row),
        "premiered": row.get("release_date") or row.get("first_air_date") or "",
        "rating": row.get("vote_average") or 0,
        "votes": row.get("vote_count") or 0,
        "genres": genre_names,
        "mediatype": "movie" if kind == "movie" else "tvshow",
        "uniqueids": ids,
        "cast": cast,
        "duration": int(runtime or 0) * 60,
    }


def _art(row):
    poster = tmdb.poster_url(row.get("poster_path"))
    back = tmdb.backdrop_url(row.get("backdrop_path")) or kodiutil.fanart()
    art = {"fanart": back}
    if poster:
        art.update({"poster": poster, "thumb": poster, "icon": poster})
    return art


def _progress_text(entry, seen="visto"):
    if resume.is_watched(entry):
        return "  [COLOR limegreen](%s)[/COLOR]" % seen
    if resume.resumable(entry):
        return "  [COLOR gold](a medias · %s)[/COLOR]" % resume.left_text(entry)
    return ""


def add_title(row, fav_paths):
    kind = row.get("media_type")
    title = tmdb.title_of(row)
    year = tmdb.year_of(row)
    label = "%s (%d)" % (title, year) if year else title
    target = url(action="movie" if kind == "movie" else "show", id=row.get("id"))
    meta = _meta(row)
    if kind == "movie":
        meta["progress"] = resume.get(resume.key_for("movie", row.get("id")))
        label += _progress_text(meta["progress"], "vista")
    else:
        last = resume.last_episode(row.get("id"))
        if last:
            label += "  [COLOR FF00BFFF]vas por el %dx%02d[/COLOR]" % last[:2]
    li = xbmcgui.ListItem(label)
    art = _art(row)
    li.setArt(art)
    _info(li, meta)
    li.addContextMenuItems([
        ("Sinopsis completa", "RunPlugin(%s)" % url(action="info", kind=kind, id=row.get("id"))),
    ])
    _add_item(target, li, True)


def add_titles(rows, page, total, next_target):
    favs = kodi_favs.known_paths()
    for row in rows:
        add_title(row, favs)
    if page < total:
        add_next(next_target)


# =============================================================== menús
def main_menu():
    try:
        from . import catalog
        catalog.check_updates()  # ¿GitHub tiene listas nuevas? (archivo pequeño, máx. 1 vez/min)
    except Exception as exc:
        kodiutil.log("Catálogo: %s" % exc)
    # Los Ajustes siguen a mano: pulsación larga (menú contextual) sobre cualquier opción.
    settings = [("Ajustes de Iris", "RunPlugin(%s)" % url(action="settings"))]
    add_dir("[B]Películas[/B]", url(action="catmenu", name="movies"), kodiutil.media("movies"),
            plot="Todas las películas con enlaces, de la más popular a la menos.", context=settings)
    add_dir("[B]Estrenos[/B]", url(action="cat", name="estrenos"), kodiutil.media("estrenos"),
            plot="Películas del último año con enlaces, las más nuevas primero.", context=settings)
    add_dir("[B]Series[/B]", url(action="catmenu", name="series"), kodiutil.media("series"),
            plot="Series con enlaces; primero las más nuevas disponibles en España.", context=settings)
    add_dir("[B]Buscar película o serie[/B]", url(action="search_menu"), kodiutil.media("search"),
            plot="Busca entre las películas y series con enlaces.", context=settings)
    finish(cache=False, view=VIEW_BIG_LIST)


# Si GitHub aún no tiene la lista (o no hay internet hacia GitHub) se hace como antes:
# se comprueba en el momento con TMDB + Torrentio/Peerflix.
CATALOG_FALLBACK = {"movies": "movie_popular", "estrenos": "movie_now", "series": "tv_popular"}


def show_catalog():
    from . import catalog
    name, page = p("name", "movies"), p_int("page", 1)
    content = "tvshows" if name == "series" else "movies"
    rows = catalog.load(name)
    if not rows:
        fallback = CATALOG_FALLBACK.get(name, "movie_popular")
        _list_titles(lambda n: tmdb.listing(fallback, n), page, lambda n: url(action="list", name=fallback, page=n))
        return finish(content, view=VIEW_LIST if name in ("movies", "series") else VIEW_BIG_LIST, title=CAT_TITLE.get(name))
    start = (page - 1) * PER_PAGE
    favs = kodi_favs.known_paths()
    pages = (len(rows) + PER_PAGE - 1) // PER_PAGE
    if page > 1:
        add_prev(url(action="cat", name=name, page=page - 1))
    for row in rows[start:start + PER_PAGE]:
        add_title(row, favs)
    if page < pages:
        add_next(url(action="cat", name=name, page=page + 1))
    # En la última página no hay «Siguiente»: todo sale de GitHub ya comprobado, Kodi no
    # se pone a comprobar títulos en el momento (eso era lo que lo dejaba «pensando»).
    finish(content, view=VIEW_LIST if name in ("movies", "series") else VIEW_BIG_LIST, title=CAT_TITLE.get(name))


def _row_year(row):
    d = row.get("release_date") or row.get("first_air_date") or ""
    return int(d[:4]) if len(d) >= 4 and d[:4].isdigit() else 0


def _kind_of(name):
    return "tv" if name == "series" else "movie"


def catalog_menu():
    """Películas o Series: primero elegir cómo ver la lista."""
    name = p("name", "movies")
    kind = "series" if name == "series" else "movies"
    add_dir("[B]Todas[/B]", url(action="cat", name=name), kodiutil.media(kind))
    add_dir("[B]Por año[/B]", url(action="byyear", name=name), kodiutil.media(kind + "_year"))
    add_dir("[B]Por género[/B]", url(action="bygenre", name=name), kodiutil.media(kind + "_genre"))
    finish(view=VIEW_BIG_LIST, title=CAT_TITLE.get(name))


def byyear_menu():
    name = p("name", "movies")
    years = {}
    for row in catalog.load(name) or []:
        y = _row_year(row)
        if y:
            years[y] = years.get(y, 0) + 1
    icon = kodiutil.media("series" if name == "series" else "movies")
    for y in sorted(years, reverse=True):
        add_dir("%d (%d)" % (y, years[y]), url(action="filt", name=name, by="year", val=y), icon)
    finish("files", view=VIEW_ICON_WALL, title="Por año")  # Muro de iconos (regla del usuario: solo Por año y Por género)


def _genre_icon(gid, kind="movie"):
    """Imagen propia del género (resources/media/genres/<id TMDB>.png); si no hay, la genérica.
    En series se mira antes genres/tv_<id>.png (p. ej. Misterio en series usa la de terror)."""
    candidates = (["tv_%d" % gid] if kind == "tv" else []) + ["%d" % gid]
    for name in candidates:
        own = kodiutil.media("genres/" + name)
        if os.path.exists(own):
            return own
    return kodiutil.media("genres")


def bygenre_menu():
    name = p("name", "movies")
    names = _genre_names(_kind_of(name))
    counts = {}
    for row in catalog.load(name) or []:
        for g in row.get("genre_ids") or []:
            if g in names:
                counts[g] = counts.get(g, 0) + 1
    for g in sorted(counts, key=lambda g: names[g]):
        add_dir("%s (%d)" % (names[g], counts[g]), url(action="filt", name=name, by="genre", val=g),
                _genre_icon(g, _kind_of(name)))
    finish("files", view=VIEW_ICON_WALL, title="Por género")  # Muro de iconos (regla del usuario: solo Por año y Por género)


def show_filtered():
    name, by, val, page = p("name", "movies"), p("by", ""), p("val", ""), p_int("page", 1)
    rows = catalog.load(name) or []
    if by == "year":
        sel = [r for r in rows if str(_row_year(r)) == val]
        value = val
    else:
        try:
            gid = int(val)
        except ValueError:
            gid = -1
        sel = [r for r in rows if gid in (r.get("genre_ids") or [])]
        value = _genre_names(_kind_of(name)).get(gid, "")
    title = "%s · %s" % (CAT_TITLE.get(name, "Películas"), value)
    pages = max(1, (len(sel) + PER_PAGE - 1) // PER_PAGE)
    start = (page - 1) * PER_PAGE
    base = dict(action="filt", name=name, by=by, val=val)
    favs = kodi_favs.known_paths()
    if page > 1:
        add_prev(url(page=page - 1, **base))
    for row in sel[start:start + PER_PAGE]:
        add_title(row, favs)
    if page < pages:
        add_next(url(page=page + 1, **base))
    finish("files", view=VIEW_BIG_LIST, title=title)  # dentro de año o género: lista ampliada


def _page_link(label, target, plot):
    """Página nueva en su propia ventana (como «ActivateWindow … return»): así el botón atrás vuelve a la página anterior y no salta fuera de Iris."""
    add_dir(label, url(action="go", to=target), kodiutil.media("vacio"), plot=plot)


def add_next(target):
    _page_link("[B][COLOR gold]Siguiente »[/COLOR][/B]", target, "Ir a la página siguiente con más títulos.")


def add_prev(target):
    """Flecha de vuelta: va justo antes de «Siguiente» y lleva a la página anterior."""
    _page_link("[B][COLOR gold]« Anterior[/COLOR][/B]", target, "Volver a la página anterior.")


def _with_hist(target, hist):
    return target + ("&" + urllib.parse.urlencode({"hist": ",".join(str(h) for h in hist)}) if hist else "")

def menu_movies():
    add_dir("Populares", url(action="list", name="movie_popular"), kodiutil.media("movies"))
    add_dir("En cartelera", url(action="list", name="movie_now"), kodiutil.media("movies"))
    add_dir("Próximos estrenos", url(action="list", name="movie_upcoming"), kodiutil.media("movies"))
    add_dir("Mejor valoradas", url(action="list", name="movie_top"), kodiutil.media("movies"))
    add_dir("Tendencias de la semana", url(action="list", name="trending_movie"), kodiutil.media("trending"))
    add_dir("Géneros", url(action="genres", kind="movie"), kodiutil.media("genres"))
    add_dir("Buscar película", url(action="new_search", kind="movie"), kodiutil.media("search"), folder=False)
    finish(view=VIEW_BIG_LIST)


def menu_tv():
    add_dir("Populares", url(action="list", name="tv_popular"), kodiutil.media("series"))
    add_dir("En emisión", url(action="list", name="tv_onair"), kodiutil.media("series"))
    add_dir("Mejor valoradas", url(action="list", name="tv_top"), kodiutil.media("series"))
    add_dir("Tendencias de la semana", url(action="list", name="trending_tv"), kodiutil.media("trending"))
    add_dir("Géneros", url(action="genres", kind="tv"), kodiutil.media("genres"))
    add_dir("Buscar serie", url(action="new_search", kind="tv"), kodiutil.media("search"), folder=False)
    finish(view=VIEW_BIG_LIST)


PER_PAGE = 200      # pósters por página de Iris (solo títulos con enlaces)
MAX_TMDB_PAGES = 30  # tope de páginas de TMDB que se miran para llenar una página
CHUNK = 5            # páginas de TMDB que se piden a la vez


def linked_rows(fetch, page, limit=500, progress=True):
    """Junta páginas de TMDB desde `page` hasta tener PER_PAGE títulos con enlaces.

    Devuelve (filas, última página de TMDB usada, total de páginas de TMDB)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import availability
    rows, seen, cur, total = [], set(), page - 1, None
    bg = None
    if progress:
        bg = xbmcgui.DialogProgressBG()
        bg.create(kodiutil.NAME, "Buscando títulos con enlaces...")
    try:
        while len(rows) < PER_PAGE and cur - page + 1 < MAX_TMDB_PAGES:
            last = min(cur + CHUNK, limit if total is None else min(total, limit), page + MAX_TMDB_PAGES - 1)
            numbers = list(range(cur + 1, last + 1))
            if not numbers:
                break
            with ThreadPoolExecutor(max_workers=CHUNK) as pool:
                results = list(pool.map(fetch, numbers))
            batch = []
            for found, pages in results:
                total = pages
                for row in found:
                    key = (row.get("media_type"), row.get("id"))
                    if key not in seen:
                        seen.add(key)
                        batch.append(row)
            cur = numbers[-1]
            rows.extend(availability.filter_rows(batch, bg, len(rows), PER_PAGE))
            if not availability.enabled() or cur >= min(total or 1, limit):
                break
    finally:
        if bg:
            bg.close()
    # No se recorta a 200: lo que sobra del último bloque se muestra (si no, se perdería).
    return rows, cur, min(total or 1, limit)


def _list_titles(fetch, page, next_url, limit=500, first_prev=None):
    """Las páginas en vivo no tienen número fijo (cada una junta varias de TMDB): en `hist` se
    apunta dónde empezó cada página anterior para que «Anterior» lleve justo a la de antes.
    first_prev: adónde vuelve «Anterior» desde la primera página (p. ej. la última de GitHub)."""
    rows, cur, total = linked_rows(fetch, page, limit)
    if not rows:
        add_dir("[I]No hay títulos con enlaces[/I]", url(action="noop"), kodiutil.media("info"), folder=False)
    favs = kodi_favs.known_paths()
    hist = [int(h) for h in (p("hist") or "").split(",") if h.isdigit()]
    if hist:
        add_prev(_with_hist(next_url(hist[-1]), hist[:-1]))
    elif first_prev:
        add_prev(first_prev)
    for row in rows:
        add_title(row, favs)
    if cur < total:
        add_next(_with_hist(next_url(cur + 1), hist + [page]))


def show_list():
    name, page, skip = p("name"), p_int("page", 1), p("skip")
    fetch = lambda n: tmdb.listing(name, n)  # noqa: E731
    if skip:
        # Continuación de una lista de GitHub: fuera lo que ya salió en ella.
        from . import catalog
        known = {"%s:%s" % (r.get("media_type"), r.get("id")) for r in (catalog.load(skip) or [])}

        def fetch(n):
            found, pages = tmdb.listing(name, n)
            return [r for r in found if "%s:%s" % (r.get("media_type"), r.get("id")) not in known], pages
    back = url(action="cat", name=skip, page=p_int("last", 1)) if skip else None
    _list_titles(fetch, page, lambda n: url(action="list", name=name, page=n, skip=skip, last=p("last")), first_prev=back)
    finish("movies" if name.startswith("movie") else "tvshows" if name.startswith("tv") else "movies", view=VIEW_BIG_LIST)


def show_genres():
    kind = p("kind")
    for g in tmdb.genres(kind):
        add_dir(g["name"], url(action="genre", kind=kind, gid=g["id"]), kodiutil.media("genres"))
    finish(view=VIEW_BIG_LIST)


def show_genre():
    kind, gid, page = p("kind"), p("gid"), p_int("page", 1)
    _list_titles(lambda n: tmdb.by_genre(kind, gid, n), page, lambda n: url(action="genre", kind=kind, gid=gid, page=n))
    finish("movies" if kind == "movie" else "tvshows", view=VIEW_BIG_LIST)


def continue_watching():
    if not resume.in_progress():
        add_dir("[I]No tienes nada a medias[/I]", url(action="noop"), kodiutil.media("history"), folder=False,
                plot="Cuando dejes una película o un episodio a medias, aparecerá aquí.")
    for row in resume.in_progress():
        pct = int(row["pos"] * 100 / row["total"])
        li = xbmcgui.ListItem("%s  [COLOR gold](%s · %d %%)[/COLOR]" % (row.get("title") or row["key"], resume.clock(row["pos"]), pct))
        art = {"fanart": row.get("fanart") or kodiutil.fanart()}
        if row.get("poster"):
            art.update({"poster": row["poster"], "thumb": row["poster"]})
        li.setArt(art)
        _info(li, {"title": row.get("title") or "", "plot": "Te quedaste en %s de %s." % (resume.clock(row["pos"]), resume.clock(row["total"])),
                   "progress": row})
        li.addContextMenuItems([("Quitar de Seguir viendo", "RunPlugin(%s)" % url(action="forget_progress", key=row["key"]))])
        _add_item(row.get("target") or url(action="noop"), li, True)
    finish("movies", cache=False, view=VIEW_BIG_LIST)


def _start_point(kind, tmdb_id, season, episode, title, art):
    """Deja el aviso para que el servicio siga siempre donde se quedó."""
    key = resume.key_for(kind, tmdb_id, season, episode)
    if season is not None:
        target = url(action="episode", id=tmdb_id, s=season, e=episode)
    else:
        target = url(action="movie", id=tmdb_id)
    resume.set_pending(key, resume.start_for(key), {"title": title, "poster": art.get("poster", ""), "fanart": art.get("fanart", ""), "target": target})


# =============================================================== búsqueda
def _history():
    return kodiutil.read_json(HISTORY_FILE, [])


def _remember(text):
    items = [h for h in _history() if h.lower() != text.lower()]
    items.insert(0, text)
    kodiutil.write_json(HISTORY_FILE, items[:20])


def search_menu():
    add_dir("[B][COLOR gold]Nueva búsqueda...[/COLOR][/B]", url(action="new_search"), kodiutil.media("search"), folder=False)
    for text in _history():
        add_dir(text, url(action="search_results", q=text), kodiutil.media("history"),
                context=[("Borrar del historial", "RunPlugin(%s)" % url(action="forget", q=text))])
    finish(cache=False, view=VIEW_BIG_LIST)


def new_search():
    kind = p("kind")
    last = (_history() or [""])[0]
    text = xbmcgui.Dialog().input("Buscar " + ("películas" if kind == "movie" else "series" if kind == "tv" else "películas y series"), last)
    text = (text or "").strip()
    if not text:
        return
    _remember(text)
    target = url(action="search", kind=kind, q=text) if kind else url(action="search_results", q=text)
    xbmc.executebuiltin("ActivateWindow(Videos,%s,return)" % target)


OUTSIDE_MAX = 12     # títulos de TMDB que se comprueban si la lista no tiene nada
OUTSIDE_EXTRA = 6    # ídem cuando la lista ya tiene resultados (solo los que llevan esas palabras)


def _catalog_rows():
    """Todos los títulos de las listas de GitHub, sin repetir."""
    seen, out = set(), []
    for name in catalog.NAMES:
        for row in catalog.load(name) or []:
            if isinstance(row, dict):
                key = (row.get("media_type"), row.get("id"))
                if key not in seen:
                    seen.add(key)
                    out.append(row)
    return out


def _outside(text, found, bg):
    """Títulos que no están en las listas de GitHub pero sí en TMDB, solo los que tienen enlaces."""
    from concurrent.futures import ThreadPoolExecutor
    from . import availability

    def ask(kind):
        try:
            return tmdb.search(kind, text)[0]
        except TmdbError as exc:
            kodiutil.log("Búsqueda en TMDB: %s" % exc)
            return []
    with ThreadPoolExecutor(max_workers=2) as pool:
        answers = list(pool.map(ask, ("movie", "tv")))
    have = {(r.get("media_type"), r.get("id")) for r in found}
    inside = catalog.known_with_links()
    listed, pending = [], []
    for rows in answers:
        new = [r for r in rows if (r.get("media_type"), r.get("id")) not in have]
        if found:  # ya hay resultados: solo se añade lo que de verdad lleva esas palabras
            new = [r for r in new if (r.get("vote_count") or 0) >= 20 and title_search.matches(r, text)]
        # TMDB conoce otros nombres («Una nueva esperanza»): lo que ya está en la lista no se comprueba.
        listed += [r for r in new if "%s:%s" % (r.get("media_type"), r.get("id")) in inside]
        pending += [r for r in new if r not in listed][:OUTSIDE_EXTRA if found else OUTSIDE_MAX]
    if pending:
        bg.update(50, message="Comprobando enlaces de más títulos...")
        torrent_finder.few_titles()
    return listed + availability.filter_rows(pending)


def _search(text):
    """Busca en las listas de GitHub, luego en TMDB y, si no hay nada, admite erratas."""
    bg = xbmcgui.DialogProgressBG()
    bg.create(kodiutil.NAME, "Buscando...")
    try:
        rows = _catalog_rows()
        found = title_search.find(rows, text)
        if not (found and title_search.is_title(found[0], text)):
            # Si ya está justo el título buscado, no se hace esperar mirando fuera.
            found += _outside(text, found, bg)
        return found or title_search.find_similar(rows, text)
    finally:
        bg.close()


def search_results():
    text = p("q", "")
    found = _search(text)
    movies = [r for r in found if r.get("media_type") == "movie"]
    shows = [r for r in found if r.get("media_type") == "tv"]
    if not movies and not shows:
        add_dir("No hay resultados para «%s»" % text, url(action="search_menu"), kodiutil.media("search"))
        return finish("files", cache=False, view=VIEW_BIG_LIST)
    if movies:
        add_dir("[B]Películas[/B] con «%s»" % text, url(action="search", kind="movie", q=text),
                kodiutil.media("movies"))
    if shows:
        add_dir("[B]Series[/B] con «%s»" % text, url(action="search", kind="tv", q=text),
                kodiutil.media("series"))
    finish("files", cache=False, view=VIEW_BIG_LIST)


def search_kind():
    kind, text, page = p("kind"), p("q", ""), p_int("page", 1)
    rows = [r for r in _search(text) if r.get("media_type") == kind]
    start = (page - 1) * PER_PAGE
    favs = kodi_favs.known_paths()
    if page > 1:
        add_prev(url(action="search", kind=kind, q=text, page=page - 1))
    for row in rows[start:start + PER_PAGE]:
        add_title(row, favs)
    if start + PER_PAGE < len(rows):
        add_next(url(action="search", kind=kind, q=text, page=page + 1))
    finish("movies" if kind == "movie" else "tvshows", view=VIEW_BIG_LIST)


# =============================================================== series
def _add_continue(show, art, meta):
    """Arriba de las temporadas: el capítulo a medias o, si se acabó, el siguiente ya estrenado."""
    last = resume.last_episode(show["id"])
    if not last:
        return
    if resume.resumable(last[2]):
        s, e, ep = last[0], last[1], episodes.info(show["id"], last[0], last[1])
    else:
        nxt = episodes.following(show, last[0], last[1])
        if not nxt or episodes.premiere(nxt[2]):
            return
        s, e, ep = nxt
    # Sin «▶»: la letra de Kodi no lo tiene y sale un cuadrado.
    label = "[B]» Continuar: %dx%02d[/B]" % (s, e)
    li = xbmcgui.ListItem(label)
    li.setArt(art)
    _info(li, {"title": label, "plot": ep.get("overview") or meta["plot"]})
    _add_item(url(action="episode", id=show["id"], s=s, e=e), li, True)


def show_seasons():
    show = tmdb.details("tv", p("id"))
    art = _art(show)
    meta = _meta(show)
    _add_continue(show, art, meta)
    store = resume._all()
    for s in show.get("seasons") or []:
        n = int(s.get("season_number") or 0)
        if n <= 0:
            continue
        count = int(s.get("episode_count") or 0)
        prefix = "tv:%s:%d:" % (show["id"], n)
        seen = sum(1 for k, v in store.items() if k.startswith(prefix) and resume.is_watched(v))
        label = "Temporada %d" % n + (" (%d episodios)" % count if count else "")
        if count and seen >= count:
            label = "%s%s  [COLOR limegreen]vista entera[/COLOR]" % (SEEN_MARK, label)
        elif seen:
            label += "  [COLOR limegreen]%d de %d vistos[/COLOR]" % (seen, count) if count else "  [COLOR limegreen]%d vistos[/COLOR]" % seen
        li = xbmcgui.ListItem(label)
        if count:
            # Kodi pinta con esto la marca de «vista» o los capítulos pendientes sobre el póster
            li.setProperty("TotalEpisodes", str(count))
            # Con «WatchedEpisodes» a 0, Kodi recorre todos los capítulos al abrir el menú
            # contextual (busca alguno a medias) y se abría una ficha de enlaces por cada uno.
            # «UnWatchedEpisodes» no se pone: añadía «Continuar viendo» a ese menú, que hace lo mismo.
            if seen:
                li.setProperty("WatchedEpisodes", str(min(seen, count)))
        sart = dict(art)
        if s.get("poster_path"):
            sart.update({"poster": tmdb.poster_url(s["poster_path"]), "thumb": tmdb.poster_url(s["poster_path"])})
        li.setArt(sart)
        _info(li, {"title": "Temporada %d" % n, "plot": s.get("overview") or meta["plot"], "season": n,
                   "tvshowtitle": meta["title"], "mediatype": "season", "year": meta["year"]})
        li.addContextMenuItems([(
            "Añadir temporada a Favoritos",
            "RunPlugin(%s)" % url(action="fav", title="%s · Temporada %d" % (meta["title"], n),
                                  target=url(action="season", id=show["id"], s=n, fav=1),
                                  thumb=sart.get("poster", "")),
        )])
        _add_item(url(action="season", id=show["id"], s=n), li, True)
    finish("seasons", view=VIEW_BIG_LIST, title="Series · %s" % tmdb.title_of(show))


def show_episodes():
    tmdb_id, n = p("id"), p_int("s", 1)
    show = tmdb.details("tv", tmdb_id)
    data = tmdb.season(tmdb_id, n)
    art = _art(show)
    for ep in data.get("episodes") or []:
        e = int(ep.get("episode_number") or 0)
        key = resume.key_for("tv", tmdb_id, n, e)
        progress = resume.get(key)
        label = "%dx%02d · %s" % (n, e, ep.get("name") or "Episodio %d" % e)
        seen_text = _progress_text(progress)
        # Si ya lo ha visto o lo tiene a medias, se puede ver, diga lo que diga la fecha.
        premiere = "" if seen_text else episodes.premiere(ep)
        label += seen_text
        if premiere:
            label = "[COLOR FFA0A0A0]%s  (se estrena el %s)[/COLOR]" % (label, premiere)
        li = xbmcgui.ListItem(label)
        extra = {"title": "%s %dx%02d" % (tmdb.title_of(show), n, e), "poster": art.get("poster", ""),
                 "fanart": art.get("fanart", ""), "target": url(action="episode", id=tmdb_id, s=n, e=e)}
        if premiere:
            pass  # aún no se puede ver: ni marcas ni enlaces
        elif resume.is_watched(progress):
            li.addContextMenuItems([("Marcar como no visto", "RunPlugin(%s)" % url(action="mark", key=key, w=0))])
        else:
            li.addContextMenuItems([("[COLOR limegreen]Marcar como visto[/COLOR]", "RunPlugin(%s)" % url(
                action="mark", key=key, w=1, title=extra["title"], poster=extra["poster"], fanart=extra["fanart"], target=extra["target"]))])
        eart = dict(art)
        if ep.get("still_path"):
            eart["thumb"] = tmdb.still_url(ep["still_path"])
        li.setArt(eart)
        _info(li, {"title": label, "plot": ep.get("overview") or "Sin sinopsis disponible.", "season": n, "episode": e,
                   "tvshowtitle": tmdb.title_of(show), "mediatype": "episode", "premiered": ep.get("air_date") or "",
                   "rating": ep.get("vote_average") or 0, "duration": int(ep.get("runtime") or 0) * 60,
                   "progress": progress})
        if premiere:
            _add_item(url(action="unaired", name="%dx%02d" % (n, e), date=premiere), li, False)
        else:
            _add_item(url(action="episode", id=tmdb_id, s=n, e=e), li, True)
    finish("episodes", view=VIEW_INFO_WALL, title="Series · %s" % tmdb.title_of(show))


# =============================================================== fuentes
def _telegram_lookup(row, season, episode, out):
    try:
        from .tg import remote
        if not kodiutil.setting_bool("tg_on", True) or not remote.is_ready():
            return
        titles = [tmdb.title_of(row)]
        orig = row.get("original_title") or row.get("original_name")
        if orig and orig not in titles:
            titles.append(orig)
        out.extend(remote.search(titles, tmdb.year_of(row) if season is None else None, season, episode))
    except Exception as exc:
        kodiutil.log("Telegram no disponible para esta búsqueda: %s" % exc)


TG_WAIT = 8        # segundos como mucho esperando a Telegram si ya hay torrents
TG_WAIT_ALONE = 90  # sin torrents, Telegram es lo único que puede haber: se le espera más


def gather(row, season=None, episode=None):
    """Busca torrents y Telegram a la vez. Devuelve (torrents, telegram, errores)."""
    kind = row["media_type"]
    started = time.time()
    tg_items = []
    tg_thread = threading.Thread(target=_telegram_lookup, args=(row, season, episode, tg_items))
    tg_thread.daemon = True
    tg_thread.start()
    torrents, hidden, errors = torrent_finder.find(
        kind, tmdb.imdb_of(row), season, episode, with_dead=alldebrid.connected())
    dead = [x for x in torrents if x.get("dead")]
    if dead:
        cached = alldebrid.keep_cached(dead, season, episode, torrent_finder.magnet)
        hidden += len(dead) - len(cached)
        torrents = [x for x in torrents if not x.get("dead")] + cached
    # Telegram suele contestar en menos de un segundo, pero una búsqueda nueva puede tardar
    # 10-25 s: con torrents ya listos no se hace esperar más de TG_WAIT desde el principio.
    alive = any(not x.get("dead") for x in torrents)
    tg_thread.join(max(1.0, started + TG_WAIT - time.time()) if alive else TG_WAIT_ALONE)
    if tg_thread.is_alive():
        kodiutil.log("Telegram tarda: la lista sale sin esperarle")
        errors = list(errors) + ["Telegram tarda: vuelve a abrir el título para ver sus enlaces"]
    # Telegram viene ordenado por parecido con el título y tamaño: quedan los mejores de cada calidad.
    tg_items = torrent_finder.best_per_quality(list(tg_items), lambda x: "Telegram")
    dead = sum(1 for x in torrents if x.get("dead"))
    kodiutil.log("Fuentes: %d torrents con peers, %d sin peers para AllDebrid, %d ocultos, %d Telegram" % (
        len(torrents) - dead, dead, hidden, len(tg_items)))
    return torrents, tg_items, errors


def _torrent_label(item):
    color = "gold" if item["provider"] == "Torrentio" else "lightgreen"
    rel = item.get("release") or ""
    rel = rel if len(rel) <= 70 else rel[:67] + "..."
    peers = "[COLOR gray]sin peers · AllDebrid[/COLOR]" if item.get("dead") else "%d peers" % item["peers"]
    if item.get("saved"):
        peers += " · [COLOR gray]guardado[/COLOR]"
    return "[COLOR %s][%s][/COLOR] [B]%s[/B] · %s · %s — %s" % (
        color, item["provider"], item["quality"], peers, torrent_finder.human_size(item["size"]), rel)


def _tg_label(item):
    name = item.get("name") or "vídeo"
    name = name if len(name) <= 70 else name[:67] + "..."
    return "[COLOR deepskyblue][Telegram][/COLOR] [B]%s[/B] · %s — %s" % (item["quality"], torrent_finder.human_size(item["size"]), name)


def _facts(meta, season=None, episode=None, ep_name=""):
    lines = []
    if season is not None:
        lines.append("[B]Episodio %dx%02d[/B]" % (season, episode) + ("\n" + ep_name if ep_name else ""))
    if meta["year"]:
        lines.append("[B]Año:[/B] %d" % meta["year"])
    if meta["genres"]:
        lines.append("[B]Género:[/B] " + ", ".join(meta["genres"][:3]))
    if meta["rating"]:
        lines.append("[B]Valoración:[/B] %.1f / 10" % meta["rating"])
    if meta["duration"] and season is None:
        lines.append("[B]Duración:[/B] %d min" % (meta["duration"] // 60))
    if meta["cast"]:
        lines.append("[B]Reparto:[/B] " + ", ".join(c["name"] for c in meta["cast"][:4]))
    return "\n\n".join(lines)


FAILED_MARK = "[COLOR red]No arrancó[/COLOR] · "
SOURCE_ORDER = {"Torrentio": 0, "Peerflix": 1, "Telegram": 2}


def _ordered_choices(tg_items, torrents):
    """Primero Torrentio, luego Peerflix y al final Telegram; dentro de cada uno, de más calidad a menos y por peers.

    Los torrents sin peers (solo sirven con AllDebrid) van detrás de todo lo demás."""
    choices = [("tg", x) for x in tg_items] + [("torrent", x) for x in torrents]

    def key(choice):
        t, item = choice
        source = "Telegram" if t == "tg" else item["provider"]
        return (bool(item.get("dead")), SOURCE_ORDER.get(source, 9), -torrent_finder.QUALITY_ORDER.get(item.get("quality"), 0),
                -int(item.get("peers") or 0))
    return sorted(choices, key=key)  # sorted es estable: Telegram mantiene su orden


def sources_screen(kind, tmdb_id, season=None, episode=None):
    """Ficha propia: enlaces a la izquierda, póster y sinopsis a la derecha."""
    from . import availability, sources_window
    # La ficha es una ventana propia: la lista de Kodi se queda donde estaba.
    xbmcplugin.endOfDirectory(Ctx.handle, succeeded=False)
    try:
        row = tmdb.details(kind, tmdb_id)
    except TmdbError as exc:
        return kodiutil.notify(str(exc), error=True, ms=5000)
    art = _art(row)
    meta = _meta(row)
    title = meta["title"]
    ep_name = ""
    if season is not None:
        try:
            for ep in tmdb.season(tmdb_id, season).get("episodes") or []:
                if int(ep.get("episode_number") or 0) == episode:
                    ep_name = ep.get("name") or ""
                    if ep.get("overview"):
                        meta["plot"] = ep["overview"]
        except TmdbError:
            pass

    torrents, tg_items, errors, failed = _find_links(row, season, episode, "Buscando enlaces de %s..." % title)

    # Los que no tienen peers no cuentan: hasta probarlos no se sabe si AllDebrid los tiene.
    has = bool(tg_items) or any(not x.get("dead") for x in torrents)
    # Un «sí» de cualquier capítulo vale; un «no» solo cuenta en el 1x01 (o en una película).
    if season is None or (season == 1 and episode == 1) or has:
        if torrents or tg_items or not errors:
            availability.remember(kind, tmdb_id, has)
    if not torrents and not tg_items:
        msg = "No hay enlaces para «%s»" % title
        if errors:
            msg += " (" + ", ".join(errors) + ")"
        return kodiutil.notify(msg, ms=5000)
    if errors:
        kodiutil.notify(", ".join(errors), ms=4000)

    heading = "%s (%d)" % (title, meta["year"]) if meta["year"] else title
    if season is not None:
        heading = "%s · %dx%02d" % (title, season, episode)
    choices = _ordered_choices(tg_items, torrents)

    def _n(count, one, many):
        return "%d %s" % (count, one if count == 1 else many)

    parts = []
    if tg_items:
        parts.append("%d de Telegram" % len(tg_items))
    for name in ("Torrentio", "Peerflix"):
        count = sum(1 for x in torrents if x["provider"] == name)
        if count:
            parts.append("%d de %s" % (count, name))
    props = {
        "heading": "[B]%s[/B]" % heading,
        "count": "%s · %s" % (_n(len(choices), "enlace", "enlaces"), " · ".join(parts)),
        "poster": art.get("poster", ""),
        "fanart": art.get("fanart", ""),
        "plot": meta["plot"],
        "facts": _facts(meta, season, episode, ep_name),
    }
    if kind == "tv" and season is not None:
        # Desde un episodio se guarda la temporada, no la serie completa.
        fav_target = url(action="season", id=tmdb_id, s=season, fav=1)
        fav_title = "%s · Temporada %d" % (title, season)
    else:
        fav_target = url(action="movie" if kind == "movie" else "show", id=tmdb_id, fav=1)
        fav_title = "%s (%d)" % (title, meta["year"]) if meta["year"] else title

    def add_fav():
        # La pulsación larga ya no añade directamente: primero se pregunta.
        if xbmcgui.Dialog().contextmenu(["Añadir a Favoritos de Kodi"]) == 0:
            kodi_favs.add(fav_title, fav_target, art.get("poster", ""))

    def ask(labels, start):
        return sources_window.choose([(text, "") for text in labels], props, context=add_fav, start=start)

    _choose_until_it_plays(choices, failed, ask, kind, tmdb_id, season, episode, heading)


def _find_links(row, season, episode, message):
    """Enlaces de un título y los que ya fallaron: (torrents, telegram, errores, fallidos).

    Se recuerdan unos minutos: si un enlace no va, la lista vuelve a salir al momento."""
    key = resume.key_for(row["media_type"], row["id"], season, episode)
    saved = link_memory.load(key, alldebrid.connected())
    if saved:
        kodiutil.log("Fuentes: lista recordada")
        return saved["torrents"], saved["telegram"], [], set(saved["failed"])
    bg = xbmcgui.DialogProgressBG()
    bg.create(kodiutil.NAME, message)
    try:
        torrents, tg_items, errors = gather(row, season, episode)
    finally:
        bg.close()
    if (torrents or tg_items) and not errors:
        link_memory.save(key, alldebrid.connected(), torrents, tg_items)
    return torrents, tg_items, errors, set()


def _choose_until_it_plays(choices, failed, ask, kind, tmdb_id, season, episode, label=None, first=-1):
    """Enseña los enlaces y reproduce el elegido. Si no arranca, vuelve a la misma lista con ese
    enlace marcado y el cursor en el siguiente; si lo cancela el usuario, sin marca y en el mismo.
    El orden no cambia nunca. `first` es el enlace que se reproduce sin preguntar (siguiente capítulo)."""
    key = resume.key_for(kind, tmdb_id, season, episode)
    start = 0
    while True:
        bad = [link_memory.link_id(t, item) in failed for t, item in choices]
        if start == 0 and bad[0] and not all(bad):
            start = bad.index(False)
        labels = [(FAILED_MARK if bad[i] else "") + (_tg_label(item) if t == "tg" else _torrent_label(item))
                  for i, (t, item) in enumerate(choices)]
        idx, first = first if first >= 0 else ask(labels, start), -1
        if idx < 0:
            return
        t, item = choices[idx]
        next_link.remember(t, item)
        window = xbmcgui.getCurrentWindowId()
        watcher = playback.Watcher()
        if t == "tg":
            sent = _play_tg_item(item, kind, tmdb_id, season, episode)
        else:
            sent = _play_magnet(torrent_finder.magnet(item), kind, tmdb_id, season, episode, label,
                                item.get("release") or "", bool(item.get("dead")), watcher.token,
                                item.get("file_index"))
        if sent and watcher.wait():
            return
        resume.take_pending()
        if t != "tg":
            elementum_link.stop_download(torrent_finder.magnet(item))
        if watcher.cancelled:
            kodiutil.log("Enlace cancelado por el usuario: vuelvo a la lista")
        else:
            kodiutil.log("El enlace no ha arrancado: vuelvo a la lista")
            failed.add(link_memory.link_id(t, item))
            link_memory.add_failed(key, link_memory.link_id(t, item))
        if not playback.back_to(window, watcher.failed):
            return  # el usuario ya se ha ido a otra pantalla: no se le interrumpe
        start = idx if watcher.cancelled or idx + 1 == len(choices) else idx + 1


# =============================================================== reproducción
def _play_item(kind, tmdb_id, season, episode, label=None):
    try:
        row = tmdb.details(kind, tmdb_id)
    except TmdbError:
        row = {"media_type": kind, "id": tmdb_id}
    meta = _meta(row)
    art = _art(row)
    name = meta["title"] or label or ""
    if season is not None:
        name = "%s %dx%02d" % (meta["title"], season, episode)
        meta.update({"tvshowtitle": meta["title"], "season": season, "episode": episode, "mediatype": "episode"})
    li = xbmcgui.ListItem(label or name)
    li.setArt(art)
    _info(li, meta)
    return li, art, name


def _opt_int(name):
    v = p(name)
    return int(v) if v not in (None, "", "None") else None


def play_torrent():
    _play_magnet(p("magnet"), p("kind"), p("id"), _opt_int("s"), _opt_int("e"), p("title"), p("file", ""), bool(p("dead")))


def _play_magnet(magnet, kind, tmdb_id, season, episode, label=None, filename="", dead=False, token=None, file_index=None):
    """Reproduce con AllDebrid si está vinculado y ya tiene el torrent; si no, con Elementum.

    Devuelve False si no se ha podido ni intentar."""
    direct = _from_alldebrid(magnet, season, episode, filename, dead)
    if dead and not direct:
        return False  # sin peers, Elementum no puede con él (ya se ha avisado)
    li, art, name = _play_item(kind, tmdb_id, season, episode, label)
    _start_point(kind, tmdb_id, season, episode, name, art)
    if not direct:
        return elementum_link.play(magnet, kind, tmdb_id, li, season, episode, token, file_index)
    li.setPath(direct)
    li.setContentLookup(False)
    li.setProperty("IsPlayable", "true")
    # El servicio reconoce así el vídeo para guardar por dónde va (la dirección cambia cada vez).
    xbmcgui.Window(10000).setProperty("topiris_direct", direct)
    xbmc.Player().play(direct, li)
    return True


def _from_alldebrid(magnet, season, episode, filename, dead):
    if not alldebrid.connected():
        return None
    bg = xbmcgui.DialogProgressBG()
    bg.create(kodiutil.NAME, "Preguntando a AllDebrid...")
    try:
        return alldebrid.resolve(magnet, season, episode, filename)
    except alldebrid.NotCached:
        msg = "AllDebrid no tiene este enlace. Elige otro" if dead else "AllDebrid aún no lo tiene: sigo con Elementum"
        kodiutil.log("AllDebrid: no lo tiene")
    except alldebrid.AllDebridError as exc:
        msg = str(exc)
    finally:
        bg.close()
    kodiutil.notify(msg, ms=5000)
    return None


def play_tg():
    item = {"file_id": p("fid"), "chat_id": p("chat") or 0, "message_id": p("msg") or 0, "size": p("size") or 0, "name": p("name")}
    _play_tg_item(item, p("kind"), p("id"), _opt_int("s"), _opt_int("e"))


TG_SPACE_MARGIN = 500 * 1024 * 1024  # se deja libre siempre medio giga para Kodi


def _tg_space_short(item):
    """Texto del aviso si el aparato no tiene sitio para el vídeo de Telegram; "" si cabe.

    Mientras se ve, el vídeo se va guardando en el aparato (se borra al acabar): si no cabe,
    se llenaría y Kodi podría cerrarse (1.3.8)."""
    import shutil
    size = int(item.get("size") or 0)
    try:
        free = shutil.disk_usage(kodiutil.profile_path()).free
    except (OSError, AttributeError):
        return ""
    if not size or free >= size + TG_SPACE_MARGIN:
        return ""
    gb = lambda n: "%.1f GB" % (n / 1024.0 ** 3)
    return "No hay sitio en el aparato para este vídeo (ocupa %s y quedan %s libres). Elige otro enlace." % (gb(size), gb(free))


def _play_tg_item(item, kind, tmdb_id, season, episode):
    from .tg import remote
    if not remote.is_ready():
        kodiutil.ok("Telegram no está conectado. Conéctalo en Ajustes > Telegram.")
        return False
    short = _tg_space_short(item)
    if short:
        kodiutil.notify(short, error=True, ms=8000)
        return False
    stream = remote.stream_url(item)
    li, art, name = _play_item(kind, tmdb_id, season, episode)
    _start_point(kind, tmdb_id, season, episode, name, art)
    li.setPath(stream)
    li.setContentLookup(False)
    li.setProperty("IsPlayable", "true")
    kodiutil.log("Telegram stream -> %s" % stream)
    xbmc.Player().play(stream, li)
    return True


def pick_and_play():
    """Usado por TMDb Helper: muestra un selector de fuentes y reproduce."""
    kind, tmdb_id = p("kind"), p("id")
    season, episode = _opt_int("season"), _opt_int("episode")
    try:
        row = tmdb.details(kind, tmdb_id)
    except TmdbError as exc:
        return kodiutil.notify(str(exc), error=True)
    torrents, tg_items, _, failed = _find_links(row, season, episode, "Buscando fuentes...")
    choices = _ordered_choices(tg_items, torrents)
    auto = p("auto") == "1"  # ha terminado un capítulo: el siguiente se reproduce solo
    name = "%dx%02d" % (season, episode) if season is not None and episode is not None else ""
    if not choices:
        return kodiutil.notify("Siguiente capítulo %s: no hay enlaces" % name if auto else "No hay fuentes con peers", ms=5000)

    heading = "%s · elige fuente" % kodiutil.NAME
    if p("next") == "1":
        # Ventana que sale al terminar un capítulo: que se vea claro que es el siguiente.
        heading = "[B]Siguiente capítulo[/B] · %s %s · elige enlace" % (tmdb.title_of(row), name)

    def ask(labels, start):
        return xbmcgui.Dialog().select(heading, labels, preselect=start)

    first = -1
    if auto:
        first = next_link.pick(choices, failed)
        # Elementum puede estar preguntando algo al acabar el vídeo, o el usuario haber puesto otro.
        if not playback.kodi_is_free() or xbmc.Player().isPlayingVideo():
            return
        if first >= 0:
            kodiutil.notify("Siguiente capítulo: %s" % name, ms=5000)
    _choose_until_it_plays(choices, failed, ask, kind, tmdb_id, season, episode, first=first)


# =============================================================== acciones sueltas
def show_info():
    kind, tmdb_id = p("kind"), p("id")
    row = tmdb.details(kind, tmdb_id)
    meta = _meta(row)
    lines = ["[B]%s[/B] (%s)" % (meta["title"], meta["year"] or "?")]
    if meta["genres"]:
        lines.append("Género: " + ", ".join(meta["genres"]))
    if meta["rating"]:
        lines.append("Valoración TMDB: %.1f / 10 (%d votos)" % (meta["rating"], meta["votes"]))
    if meta["cast"]:
        lines.append("Reparto: " + ", ".join(c["name"] for c in meta["cast"][:8]))
    plot = meta["plot"]
    s, e = _opt_int("s"), _opt_int("e")
    if s is not None and e is not None:
        for ep in tmdb.season(tmdb_id, s).get("episodes") or []:
            if int(ep.get("episode_number") or 0) == e:
                lines.append("Episodio %dx%02d: %s" % (s, e, ep.get("name") or ""))
                plot = ep.get("overview") or plot
    lines += ["", plot]
    xbmcgui.Dialog().textviewer(meta["title"], "\n".join(lines))


def toggle_fav():
    if kodi_favs.add(p("title", ""), p("target", ""), p("thumb", "")):
        xbmc.executebuiltin("Container.Refresh")


def _came_from_outside():
    """True si el usuario acaba de entrar en Iris desde fuera (lo anota el servicio).

    Dos casos: el servicio aún no ha visto la entrada (lo último que vio dentro es de hace
    más de 3 s) o la acaba de ver (marca de «entrada» de hace menos de 6 s). La marca se
    gasta en cuanto se usa o se carga el menú principal."""
    home = xbmcgui.Window(10000)
    now = time.time()
    try:
        inside = float(home.getProperty("topiris_inside_ts") or 0)
        entered = float(home.getProperty("topiris_entered_ts") or 0)
        fav = float(home.getProperty("topiris_fav_ts") or 0)
    except ValueError:
        return False
    if not inside:
        return False  # servicio aún sin datos
    if now - fav < 3:
        return False  # se acaba de abrir un favorito: ya se está navegando dentro de él
    if now - inside > 3:
        return True
    if entered and now - entered < 6:
        home.clearProperty("topiris_entered_ts")
        return not 0 <= entered - fav < 5  # esa entrada fue la del propio favorito
    return False


def _opened_from_favourite():
    """True si esta carpeta se ha abierto desde Favoritos (y no es la última carpeta recordada)."""
    return bool(p("fav")) or kodi_favs.has_params(BASE, Ctx.params)


def _inside_list():
    """True si en pantalla hay una lista de Iris."""
    return xbmc.getInfoLabel("Container.FolderPath").startswith(BASE)


def _open_folder(route):
    try:
        route()
    except TmdbError as exc:
        fail_dir(str(exc))


def dispatch(argv):
    Ctx.count = 0
    Ctx.handle = int(argv[1]) if len(argv) > 1 and argv[1].lstrip("-").isdigit() else -1
    query = argv[2][1:] if len(argv) > 2 and argv[2].startswith("?") else ""
    Ctx.params = dict(urllib.parse.parse_qsl(query))
    Ctx.path = BASE + ("?" + query if query else "")
    action = p("action", "")
    kodiutil.log("acción=%s %s" % (action or "menu", {k: v for k, v in Ctx.params.items() if k not in ("magnet",)}))

    folder_routes = {
        "": main_menu, "cat": show_catalog, "catmenu": catalog_menu, "byyear": byyear_menu,
        "bygenre": bygenre_menu, "filt": show_filtered, "menu_movies": menu_movies, "menu_tv": menu_tv, "list": show_list,
        "genres": show_genres, "genre": show_genre, "search_menu": search_menu,
        "search_results": search_results, "continue": continue_watching, "search": search_kind, "show": show_seasons, "season": show_episodes,
        "movie": lambda: sources_screen("movie", p("id")),
        "episode": lambda: sources_screen("tv", p("id"), p_int("s"), p_int("e")),
    }
    if action == "go":
        # Página siguiente o anterior: se abre en su propia ventana, así «atrás» vuelve a la página de antes.
        xbmcplugin.endOfDirectory(Ctx.handle, succeeded=False)
        time.sleep(1.5)  # Kodi termina de «fallar» la carpeta antes de abrir la página
        xbmc.executebuiltin("ActivateWindow(Videos,%s,return)" % p("to"))
        return
    if not action:
        xbmcgui.Window(10000).clearProperty("topiris_entered_ts")  # ya está en el menú principal
    elif action in ("movie", "episode") and (_came_from_outside() or not _inside_list()):
        # Favorito de película o capítulo. La ficha de enlaces es una ventana, no una carpeta:
        # se cierra la carpeta, se vuelve a donde estaba el usuario y se abre la ficha encima.
        kodiutil.log("Entrada desde Favoritos en «%s»" % action)
        xbmcgui.Window(10000).setProperty("topiris_fav_ts", str(time.time()))
        xbmcplugin.endOfDirectory(Ctx.handle, succeeded=False)
        time.sleep(1)  # Kodi termina de «fallar» la carpeta
        if xbmc.getCondVisibility("Window.IsActive(videos)") and not _inside_list():
            xbmc.executebuiltin("Action(Back)", True)  # deja Vídeos, que se ha quedado vacío
            time.sleep(0.5)
        xbmc.executebuiltin("RunPlugin(%s)" % url(
            action="open_sources", kind=action, id=p("id"), s=p("s"), e=p("e")))
        return
    elif action in folder_routes and _came_from_outside():
        if _opened_from_favourite():
            xbmcgui.Window(10000).setProperty("topiris_fav_ts", str(time.time()))
            kodiutil.log("Entrada desde Favoritos en «%s»" % action)
            return _open_folder(folder_routes[action])
        # Kodi recuerda la última carpeta del addon y entra directamente en ella.
        # Al volver a entrar desde fuera se empieza siempre por el menú principal.
        kodiutil.log("Entrada desde fuera en «%s»: vuelvo al menú principal" % action)
        xbmcplugin.endOfDirectory(Ctx.handle, succeeded=False)
        xbmc.executebuiltin("Container.Update(%s,replace)" % BASE)
        return
    if action in folder_routes:
        return _open_folder(folder_routes[action])

    if action == "open_sources":
        # Ficha de enlaces abierta desde un favorito (ver arriba).
        if p("kind") == "episode":
            return sources_screen("tv", p("id"), p_int("s"), p_int("e"))
        return sources_screen("movie", p("id"))

    if action == "new_search":
        new_search()
    elif action == "unaired":
        kodiutil.notify("El %s se estrena el %s" % (p("name"), p("date")), ms=5000)
    elif action == "play_torrent":
        play_torrent()
    elif action == "play_tg":
        play_tg()
    elif action == "pick":
        pick_and_play()
    elif action == "info":
        try:
            show_info()
        except TmdbError as exc:
            kodiutil.notify(str(exc), error=True)
    elif action == "fav":
        toggle_fav()
    elif action == "favourites":
        kodi_favs.open_window()
    elif action == "settings":
        kodiutil.addon().openSettings()
    elif action == "forget":
        kodiutil.write_json(HISTORY_FILE, [h for h in _history() if h != p("q")])
        xbmc.executebuiltin("Container.Refresh")
    elif action == "mark":
        extra = {k: p(k) for k in ("title", "poster", "fanart", "target") if p(k)}
        resume.mark(p("key"), p("w") == "1", extra)
        xbmc.executebuiltin("Container.Refresh")
    elif action == "forget_progress":
        resume.forget(p("key"))
        xbmc.executebuiltin("Container.Refresh")
    elif action == "clear_history":
        kodiutil.write_json(HISTORY_FILE, [])
        kodiutil.notify("Historial de búsquedas borrado")
    elif action == "clear_cache":
        tmdb.clear_cache()
        kodiutil.notify("Caché de TMDB borrada")
    elif action == "ad_login":
        alldebrid.login()
    elif action == "ad_logout":
        if xbmcgui.Dialog().yesno(kodiutil.NAME, "¿Desvincular AllDebrid de este aparato?"):
            alldebrid.logout()
            kodiutil.notify("AllDebrid desvinculado")
    elif action == "tg_login":
        from .tg import login
        login.connect()
    elif action == "tg_logout":
        from .tg import login
        login.disconnect()
    elif action == "tg_status":
        from .tg import login
        login.show_status()
    elif action == "install_helper":
        from . import helper_tools
        helper_tools.install_helper()
    elif action == "install_player":
        from . import helper_tools
        helper_tools.install_player()
    elif action == "noop":
        pass
    else:
        main_menu()
