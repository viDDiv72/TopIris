#!/usr/bin/env python3
"""Genera un canal del repositorio Kodi de Iris.

    python tools/build_repo.py --check
        Solo comprueba (sintaxis Python, XML y número de versión).

    python tools/build_repo.py --out dist [--plugin-root RUTA]
        Crea un canal en --out. El add-on se toma de --plugin-root (por defecto,
        este repositorio); los dos add-ons de repositorio siempre de aquí.

La CI genera dos canales y los publica en GitHub Pages:
    dist/        canal Estable  (última versión publicada)
    dist/beta/   canal Beta     (lo último de main, betas incluidas)

Números de versión (ver README):
    publicada  X.Y.Z        p. ej. 1.2.3
    beta       X.Y.Z~betaN  p. ej. 1.2.3~beta1  (Kodi la ordena antes que 1.2.3)
"""
import argparse
import hashlib
import os
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = "plugin.video.topiris"
REPOS = ["repository.topiris", "repository.topiris.beta"]
SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode"}
SKIP_EXT = (".pyc", ".pyo", ".log")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(~beta\d+)?$")


def read_addon(src):
    path = os.path.join(src, "addon.xml")
    node = ET.parse(path).getroot()
    addon_id = os.path.basename(os.path.normpath(src))
    if node.get("id") != addon_id:
        raise SystemExit("%s: el id (%s) no coincide con la carpeta" % (path, node.get("id")))
    version = node.get("version") or ""
    if not VERSION_RE.match(version):
        raise SystemExit("%s: versión '%s' no válida (usa X.Y.Z o X.Y.Z~betaN)" % (path, version))
    return addon_id, version


def check(src):
    for folder, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            full = os.path.join(folder, name)
            if name.endswith(".py"):
                with open(full, "rb") as fh:
                    compile(fh.read(), full, "exec")  # error de sintaxis -> se para
            elif name.endswith(".xml"):
                ET.parse(full)


def make_zip(src, addon_id, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if name.endswith(SKIP_EXT):
                    continue
                full = os.path.join(folder, name)
                rel = os.path.relpath(full, src).replace(os.sep, "/")
                zf.write(full, addon_id + "/" + rel)


def addon_xml_text(src):
    with open(os.path.join(src, "addon.xml"), encoding="utf-8") as fh:
        text = fh.read().lstrip("﻿")
    if text.startswith("<?xml"):
        text = text.split("?>", 1)[1]
    return text.strip()


def build(out, plugin_root, repos=tuple(REPOS)):
    sources = [os.path.join(plugin_root, PLUGIN)] + [os.path.join(ROOT, r) for r in repos]
    infos = []
    for src in sources:
        check(src)
        infos.append((src,) + read_addon(src))

    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    links = []
    for src, addon_id, version in infos:
        zip_path = os.path.join(out, addon_id, "%s-%s.zip" % (addon_id, version))
        make_zip(src, addon_id, zip_path)
        for asset in ("iris_logo.png", "iris_logo2.png", "iris_fanart.jpg"):
            if os.path.exists(os.path.join(src, asset)):
                shutil.copy2(os.path.join(src, asset), os.path.join(out, addon_id, asset))
        if addon_id in repos:
            shutil.copy2(zip_path, os.path.join(out, os.path.basename(zip_path)))
            links.append(os.path.basename(zip_path))
        print("ZIP %s %s" % (addon_id, version))

    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', "<addons>"]
    parts += [addon_xml_text(src) for src, _, _ in infos]
    parts.append("</addons>\n")
    data = "\n".join(parts).encode("utf-8")
    ET.fromstring(data)  # debe ser XML válido
    with open(os.path.join(out, "addons.xml"), "wb") as fh:
        fh.write(data)
    with open(os.path.join(out, "addons.xml.md5"), "w", encoding="ascii") as fh:
        fh.write(hashlib.md5(data).hexdigest())

    # index.html: Kodi lo lee como carpeta al usar "Añadir fuente"
    rows = "\n".join('<a href="%s">%s</a><br>' % (n, n) for n in links)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as fh:
        fh.write("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>Iris</title></head>"
                 "<body>\n%s\n</body></html>\n" % rows)
    open(os.path.join(out, ".nojekyll"), "w").close()
    print("Canal listo en %s (Iris %s)" % (out, infos[0][2]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--plugin-root", default=ROOT)
    ap.add_argument("--sin-beta", action="store_true", help="el canal Estable no lista el repositorio Beta")
    args = ap.parse_args()
    if args.check:
        for src in [os.path.join(ROOT, PLUGIN)] + [os.path.join(ROOT, r) for r in REPOS]:
            check(src)
            print("OK  %s %s" % read_addon(src))
        return
    repos = [r for r in REPOS if not (args.sin_beta and r.endswith(".beta"))]
    build(os.path.abspath(args.out), os.path.abspath(args.plugin_root), repos)


if __name__ == "__main__":
    main()
