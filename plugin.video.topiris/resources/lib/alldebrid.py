# -*- coding: utf-8 -*-
"""AllDebrid: convierte un torrent en un enlace directo si ya lo tiene en sus servidores.

No busca títulos (de eso se encargan Torrentio y Peerflix). La cuenta se vincula con un
código en alldebrid.com/pin, así que nunca se escribe la clave con el mando. La clave se
guarda en la carpeta de datos de Iris y solo se envía a api.alldebrid.com.
"""
import concurrent.futures
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import kodiutil, net_guard
from .tg import matcher

API = "https://api.alldebrid.com/"
STORE = "alldebrid.json"
TIMEOUT = 15
READY_WAIT = 6         # segundos que se espera a que un torrent ya guardado aparezca como listo
DELAYED_WAIT = 30
OWN_UPLOAD = 300       # solo se borra de la cuenta lo que se acaba de añadir
CHECK_WAIT = 10        # segundos como máximo para comprobar los enlaces sin peers
CHECK_AT_ONCE = 4      # preguntas a la vez, para no saturar AllDebrid
_CAP = re.compile(r"cap(?:itulo)?[ ._-]*(\d{1,2})(\d{2})(?!\d)", re.I)   # «Cap.508» = 5x08
_SAMPLE = re.compile(r"\b(sample|trailer|extras?|featurette)\b", re.I)
_BAD_ACCOUNT = ("AUTH_BAD_APIKEY", "AUTH_MISSING_APIKEY")
_MESSAGES = {
    "AUTH_BLOCKED": "AllDebrid ha bloqueado el acceso desde esta conexión. Mira tu correo o su web",
    "AUTH_USER_BANNED": "La cuenta de AllDebrid está bloqueada",
    "MUST_BE_PREMIUM": "La licencia de AllDebrid ha caducado",
    "MAGNET_MUST_BE_PREMIUM": "La licencia de AllDebrid ha caducado",
    "MAGNET_TOO_MANY_ACTIVE": "AllDebrid tiene demasiadas descargas activas",
    "NO_SERVER": "AllDebrid no permite esta conexión (¿VPN?)",
    "MAGNET_NO_SERVER": "AllDebrid no permite esta conexión (¿VPN?)",
}


class AllDebridError(Exception):
    """Fallo de la cuenta o del servicio. El texto se puede enseñar al usuario."""


class NotCached(Exception):
    """AllDebrid no tiene (todavía) ese torrent, o no trae el capítulo pedido."""


# ------------------------------------------------------------------ cuenta
def _key():
    data = kodiutil.read_json(STORE, {})
    return (data.get("apikey") or "") if isinstance(data, dict) else ""


def connected():
    return bool(_key())


def sync_settings():
    """Estado que se ve en Ajustes y qué botón sale (vincular o desvincular)."""
    on = connected()
    kodiutil.addon().setSetting("ad_status", "AllDebrid activado" if on else "Sin vincular")
    kodiutil.addon().setSetting("ad_connected", "true" if on else "false")


def logout():
    kodiutil.write_json(STORE, {})
    sync_settings()


