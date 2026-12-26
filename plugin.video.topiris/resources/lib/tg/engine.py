# -*- coding: utf-8 -*-
"""Motor de Telegram que vive dentro del servicio de Iris (único dueño de la sesión TDLib)."""
import os
import shutil
import threading
import time

from .. import kodiutil
from . import matcher, native
from .tdclient import TdClient, TdError, TdTimeout

try:
    from ..keys import TG_API_ID as DEFAULT_API_ID, TG_API_HASH as DEFAULT_API_HASH
except ImportError:  # copia sin claves (código fuente de GitHub)
    DEFAULT_API_ID, DEFAULT_API_HASH = "", ""


class Engine(object):
    def __init__(self):
        self.client = None
        self.phase = "off"          # off | downloading | loading | running | error
        self.progress = 0
        self.error = ""
        self._lock = threading.RLock()
        self._api = None
        self._boot_thread = None
        self._stop_boot = threading.Event()
        self._streamed_lock = threading.Lock()
        self.streamed = set()

    # ------------------------------------------------------------------ rutas
    @staticmethod
    def session_dir():
        path = os.path.join(kodiutil.profile_path(), "telegram")
        if not os.path.isdir(path):
            os.makedirs(path)
        return path

    def _flag(self):
        return os.path.join(self.session_dir(), "authorized.flag")

    @staticmethod
    def backup_dir():
        return os.path.join(kodiutil.profile_path(), "telegram_backup")

    @staticmethod
    def _valid_backup(path):
        return os.path.isfile(os.path.join(path, "authorized.flag")) \
            and os.path.isdir(os.path.join(path, "db"))

    def _recover_backup_swap(self):
        """Termina o deshace un intercambio interrumpido de la copia."""
        bak = self.backup_dir()
        staged, previous = bak + ".new", bak + ".old"
        try:
            if self._valid_backup(bak):
                shutil.rmtree(staged, ignore_errors=True)
                shutil.rmtree(previous, ignore_errors=True)
            else:
                candidate = staged if self._valid_backup(staged) else \
                    previous if self._valid_backup(previous) else ""
                if candidate:
                    shutil.rmtree(bak, ignore_errors=True)
                    os.rename(candidate, bak)
                for path in (staged, previous):
                    if path != candidate:
                        shutil.rmtree(path, ignore_errors=True)
            # Versiones anteriores podían guardar aquí toda la caché multimedia.
            shutil.rmtree(os.path.join(bak, "files"), ignore_errors=True)
        except (OSError, shutil.Error) as exc:
            kodiutil.log("Telegram: no se pudo recuperar el intercambio de la copia: %s" % exc)

    def _save_backup(self):
        """Copia la base de datos de sesión después de parar TDLib.

        ``files`` es caché de descargas, no la sesión: copiarla duplicaba vídeos y
        podía llenar o bloquear el almacenamiento de los Android TV.
        """
        bak = self.backup_dir()
        staged, previous = bak + ".new", bak + ".old"
        try:
            base = self.session_dir()
            src_db = os.path.join(base, "db")
            if not os.path.isfile(self._flag()) or not os.path.isdir(src_db):
                return
            # La copia anterior sigue válida mientras se construye la nueva.
            shutil.rmtree(staged, ignore_errors=True)
            os.makedirs(staged)
            shutil.copytree(src_db, os.path.join(staged, "db"))
            shutil.copy2(self._flag(), os.path.join(staged, "authorized.flag"))

            # El cambio de nombres ocurre en el mismo almacenamiento. Si se corta
            # entre ambos pasos, _recover_backup_swap conserva .new o .old.
            shutil.rmtree(previous, ignore_errors=True)
            if os.path.exists(bak):
                os.rename(bak, previous)
            try:
                os.rename(staged, bak)
            except OSError:
                if os.path.exists(previous) and not os.path.exists(bak):
                    os.rename(previous, bak)
                raise
            shutil.rmtree(previous, ignore_errors=True)
        except (OSError, shutil.Error) as exc:
            shutil.rmtree(staged, ignore_errors=True)
            kodiutil.log("Telegram: no se pudo guardar la copia de la sesión: %s" % exc)

    def _restore_if_lost(self):
        """Si la sesión activa falta y hay copia de seguridad, la devuelve antes de arrancar TDLib."""
        self._recover_backup_swap()
        bak = self.backup_dir()
        has_backup = self._valid_backup(bak)
        has_active = os.path.isfile(self._flag()) and os.path.isdir(os.path.join(self.session_dir(), "db"))
        restored = False
        if has_backup and not has_active:
            try:
                shutil.rmtree(os.path.join(self.session_dir(), "db"), ignore_errors=True)
                shutil.copytree(os.path.join(bak, "db"), os.path.join(self.session_dir(), "db"))
                shutil.copy2(os.path.join(bak, "authorized.flag"), self._flag())
                restored = True
            except (OSError, shutil.Error) as exc:
                kodiutil.log("Telegram: no se pudo restaurar la copia de la sesión: %s" % exc)
        kodiutil.log("Telegram: sesión activa=%s, copia de seguridad=%s, restaurada=%s" % (
            has_active, has_backup, restored))

    def remembered(self):
        return os.path.isfile(self._flag())

    # ------------------------------------------------------------------ estado
    def status(self):
        state = self.client.state if self.client else "off"
        return {
            "phase": self.phase, "progress": self.progress, "error": self.error,
            "state": state, "native": native.installed(), "platform": native.platform_key(),
            "hint": self.client.password_hint if self.client else "",
        }

    def ready(self):
        return bool(self.client) and self.client.state == "ready"

    # ------------------------------------------------------------------ arranque
    def boot(self, allow_download):
        """Arranca TDLib en segundo plano. Solo descarga la librería si allow_download."""
        with self._lock:
            if self.client or (self._boot_thread and self._boot_thread.is_alive()):
                return
            self._stop_boot.clear()
            self.phase, self.error, self.progress = "loading", "", 0
            thread = threading.Thread(target=self._boot, args=(allow_download,), name="TopIris-TgBoot")
            self._boot_thread = thread
            thread.start()

    def _boot(self, allow_download):
        client = None
        assigned = False
        try:
            if self._stop_boot.is_set():
                return
            fresh = False
            if not native.installed():
                if not allow_download:
                    self.phase = "off"
                    return
                self.phase = "downloading"
                native.install(progress=self._set_progress, should_stop=self._stop_boot.is_set)
                fresh = True
            self.phase = "loading"
            if self._api is None:
                try:
                    self._api = native.load()
                except native.NativeError as exc:
                    # Una librería a medias (Kodi cerrado mientras se guardaba) dejaba Telegram
                    # roto para siempre. Se baja de nuevo, como mucho una vez por semana (1.3.10).
                    if fresh or not native.repair_due():
                        raise
                    kodiutil.log("Telegram: la librería no carga (%s); se descarga de nuevo" % exc)
                    native.remove_for_repair()
                    self.phase = "downloading"
                    native.install(progress=self._set_progress, should_stop=self._stop_boot.is_set)
                    self.phase = "loading"
                    self._api = native.load()
            if self._stop_boot.is_set():
                return
            base = self.session_dir()
            self._restore_if_lost()
            api_id = kodiutil.setting("tg_api_id", DEFAULT_API_ID).strip() or DEFAULT_API_ID
            api_hash = kodiutil.setting("tg_api_hash", DEFAULT_API_HASH).strip() or DEFAULT_API_HASH
            self._drop_leftovers(os.path.join(base, "files"))
            client = TdClient(self._api, os.path.join(base, "db"), os.path.join(base, "files"), api_id, api_hash)
            client.start()
            accepted = ("phone", "code", "password", "ready", "email", "email_code", "register", "closed")
            deadline = time.time() + 40
            while client.state not in accepted and time.time() < deadline:
                if self._stop_boot.wait(0.1):
                    return
            with self._lock:
                if self._stop_boot.is_set():
                    return
                self.client = client
                assigned = True
                self.phase = "running"
            if client.state == "ready":
                self._mark(True)
        except Exception as exc:
            if not self._stop_boot.is_set():
                kodiutil.log("Telegram no arrancó: %s" % exc)
                self.phase, self.error = "error", str(exc)
        finally:
            if client is not None and not assigned:
                client.stop()
            with self._lock:
                if self._boot_thread is threading.current_thread():
                    self._boot_thread = None
                if self._stop_boot.is_set() and self.client is None:
                    self.phase = "off"

    def _set_progress(self, pct):
        self.progress = pct

    def _mark(self, on):
        try:
            if on:
                open(self._flag(), "w").close()
            elif os.path.exists(self._flag()):
                os.remove(self._flag())
        except OSError:
            pass

    def shutdown(self):
        with self._lock:
            self._stop_boot.set()
            client, self.client = self.client, None
            thread = self._boot_thread
            self.phase = "off"
        stopped = True
        if client:
            stopped = client.stop()
        if thread and thread is not threading.current_thread():
            thread.join(10)
            if thread.is_alive():
                kodiutil.log("Telegram: el hilo de arranque no terminó al cerrar")
                stopped = False
        if client and stopped:
            self._save_backup()
        return stopped

    # ------------------------------------------------------------------ login
    def _need(self):
        if not self.client:
            raise TdError("Telegram no está iniciado")
        return self.client

    def _after(self, client):
        state = client.wait_state(("code", "password", "ready", "phone", "email", "email_code", "register"), 20)
        if state == "ready":
            self._mark(True)
        return state

    def send_phone(self, number):
        c = self._need()
        c.call({"@type": "setAuthenticationPhoneNumber", "phone_number": number, "settings": {
            "@type": "phoneNumberAuthenticationSettings", "allow_flash_call": False,
            "allow_missed_call": False, "is_current_phone_number": False}})
        time.sleep(0.5)
        return self._after(c)

    def send_code(self, code):
        c = self._need()
        c.call({"@type": "checkAuthenticationCode", "code": code})
        time.sleep(0.5)
        return self._after(c)

    def send_password(self, password):
        c = self._need()
        c.call({"@type": "checkAuthenticationPassword", "password": password}, timeout=60)
        time.sleep(0.5)
        return self._after(c)

    def send_email(self, email):
        c = self._need()
        c.call({"@type": "setAuthenticationEmailAddress", "email_address": email})
        return self._after(c)

    def send_email_code(self, code):
        c = self._need()
        c.call({"@type": "checkAuthenticationEmailCode", "code": {"@type": "emailAddressAuthenticationCode", "code": code}})
        return self._after(c)

    def logout(self):
        client = self.client
        if client and client.state == "ready":
            try:
                client.call({"@type": "logOut"}, timeout=20)
                client.wait_state(("closed",), 20)
            except TdError:
                pass
        if not self.shutdown():
            kodiutil.log("Telegram: no se borra la sesión porque TDLib no terminó de cerrar")
            return False
        self._mark(False)
        base = self.session_dir()
        for _ in range(20):
            for sub in ("db", "files"):
                shutil.rmtree(os.path.join(base, sub), ignore_errors=True)
            if not any(os.path.exists(os.path.join(base, s)) for s in ("db", "files")):
                break
            time.sleep(0.25)
        for path in (self.backup_dir(), self.backup_dir() + ".new", self.backup_dir() + ".old"):
            shutil.rmtree(path, ignore_errors=True)  # desconectar borra también las copias temporales
        return True

    # ------------------------------------------------------------------ búsqueda
    def _search_raw(self, text):
        c = self._need()
        try:
            res = c.call({"@type": "searchMessages", "chat_list": None, "query": text, "offset": "",
                          "limit": 100, "filter": None, "min_date": 0, "max_date": 0}, timeout=25)
        except TdError:
            res = c.call({"@type": "searchMessages", "query": text, "offset_date": 0, "offset_chat_id": 0,
                          "offset_message_id": 0, "limit": 100}, timeout=25)
        return res.get("messages") or []

    def diagnose(self, text):
        """Resumen crudo de una búsqueda (para ver qué devuelve Telegram)."""
        c = self._need()
        chats = c.call({"@type": "getChats", "chat_list": None, "limit": 200}, timeout=25)
        out = {"chats": len(chats.get("chat_ids") or []), "messages": []}
        for msg in self._search_raw(text):
            content = msg.get("content") or {}
            media = self._media(msg)
            out["messages"].append({
                "type": content.get("@type"),
                "chat": msg.get("chat_id"),
                "name": media["name"] if media else "",
                "mime": media["mime"] if media else "",
                "size": media["size"] if media else 0,
                "res": "%sx%s" % (media["width"], media["height"]) if media else "",
                "caption": (media["caption"] if media else "")[:200],
            })
        return out

    @staticmethod
    def _media(message):
        content = message.get("content") or {}
        kind = content.get("@type")
        if kind == "messageVideo":
            box = content.get("video") or {}
            f = box.get("video") or {}
        elif kind == "messageDocument":
            box = content.get("document") or {}
            f = box.get("document") or {}
        else:
            return None
        caption = ((content.get("caption") or {}).get("text") or "").strip()
        return {
            "file_id": f.get("id"), "size": int(f.get("size") or f.get("expected_size") or 0),
            "name": box.get("file_name") or "", "mime": box.get("mime_type") or "",
            "caption": caption, "chat_id": message.get("chat_id"), "message_id": message.get("id"),
            "width": int(box.get("width") or 0), "height": int(box.get("height") or 0),
            "duration": int(box.get("duration") or 0),
        }

    # Carpetas de TDLib donde quedan los vídeos vistos por Telegram (1.3.8).
    LEFTOVER_DIRS = ("videos", "documents", "animations", "video_notes", "temp")
    SLOW_FOR = 600   # si Telegram no contesta a una búsqueda, no se le busca en 10 minutos

    @classmethod
    def _drop_leftovers(cls, files_dir):
        """Borra los vídeos que quedaron de antes (si Kodi se cerró de golpe viendo uno, no se
        borraron). Se hace antes de arrancar TDLib, así que nunca hay uno viéndose."""
        freed = 0
        for sub in cls.LEFTOVER_DIRS:
            folder = os.path.join(files_dir, sub)
            if not os.path.isdir(folder):
                continue
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                try:
                    if os.path.isfile(path):
                        freed += os.path.getsize(path)
                        os.remove(path)
                except OSError:
                    pass
        if freed:
            kodiutil.log("Telegram: borrados %d MB de vídeos que habían quedado" % (freed // (1024 * 1024)))

    def find(self, titles, year=None, season=None, episode=None):
        if not self.ready():
            return []
        if time.time() < getattr(self, "_slow_until", 0):
            kodiutil.log("Telegram no contestó hace poco: esta vez no se busca")
            return []
        from ..torrent_finder import allowed_qualities
        wanted = allowed_qualities()
        hits, seen = [], set()
        for text in matcher.queries(titles, year, season, episode):
            try:
                messages = self._search_raw(text)
            except TdTimeout as exc:
                # Sin respuesta: las demás búsquedas esperarían lo mismo cada una (25 s).
                kodiutil.log("Telegram no contesta (%s): no se busca más en 10 minutos" % exc)
                self._slow_until = time.time() + self.SLOW_FOR
                break
            except TdError as exc:
                kodiutil.log("Telegram búsqueda '%s' falló: %s" % (text, exc))
                continue
            for msg in messages:
                media = self._media(msg)
                if not media or not media["file_id"]:
                    continue
                if not matcher.is_video(media["name"], media["mime"]):
                    continue
                key = (media["name"], media["size"])
                if key in seen:
                    continue
                seen.add(key)
                if matcher.too_small(media["size"], season):
                    continue
                pts = matcher.score(media["name"], media["caption"], titles, year, season, episode)
                if pts <= 0:
                    continue
                media["score"] = pts
                media["quality"] = matcher.quality(media["name"] + " " + media["caption"])
                if media["quality"] == "?":
                    media["quality"] = matcher.quality_from_size(media["width"], media["height"])
                if media["quality"] not in wanted:
                    continue
                hits.append(media)
        order = {"4K": 3, "1080p": 2, "720p": 1}
        hits.sort(key=lambda m: (m["score"], order.get(m["quality"], 0), m["size"]), reverse=True)
        return hits[:40]

    # ------------------------------------------------------------------ ficheros
    def file(self, file_id):
        return self._need().call({"@type": "getFile", "file_id": int(file_id)}, timeout=15)

    def refresh_file(self, chat_id, message_id):
        msg = self._need().call({"@type": "getMessage", "chat_id": int(chat_id), "message_id": int(message_id)})
        media = self._media(msg)
        if not media:
            raise TdError("El mensaje ya no contiene el vídeo")
        return media

    def download_from(self, file_id, offset, limit=0):
        """Pide a TDLib bajar desde `offset`; `limit` bytes como mucho (0 = hasta el final)."""
        file_id = int(file_id)
        with self._streamed_lock:
            self.streamed.add(file_id)
        self._need().call({"@type": "downloadFile", "file_id": file_id, "priority": 32,
                           "offset": int(offset), "limit": int(limit), "synchronous": False}, timeout=15)

    def ready_bytes(self, file_id, offset):
        res = self._need().call({"@type": "getFileDownloadedPrefixSize", "file_id": int(file_id), "offset": int(offset)}, timeout=10)
        return int(res.get("size") or 0)

    def forget_streamed(self):
        with self._streamed_lock:
            streamed = list(self.streamed)
            self.streamed.clear()
        client = self.client
        if not client:
            return
        for fid in streamed:
            try:
                client.call({"@type": "cancelDownloadFile", "file_id": fid, "only_if_pending": False}, timeout=10)
                client.call({"@type": "deleteFile", "file_id": fid}, timeout=10)
            except TdError:
                pass


ENGINE = Engine()
