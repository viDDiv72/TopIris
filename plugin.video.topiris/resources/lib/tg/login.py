# -*- coding: utf-8 -*-
"""Asistente para conectar / desconectar la cuenta de Telegram (se lanza desde Ajustes)."""
import time

import xbmc
import xbmcgui

from .. import kodiutil
from . import remote

TITLE = "Top Iris · Telegram"


def _normalize_phone(raw):
    phone = raw.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if not phone.startswith("+"):
        phone = ("+34" + phone) if len(phone) == 9 else ("+" + phone)
    return phone


def _wait_boot():
    """Arranca el motor (descargando TDLib si falta) mostrando el progreso."""
    dlg = xbmcgui.DialogProgress()
    dlg.create(TITLE, "Preparando Telegram...")
    try:
        remote.post("/api/connect")
        end = time.time() + 600
        while time.time() < end:
            st = remote.status()
            if st.get("phase") == "downloading":
                dlg.update(st.get("progress", 0), "Descargando el motor de Telegram para %s..." % st.get("platform"))
            elif st.get("phase") == "loading":
                dlg.update(100, "Iniciando Telegram...")
            elif st.get("phase") == "error":
                return st
            elif st.get("phase") == "running" and st.get("state") not in ("starting", ""):
                return st
            if dlg.iscanceled():
                return None
            xbmc.sleep(500)
        return remote.status()
    finally:
        dlg.close()


def connect():
    if not remote.alive():
        kodiutil.ok("El servicio de Top Iris no está activo.\nReinicia Kodi y vuelve a intentarlo.", TITLE)
        return False
    st = _wait_boot()
    if not st:
        return False
    if st.get("phase") == "error":
        kodiutil.ok("No se pudo iniciar Telegram:\n%s" % st.get("error"), TITLE)
        return False
    state = st.get("state")
    dialog = xbmcgui.Dialog()
    for _ in range(12):
        if state == "ready":
            kodiutil.notify("Telegram conectado")
            return True
        if state == "closed":
            res = remote.post("/api/restart")
            state = remote.status().get("state")
            continue
        try:
            if state == "phone":
                value = dialog.input("Tu número de teléfono (con prefijo, ej. +34...)", "+34", type=xbmcgui.INPUT_ALPHANUM)
                if not value or value.strip() == "+34":
                    return False
                res = remote.post("/api/phone", _normalize_phone(value.strip()))
            elif state == "code":
                value = dialog.input("Código que te ha enviado Telegram", type=xbmcgui.INPUT_NUMERIC)
                if not value:
                    return False
                res = remote.post("/api/code", value.strip())
            elif state == "password":
                hint = remote.status().get("hint")
                label = "Contraseña de verificación en dos pasos" + (" (pista: %s)" % hint if hint else "")
                value = dialog.input(label, option=xbmcgui.ALPHANUM_HIDE_INPUT)
                if not value:
                    return False
                res = remote.post("/api/password", value)
            elif state == "email":
                value = dialog.input("Telegram pide un correo electrónico de acceso")
                if not value:
                    return False
                res = remote.post("/api/email", value.strip())
            elif state == "email_code":
                value = dialog.input("Código recibido por correo", type=xbmcgui.INPUT_NUMERIC)
                if not value:
                    return False
                res = remote.post("/api/email_code", value.strip())
            elif state == "register":
                kodiutil.ok("Ese número no tiene cuenta de Telegram. Crea la cuenta desde el móvil primero.", TITLE)
                return False
            else:
                xbmc.sleep(1000)
                res = {"state": remote.status().get("state")}
        except remote.ServiceDown as exc:
            kodiutil.ok("Se perdió la conexión con el servicio: %s" % exc, TITLE)
            return False
        if res.get("error"):
            kodiutil.ok("Telegram: %s" % res["error"], TITLE)
        state = res.get("state") or remote.status().get("state")
    return state == "ready"


def disconnect():
    if not xbmcgui.Dialog().yesno(TITLE, "¿Desconectar la cuenta de Telegram de este dispositivo?"):
        return False
    try:
        remote.post("/api/logout")
    except remote.ServiceDown as exc:
        kodiutil.ok("No se pudo contactar con el servicio: %s" % exc, TITLE)
        return False
    kodiutil.notify("Telegram desconectado")
    return True


def show_status():
    try:
        st = remote.status()
    except remote.ServiceDown:
        kodiutil.ok("El servicio de Top Iris no está activo. Reinicia Kodi.", TITLE)
        return
    names = {"ready": "Conectado", "phone": "Esperando número", "code": "Esperando código",
             "password": "Esperando contraseña", "off": "Desconectado", "closed": "Desconectado"}
    kodiutil.ok("Estado: %s\nMotor instalado: %s\nPlataforma: %s%s" % (
        names.get(st.get("state"), st.get("state")), "Sí" if st.get("native") else "No",
        st.get("platform"), ("\nError: " + st["error"]) if st.get("error") else ""), TITLE)
