# -*- coding: utf-8 -*-
"""Envía un magnet al motor de torrents Elementum."""
import json
import re
import urllib.parse
import urllib.request

import xbmc
import xbmcaddon
import xbmcgui

from . import kodiutil

ELEMENTUM = "plugin.video.elementum"
OURS = "elementum_torrents.json"  # torrents que ha metido Iris en Elementum (solo esos se pueden quitar)
_sent = {}  # último torrent mandado a Elementum en esta ejecución


def _api(path):
    """Pregunta al motor de Elementum; None si no responde."""
    host, port = "127.0.0.1", "65220"
    try:
        settings = xbmcaddon.Addon(ELEMENTUM)
        host, port = settings.getSetting("remote_host") or host, settings.getSetting("remote_port") or port
    except RuntimeError:
        pass
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("http://%s:%s%s" % (host, port, path), timeout=5) as res:
            return res.read().decode("utf-8", "replace")
    except (OSError, ValueError) as exc:
        kodiutil.log("Elementum no responde a %s: %s" % (path.split("?")[0], exc))
        return None


def _loaded():
    """Torrents que tiene ahora Elementum, o None si no se sabe."""
    try:
        return {str(x.get("id") or "").lower() for x in json.loads(_api("/torrents/list") or "")}
    except (ValueError, AttributeError, TypeError):
        return None


def info_hash(magnet):
    found = re.search(r"btih:([0-9a-zA-Z]+)", urllib.parse.unquote(magnet or ""))
    return found.group(1).lower() if found else ""


def _remember(magnet):
    """Apunta el torrent como de Iris, salvo que el usuario ya lo tuviera en Elementum."""
    torrent, ours = info_hash(magnet), kodiutil.read_json(OURS, [])
    if not torrent or torrent in ours:
        return
    loaded = _loaded()
    if loaded is not None and torrent not in loaded:
        kodiutil.write_json(OURS, (ours + [torrent])[-200:])


def _cancel_dialog():
    """Pulsa «Cancelar» en la ventana de carga de Elementum, si sigue abierta."""
    for _ in range(3):
        if not xbmc.getCondVisibility("Window.IsActive(progressdialog)"):
            return
        xbmc.executebuiltin("SendClick(10101,10)", True)
        xbmc.sleep(1000)


def stop_download(magnet):
    """Quita de Elementum un torrent que no ha llegado a verse: si no, sigue descargando para nada.

    Su script se rinde a los 2 minutos, pero el motor sigue, con su ventana de carga abierta."""
    torrent = info_hash(magnet)
    if not torrent or torrent != _sent.get("hash"):
        return  # no se ha mandado a Elementum (AllDebrid)
    _sent.clear()
    _cancel_dialog()
    if torrent in kodiutil.read_json(OURS, []) and torrent in (_loaded() or ()):
        if _api("/torrents/delete/%s?files=true" % torrent) is not None:
            kodiutil.log("Elementum: descarga parada y borrada (%s)" % torrent)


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


def build_url(magnet, kind, tmdb_id, season=None, episode=None, token=None, file_index=None):
    params = [("uri", magnet)]
    if kind == "tv" and season is not None and episode is not None:
        params += [("type", "episode"), ("show", str(tmdb_id)), ("season", str(season)), ("episode", str(episode)), ("tmdb", str(tmdb_id))]
    else:
        params += [("type", "movie"), ("tmdb", str(tmdb_id))]
    # La reanudación la gestiona Iris; así Elementum no pregunta por su cuenta.
    params.append(("doresume", "false"))
    if isinstance(file_index, int) and file_index >= 0:
        # Archivo del capítulo dentro del torrent, tal como lo da Torrentio/Peerflix (1.3.8):
        # en los torrents de temporada entera, Elementum ya no tiene que adivinarlo.
        params.append(("oindex", str(file_index)))
    if token:
        params.append(("resolution_token", token))  # Elementum avisa con esto si no arranca (ver playback.py)
    return "plugin://%s/play?%s" % (ELEMENTUM, urllib.parse.urlencode(params, quote_via=urllib.parse.quote))


def play(magnet, kind, tmdb_id, listitem=None, season=None, episode=None, token=None, file_index=None):
    if not ensure_installed():
        return False
    _remember(magnet)
    _sent["hash"] = info_hash(magnet)
    url = build_url(magnet, kind, tmdb_id, season, episode, token, file_index)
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
