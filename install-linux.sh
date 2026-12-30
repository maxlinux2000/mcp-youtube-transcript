#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
#
# Installer for the youtube-transcript MCP server on Linux (usually run through install.sh).
# Leaves the server ready in  $IA_DIR/MCP/youtube-transcript  (default ~/IA/MCP/...)
# for KASAII to start. It does NOT start it and creates NO service by default.
# Messages are in $KASAII_LANG (es, en, fr, it, de; English by default): see i18n/installer.*.txt
#
#   --home FOLDER   destination folder (what KASAII passes as {target})
#   --service       also create a systemd user service (use without KASAII)
#   --no-service    accepted, does nothing        -y   accepted (never asks anything)
#   --uninstall     remove the service and delete the folder
#
# Variables: IA_DIR, KASAII_LANG, KASAII_PYTHON, KASAII_TARGET, YT_MCP_PORT, YT_MCP_HOST.
set -euo pipefail

CARPETA="youtube-transcript"
LANZADOR_SH="start-mcp-$CARPETA.sh"
LANZADOR_BAT="start-mcp-$CARPETA.bat"
ENV_FILE="mcp-$CARPETA.env"
SERVICIO="youtube-mcp"                       # nombre de la unidad systemd (heredado)
IA_DIR="${IA_DIR:-$HOME/IA}"
DIR_ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR_SERVICIO="$HOME/.config/systemd/user"
ARCHIVO_SERVICIO="$DIR_SERVICIO/$SERVICIO.service"
MARCA_SERVICIO="install-linux.sh --service"   # distingue nuestra unidad de las antiguas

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

[[ "$(uname -s)" == "Linux" ]] || fallo wrong_os_linux
case "$DIR_INSTALL" in ""|"$HOME"|"$IA_DIR"|"$IA_DIR/MCP") fallo bad_path "$DIR_INSTALL" ;; esac
[[ "$DIR_INSTALL" == */MCP/* || "${DIR_INSTALL##*/}" == "$CARPETA" ]] || fallo bad_path "$DIR_INSTALL"

hay_systemctl() { command -v systemctl >/dev/null 2>&1; }

# Quita un servicio de usuario (el nuestro o el de una versión anterior)
quitar_servicio() {
  if hay_systemctl; then
    systemctl --user disable --now "$SERVICIO.service" >/dev/null 2>&1 || true
  fi
  rm -f "$ARCHIVO_SERVICIO"
  if hay_systemctl; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    systemctl --user reset-failed "$SERVICIO.service" >/dev/null 2>&1 || true
  fi
}

# Rastros de versiones anteriores del instalador (rutas que ya no se usan)
limpiar_rastros_antiguos() {
  rm -rf "$HOME/.local/share/youtube-mcp"
  rm -rf "$DIR_INSTALL/.estado.json" "$DIR_INSTALL/__pycache__"
  if [[ -f "$DIR_INSTALL/venv/pyvenv.cfg" ]]; then          # el venv se llamaba "venv"
    rm -rf "$DIR_INSTALL/venv"
  fi
  local m="$IA_DIR/MCP"                                      # versión que instalaba en ~/IA/MCP
  if [[ -f "$m/youtube_transcript_server.py" ]]; then
    rm -f "$m/youtube_transcript_server.py"
    rm -rf "$m/__pycache__"
    [[ -f "$m/venv/pyvenv.cfg" ]] && rm -rf "$m/venv"
    if [[ -f "$m/mcp.json" ]] && grep -q '"youtube-transcript"' "$m/mcp.json"; then
      rm -f "$m/mcp.json"
    fi
  fi
  rm -rf "/tmp/youtube-mcp-$(id -u)" "${XDG_RUNTIME_DIR:-/nonexistent}/youtube-mcp"  # descargas antiguas
}

# ---------- Desinstalar ----------
if (( UNINSTALL )); then
  quitar_servicio
  if [[ "$DIR_ORIGEN" -ef "$DIR_INSTALL" || -d "$DIR_INSTALL/.git" ]]; then
    # La carpeta es una copia del repositorio: se borra solo lo generado
    rm -rf "$DIR_INSTALL/.venv" "$DIR_INSTALL/venv" "$DIR_INSTALL/descargas" "$DIR_INSTALL/__pycache__"
    rm -f "$DIR_INSTALL/mcp.json" "$DIR_INSTALL/mcp.json.invalido"
    msg uninst_keep1; echo
    msg uninst_keep2 "$DIR_INSTALL"; echo
  else
    rm -rf "$DIR_INSTALL"
    msg uninst_all "$DIR_INSTALL"; echo
  fi
  limpiar_rastros_antiguos
  exit 0
fi

# ---------- Requisitos ----------
PYTHON=""
for c in "${KASAII_PYTHON:-}" python3.13 python3.12 python3.11 python3.10 python3; do
  [[ -n "$c" ]] || continue
  if command -v "$c" >/dev/null 2>&1 \
     && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$c"; break
  fi
done
[[ -n "$PYTHON" ]] || fallo no_python_linux

ARCHIVOS_BASE=(youtube_transcript_server.py youtube_library.py web/index.html web/player.html requirements.txt "$LANZADOR_SH" "$LANZADOR_BAT")
for f in "${ARCHIVOS_BASE[@]}"; do
  [[ -f "$DIR_ORIGEN/$f" ]] || fallo missing_file "$DIR_ORIGEN/$f"
done
[[ -f "$DIR_ORIGEN/i18n/en.json" ]] || fallo missing_file "$DIR_ORIGEN/i18n"

# ---------- Migración: servicios de versiones anteriores ----------
AJUSTES_ANTIGUOS=""
if [[ -f "$ARCHIVO_SERVICIO" ]]; then
  if grep -qE "(installer|install)-linux.sh --service" "$ARCHIVO_SERVICIO"; then
    # Servicio que el usuario pidió con --service: se conserva y se vuelve a crear al final
    SERVICE=1
    hay_systemctl && systemctl --user stop "$SERVICIO.service" >/dev/null 2>&1 || true
  else
    info old_svc_systemd "$SERVICIO.service"
    AJUSTES_ANTIGUOS="$(grep -E '^Environment=YT_MCP_(HOST|PORT)=' "$ARCHIVO_SERVICIO" | sed 's/^Environment=//' || true)"
    quitar_servicio
  fi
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
limpiar_rastros_antiguos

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
while IFS='=' read -r k v; do
  case "$k" in      # ajustes de la unidad antigua; solo los que no son el valor por defecto
    YT_MCP_HOST) [[ -n "$HOST_CFG" || "$v" == "127.0.0.1" ]] || HOST_CFG="$v" ;;
    YT_MCP_PORT) [[ -n "$PORT_CFG" || "$v" == "10005" ]] || PORT_CFG="$v" ;;
  esac
