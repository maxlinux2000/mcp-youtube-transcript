#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
#
# Installer for the youtube-transcript MCP server on macOS (usually run through install.sh).
# Leaves the server ready in  $IA_DIR/MCP/youtube-transcript  (default ~/IA/MCP/...)
# for KASAII to start. It does NOT start it and creates NO service by default.
# Messages are in $KASAII_LANG (es, en, fr, it, de; English by default): see i18n/installer.*.txt
#
#   --home FOLDER   destination folder (what KASAII passes as {target})
#   --service       also create a launchd LaunchAgent (use without KASAII)
#   --no-service    accepted, does nothing        -y   accepted (never asks anything)
#   --uninstall     remove the service and delete the folder
#
# Variables: IA_DIR, KASAII_LANG, KASAII_PYTHON, KASAII_TARGET, YT_MCP_PORT, YT_MCP_HOST.
set -euo pipefail

CARPETA="youtube-transcript"
LANZADOR_SH="start-mcp-$CARPETA.sh"
LANZADOR_BAT="start-mcp-$CARPETA.bat"
ENV_FILE="mcp-$CARPETA.env"
ETIQUETA="local.youtube-mcp"                  # etiqueta del LaunchAgent
IA_DIR="${IA_DIR:-$HOME/IA}"
DIR_ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR_AGENTES="$HOME/Library/LaunchAgents"
PLIST="$DIR_AGENTES/$ETIQUETA.plist"
LOG="$IA_DIR/logs/mcp-$CARPETA.log"
DOMINIO="gui/$(id -u)"

# ---------- Mensajes en el idioma de KASAII (i18n/installer.<idioma>.txt) ----------
LANG_K="${KASAII_LANG:-en}"; LANG_K="${LANG_K%%[-_]*}"
case "$LANG_K" in es|en|fr|it|de) ;; *) LANG_K="en" ;; esac
msg() {
  local clave="$1" fila="" l; shift
  for l in "$LANG_K" en es; do
    fila="$(grep "^$clave=" "$DIR_ORIGEN/i18n/installer.$l.txt" 2>/dev/null | head -n 1 || true)"
    [[ -n "$fila" ]] && break
  done
  fila="${fila#*=}"
  # shellcheck disable=SC2059
  printf -- "$fila" "$@"
}
info()  { echo "→ $(msg "$@")"; }
aviso() { echo "$(msg p_warn): $(msg "$@")" >&2; }
fallo() { echo "$(msg p_error): $(msg "$@")" >&2; exit 1; }

SERVICE=0
UNINSTALL=0
HOME_ARG=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --service)    SERVICE=1 ;;
    --no-service) ;;                       # aceptado por compatibilidad; no hace nada
    --uninstall)  UNINSTALL=1 ;;
    -y|--yes)     ;;                       # el instalador nunca pregunta
    --home)       [[ $# -ge 2 ]] || fallo bad_option "$1"; HOME_ARG="$2"; shift ;;
    --home=*)     HOME_ARG="${1#--home=}" ;;
    -h|--help)    msg usage; echo; exit 0 ;;
    *)            fallo bad_option "$1" ;;
  esac
  shift
done

DIR_INSTALL="${HOME_ARG:-${KASAII_TARGET:-$IA_DIR/MCP/$CARPETA}}"
case "$DIR_INSTALL" in /*) ;; *) DIR_INSTALL="$PWD/$DIR_INSTALL" ;; esac
DIR_INSTALL="${DIR_INSTALL%/}"

[[ "$(uname -s)" == "Darwin" ]] || fallo wrong_os_mac
case "$DIR_INSTALL" in ""|"$HOME"|"$IA_DIR"|"$IA_DIR/MCP") fallo bad_path "$DIR_INSTALL" ;; esac
[[ "$DIR_INSTALL" == */MCP/* || "${DIR_INSTALL##*/}" == "$CARPETA" ]] || fallo bad_path "$DIR_INSTALL"

# Quita el LaunchAgent (si existe)
quitar_servicio() {
  launchctl bootout "$DOMINIO/$ETIQUETA" >/dev/null 2>&1 \
    || launchctl unload "$PLIST" >/dev/null 2>&1 || true
  rm -f "$PLIST"
}

# ---------- Desinstalar ----------
if (( UNINSTALL )); then
  quitar_servicio
  if [[ "$DIR_ORIGEN" -ef "$DIR_INSTALL" || -d "$DIR_INSTALL/.git" ]]; then
    # La carpeta es una copia del repositorio: se borra solo lo generado
    rm -rf "$DIR_INSTALL/.venv" "$DIR_INSTALL/descargas" "$DIR_INSTALL/__pycache__"
    rm -f "$DIR_INSTALL/mcp.json" "$DIR_INSTALL/mcp.json.invalido"
    msg uninst_keep1; echo
    msg uninst_keep2 "$DIR_INSTALL"; echo
  else
    rm -rf "$DIR_INSTALL"
    msg uninst_all "$DIR_INSTALL"; echo
  fi
  exit 0
