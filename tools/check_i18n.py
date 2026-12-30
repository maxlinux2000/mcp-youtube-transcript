#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
"""Comprueba las traducciones (falla si falta o sobra alguna clave).

 1. i18n/en.json, fr.json, it.json, de.json: mismas claves, mismos {marcadores}, y las claves son
    exactamente los textos pasados a t("...") en youtube_transcript_server.py y
    youtube_library.py, y los de T("...") / data-t / data-ph de web/*.html.
 2. i18n/installer.{es,en,fr,it,de}.txt: mismas claves y mismos %s, y las claves son las que
    usan los instaladores (msg / T).
Uso: python3 tools/check_i18n.py   (desde la raíz del repositorio o con la ruta como argumento)
"""
import ast, json, re, sys
from pathlib import Path

raiz = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
if not (raiz / "youtube_transcript_server.py").exists():
    raiz = Path(__file__).resolve().parent
errores = []
marcadores = lambda s: sorted(re.findall(r"\{(\w+)\}", s))

# --- servidor (y módulos que usan t() o el panel web)
usados = set()
def literales_t(ruta):
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    for n in ast.walk(arbol):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "t" and n.args:
            # el argumento puede ser varios literales pegados (ast ya los une)
            if isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                usados.add(n.args[0].value)
            else:
                errores.append(f"{ruta.name} línea {n.lineno}: t() con un argumento que no es un literal")
literales_t(raiz / "youtube_transcript_server.py")
if (raiz / "youtube_library.py").exists():
    literales_t(raiz / "youtube_library.py")
for web in sorted((raiz / "web").glob("*.html")) if (raiz / "web").is_dir() else []:
    codigo = web.read_text(encoding="utf-8")
    usados |= set(re.findall(r'\bT\(\s*"((?:[^"\\]|\\.)+)"', codigo))
    usados |= set(re.findall(r'\bdata-(?:t|ph)="([^"]+)"', codigo))
cat = {l: json.loads((raiz / "i18n" / f"{l}.json").read_text(encoding="utf-8")) for l in ("en", "fr", "it", "de")}
for l, d in cat.items():
    for k in usados - set(d): errores.append(f"{l}.json: falta la clave «{k[:60]}»")
    for k in set(d) - usados: errores.append(f"{l}.json: sobra la clave «{k[:60]}»")
    for k, v in d.items():
        if not v.strip(): errores.append(f"{l}.json: traducción vacía de «{k[:60]}»")
        if marcadores(k) != marcadores(v): errores.append(f"{l}.json: marcadores distintos en «{k[:60]}»")

# --- instaladores
def leer_txt(l):
    d = {}
    for n, linea in enumerate((raiz / "i18n" / f"installer.{l}.txt").read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip() or linea.startswith("#"): continue
        if "=" not in linea: errores.append(f"installer.{l}.txt:{n}: línea sin '='"); continue
        k, v = linea.split("=", 1); d[k] = v
    return d
txt = {l: leer_txt(l) for l in ("es", "en", "fr", "it", "de")}
usados_i = set()
for f in ("install-linux.sh", "install-macos.sh", "install.ps1"):
    codigo = (raiz / f).read_text(encoding="utf-8-sig")
    usados_i |= set(re.findall(r"\b(?:msg|info|aviso|fallo)\s+([a-z_0-9]+)", codigo)) | set(re.findall(r"\bT\s+'([a-z_0-9]+)'", codigo))
claves = set(txt["es"])
for l, d in txt.items():
    for k in claves - set(d): errores.append(f"installer.{l}.txt: falta «{k}»")
    for k in set(d) - claves: errores.append(f"installer.{l}.txt: sobra «{k}»")
    for k, v in d.items():
        if not v.strip(): errores.append(f"installer.{l}.txt: «{k}» vacío")
        if v.count("%s") != txt["es"].get(k, "").count("%s"): errores.append(f"installer.{l}.txt: %s distintos en «{k}»")
for k in usados_i - claves: errores.append(f"los instaladores usan «{k}» y no existe en el catálogo")
for k in claves - usados_i: errores.append(f"«{k}» está en el catálogo y ningún instalador lo usa")

if errores:
    print("FALLO de traducciones:"); [print(" -", e) for e in errores]; sys.exit(1)
print(f"Traducciones correctas: {len(usados)} textos del servidor x 4 idiomas, {len(claves)} del instalador x 5.")