def login():
    """Enseña el código y espera a que el usuario lo escriba en la web de AllDebrid."""
    import xbmc
    import xbmcgui
    try:
        pin = _call("v4.1/pin/get", auth="")
    except AllDebridError as exc:
        return kodiutil.ok(str(exc))
    total = max(60, int(pin.get("expires_in") or 600))
    started = time.time()
    dialog = xbmcgui.DialogProgress()
    dialog.create("Vincular AllDebrid", "")
    monitor = xbmc.Monitor()
    apikey = ""
    try:
        while not apikey:
            left = int(total - (time.time() - started))
            if left <= 0:
                break
            dialog.update(int(left * 100 / total), (
                "En el móvil o el ordenador, entra en [B]alldebrid.com/pin[/B]\n"
                "y escribe este código:  [B][COLOR gold]%s[/COLOR][/B]\n"
                "Caduca en %d:%02d" % (pin["pin"], left // 60, left % 60)))
            for _ in range(5):  # se pregunta cada 5 s, pero Cancelar responde al momento
                if dialog.iscanceled() or monitor.waitForAbort(1):
                    return
            try:
                data = _call("v4/pin/check", {"pin": pin["pin"], "check": pin["check"]}, auth="")
            except AllDebridError as exc:
                kodiutil.log("AllDebrid: esperando el código (%s)" % exc)
                continue
            if data.get("activated"):
                apikey = data.get("apikey") or ""
    finally:
        dialog.close()
    if not apikey:
        return kodiutil.ok("El código ha caducado. Vuelve a intentarlo.")
    try:
        user = _call("v4/user", auth=apikey).get("user") or {}
    except AllDebridError as exc:
        return kodiutil.ok(str(exc))
    kodiutil.write_json(STORE, {"apikey": apikey})
    sync_settings()
    if user.get("isPremium"):
        until = time.strftime("%d/%m/%Y", time.localtime(int(user.get("premiumUntil") or 0)))
        kodiutil.ok("AllDebrid vinculado.\nTu licencia es válida hasta el %s." % until)
    else:
        kodiutil.ok("AllDebrid vinculado, pero la cuenta no tiene una licencia activa.")


# ------------------------------------------------------------------ API
def _call(path, data=None, auth=None):
    headers = {"User-Agent": "Iris", "Accept": "application/json"}
    key = _key() if auth is None else auth
    if key:
        headers["Authorization"] = "Bearer " + key
    body = urllib.parse.urlencode(data).encode("utf-8") if data else None
    # Días de partido: si AllDebrid no contesta, se sigue sin él (Elementum) durante 10 minutos.
    if net_guard.is_down("AllDebrid"):
        raise AllDebridError("AllDebrid no responde")
    if not net_guard.reachable(API):
        net_guard.mark_down("AllDebrid")
        raise AllDebridError("AllDebrid no responde")
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, data=body, headers=headers), timeout=TIMEOUT) as resp:
            answer = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:  # los errores de la cuenta llegan con su explicación dentro
            answer = json.loads(exc.read().decode("utf-8"))
        except Exception:
            raise AllDebridError("AllDebrid no responde (error %d)" % exc.code)
    except Exception as exc:
        # Ya se ha podido conectar: si tarda o falla aquí, va lento, no está cortado. No se deja
        # de preguntarle (1.3.8); si de verdad se ha cortado, la próxima comprobación lo verá.
        kodiutil.log("AllDebrid: %s falló (%s)" % (path, type(exc).__name__))
        raise AllDebridError("AllDebrid no responde")
    if not isinstance(answer, dict) or answer.get("status") != "success":
        _fail((answer or {}).get("error") if isinstance(answer, dict) else None, auth is None)
    return answer.get("data") or {}


def _fail(error, stored_key=True):
    code = (error or {}).get("code") or "?"
    kodiutil.log("AllDebrid: error %s" % code)
    if code in _BAD_ACCOUNT and stored_key:
        logout()  # la clave ya no vale (borrada en la web): se deja de usar
        raise AllDebridError("AllDebrid se ha desvinculado. Vuelve a vincularlo en Ajustes")
    raise AllDebridError(_MESSAGES.get(code, "AllDebrid no puede con este enlace (%s)" % code))


def _status(magnet_id):
    found = _call("v4.1/magnet/status", {"id": magnet_id}).get("magnets") or {}
    if isinstance(found, list):
        found = next((m for m in found if str(m.get("id")) == str(magnet_id)), {})
    return found


def _wait_ready(magnet_id):
    """True si está listo. Si no, lo quita de la cuenta (solo si lo acaba de añadir Iris)."""
    info, deadline = {}, time.time() + READY_WAIT
    while True:
        info = _status(magnet_id)
        code = int(info.get("statusCode") or 0)
        if code == 4:
            return True
        if code > 4 or code == 1 or time.time() >= deadline:
            break
        time.sleep(1.5)
    _drop_own(magnet_id, info)
    return False


def _drop_own(magnet_id, info=None):
    """Lo quita de la cuenta solo si lo acaba de añadir Iris (lo del usuario no se toca)."""
    try:
        info = info if info is not None else _status(magnet_id)
        if abs(time.time() - int(info.get("uploadDate") or 0)) < OWN_UPLOAD:
            _call("v4/magnet/delete", {"id": magnet_id})
    except AllDebridError:
        pass


def _flatten(nodes):
    for node in nodes or []:
        if node.get("e") is not None:
            for item in _flatten(node["e"]):
                yield item
        elif node.get("l"):
            yield {"name": node.get("n") or "", "size": int(node.get("s") or 0), "link": node["l"]}


def _episodes(name):
    found = matcher.episode_of(name)
    return found or [(int(s), int(e)) for s, e in _CAP.findall(name)]


def pick_file(files, season=None, episode=None, filename=""):
    """El vídeo que toca: el que indica el proveedor, el del capítulo o el más grande."""
    videos = [f for f in files if matcher.is_video(f["name"], "")]
    videos = [f for f in videos if not _SAMPLE.search(f["name"])] or videos
    if not videos:
        return None
    if filename:
        wanted = filename.rsplit("/", 1)[-1].lower()
        for item in videos:
            if item["name"].lower() == wanted:
                return item
    if season is not None and episode is not None:
        for item in videos:
            if (int(season), int(episode)) in _episodes(item["name"]):
                return item
        # Un solo vídeo sin numerar es el capítulo. Con varios no se adivina: saldría otro.
        return videos[0] if len(videos) == 1 and not _episodes(videos[0]["name"]) else None
    return max(videos, key=lambda f: f["size"])


def _unlock(link):
    data = _call("v4/link/unlock", {"link": link})
    if data.get("link"):
        return data["link"]
    delayed, deadline = data.get("delayed"), time.time() + DELAYED_WAIT
    while delayed and time.time() < deadline:
        time.sleep(5)
        data = _call("v4/link/delayed", {"id": delayed})
        if data.get("link"):
            return data["link"]
        if data.get("status") == 3:
            break
    raise AllDebridError("AllDebrid no ha podido preparar el enlace")


def has(magnet, season=None, episode=None, filename=""):
    """True si AllDebrid ya tiene el torrent guardado (y, en series, el capítulo).

    Para saberlo hay que añadirlo a la cuenta; lo que añade Iris para preguntar se quita
    enseguida. Al reproducirlo se vuelve a añadir y, como ya lo tiene, sale al momento."""
    uploaded = (_call("v4/magnet/upload", {"magnets[]": magnet}).get("magnets") or [{}])[0]
    if uploaded.get("error"):
        _fail(uploaded["error"])
    magnet_id = uploaded.get("id")
    if not magnet_id:
        return False
    try:
        if not uploaded.get("ready"):
            return False
        answer = (_call("v4/magnet/files", {"id[]": magnet_id}).get("magnets") or [{}])[0]
        return not answer.get("error") and bool(pick_file(list(_flatten(answer.get("files"))), season, episode, filename))
    finally:
        _drop_own(magnet_id)


def keep_cached(items, season, episode, magnet_of):
    """De los torrents sin peers, solo los que AllDebrid ya tiene: así no se enseñan enlaces
    que van a fallar. Los que no contestan a tiempo tampoco se enseñan."""
    def ask(item):
        try:
            return has(magnet_of(item), season, episode, item.get("release") or "")
        except AllDebridError as exc:
            kodiutil.log("AllDebrid: no se pudo comprobar un enlace sin peers (%s)" % exc)
            return False
        except Exception as exc:  # respuesta inesperada: solo se oculta este enlace
            kodiutil.log("AllDebrid: respuesta inesperada al comprobar un enlace sin peers (%s)" % type(exc).__name__)
            return False
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=CHECK_AT_ONCE)
    try:
        jobs = [pool.submit(ask, item) for item in items]
        concurrent.futures.wait(jobs, timeout=CHECK_WAIT)
        keep = [item for item, job in zip(items, jobs) if job.done() and not job.cancelled() and job.result()]
    finally:
        pool.shutdown(wait=False)
    kodiutil.log("AllDebrid: tiene %d de %d enlaces sin peers" % (len(keep), len(items)))
    return keep


def resolve(magnet, season=None, episode=None, filename=""):
    """Enlace directo del vídeo. Lanza NotCached si no lo tiene y AllDebridError si falla."""
    uploaded = (_call("v4/magnet/upload", {"magnets[]": magnet}).get("magnets") or [{}])[0]
    if uploaded.get("error"):
        _fail(uploaded["error"])
    magnet_id = uploaded.get("id")
    if not magnet_id:
        raise AllDebridError("AllDebrid no ha aceptado el enlace")
    if not uploaded.get("ready") and not _wait_ready(magnet_id):
        raise NotCached()
    answer = (_call("v4/magnet/files", {"id[]": magnet_id}).get("magnets") or [{}])[0]
    if answer.get("error"):
        _fail(answer["error"])
    chosen = pick_file(list(_flatten(answer.get("files"))), season, episode, filename)
    if not chosen:
        raise NotCached()
    kodiutil.log("AllDebrid: listo «%s»" % chosen["name"])
    return _unlock(chosen["link"])
