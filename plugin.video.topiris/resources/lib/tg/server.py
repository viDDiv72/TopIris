# -*- coding: utf-8 -*-
"""Servidor HTTP local (127.0.0.1) del servicio: API de control y streaming de vídeos de Telegram."""
import json
import mimetypes
import os
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

from .. import kodiutil
from .engine import ENGINE
from .tdclient import TdError

PORTS = range(38755, 38766)
CHUNK = 512 * 1024
STALL_LIMIT = 120.0
# Se baja solo un tramo por delante de lo que se está viendo (1.3.8). Antes se bajaba el vídeo
# entero a toda velocidad: uno de 2 GB ocupaba 1,1 GB del aparato al minuto de verlo.
READ_AHEAD = 300 * 1024 * 1024


def port_file():
    return os.path.join(kodiutil.profile_path(), "tg_port.txt")


def _send_all(wfile, conn, data, stopping):
    """Envía todo; False si Iris se para antes. Con `send` se sabe cuánto ha salido: tras
    una espera agotada no se pierde ni se repite nada del vídeo (1.3.12)."""
    if conn is None:
        wfile.write(data)
        return True
    view = memoryview(data)
    while view:
        if stopping is not None and stopping.is_set():
            return False
        try:
            sent = conn.send(view)
        except socket.timeout:
            continue  # Kodi aún no lee (pausa o memoria llena): se vuelve a intentar
        view = view[sent:]
    return True


