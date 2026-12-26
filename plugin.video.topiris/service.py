# -*- coding: utf-8 -*-
"""Servicio de Iris: sesión de Telegram, servidor local de streaming y puntos de reanudación."""
import threading
import time

import xbmc
import xbmcgui

from resources.lib import alldebrid, kodiutil, list_guard, next_notice, resume
from resources.lib.tg import native
from resources.lib.tg.engine import ENGINE
from resources.lib.tg.server import LocalServer

SAVE_EVERY = 5
WARM_EVERY = 30 * 60   # mirar info.json es barato: así Kodi encendido también se entera
INSIDE_PROP = "topiris_inside_ts"
ENTERED_PROP = "topiris_entered_ts"


def warm_lists(monitor):
    """Descarga de GitHub las listas ya comprobadas (Películas, Estrenos, Series) para
    que al abrirlas salgan al momento."""
    from resources.lib import catalog
    if monitor.waitForAbort(20):
        return
    try:
        catalog.sync()
    except Exception as exc:
        kodiutil.log("Catálogo: fallo al descargar (%s)" % exc)
    try:
        # Copias de TMDB de más de 7 días: se limpian una vez al arrancar Kodi (1.3.8).
        from resources.lib import catalog_tmdb
        catalog_tmdb.purge_cache()
    except Exception as exc:
        kodiutil.log("Caché de TMDB: no se pudo limpiar (%s)" % exc)


class EndWatcher(xbmc.Player):
    """Distingue un vídeo que ha llegado solo al final de uno que ha parado el usuario."""

    def __init__(self):
        super(EndWatcher, self).__init__()
        self.ended_at = 0

    def onPlayBackEnded(self):
        self.ended_at = time.time()


class ResumeTracker(object):
    """Sigue el vídeo que lanzó Iris: salta al punto guardado y anota la posición."""

    def __init__(self, player):
        self.player = player
        self.active = None
        self.seeked = False
        self.landed = False
        self.last_save = 0
        self.pos = 0.0
        self.total = 0.0
        self.finished = None
        self.skip = None  # capítulo en el que se ha pulsado «Ver ahora» en el aviso del siguiente

    @staticmethod
    def _ours(path):
        direct = xbmcgui.Window(10000).getProperty("topiris_direct")  # enlace directo de AllDebrid
        if direct and path.split("|")[0] == direct:
            return True
        return path.startswith(("http://127.0.0.1", "http://localhost", "plugin://plugin.video.elementum"))

    def tick(self, playing, path):
        if playing and self.active is None and self._ours(path):
            pending = resume.claim_pending(path)
            if pending and pending.get("resumed"):
                # Iris se ha actualizado con el vídeo en marcha: se sigue sin saltar a ningún sitio.
                self.active, self.seeked, self.landed, self.pos, self.total = pending, True, True, 0.0, 0.0
                self.skip = None
                kodiutil.log("Reanudación: sigo %s tras reiniciarse Iris" % pending["key"])
            elif pending:
                start = float(pending.get("start") or 0)
                # Hasta que el salto llegue de verdad, la posición buena es la guardada.
                self.active, self.seeked, self.landed, self.pos, self.total = pending, False, start <= 0, start, 0.0
                self.skip = None
                kodiutil.log("Reanudación: siguiendo %s (inicio %ds)" % (pending["key"], pending.get("start", 0)))
        if self.active is None:
            return
        if playing and path and not self._ours(path):
            # Ha empezado otro vídeo sin pararse este (p. ej. desde la biblioteca de Kodi): antes se
            # seguía apuntando su progreso en el capítulo de Iris, y hasta podía marcarlo visto (1.3.12).
            kodiutil.log("Reanudación: ya suena otro vídeo; dejo de seguir %s" % self.active["key"])
            playing = False
        if not playing:
            self._store()
            kodiutil.log("Reanudación: guardado %s en %ds de %ds" % (self.active["key"], self.pos, self.total))
            key = self.active["key"]
            if self.skip == key:
                resume.save(key, self.total, self.total)  # ha pasado al siguiente: este queda visto
                self.finished = key
            elif key.startswith("tv:") and self.total > 0 and self.pos / self.total >= resume.WATCHED_RATIO:
                self.finished = key  # capítulo visto del todo: toca el siguiente
            resume.release_pending(key)
            self.active = None
            return
        try:
            now, total = self.player.getTime(), self.player.getTotalTime()
        except RuntimeError:
            return
        if total <= 0:
            return
        start = self.active.get("start") or 0
        if not self.seeked:
            if start > 0 and now < start - 5:
                self.player.seekTime(float(start))
                kodiutil.log("Reanudación: salto a %ds" % start)
            self.seeked = True
            return
        if not self.landed:
            # El torrent aún está cargando el salto: no se pisa el punto guardado con 0.
            self.total = total
            if now >= start - 10:
                self.landed = True
            else:
                return
        self.pos, self.total = now, total
        if time.time() - self.last_save >= SAVE_EVERY:
            self._store()

    def save_now(self):
        """Al pararse Iris (actualización o salida de Kodi): se guarda por dónde va (1.3.12)."""
        if self.active and self.landed:
            self._store()

    def _store(self):
        if not self.active or self.total <= 0:
            return
        extra = {k: self.active.get(k) for k in ("title", "poster", "fanart", "target") if self.active.get(k)}
        resume.save(self.active["key"], self.pos, self.total, extra)
        self.last_save = time.time()

    def skip_to_next(self, key):
        """«Ver ahora»: para este capítulo y el bucle principal lanza el siguiente."""
        if self.active and self.active["key"] == key and self.player.isPlayingVideo():
            self.skip = key
            self.player.stop()


