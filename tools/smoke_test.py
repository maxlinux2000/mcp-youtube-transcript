#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
"""Prueba de humo multiplataforma: arranca el servidor instalado como lo hace KASAII
(/bin/sh start-*.sh o cmd /c start-*.bat), comprueba mcp.json + puerto, /ping, tools/list,
la segunda instancia y la parada limpia. Solo usa la biblioteca estándar.

    python tools/smoke_test.py <carpeta instalada>   (p. ej. ~/IA/MCP/youtube-transcript)
"""
import json, os, signal, socket, subprocess, sys, time, urllib.request
from pathlib import Path

d = Path(sys.argv[1]).expanduser().resolve()
win = os.name == "nt"
lanzador = d / ("start-mcp-youtube-transcript.bat" if win else "start-mcp-youtube-transcript.sh")
fallos = []


def ok(nombre, cond, detalle=""):
    print(("  OK    " if cond else "  FALLO ") + nombre + (f"  [{detalle}]" if detalle else ""))
    if not cond:
        fallos.append(nombre)


def arrancar(log):
    env = dict(os.environ, PYTHONUNBUFFERED="1", YT_MCP_AUTOUPDATE=os.environ.get("YT_MCP_AUTOUPDATE", "0"))
    if win:
        return subprocess.Popen(["cmd", "/c", str(lanzador)], cwd=d, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, env=env,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
    return subprocess.Popen(["/bin/sh", str(lanzador)], cwd=d, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, env=env, start_new_session=True)


def responde(puerto):
    try:
        socket.create_connection(("127.0.0.1", puerto), timeout=0.3).close()
        return True
    except OSError:
        return False


def parar(p):
    if win:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(p.pid, signal.SIGTERM)
    try:
        p.wait(15)
    except subprocess.TimeoutExpired:
        if not win:
            os.killpg(p.pid, signal.SIGKILL)


def rpc(url, metodo, params=None):
    cuerpo = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params or {}}).encode()
    peticion = urllib.request.Request(url, cuerpo, {"Content-Type": "application/json",
                                                    "Accept": "application/json, text/event-stream"})
    return json.loads(urllib.request.urlopen(peticion, timeout=30).read())


ok("existe el lanzador", lanzador.is_file(), str(lanzador))
ok("existe el entorno virtual", (d / ".venv").is_dir())
ok("existen las traducciones", (d / "i18n" / "en.json").is_file())
ok("existen la biblioteca y su panel", (d / "youtube_library.py").is_file() and (d / "web" / "index.html").is_file() and (d / "web" / "player.html").is_file())
if fallos:
    sys.exit(1)

ruta = d / "mcp.json"
antes = ruta.stat().st_mtime_ns if ruta.exists() else 0
log = open(d / "smoke_test.log", "wb")
p = arrancar(log)
try:
    t0, url = time.time(), None
    while time.time() - t0 < 25:
        try:
            if ruta.exists() and ruta.stat().st_mtime_ns != antes:
                url = json.loads(ruta.read_text(encoding="utf-8-sig"))["url"]
                if responde(int(url.rsplit(":", 1)[1].split("/")[0])):
                    break
        except (OSError, ValueError, KeyError):
            pass
        url = None
        time.sleep(0.1)
    ok("mcp.json cambia y el puerto responde en < 25 s", url is not None, f"{time.time() - t0:.1f} s")
    if url:
        puerto = int(url.rsplit(":", 1)[1].split("/")[0])
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
        ok("mcp.json con display_name/description en 5 idiomas",
           all(isinstance(datos.get(k), dict) and set(datos[k]) == {"es", "en", "fr", "it", "de"}
               for k in ("display_name", "description")))
        ping = json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            url[:-4] + "/ping", timeout=5).read())
        ok("/ping identifica al servidor", ping.get("server") == "youtube-transcript", str(ping))
        nombres = [x["name"] for x in rpc(url, "tools/list")["result"]["tools"]]
        ok("tools/list devuelve get_youtube_transcript", "get_youtube_transcript" in nombres)
        p2 = arrancar(open(d / "smoke_test2.log", "wb"))
        try:
            rc = p2.wait(20)
        except subprocess.TimeoutExpired:
            rc = None
            parar(p2)
        ok("una segunda instancia sale con error", rc not in (None, 0), f"código {rc}")
finally:
    parar(p)
time.sleep(0.5)
if url:
    ok("tras parar, el puerto está cerrado", not responde(puerto))
print("\n" + ("TODO CORRECTO" if not fallos else f"FALLARON {len(fallos)}: " + "; ".join(fallos)))
sys.exit(1 if fallos else 0)
