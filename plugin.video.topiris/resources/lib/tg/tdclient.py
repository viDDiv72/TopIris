# -*- coding: utf-8 -*-
"""Cliente JSON de TDLib: un hilo lector despacha respuestas y actualizaciones."""
import itertools
import json
import platform
import threading
import time

from .. import kodiutil

STATE_NAMES = {
    "authorizationStateWaitTdlibParameters": "starting",
    "authorizationStateWaitEncryptionKey": "starting",
    "authorizationStateWaitPhoneNumber": "phone",
    "authorizationStateWaitEmailAddress": "email",
    "authorizationStateWaitEmailCode": "email_code",
    "authorizationStateWaitCode": "code",
    "authorizationStateWaitOtherDeviceConfirmation": "phone",
    "authorizationStateWaitRegistration": "register",
    "authorizationStateWaitPassword": "password",
    "authorizationStateReady": "ready",
    "authorizationStateLoggingOut": "closing",
    "authorizationStateClosing": "closing",
    "authorizationStateClosed": "closed",
}


class TdError(Exception):
    def __init__(self, message, code=0):
        Exception.__init__(self, message)
        self.code = code


class TdTimeout(TdError):
    """TDLib no ha contestado a tiempo (por ejemplo, sin conexión con Telegram)."""


class TdClient(object):
    def __init__(self, api, database_dir, files_dir, api_id, api_hash):
        self._api = api
        self._db = database_dir
        self._files = files_dir
        self._api_id = int(api_id)
        self._api_hash = api_hash
        self._handle = None
        self._ids = itertools.count(1)
        self._waiters = {}
        self._lock = threading.Lock()
        # Envío y destrucción del cliente nunca a la vez: mandar algo a un cliente ya destruido
        # (un vídeo de Telegram en marcha al cerrarse Iris) puede cerrar Kodi (1.3.12).
        self._send_lock = threading.Lock()
        self._running = False
        self._thread = None
        self.raw_state = ""
        self.password_hint = ""
        self.files = {}
        self.files_changed = threading.Condition()

    # ------------------------------------------------------------------ ciclo de vida
    def start(self):
        self._handle = self._api.create()
        if not self._handle:
            raise TdError("TDLib no pudo crear el cliente")
        self._running = True
        self._send({"@type": "setLogVerbosityLevel", "new_verbosity_level": 1})
        self._thread = threading.Thread(target=self._loop, name="TopIris-TDLib")
        self._thread.daemon = True
        self._thread.start()

    def _fail_waiters(self, why):
        """Despierta a quien espera una respuesta: ya no va a llegar (1.3.12).

        Antes esperaban hasta 10-15 s; con un vídeo de Telegram en marcha al actualizar Iris,
        ese hilo seguía vivo y Kodi tenía que matar el servicio (visto en el PC el 26/12/2026)."""
        with self._lock:
            waiters, self._waiters = list(self._waiters.values()), {}
        for waiter in waiters:
            waiter[1] = {"@type": "error", "message": why, "code": 0}
            waiter[0].set()

    def stop(self):
        self._running = False
        self._fail_waiters("TDLib se está cerrando")
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(5)
            if self._thread.is_alive():
                # Destruir el cliente mientras receive() sigue usando el puntero puede
                # cerrar Kodi, especialmente con la librería nativa de Android.
                kodiutil.log("TDLib: el hilo lector no terminó; no se destruye el cliente en uso")
                return False
        with self._send_lock:
            handle, self._handle = self._handle, None
            if handle:
                try:
                    self._api.destroy(handle)
                except Exception:
                    pass
        self._thread = None
        return True

    @property
    def state(self):
        return STATE_NAMES.get(self.raw_state, self.raw_state or "starting")

    def wait_state(self, accepted, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            if self.state in accepted:
                return self.state
            time.sleep(0.1)
        return self.state

    # ------------------------------------------------------------------ E/S
    def _send(self, obj):
        data = json.dumps(obj).encode("utf-8")
        with self._send_lock:
            if not self._handle or not self._running:
                raise TdError("TDLib está cerrado")
            self._api.send(self._handle, data)

    def call(self, obj, timeout=30):
        req_id = str(next(self._ids))
        waiter = [threading.Event(), None]
        with self._lock:
            self._waiters[req_id] = waiter
        payload = dict(obj)
        payload["@extra"] = req_id
        try:
            self._send(payload)
        except TdError:
            with self._lock:
                self._waiters.pop(req_id, None)
            raise
        if not self._running:
            self._fail_waiters("TDLib se está cerrando")  # por si se paró justo entre medias
        if not waiter[0].wait(timeout):
            with self._lock:
                self._waiters.pop(req_id, None)
            raise TdTimeout("TDLib no respondió a %s" % obj.get("@type"))
        result = waiter[1]
        if result.get("@type") == "error":
            raise TdError(result.get("message", "Error de Telegram"), result.get("code", 0))
        return result

    def _loop(self):
        while self._running:
            try:
                raw = self._api.receive(self._handle, 1.0)
            except Exception as exc:
                kodiutil.log("TDLib receive falló: %s" % exc)
                break
            if not raw:
                continue
            try:
                event = json.loads(raw.decode("utf-8"))
            except ValueError:
                continue
            extra = event.get("@extra")
            if extra is not None:
                with self._lock:
                    waiter = self._waiters.pop(str(extra), None)
                if waiter:
                    waiter[1] = event
                    waiter[0].set()
                continue
            kind = event.get("@type")
            if kind == "updateAuthorizationState":
                self._on_auth(event.get("authorization_state") or {})
            elif kind == "updateFile":
                f = event.get("file") or {}
                with self.files_changed:
                    self.files[f.get("id")] = f
                    self.files_changed.notify_all()
        self._fail_waiters("TDLib se ha cerrado")

    def _on_auth(self, state):
        self.raw_state = state.get("@type", "")
        kodiutil.log("Telegram estado: %s" % self.raw_state)
        if self.raw_state == "authorizationStateWaitTdlibParameters":
            self._send({
                "@type": "setTdlibParameters",
                "use_test_dc": False,
                "database_directory": self._db,
                "files_directory": self._files,
                "database_encryption_key": "",
                "use_file_database": True,
                "use_chat_info_database": True,
                "use_message_database": True,
                "use_secret_chats": False,
                "api_id": self._api_id,
                "api_hash": self._api_hash,
                "system_language_code": "es",
                "device_model": "Kodi Iris",
                "system_version": platform.system() or "Kodi",
                "application_version": "1.0.0",
                "enable_storage_optimizer": True,
            })
        elif self.raw_state == "authorizationStateWaitEncryptionKey":
            self._send({"@type": "checkDatabaseEncryptionKey", "encryption_key": ""})
        elif self.raw_state == "authorizationStateWaitPassword":
            self.password_hint = state.get("password_hint", "")
