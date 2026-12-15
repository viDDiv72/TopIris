# -*- coding: utf-8 -*-
"""Envía un magnet al motor de torrents Elementum."""
import urllib.parse

import xbmc
import xbmcgui

from . import kodiutil

ELEMENTUM = "plugin.video.elementum"


def ensure_installed():
    if kodiutil.has_addon(ELEMENTUM):
        if not xbmc.getCondVisibility("System.AddonIsEnabled(%s)" % ELEMENTUM):
            kodiutil.jsonrpc("Addons.SetAddonEnabled", {"addonid": ELEMENTUM, "enabled": True})
        return True
    if xbmcgui.Dialog().yesno(kodiutil.NAME, "Para reproducir torrents necesitas Elementum.\n¿Quieres instalarlo ahora?\n(Requiere el repositorio de Elementum instalado en Kodi)"):
        xbmc.executebuiltin("InstallAddon(%s)" % ELEMENTUM, True)
        if kodiutil.has_addon(ELEMENTUM):
            return True
    kodiutil.ok("Elementum no está instalado.\nInstálalo desde su repositorio (elementumorg) y vuelve a intentarlo.")
    return False


def build_url(magnet, kind, tmdb_id, season=None, episode=None, token=None):
    params = [("uri", magnet)]
    if kind == "tv" and season is not None and episode is not None:
        params += [("type", "episode"), ("show", str(tmdb_id)), ("season", str(season)), ("episode", str(episode)), ("tmdb", str(tmdb_id))]
    else:
        params += [("type", "movie"), ("tmdb", str(tmdb_id))]
    # La reanudación la gestiona Iris; así Elementum no pregunta por su cuenta.
    params.append(("doresume", "false"))
    if token:
        params.append(("resolution_token", token))  # Elementum avisa con esto si no arranca (ver playback.py)
    return "plugin://%s/play?%s" % (ELEMENTUM, urllib.parse.urlencode(params, quote_via=urllib.parse.quote))


def play(magnet, kind, tmdb_id, listitem=None, season=None, episode=None, token=None):
    if not ensure_installed():
        return False
    url = build_url(magnet, kind, tmdb_id, season, episode, token)
    kodiutil.log("Elementum -> %s" % url[:200])
    try:
        if listitem is not None:
            listitem.setPath(url)
            xbmc.Player().play(url, listitem)
        else:
            xbmc.Player().play(url)
        return True
    except Exception as exc:
        kodiutil.log("Player.play falló (%s); uso PlayMedia" % exc, xbmc.LOGWARNING)
        xbmc.executebuiltin("PlayMedia(%s)" % url)
        return True
