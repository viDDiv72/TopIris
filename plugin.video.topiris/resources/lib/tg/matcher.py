# -*- coding: utf-8 -*-
"""Decide si un vídeo de Telegram corresponde a la película o episodio pedido."""
import re
import unicodedata

VIDEO_EXTS = ("mkv", "mp4", "avi", "m4v", "mov", "ts", "m2ts", "webm", "wmv", "mpg", "mpeg")
_EP_PATTERNS = (
    re.compile(r"s(\d{1,2})[ ._-]*e(\d{1,3})", re.I),
    re.compile(r"\b(\d{1,2})x(\d{1,3})\b", re.I),
    re.compile(r"temporada[ ._-]*(\d{1,2})[ ._-]*(?:cap(?:itulo)?|ep(?:isodio)?)[ ._-]*(\d{1,3})", re.I),
    # «Cap.205» = 2x05 y «Cap.1012» = 10x12, como en las copias españolas (1.3.12; AllDebrid ya lo leía)
    re.compile(r"(?<![a-z])cap(?:itulo)?[ ._-]*(\d{1,2})(\d{2})(?![\dp])", re.I),
)
# Tráilers y avances: no son la película ni el capítulo (1.3.12)
# (sin \\b: en «House_of_the_Dragon_Trailer» el guion bajo cuenta como letra)
_EXTRA = re.compile(r"(?<![a-z])(trailer|tr[aá]iler|teaser|featurette|sample|preview)(?![a-z])", re.I)
MIN_MOVIE = 300 * 1024 * 1024   # una película de 720p o más no ocupa menos
MIN_EPISODE = 40 * 1024 * 1024  # ni un capítulo de 7 minutos de dibujos
_WHOLE_SEASON = re.compile(r"(temporada|season)[ ._-]*\d{1,2}[ ._-]*(completa|complete)|\bs\d{1,2}\b(?![ ._-]*e\d)", re.I)
_RANGE = re.compile(r"e\d{1,3}[ ._-]*(?:-|al|a)[ ._-]*e?\d{1,3}"
                    r"|(?<![a-z])cap(?:itulo)?[ ._-]*\d{3,4}[ ._-]*(?:_|-|al|a)[ ._-]*\d{3,4}", re.I)
_YEAR = re.compile(r"\b(19[2-9]\d|20[0-4]\d)\b")
_STOP = {"el", "la", "los", "las", "de", "del", "y", "a", "en", "the", "of", "and", "un", "una"}


def fold(text):
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def words(text):
    return [w for w in fold(text).split() if w not in _STOP]


def is_video(file_name, mime):
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    return (mime or "").startswith("video/") or ext in VIDEO_EXTS


def _title_hit(blob, title):
    want = words(title)
    if not want:
        return False
    have = fold(blob)
    joined = " ".join(want)
    if joined and joined in have:
        return True
    tokens = set(have.split())
    hits = sum(1 for w in want if w in tokens)
    # Títulos de una o dos palabras exigen coincidencia completa; largos aceptan 80 %.
    return hits == len(want) if len(want) <= 2 else hits >= int(len(want) * 0.8 + 0.5)


def episode_of(blob):
    for pat in _EP_PATTERNS:
        found = pat.findall(blob)
        if found:
            return [(int(s), int(e)) for s, e in found]
    return []


def too_small(size, season=None):
    """True si el vídeo es demasiado pequeño para ser la película o el capítulo (tráiler)."""
    size = int(size or 0)
    if size <= 0:
        return False  # sin tamaño no se descarta
    return size < (MIN_EPISODE if season is not None else MIN_MOVIE)


def score(file_name, caption, titles, year=None, season=None, episode=None):
    blob = "%s %s" % (file_name or "", caption or "")
    if not any(_title_hit(blob, t) for t in titles if t):
        return 0
    if _EXTRA.search(blob):
        return 0
    points = 60
    if season is not None and episode is not None:
        eps = episode_of(blob)
        if (season, episode) not in eps or len(set(eps)) > 1 or _RANGE.search(blob):
            return 0
        points += 30
    else:
        if episode_of(blob):
            return 0  # es un episodio, no la película
        years = [int(y) for y in _YEAR.findall(blob)]
        if year and years:
            if year in years:
                points += 30
            elif any(abs(y - year) == 1 for y in years):
                points += 10
            else:
                return 0
        elif year:
            points += 5
    if season is not None and _WHOLE_SEASON.search(blob) and not episode_of(blob):
        return 0
    return points


def quality(name):
    low = (name or "").lower()
    if re.search(r"2160p?|\b4k\b|uhd", low):
        return "4K"
    if re.search(r"1080[pi]?|fullhd|full hd|\bfhd\b", low):
        return "1080p"
    if re.search(r"720p?\b|\bmicrohd\b", low):
        return "720p"
    if re.search(r"480p|576p|360p|dvdrip|xvid|divx|\bsd\b", low):
        return "SD"
    return "?"


def quality_from_size(width, height):
    """Calidad según la resolución real del vídeo (cuando el nombre no la dice)."""
    w, h = int(width or 0), int(height or 0)
    if not w and not h:
        return "?"
    if w >= 3200 or h >= 1800:
        return "4K"
    if w >= 1700 or h >= 950:
        return "1080p"
    if w >= 1200 or h >= 680:
        return "720p"
    return "SD"


def queries(titles, year=None, season=None, episode=None):
    out = []
    for t in titles:
        if not t:
            continue
        if season is not None and episode is not None:
            out.append("%s S%02dE%02d" % (t, season, episode))
            out.append("%s %dx%02d" % (t, season, episode))
        elif year:
            out.append("%s %s" % (t, year))
        out.append(t)
    seen, uniq = set(), []
    for q in out:
        key = fold(q)
        if key and key not in seen:
            seen.add(key)
            uniq.append(q)
    return uniq