done <<< "$AJUSTES_ANTIGUOS"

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
  hay_systemctl || fallo need_systemd
  mkdir -p "$DIR_SERVICIO"
  info svc_creating_linux "$SERVICIO"
  cat > "$ARCHIVO_SERVICIO" <<UNIT
# Created by $MARCA_SERVICIO (removed with install-linux.sh --uninstall)
[Unit]
Description=youtube-transcript MCP server (Streamable HTTP)
After=network-online.target

[Service]
WorkingDirectory=$DIR_INSTALL
Environment=PYTHONUNBUFFERED=1
# The server exits every 7 days (code 75) and systemd restarts it: that is how yt-dlp gets updated
Environment=YT_MCP_MAX_UPTIME_DAYS=7
ExecStart=/bin/sh $DIR_INSTALL/$LANZADOR_SH
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT
  DESDE="$(date +%s)"
  systemctl --user daemon-reload
  systemctl --user enable "$SERVICIO.service" >/dev/null 2>&1
  systemctl --user restart "$SERVICIO.service"
  if ! loginctl enable-linger "${USER:-$(id -un)}" 2>/dev/null; then
    aviso linger_warn "${USER:-$(id -un)}"
  fi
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
    echo "✘ $(msg svc_timeout_linux "$SERVICIO")" >&2
    exit 1
  fi
  echo "  $(msg svc_status_linux "$SERVICIO")"
  echo "  $(msg svc_logs_linux "$SERVICIO")"
  echo "  $(msg svc_remove "$0")"
  exit 0
fi

echo
echo "✔ $(msg done_installed "$DIR_INSTALL")"
echo "  $(msg done_open)"
echo "  $(msg done_manual "$DIR_INSTALL/$LANZADOR_SH")"
