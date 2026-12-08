# -*- coding: utf-8 -*-
"""Integración opcional con TMDb Helper: instalarlo y registrar Top Iris como reproductor."""
import json
import os
import urllib.request

import xbmc
import xbmcvfs

from . import kodiutil

HELPER = "plugin.video.themoviedb.helper"
REPO = "repository.jurialmunkey"
REPO_ZIP = "https://michaz1988.github.io/repo/repository.jurialmunkey/repository.jurialmunkey-3.5.zip"

PLAYER = {
    "name": "Top Iris",
    "plugin": kodiutil.ADDON_ID,
    "priority": 90,
    "is_resolvable": "false",
    "assert": {
        "play_movie": ["tmdb"],
        "play_episode": ["tmdb", "season", "episode"],
    },
    "play_movie": "plugin://plugin.video.topiris/?action=pick&kind=movie&id={tmdb}",
    "play_episode": "plugin://plugin.video.topiris/?action=pick&kind=tv&id={tmdb}&season={season}&episode={episode}",
}


def install_helper():
    if kodiutil.has_addon(HELPER):
        kodiutil.notify("TMDb Helper ya está instalado")
        return
    if not kodiutil.has_addon(REPO):
        target = os.path.join(kodiutil.profile_path(), "repository.jurialmunkey.zip")
        try:
            req = urllib.request.Request(REPO_ZIP, headers={"User-Agent": "Kodi TopIris/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(target, "wb") as fh:
                fh.write(resp.read())
        except Exception as exc:
            kodiutil.ok("No se pudo descargar el repositorio de TMDb Helper:\n%s" % exc)
            return
        xbmc.executebuiltin("InstallAddon(%s)" % target, True)
        xbmc.sleep(3000)
    xbmc.executebuiltin("InstallAddon(%s)" % HELPER, True)
    kodiutil.notify("Instalación de TMDb Helper solicitada")


def install_player():
    if not kodiutil.has_addon(HELPER):
        kodiutil.ok("Primero instala TMDb Helper.")
        return
    folder = xbmcvfs.translatePath("special://profile/addon_data/%s/players" % HELPER)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(os.path.join(folder, "topiris.json"), "w", encoding="utf-8") as fh:
        json.dump(PLAYER, fh, indent=2)
    kodiutil.notify("Reproductor Top Iris instalado en TMDb Helper")
