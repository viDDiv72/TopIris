# -*- coding: utf-8 -*-
"""Motor de Telegram que vive dentro del servicio de Iris (único dueño de la sesión TDLib)."""
import os
import shutil
import threading
import time

from .. import kodiutil
from . import matcher, native
from .tdclient import TdClient, TdError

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

    def _save_backup(self):
        """Copia la sesión (db, files y flag) fuera de la carpeta activa, para restaurarla si desaparece."""
        try:
            base, bak = self.session_dir(), self.backup_dir()
            if not os.path.isfile(self._flag()):
                return
            for sub in ("db", "files"):
                src = os.path.join(base, sub)
                if os.path.isdir(src):
                    shutil.copytree(src, os.path.join(bak, sub), dirs_exist_ok=True)
            shutil.copy2(self._flag(), os.path.join(bak, "authorized.flag"))
        except (OSError, shutil.Error) as exc:
            kodiutil.log("Telegram: no se pudo guardar la copia de la sesión: %s" % exc)

    def _restore_if_lost(self):
        """Si la sesión activa falta y hay copia de seguridad, la devuelve antes de arrancar TDLib."""
        bak = self.backup_dir()
        has_backup = os.path.isfile(os.path.join(bak, "authorized.flag"))
        has_active = os.path.isfile(self._flag()) and os.path.isdir(os.path.join(self.session_dir(), "db"))
        restored = False
        if has_backup and not has_active:
            try:
                for sub in ("db", "files"):
                    shutil.copytree(os.path.join(bak, sub), os.path.join(self.session_dir(), sub), dirs_exist_ok=True)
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
            if self.client or self.phase in ("downloading", "loading"):
                return
            self.phase, self.error, self.progress = "loading", "", 0
        threading.Thread(target=self._boot, args=(allow_download,), name="TopIris-TgBoot").start()

    def _boot(self, allow_download):
        try:
            if not native.installed():
                if not allow_download:
                    self.phase = "off"
                    return
                self.phase = "downloading"
                native.install(progress=self._set_progress)
            self.phase = "loading"
            if self._api is None:
                self._api = native.load()
            base = self.session_dir()
            self._restore_if_lost()
            api_id = kodiutil.setting("tg_api_id", DEFAULT_API_ID).strip() or DEFAULT_API_ID
            api_hash = kodiutil.setting("tg_api_hash", DEFAULT_API_HASH).strip() or DEFAULT_API_HASH
            client = TdClient(self._api, os.path.join(base, "db"), os.path.join(base, "files"), api_id, api_hash)
            client.start()
            client.wait_state(("phone", "code", "password", "ready", "email", "email_code", "register", "closed"), 40)
            with self._lock:
                self.client = client
                self.phase = "running"
            if client.state == "ready":
                self._mark(True)
                self._save_backup()
        except Exception as exc:
            kodiutil.log("Telegram no arrancó: %s" % exc)
            self.phase, self.error = "error", str(exc)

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
            client, self.client = self.client, None
            self.phase = "off"
        if client:
            client.stop()
            self._save_backup()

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
        self.shutdown()
        self._mark(False)
        base = self.session_dir()
        for _ in range(20):
            for sub in ("db", "files"):
                shutil.rmtree(os.path.join(base, sub), ignore_errors=True)
            if not any(os.path.exists(os.path.join(base, s)) for s in ("db", "files")):
                break
            time.sleep(0.25)
        shutil.rmtree(self.backup_dir(), ignore_errors=True)  # desconectar borra también la copia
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

    def find(self, titles, year=None, season=None, episode=None):
        if not self.ready():
            return []
        from ..torrent_finder import allowed_qualities
        wanted = allowed_qualities()
        hits, seen = [], set()
        for text in matcher.queries(titles, year, season, episode):
            try:
                messages = self._search_raw(text)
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

    def download_from(self, file_id, offset):
        self.streamed.add(int(file_id))
        self._need().call({"@type": "downloadFile", "file_id": int(file_id), "priority": 32,
                           "offset": int(offset), "limit": 0, "synchronous": False}, timeout=15)

    def ready_bytes(self, file_id, offset):
        res = self._need().call({"@type": "getFileDownloadedPrefixSize", "file_id": int(file_id), "offset": int(offset)}, timeout=10)
        return int(res.get("size") or 0)

    def forget_streamed(self):
        if not self.client:
            self.streamed.clear()
            return
        for fid in list(self.streamed):
            try:
                self.client.call({"@type": "cancelDownloadFile", "file_id": fid, "only_if_pending": False}, timeout=10)
                self.client.call({"@type": "deleteFile", "file_id": fid}, timeout=10)
            except TdError:
                pass
        self.streamed.clear()


ENGINE = Engine()