fi

# ---------- Requisitos ----------
PYTHON=""
for c in "${KASAII_PYTHON:-}" \
         /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
         /opt/homebrew/bin/python3.10 /usr/local/bin/python3.13 /usr/local/bin/python3.12 \
         /usr/local/bin/python3.11 /usr/local/bin/python3.10 \
         python3.13 python3.12 python3.11 python3.10 python3; do
  [[ -n "$c" ]] || continue
  command -v "$c" >/dev/null 2>&1 || continue
  # El python3 de /usr/bin es un atajo que abre el instalador de las Command Line Tools
  if [[ "$(command -v "$c")" == "/usr/bin/python3" ]] && ! xcode-select -p >/dev/null 2>&1; then
    continue
  fi
  if "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$c"; break
  fi
done
[[ -n "$PYTHON" ]] || fallo no_python_mac

ARCHIVOS_BASE=(youtube_transcript_server.py youtube_library.py web/index.html web/player.html requirements.txt "$LANZADOR_SH" "$LANZADOR_BAT")
for f in "${ARCHIVOS_BASE[@]}"; do
  [[ -f "$DIR_ORIGEN/$f" ]] || fallo missing_file "$DIR_ORIGEN/$f"
done
[[ -f "$DIR_ORIGEN/i18n/en.json" ]] || fallo missing_file "$DIR_ORIGEN/i18n"

# Si ya había un LaunchAgent nuestro (de un --service anterior), se conserva y se recrea al final
if [[ -f "$PLIST" ]]; then
  SERVICE=1
  launchctl bootout "$DOMINIO/$ETIQUETA" >/dev/null 2>&1 || true
fi

# Aviso si el servidor ya está en marcha (p. ej. lanzado por KASAII)
if [[ -f "$DIR_INSTALL/mcp.json" ]]; then
  if "$PYTHON" - "$DIR_INSTALL/mcp.json" <<'PY' 2>/dev/null
import json, socket, sys
from urllib.parse import urlparse
u = urlparse(json.load(open(sys.argv[1]))["url"])
socket.create_connection((u.hostname, u.port), timeout=0.5).close()
PY
  then
    aviso running_warn "$CARPETA"
  fi
fi

# ---------- Archivos ----------
info installing_in "$DIR_INSTALL"
mkdir -p "$DIR_INSTALL" "$DIR_INSTALL/i18n" "$DIR_INSTALL/web"
for f in "${ARCHIVOS_BASE[@]}"; do
  [[ "$DIR_ORIGEN/$f" -ef "$DIR_INSTALL/$f" ]] || cp "$DIR_ORIGEN/$f" "$DIR_INSTALL/$f"
