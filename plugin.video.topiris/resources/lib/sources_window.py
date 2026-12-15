# -*- coding: utf-8 -*-
"""Ventana propia de la ficha: enlaces a la izquierda, póster y sinopsis a la derecha."""
import xbmcgui

from . import kodiutil

XML = "topiris-sources.xml"

ACTION_PREVIOUS_MENU = 10
ACTION_NAV_BACK = 92
ACTION_CONTEXT_MENU = 117   # menú contextual (pulsación larga de OK en Android TV)
ACTION_MOUSE_RIGHT = 101
LIST_ID = 100


class SourcesWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super(SourcesWindow, self).__init__(*args, **kwargs)
        self.entries = kwargs.get("entries") or []      # [(label, detalle)]
        self.props = kwargs.get("props") or {}
        self.context = kwargs.get("context")            # función sin argumentos (Favoritos)
        self.start = kwargs.get("start") or 0           # enlace en el que empieza el cursor
        self.choice = -1

    def onInit(self):
        for key, value in self.props.items():
            self.setProperty(key, value or "")
        control = self.getControl(LIST_ID)
        control.reset()
        items = []
        for label, detail in self.entries:
            li = xbmcgui.ListItem(label, detail or "")
            items.append(li)
        control.addItems(items)
        if self.start:
            control.selectItem(self.start)
        self.setFocusId(LIST_ID)

    def onClick(self, control_id):
        if control_id == LIST_ID:
            self.choice = self.getControl(LIST_ID).getSelectedPosition()
            self.close()

    def onAction(self, action):
        aid = action.getId()
        if aid in (ACTION_PREVIOUS_MENU, ACTION_NAV_BACK):
            self.close()
        elif aid in (ACTION_CONTEXT_MENU, ACTION_MOUSE_RIGHT) and self.context:
            self.context()


def choose(entries, props, context=None, start=0):
    """Muestra la ficha y devuelve el índice elegido (-1 si se sale con Atrás)."""
    win = SourcesWindow(XML, kodiutil.addon().getAddonInfo("path"), "Default", "1080i",
                        entries=entries, props=props, context=context, start=start)
    home = xbmcgui.Window(10000)
    home.setProperty("topiris_dialog", "1")  # el servicio sabe que seguimos dentro de Iris
    try:
        win.doModal()
    finally:
        home.clearProperty("topiris_dialog")
    choice = win.choice
    del win
    return choice
