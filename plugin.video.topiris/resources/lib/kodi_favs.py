# -*- coding: utf-8 -*-
"""Favoritos de Kodi (los del sistema, no una lista propia) vía JSON-RPC."""
import urllib.parse

import xbmc
import xbmcgui

from . import kodiutil


def _all():
    res = kodiutil.jsonrpc("Favourites.GetFavourites", {"type": None, "properties": ["window", "windowparameter", "path", "thumbnail"]})
    return ((res.get("result") or {}).get("favourites")) or []


def known_paths():
    out = set()
    for fav in _all():
        for key in ("windowparameter", "path"):
            if fav.get(key):
                out.add(fav[key].rstrip("/"))
    return out


def is_favourite(url, paths=None):
    paths = known_paths() if paths is None else paths
    return url.rstrip("/") in paths


def _params(url):
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    query.pop("fav", None)  # solo la llevan los favoritos añadidos desde el menú de Iris
    return query


def has_params(base, params):
    """True si hay un favorito de Iris que abre justo esta pantalla.

    El menú de Kodi («Añadir a favoritos») guarda la ruta tal cual, sin ninguna marca
    nuestra, así que la única forma de reconocerlo es buscarlo en la lista de Favoritos."""
    wanted = {k: v for k, v in params.items() if k != "fav"}
    return any(path.startswith(base) and _params(path) == wanted for path in known_paths())


def add(title, url, thumb=""):
    """Añade un elemento a Favoritos de Kodi. Si ya estaba, ofrece abrir Favoritos para quitarlo
    (la API JSON-RPC de Kodi permite añadir, pero no borrar favoritos)."""
    if is_favourite(url):
        if xbmcgui.Dialog().yesno(kodiutil.NAME, "«%s» ya está en Favoritos de Kodi.\n¿Abrir Favoritos para gestionarlo?" % title):
            open_window()
        return True
    params = {"title": title, "type": "window", "window": "videos", "windowparameter": url}
    if thumb:
        params["thumbnail"] = thumb
    res = kodiutil.jsonrpc("Favourites.AddFavourite", params)
    if "error" in res or not is_favourite(url):
        kodiutil.log("AddFavourite error: %s" % res.get("error"), xbmc.LOGERROR)
        kodiutil.notify("No se pudo añadir a Favoritos", error=True)
        return False
    kodiutil.notify("Añadido a Favoritos: %s" % title)
    return True


def open_window():
    xbmc.executebuiltin("ActivateWindow(favouritesbrowser)")