done
for f in "$DIR_ORIGEN"/i18n/*; do
  [[ "$f" -ef "$DIR_INSTALL/i18n/$(basename "$f")" ]] || cp "$f" "$DIR_INSTALL/i18n/"
done
chmod +x "$DIR_INSTALL/$LANZADOR_SH"
rm -rf "$DIR_INSTALL/__pycache__"

# ---------- Entorno virtual ----------
VENV_PY="$DIR_INSTALL/.venv/bin/python"
if [[ -e "$VENV_PY" ]] && ! "$VENV_PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
  info venv_bad
  rm -rf "$DIR_INSTALL/.venv"
fi
if [[ ! -x "$VENV_PY" ]]; then
  info venv_create
  "$PYTHON" -m venv "$DIR_INSTALL/.venv" || fallo venv_fail_linux
fi
info deps
"$VENV_PY" -m pip install --quiet --upgrade pip || fallo pip_fail
"$VENV_PY" -m pip install --quiet --upgrade -r "$DIR_INSTALL/requirements.txt" || fallo pip_fail
echo "  $("$DIR_INSTALL/.venv/bin/deno" --version | head -1)"

# ---------- Configuración (.env) y mcp.json ----------
HOST_CFG="${YT_MCP_HOST:-}"
PORT_CFG="${YT_MCP_PORT:-}"

if [[ ! -f "$DIR_INSTALL/$ENV_FILE" ]]; then
  {
    msg env_c1; echo
    msg env_c2; echo
    echo
    msg env_c3; echo
    if [[ -n "$HOST_CFG" ]]; then echo "YT_MCP_HOST=$HOST_CFG"; else echo "# YT_MCP_HOST=127.0.0.1"; fi
    msg env_c4; echo
    msg env_c5; echo
    if [[ -n "$PORT_CFG" ]]; then echo "YT_MCP_PORT=$PORT_CFG"; else echo "# YT_MCP_PORT=10005"; fi
    msg env_c6; echo
    echo "# YT_MCP_AUTOUPDATE=1"
    msg env_c7; echo
    echo "# YT_MCP_MAX_UPTIME_DAYS=0"
    msg env_c8; echo
    echo "# YT_MCP_LLM_URL=http://127.0.0.1:8080/v1"
    msg env_c9; echo
    echo "# YT_MCP_LIBRARY=1"
    echo "# YT_MCP_LIBRARY_MAX_GB=5"
  } > "$DIR_INSTALL/$ENV_FILE"
  info env_created "$ENV_FILE"
fi

# mcp.json inicial: el servidor lo reescribe en cada arranque con el puerto real
if [[ ! -f "$DIR_INSTALL/mcp.json" ]]; then
  cat > "$DIR_INSTALL/mcp.json" <<JSON
{
  "name": "youtube-transcript",
  "display_name": {"es": "Vídeos", "en": "Videos", "fr": "Vidéos", "it": "Video", "de": "Videos"},
  "description": {"es": "Transcripción original de videos de YouTube, sin marcas de tiempo ni traducciones", "en": "Original transcript of YouTube videos, without timestamps or translations", "fr": "Transcription originale des vidéos YouTube, sans horodatage ni traduction", "it": "Trascrizione originale dei video di YouTube, senza marcatori temporali né traduzioni", "de": "Originaltranskript von YouTube-Videos, ohne Zeitmarken und ohne Übersetzungen"},
  "icon": "📝",
  "url": "http://${HOST_CFG:-127.0.0.1}:${PORT_CFG:-10005}/mcp",
  "transport": "streamable-http",
  "enabled": true
}
JSON
  info mcp_created
fi

# ---------- Servicio (solo con --service) ----------
if (( SERVICE )); then
  mkdir -p "$DIR_AGENTES" "$IA_DIR/logs"
  info svc_creating_mac "$ETIQUETA"
  # Con plistlib el XML siempre sale válido, aunque la ruta tenga espacios o símbolos
  "$VENV_PY" - "$PLIST" "$ETIQUETA" "$DIR_INSTALL" "$DIR_INSTALL/$LANZADOR_SH" "$LOG" <<'PY'
import plistlib, sys
ruta, etiqueta, carpeta, lanzador, log = sys.argv[1:6]
datos = {
    "Label": etiqueta,
    "ProgramArguments": ["/bin/sh", lanzador],
    "WorkingDirectory": carpeta,
    "RunAtLoad": True,
    "KeepAlive": True,
    "ThrottleInterval": 5,
    "ProcessType": "Background",
    # El servidor se cierra cada 7 días (código 75) y launchd lo relanza: así se actualiza yt-dlp
    "EnvironmentVariables": {"PYTHONUNBUFFERED": "1", "YT_MCP_MAX_UPTIME_DAYS": "7"},
    "StandardOutPath": log,
    "StandardErrorPath": log,
}
with open(ruta, "wb") as f:
    plistlib.dump(datos, f)
PY
  DESDE="$(date +%s)"
  launchctl bootout "$DOMINIO/$ETIQUETA" >/dev/null 2>&1 || true
  launchctl bootstrap "$DOMINIO" "$PLIST" || fallo launchctl_fail "$PLIST"
  launchctl enable "$DOMINIO/$ETIQUETA" >/dev/null 2>&1 || true
  launchctl kickstart -k "$DOMINIO/$ETIQUETA" >/dev/null 2>&1 || true
  # (el código Python va en una variable: el bash 3.2 de macOS no digiere
  #  documentos heredoc dentro de $(...))
  ESPERA_PY='
import json, os, socket, sys, time
ruta, desde = sys.argv[1], float(sys.argv[2])
for _ in range(90):
    try:
        if os.stat(ruta).st_mtime >= desde:
            url = json.load(open(ruta))["url"]
            host, puerto = url.split("//")[1].split("/")[0].rsplit(":", 1)
            socket.create_connection((host, int(puerto)), timeout=0.5).close()
            print(url)
            break
    except (OSError, ValueError, KeyError):
        pass
    time.sleep(1)
'
  URL_REAL="$("$VENV_PY" -c "$ESPERA_PY" "$DIR_INSTALL/mcp.json" "$DESDE" || true)"
  echo
  if [[ -n "$URL_REAL" ]]; then
    echo "✔ $(msg svc_ok "$URL_REAL")"
  else
    echo "✘ $(msg svc_timeout_log "$LOG")" >&2
    exit 1
  fi
  echo "  $(msg svc_status_mac "$DOMINIO/$ETIQUETA")"
  echo "  $(msg svc_log "$LOG")"
  echo "  $(msg svc_remove "$0")"
  exit 0
fi

echo
echo "✔ $(msg done_installed "$DIR_INSTALL")"
echo "  $(msg done_open)"
echo "  $(msg done_manual "$DIR_INSTALL/$LANZADOR_SH")"
