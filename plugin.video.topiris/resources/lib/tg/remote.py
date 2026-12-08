# -*- coding: utf-8 -*-
"""Lado plugin: habla con el servicio de Top Iris por HTTP local."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from .. import kodiutil


class ServiceDown(Exception):
    pass


def port():
    try:
        with open(os.path.join(kodiutil.profile_path(), "tg_port.txt")) as fh:
            return int(fh.read().strip())
    except (OSError, ValueError):
        return 38755


def _call(path, data=None, timeout=30):
    url = "http://127.0.0.1:%d%s" % (port(), path)
    body = None if data is None else json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return json.loads(exc.read().decode("utf-8"))
        except ValueError:
            return {"error": "HTTP %d" % exc.code}
    except Exception as exc:
        raise ServiceDown(str(exc))


def status():
    return _call("/api/status", timeout=5)


def alive():
    try:
        return bool(_call("/api/ping", timeout=3).get("ok"))
    except ServiceDown:
        return False


def is_ready():
    try:
        return status().get("state") == "ready"
    except ServiceDown:
        return False


def post(path, value=None, timeout=60):
    return _call(path, {} if value is None else {"value": value}, timeout=timeout)


def search(titles, year=None, season=None, episode=None):
    res = _call("/api/search", {"titles": titles, "year": year, "season": season, "episode": episode}, timeout=90)
    return res.get("items") or []


def stream_url(item):
    name = item.get("name") or "video.mkv"
    safe = urllib.parse.quote(name.replace("/", "_"))
    return "http://127.0.0.1:%d/tg/%d/%d/%d/%s?size=%d" % (
        port(), int(item["file_id"]), int(item.get("chat_id") or 0), int(item.get("message_id") or 0),
        safe, int(item.get("size") or 0))
