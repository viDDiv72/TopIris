# -*- coding: utf-8 -*-
"""Utilidades comunes de Kodi para Top Iris."""
import json
import os

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON_ID = "plugin.video.topiris"
NAME = "Top Iris"


def addon():
    return xbmcaddon.Addon(ADDON_ID)


def addon_path():
    return xbmcvfs.translatePath(addon().getAddonInfo("path"))


def profile_path():
    path = xbmcvfs.translatePath(addon().getAddonInfo("profile"))
    if not os.path.isdir(path):
        try:
            os.makedirs(path)
        except OSError:
            pass
    return path


def media(name):
    return os.path.join(addon_path(), "resources", "media", name + ".png")


def fanart():
    return os.path.join(addon_path(), "fanart.jpg")


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[TopIris] %s" % msg, level)


def setting(key, default=""):
    try:
        value = addon().getSetting(key)
    except Exception:
        value = ""
    return value if value != "" else default


def setting_bool(key, default=True):
    value = setting(key, "")
    if value == "":
        return default
    return value.lower() in ("true", "1", "yes")


def setting_int(key, default=0):
    try:
        return int(float(setting(key, str(default))))
    except (TypeError, ValueError):
        return default


def notify(msg, error=False, ms=3500):
    icon = xbmcgui.NOTIFICATION_ERROR if error else os.path.join(addon_path(), "icon.png")
    xbmcgui.Dialog().notification(NAME, msg, icon, ms)


def ok(msg, title=NAME):
    xbmcgui.Dialog().ok(title, msg)


def jsonrpc(method, params=None):
    request = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        request["params"] = params
    raw = xbmc.executeJSONRPC(json.dumps(request))
    try:
        return json.loads(raw)
    except ValueError:
        return {}


def has_addon(addon_id):
    return bool(xbmc.getCondVisibility("System.HasAddon(%s)" % addon_id))


def read_json(name, default):
    path = os.path.join(profile_path(), name)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(name, data):
    path = os.path.join(profile_path(), name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, path)
