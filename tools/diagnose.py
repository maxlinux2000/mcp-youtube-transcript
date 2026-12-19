#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
"""Diagnóstico de pistas de subtítulos de un vídeo: qué ofrece YouTube y cuál elige el servidor.

Solo muestra idiomas y parámetros públicos (lang, tlang, kind, caps), nunca firmas ni tokens.
Ejecútalo con el Python del entorno virtual del servidor, desde la carpeta del repositorio o instalada:

    ~/IA/MCP/youtube-transcript/.venv/bin/python tools/diagnose.py "https://www.youtube.com/watch?v=..."
    (Windows: %USERPROFILE%\\IA\\MCP\\youtube-transcript\\.venv\\Scripts\\python.exe tools\\diagnose.py URL)
"""
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

raiz = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(raiz))
if len(sys.argv) != 2:
    sys.exit(__doc__)

import youtube_transcript_server as srv  # noqa: E402

yt_dlp, runtime_js = srv._cargar_yt_dlp()
opts = {"skip_download": True, "quiet": True, "no_warnings": True, "noplaylist": True}
if runtime_js:
    opts["js_runtimes"] = runtime_js
with yt_dlp.YoutubeDL(opts) as ydl:
    info = ydl.extract_info(sys.argv[1], download=False)


def resumen(fmts):
    f = srv._vtt(fmts)
    if not f:
        return "(sin vtt)"
    q = parse_qs(urlparse(f["url"]).query)
    return " ".join(f"{k}={q[k][-1]}" for k in ("lang", "tlang", "kind", "caps") if k in q) or "(sin parámetros)"


print("yt-dlp", yt_dlp.version.__version__, "| JS:", runtime_js)
print("título:", info.get("title"))
print("language (declarado por yt-dlp):", info.get("language"))
for nombre in ("subtitles", "automatic_captions"):
    datos = info.get(nombre) or {}
    print(f"\n{nombre}: {len(datos)} pistas")
    sin_tlang = [k for k, v in datos.items() if srv._vtt(v) and "tlang" not in srv._parametros(srv._vtt(v)["url"])]
    print("  sin tlang en la URL:", sin_tlang)
    for k, v in list(datos.items())[:6] + [(k, v) for k, v in datos.items() if k.endswith("-orig")]:
        print(f"  {k:12} {resumen(v)}")
print("\nelegir_pista ->", (lambda r: (r[1], r[2]) if r else None)(srv.elegir_pista(info)))
