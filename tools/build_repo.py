#!/usr/bin/env python3
"""Genera el repositorio Kodi de Top Iris en dist/.

    python tools/build_repo.py          # crea dist/
    python tools/build_repo.py --check  # solo comprueba (XML y sintaxis Python)

Estructura de salida (se publica tal cual en GitHub Pages):
    dist/addons.xml, dist/addons.xml.md5, dist/index.html
    dist/<id>/<id>-<versión>.zip            (lo que descarga Kodi)
    dist/repository.topiris-<versión>.zip   (para instalar desde "Añadir fuente")
"""
import hashlib
import os
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
ADDONS = ["plugin.video.topiris", "repository.topiris"]
SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode"}
SKIP_EXT = (".pyc", ".pyo", ".log")


def addon_info(addon_id):
    path = os.path.join(ROOT, addon_id, "addon.xml")
    tree = ET.parse(path)
    node = tree.getroot()
    if node.get("id") != addon_id:
        raise SystemExit("%s: el id de addon.xml (%s) no coincide con la carpeta" % (path, node.get("id")))
    version = node.get("version") or ""
    if not version:
        raise SystemExit("%s: falta version" % path)
    return node, version


def check(addon_id):
    base = os.path.join(ROOT, addon_id)
    for folder, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            full = os.path.join(folder, name)
            if name.endswith(".py"):
                with open(full, "rb") as fh:
                    compile(fh.read(), full, "exec")  # error de sintaxis -> se para
            elif name.endswith(".xml"):
                ET.parse(full)


def make_zip(addon_id, version, target):
    base = os.path.join(ROOT, addon_id)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if name.endswith(SKIP_EXT):
                    continue
                full = os.path.join(folder, name)
                rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
                zf.write(full, rel)
    return target


def main():
    only_check = "--check" in sys.argv
    infos = []
    for addon_id in ADDONS:
        check(addon_id)
        node, version = addon_info(addon_id)
        infos.append((addon_id, version, node))
        print("OK  %s %s" % (addon_id, version))
    if only_check:
        return

    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)
    links = []
    for addon_id, version, _ in infos:
        zip_path = os.path.join(DIST, addon_id, "%s-%s.zip" % (addon_id, version))
        make_zip(addon_id, version, zip_path)
        for asset in ("icon.png", "fanart.jpg"):
            src = os.path.join(ROOT, addon_id, asset)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(DIST, addon_id, asset))
        if addon_id.startswith("repository."):
            shutil.copy2(zip_path, os.path.join(DIST, os.path.basename(zip_path)))
            links.append(os.path.basename(zip_path))
        print("ZIP %s" % os.path.relpath(zip_path, ROOT))

    # addons.xml: el addon.xml de cada add-on dentro de <addons>
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<addons>"]
    for addon_id, _, _ in infos:
        with open(os.path.join(ROOT, addon_id, "addon.xml"), encoding="utf-8") as fh:
            text = fh.read().lstrip("﻿")
        if text.startswith("<?xml"):
            text = text.split("?>", 1)[1]
        parts.append(text.strip())
    parts.append("</addons>\n")
    data = "\n".join(parts).encode("utf-8")
    ET.fromstring(data)  # debe ser XML válido
    with open(os.path.join(DIST, "addons.xml"), "wb") as fh:
        fh.write(data)
    with open(os.path.join(DIST, "addons.xml.md5"), "w", encoding="ascii") as fh:
        fh.write(hashlib.md5(data).hexdigest())

    # index.html: Kodi lo lee como carpeta al usar "Añadir fuente"
    rows = "\n".join('<a href="%s">%s</a><br>' % (n, n) for n in links)
    with open(os.path.join(DIST, "index.html"), "w", encoding="utf-8") as fh:
        fh.write("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>Top Iris</title></head>"
                 "<body>\n%s\n</body></html>\n" % rows)
    with open(os.path.join(DIST, ".nojekyll"), "w") as fh:
        fh.write("")
    print("addons.xml listo (%d add-ons)" % len(infos))


if __name__ == "__main__":
    main()
