# -*- coding: utf-8 -*-
"""Estreno de los capítulos y cuál toca después de uno dado."""
import datetime

from . import catalog_tmdb as tmdb

MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")


def _date(text):
    try:
        return datetime.date(*[int(x) for x in (text or "").split("-")])
    except (TypeError, ValueError):
        return None


def premiere(ep, today=None):
    """«3 de enero» si el capítulo aún no se ha estrenado; "" si ya se puede ver o no se sabe la fecha."""
    day, today = _date((ep or {}).get("air_date")), today or datetime.date.today()
    if not day or day <= today:
        return ""
    text = "%d de %s" % (day.day, MONTHS[day.month - 1])
    # El año solo hace falta si puede haber confusión («3 de enero» en diciembre se entiende).
    return text if (day - today).days < 300 else "%s de %d" % (text, day.year)


def following(show, season, episode):
    """(temporada, capítulo, ficha) del que va después, o None si la serie se ha acabado."""
    counts = {int(x.get("season_number") or 0): int(x.get("episode_count") or 0) for x in show.get("seasons") or []}
    if episode + 1 <= counts.get(season, 0):
        s, e = season, episode + 1
    elif counts.get(season + 1, 0) > 0:
        s, e = season + 1, 1
    else:
        return None
    return s, e, info(show.get("id"), s, e)


GOING_ON = ("Returning Series", "In Production", "Planned", "Pilot")


def end_text(show):
    """Aviso cuando no hay capítulo siguiente. Si TMDB dice que la serie sigue, no se dice
    «finalizada» (1.3.8); si no lo sabe, como siempre."""
    title = tmdb.title_of(show)
    if show.get("status") in GOING_ON:
        return "No hay más capítulos por ahora: %s continúa" % title
    return "Serie finalizada: %s" % title


def info(tmdb_id, season, episode):
    """Ficha del capítulo; vacía si TMDB no responde (entonces se trata como ya estrenado)."""
    try:
        for ep in tmdb.season(tmdb_id, season).get("episodes") or []:
            if int(ep.get("episode_number") or 0) == episode:
                return ep
    except tmdb.TmdbError:
        pass
    return {}