def _following(key):
    """(serie, siguiente) a partir de «tv:id:temporada:capítulo»; siguiente es None si se ha acabado."""
    from resources.lib import catalog_tmdb as tmdb, episodes
    _, tv_id, s, e = key.split(":")
    show = tmdb.details("tv", tv_id)
    return show, episodes.following(show, int(s), int(e))


def next_name(key):
    """«2x06» si hay un capítulo siguiente ya estrenado; si no, "" (no sale el aviso)."""
    from resources.lib import episodes
    nxt = _following(key)[1]
    return "%dx%02d" % nxt[:2] if nxt and not episodes.premiere(nxt[2]) else ""


def play_next(key, player, now=False):
    """Al terminar un capítulo reproduce el siguiente, o avisa si la serie ha acabado.

    Si lo ha parado el usuario en los créditos, solo le enseña los enlaces del siguiente."""
    xbmc.sleep(1500)  # el aviso de «fin» de Kodi puede llegar un poco después
    auto = {"auto": 1} if now or time.time() - player.ended_at < 10 else {}
    from resources.lib import catalog_tmdb as tmdb, episodes
    from resources.lib.navigator import url
    try:
        show, nxt = _following(key)
    except Exception as exc:
        kodiutil.log("Siguiente capítulo: %s" % exc)
        return
    if not nxt:
        kodiutil.notify(episodes.end_text(show), ms=6000)
        return
    premiere = episodes.premiere(nxt[2])
    if premiere:
        kodiutil.notify("El siguiente capítulo, %dx%02d, se estrena el %s" % (nxt[0], nxt[1], premiere), ms=8000)
        return
    xbmc.executebuiltin("RunPlugin(%s)" % url(action="pick", kind="tv", id=key.split(":")[1], season=nxt[0], episode=nxt[1], next=1, **auto))


def hide_parent_folder():
    """Quita la carpeta «..» de arriba de las listas (se vuelve atrás con el mando).

    Es un ajuste general de Kodi: se cambia una sola vez por aparato, así si el usuario
    lo vuelve a activar en Kodi no se le toca más."""
    prefs = kodiutil.read_json("prefs.json", {})
    if prefs.get("parent_hidden"):
        return
    res = kodiutil.jsonrpc("Settings.SetSettingValue", {"setting": "filelists.showparentdiritems", "value": False})
    if res.get("result") is True:
        prefs["parent_hidden"] = True
        kodiutil.write_json("prefs.json", prefs)
        kodiutil.log("Carpeta «..» de las listas desactivada")


def tg_status_text():
    """Texto que se muestra en Ajustes → Telegram → Estado de Telegram."""
    if ENGINE.ready():
        return "Telegram activado"
    phase = ENGINE.status().get("phase")
    if phase in ("downloading", "loading"):
        return "Conectando..."
    if phase == "error":
        return "Error: %s" % (ENGINE.status().get("error") or "")[:80]
    if ENGINE.remembered():
        return "Sesión guardada, sin conectar"
    return "Desconectado"


def update_tg_status(last):
    """Escribe el estado en los ajustes solo cuando cambia (así Ajustes lo muestra al abrirlo)."""
    text = tg_status_text()
    if text != last:
        try:
            kodiutil.addon().setSetting("tg_status", text)
            # Ajuste oculto que decide qué botones se ven (conectar / desconectar)
            kodiutil.addon().setSetting("tg_connected", "true" if ENGINE.ready() else "false")
        except Exception as exc:
            kodiutil.log("Telegram: no se pudo escribir el estado: %s" % exc)
        return text
    return last


def close_all(*steps):
    """Cierra todo aunque un paso falle: si uno se quedaba a medias, Kodi tenía que matar
    el servicio al actualizar Iris, y en Android eso puede cerrar Kodi."""
    for step in steps:
        try:
            step()
        except Exception as exc:
            kodiutil.log("Cierre: fallo en %s (%s)" % (getattr(step, "__name__", step), exc))


def stop_aware(monitor):
    """Lo que el servicio hace por detrás deja de esperar en cuanto Kodi pide parar Iris.

    Kodi da 5 segundos al servicio para pararse (al actualizar Iris o al salir); si un
    hilo seguía bajando listas o preguntando a TMDB, lo mataba, y en Android eso puede
    cerrar Kodi (comprobado en el PC el 26/12/2026). 1.3.11."""
    from resources.lib import catalog, catalog_tmdb
    catalog.SHOULD_STOP = monitor.abortRequested
    catalog.READ_TIMEOUT = 4
    catalog_tmdb.SHOULD_STOP = monitor.abortRequested
    catalog_tmdb.TIMEOUT = 4
    catalog_tmdb.TRIES = 3