class _Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, *args, **kwargs):
        HTTPServer.__init__(self, *args, **kwargs)
        # Conexiones abiertas y aviso de parada: al actualizar Iris, un vídeo de Telegram en
        # marcha dejaba un hilo enviando datos y Kodi tenía que matar el servicio (1.3.11).
        self.stopping = threading.Event()
        self.active = set()
        self.active_lock = threading.Lock()

    def cut_streams(self):
        self.stopping.set()
        with self.active_lock:
            conns = list(self.active)
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        return len(conns)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "TopIris"

    def log_message(self, *args):
        pass

    def setup(self):
        BaseHTTPRequestHandler.setup(self)
        with self.server.active_lock:
            self.server.active.add(self.connection)

    def finish(self):
        with self.server.active_lock:
            self.server.active.discard(self.connection)
        try:
            BaseHTTPRequestHandler.finish(self)
        except OSError:
            pass

    # ---------------------------------------------------------------- utilidades
    def _json(self, data, code=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            return {}

    # ---------------------------------------------------------------- API
    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        data = self._body()
        try:
            if path == "/api/connect":
                ENGINE.boot(allow_download=True)
                return self._json(ENGINE.status())
            if path == "/api/phone":
                return self._json({"state": ENGINE.send_phone(data.get("value", ""))})
            if path == "/api/code":
                return self._json({"state": ENGINE.send_code(data.get("value", ""))})
            if path == "/api/password":
                return self._json({"state": ENGINE.send_password(data.get("value", ""))})
            if path == "/api/email":
                return self._json({"state": ENGINE.send_email(data.get("value", ""))})
            if path == "/api/email_code":
                return self._json({"state": ENGINE.send_email_code(data.get("value", ""))})
            if path == "/api/logout":
                ENGINE.logout()
                return self._json({"state": "off"})
            if path == "/api/search":
                items = ENGINE.find(data.get("titles") or [], data.get("year"), data.get("season"), data.get("episode"))
                return self._json({"items": items})
            if path == "/api/raw":
                return self._json(ENGINE.diagnose(data.get("query", "")))
            if path == "/api/restart":
                ENGINE.shutdown()
                ENGINE.boot(allow_download=False)
                return self._json(ENGINE.status())
        except TdError as exc:
            return self._json({"error": str(exc)}, 400)
        except Exception as exc:
            kodiutil.log("API %s error: %s" % (path, exc))
            return self._json({"error": str(exc)}, 500)
        self._json({"error": "ruta desconocida"}, 404)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/ping":
            return self._json({"ok": True, "app": "topiris"})
        if path == "/api/status":
            return self._json(ENGINE.status())
        if path.startswith("/tg/"):
            return self._stream(head=False)
        self._json({"error": "ruta desconocida"}, 404)

    def do_HEAD(self):
        if urllib.parse.urlparse(self.path).path.startswith("/tg/"):
            return self._stream(head=True)
        self.send_response(404)
        self.end_headers()

    # ---------------------------------------------------------------- streaming
    def _target(self):
        """/tg/<file_id>/<chat_id>/<message_id>/<nombre>?size=N"""
        parsed = urllib.parse.urlparse(self.path)
        parts = parsed.path.split("/")
        query = urllib.parse.parse_qs(parsed.query)
        fid, chat_id, msg_id = int(parts[2]), int(parts[3]), int(parts[4])
        name = urllib.parse.unquote(parts[5]) if len(parts) > 5 else "video.mkv"
        size = int((query.get("size") or ["0"])[0] or 0)
        return fid, chat_id, msg_id, name, size

    def _resolve(self, fid, chat_id, msg_id, size):
        try:
            info = ENGINE.file(fid)
            return fid, int(info.get("size") or info.get("expected_size") or size)
        except TdError:
            media = ENGINE.refresh_file(chat_id, msg_id)
            return int(media["file_id"]), int(media["size"] or size)

    def _stream(self, head):
        try:
            fid, chat_id, msg_id, name, size = self._target()
        except (ValueError, IndexError):
            self.send_response(400)
            self.end_headers()
            return
        ctype = mimetypes.guess_type(name)[0] or "video/x-matroska"
        if head and size:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            return
        if not ENGINE.ready():
            self.send_response(503)
            self.end_headers()
            return
        try:
            fid, size = self._resolve(fid, chat_id, msg_id, size)
        except Exception as exc:
            kodiutil.log("Telegram stream: no se encuentra el archivo (%s)" % exc)
            self.send_response(404)
            self.end_headers()
            return
        start, end = 0, size - 1
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            a, _, b = rng[6:].split(",")[0].partition("-")
            try:
                if a.strip():
                    start = int(a)
                    end = min(int(b), size - 1) if b.strip() else size - 1
                else:
                    start = max(0, size - int(b))
            except ValueError:
                start, end = 0, size - 1
            if start >= size:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.end_headers()
                return
        partial = bool(rng)
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if partial:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        if head:
            return
        self._pump(fid, start, end)

    def _pump(self, fid, pos, end):
        local_path = ""
        requested_at = None
        requested_until = -1   # hasta dónde se ha pedido a TDLib
        waiting_since = None
        stopping = getattr(getattr(self, "server", None), "stopping", None)
        conn = getattr(self, "connection", None)
        if conn is not None:
            # Con espera corta: un envío bloqueado (Kodi con su memoria llena) no deja ver que
            # Iris se está parando. En Windows, cortar la conexión desde otro hilo no lo despierta
            # (visto en el PC el 26/12/2026: Kodi mataba el servicio). 1.3.12.
            conn.settimeout(1.0)
        try:
            while pos <= end:
                if stopping is not None and stopping.is_set():
                    return  # Iris se está parando (actualización o salida de Kodi)
                avail = ENGINE.ready_bytes(fid, pos)
                now = time.time()
                if pos + READ_AHEAD // 2 > requested_until:
                    # Se ha visto la mitad del tramo pedido: se pide el siguiente sin parar el vídeo.
                    ENGINE.download_from(fid, pos, READ_AHEAD)
                    requested_at, requested_until = now, pos + READ_AHEAD
                if avail <= 0:
                    if now - requested_at > 15:
                        ENGINE.download_from(fid, pos, READ_AHEAD)
                        requested_at, requested_until = now, pos + READ_AHEAD
                    waiting_since = waiting_since or now
                    if now - waiting_since > STALL_LIMIT:
                        kodiutil.log("Telegram stream: sin datos tras %ds, corto" % STALL_LIMIT)
                        return
                    time.sleep(0.2)
                    continue
                waiting_since = None
                if not local_path:
                    local_path = (ENGINE.file(fid).get("local") or {}).get("path") or ""
                    if not local_path:
                        time.sleep(0.2)
                        continue
                take = min(avail, end - pos + 1, CHUNK)
                with open(local_path, "rb") as fh:
                    fh.seek(pos)
                    data = fh.read(take)
                if not data:
                    time.sleep(0.2)
                    continue
                if not _send_all(self.wfile, conn, data, stopping):
                    return
                pos += len(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout):
            pass
        except Exception as exc:
            kodiutil.log("Telegram stream error: %s" % exc)


class LocalServer(object):
    def __init__(self):
        self.httpd = None
        self.port = 0

    def start(self):
        for port in PORTS:
            try:
                self.httpd = _Server(("127.0.0.1", port), _Handler)
                self.port = port
                break
            except OSError:
                continue
        if not self.httpd:
            kodiutil.log("No hay puerto libre para el servidor local de Iris")
            return False
        with open(port_file(), "w") as fh:
            fh.write(str(self.port))
        t = threading.Thread(target=self.httpd.serve_forever, name="TopIris-HTTP")
        t.daemon = True
        t.start()
        kodiutil.log("Servidor local en 127.0.0.1:%d" % self.port)
        return True

    def stop_streams(self):
        """Corta los vídeos de Telegram en marcha para que el servicio pueda pararse a tiempo."""
        if self.httpd:
            cut = self.httpd.cut_streams()
            if cut:
                kodiutil.log("Servidor local: %d conexiones cortadas al parar" % cut)

    def stop(self):
        if self.httpd:
            self.httpd.cut_streams()
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