def tg_cut_notice(player, marker):
    """Si se para Iris con un vídeo de Telegram en marcha (actualización), se avisa: el
    vídeo se va a cortar porque lo daba el Iris que se está cerrando."""
    try:
        if player.isPlayingVideo() and marker in player.getPlayingFile():
            xbmc.executebuiltin('Notification("Iris","Iris se está actualizando: vuelve a abrir el vídeo",8000)')
    except Exception:
        pass


def main():
    kodiutil.profile_path()  # se apunta ahora: al actualizar Iris, Kodi ya no la sabe dar
    monitor = xbmc.Monitor()
    try:
        stop_aware(monitor)
    except Exception as exc:
        kodiutil.log("Servicio: no se pudieron acortar las esperas (%s)" % exc)
    player = EndWatcher()
    server = LocalServer()
    if not server.start():
        return
    try:
        if ENGINE.remembered() and native.installed():
            ENGINE.boot(allow_download=False)
    except Exception as exc:  # sin Telegram el resto del servicio sigue
        kodiutil.log("Telegram: no se pudo arrancar (%s)" % exc)
    try:
        hide_parent_folder()
    except Exception as exc:
        kodiutil.log("No se pudo quitar la carpeta «..»: %s" % exc)
    try:
        alldebrid.sync_settings()
    except Exception as exc:
        kodiutil.log("AllDebrid: no se pudo escribir el estado: %s" % exc)
    tracker = ResumeTracker(player)
    notice = next_notice.NextNotice(next_name, tracker.skip_to_next)
    guard = list_guard.ListGuard(monitor, player.isPlayingVideo)
    was_playing = False
    marker = "127.0.0.1:%d/tg/" % server.port
    playing_tg = False
    idle_since = None
    home = xbmcgui.Window(10000)
    last_warm = 0
    last_tg, last_tg_check = None, 0
    out_since = time.time()
    # Si una parte de la vuelta falla, se apunta y se sigue; y el cierre se hace siempre.
    # Antes un fallo cortaba main(): se perdían marcas y siguiente capítulo, y al actualizar
    # Kodi tenía que matar el servicio (en Android eso puede cerrar Kodi).
    try:
        while not monitor.abortRequested():
            try:
                if time.time() - last_tg_check > 3:
                    last_tg_check = time.time()
                    last_tg = update_tg_status(last_tg)
                if time.time() - last_warm > WARM_EVERY:
                    last_warm = time.time()
                    threading.Thread(target=warm_lists, args=(monitor,), daemon=True).start()
                try:
                    playing = player.isPlayingVideo()
                    current = player.getPlayingFile() if playing else ""
                except RuntimeError:
                    playing, current = False, ""
                if was_playing and not playing:
                    guard.video_stopped()
                was_playing = playing
                # ¿Está el usuario dentro de Iris? (lo usa el plugin para volver al menú
                # principal cuando se entra de nuevo desde fuera)
                inside = playing or xbmc.getCondVisibility(
                    "[Window.IsActive(videos) + String.StartsWith(Container.FolderPath,plugin://%s/)]"
                    " | !String.IsEmpty(Window(home).Property(topiris_dialog))" % kodiutil.ADDON_ID)
                if inside:
                    if out_since and time.time() - out_since > 2:
                        home.setProperty(ENTERED_PROP, str(time.time()))  # acaba de entrar desde fuera
                    out_since = 0
                    home.setProperty(INSIDE_PROP, str(time.time()))
                elif not out_since:
                    out_since = time.time()
                try:
                    tracker.tick(playing, current)
                except Exception as exc:
                    kodiutil.log("Reanudación: error %s" % exc)
                try:
                    watching = tracker.active["key"] if tracker.active and tracker.landed and tracker.total > 0 else None
                    notice.tick(watching, tracker.total - tracker.pos, tracker.total)
                except Exception as exc:
                    kodiutil.log("Aviso del siguiente capítulo: error %s" % exc)
                if tracker.finished:
                    key, tracker.finished = tracker.finished, None
                    now, tracker.skip = tracker.skip == key, None
                    threading.Thread(target=play_next, args=(key, player, now), daemon=True).start()
                if marker in current:
                    playing_tg, idle_since = True, None
                elif playing_tg:
                    idle_since = idle_since or time.time()
                    if time.time() - idle_since > 10:
                        kodiutil.log("Fin de reproducción de Telegram: libero caché")
                        ENGINE.forget_streamed()
                        playing_tg, idle_since = False, None
            except Exception as exc:
                kodiutil.log("Servicio: error en una vuelta (%s: %s)" % (type(exc).__name__, exc))
            if monitor.waitForAbort(1):
                break
        # Primero se cortan los vídeos de Telegram: su hilo era lo que impedía pararse a tiempo.
        close_all(tracker.save_now, lambda: tg_cut_notice(player, marker), server.stop_streams)
    finally:
        close_all(notice.close, ENGINE.shutdown, server.stop)


if __name__ == "__main__":
    main()
