#!/usr/bin/env bash
# Instalador de youtube-transcript (servidor MCP) para Linux.
#
# Deja el servidor listo en  $IA_DIR/MCP/youtube-transcript  (por defecto ~/IA/MCP/...)
# para que lo arranque KASAII. NO lo arranca ni crea ningún servicio.
#
# Uso:
#   ./installer-linux.sh               instala o actualiza
#   ./installer-linux.sh --service     además crea un servicio de usuario (systemd) que lo
#                                      mantiene en marcha, para usarlo sin KASAII
#   ./installer-linux.sh --no-service  se acepta y no hace nada (es lo que ocurre por defecto)
#   ./installer-linux.sh --uninstall   quita el servicio y borra la carpeta
#
# Variables opcionales: IA_DIR (carpeta base, ~/IA). Al instalar por primera vez,
# YT_MCP_PORT y YT_MCP_HOST se guardan en mcp-youtube-transcript.env.
set -euo pipefail

CARPETA="youtube-transcript"
LANZADOR_SH="start-mcp-$CARPETA.sh"
LANZADOR_BAT="start-mcp-$CARPETA.bat"
ENV_FILE="mcp-$CARPETA.env"
SERVICIO="youtube-mcp"                       # nombre de la unidad systemd (heredado)
IA_DIR="${IA_DIR:-$HOME/IA}"
DIR_INSTALL="$IA_DIR/MCP/$CARPETA"
DIR_ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR_SERVICIO="$HOME/.config/systemd/user"
ARCHIVO_SERVICIO="$DIR_SERVICIO/$SERVICIO.service"
MARCA_SERVICIO="installer-linux.sh --service"   # distingue nuestra unidad de las antiguas

info()  { echo "→ $*"; }
aviso() { echo "Aviso: $*" >&2; }
fallo() { echo "Error: $*" >&2; exit 1; }
usage() { awk 'NR>1 && /^set -/ {exit} NR>1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"; }

SERVICE=0
UNINSTALL=0
for arg in "$@"; do
  case "$arg" in
    --service)    SERVICE=1 ;;
    --no-service) ;;                       # aceptado por compatibilidad; no hace nada
    --uninstall)  UNINSTALL=1 ;;
    -h|--help)    usage; exit 0 ;;
    *)            fallo "opción desconocida: $arg (usa --help)" ;;
  esac
done

[[ "$(uname -s)" == "Linux" ]] || fallo "este instalador es para Linux (usa installer-macos.sh o installer-windows.ps1)."
[[ "$DIR_INSTALL" == */MCP/"$CARPETA" ]] || fallo "ruta de instalación inesperada: $DIR_INSTALL"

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
    echo "Desinstalado: servicio, entorno virtual y archivos generados eliminados."
    echo "El código sigue en $DIR_INSTALL (es una copia del repositorio); bórralo a mano si no lo quieres."
  else
    rm -rf "$DIR_INSTALL"
    echo "Desinstalado: servicio y carpeta $DIR_INSTALL eliminados."
  fi
  limpiar_rastros_antiguos
  exit 0
fi

# ---------- Requisitos ----------
PYTHON=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 \
     && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$c"; break
  fi
done
[[ -n "$PYTHON" ]] || fallo "hace falta Python 3.10 o superior (Debian/Ubuntu: sudo apt install python3 python3-venv)."

for f in youtube_transcript_server.py requirements.txt "$LANZADOR_SH" "$LANZADOR_BAT"; do
  [[ -f "$DIR_ORIGEN/$f" ]] || fallo "no encuentro $DIR_ORIGEN/$f (el instalador debe estar junto a los demás archivos)."
done

# ---------- Migración: servicios de versiones anteriores ----------
AJUSTES_ANTIGUOS=""
if [[ -f "$ARCHIVO_SERVICIO" ]]; then
  if grep -q "$MARCA_SERVICIO" "$ARCHIVO_SERVICIO"; then
    # Servicio que el usuario pidió con --service: se conserva y se vuelve a crear al final
    SERVICE=1
    hay_systemctl && systemctl --user stop "$SERVICIO.service" >/dev/null 2>&1 || true
  else
    info "Quitando el servicio systemd de una versión anterior ($SERVICIO.service)"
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
    aviso "el servidor está en marcha. Párala antes de reinstalar (maple mcp stop $CARPETA); los cambios se aplican al volver a arrancarlo."
  fi
fi

# ---------- Archivos ----------
info "Instalando en $DIR_INSTALL"
mkdir -p "$DIR_INSTALL"
for f in youtube_transcript_server.py requirements.txt "$LANZADOR_SH" "$LANZADOR_BAT"; do
  [[ "$DIR_ORIGEN/$f" -ef "$DIR_INSTALL/$f" ]] || cp "$DIR_ORIGEN/$f" "$DIR_INSTALL/$f"
done
chmod +x "$DIR_INSTALL/$LANZADOR_SH"
limpiar_rastros_antiguos

# ---------- Entorno virtual ----------
VENV_PY="$DIR_INSTALL/.venv/bin/python"
if [[ -e "$VENV_PY" ]] && ! "$VENV_PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
  info "El entorno virtual existente no sirve; lo recreo"
  rm -rf "$DIR_INSTALL/.venv"
fi
if [[ ! -x "$VENV_PY" ]]; then
  info "Creando el entorno virtual (.venv)"
  "$PYTHON" -m venv "$DIR_INSTALL/.venv" \
    || fallo "no pude crear el entorno virtual. En Debian/Ubuntu: sudo apt install python3-venv"
fi
info "Instalando dependencias (mcp, yt-dlp, deno)"
"$VENV_PY" -m pip install --quiet --upgrade pip
"$VENV_PY" -m pip install --quiet --upgrade -r "$DIR_INSTALL/requirements.txt"
info "  $("$DIR_INSTALL/.venv/bin/deno" --version | head -1)"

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
    echo "# Configuración de youtube-transcript: una línea CLAVE=valor por ajuste."
    echo "# Las variables de entorno tienen prioridad sobre este fichero."
    echo
    echo "# Dirección en la que escucha (solo local: el servidor no tiene autenticación)"
    if [[ -n "$HOST_CFG" ]]; then echo "YT_MCP_HOST=$HOST_CFG"; else echo "# YT_MCP_HOST=127.0.0.1"; fi
    echo "# Primer puerto a probar; si está ocupado usa el siguiente libre."
    echo "# Sin definir, reutiliza el de la vez anterior."
    if [[ -n "$PORT_CFG" ]]; then echo "YT_MCP_PORT=$PORT_CFG"; else echo "# YT_MCP_PORT=10005"; fi
    echo "# 0 = no actualizar yt-dlp al arrancar"
    echo "# YT_MCP_AUTOUPDATE=1"
    echo "# Cerrarse solo pasados N días (solo útil como servicio; 0 = nunca)"
    echo "# YT_MCP_MAX_UPTIME_DAYS=0"
  } > "$DIR_INSTALL/$ENV_FILE"
  info "Creado $ENV_FILE"
fi

if [[ ! -f "$DIR_INSTALL/mcp.json" ]]; then
  cat > "$DIR_INSTALL/mcp.json" <<JSON
{
  "name": "youtube-transcript",
  "display_name": "YouTube Transcript",
  "description": "Transcripción original de videos de YouTube (sin marcas de tiempo ni traducciones)",
  "url": "http://${HOST_CFG:-127.0.0.1}:${PORT_CFG:-10005}/mcp",
  "transport": "streamable-http",
  "enabled": true
}
JSON
  info "Creado mcp.json (el servidor lo reescribe en cada arranque con el puerto real)"
fi

# ---------- Servicio (solo con --service) ----------
if (( SERVICE )); then
  hay_systemctl || fallo "--service necesita systemd (systemctl)."
  mkdir -p "$DIR_SERVICIO"
  info "Creando el servicio de usuario $SERVICIO.service"
  cat > "$ARCHIVO_SERVICIO" <<UNIT
# Creado por $MARCA_SERVICIO (se quita con installer-linux.sh --uninstall)
[Unit]
Description=Servidor MCP de transcripciones de YouTube (Streamable HTTP)
After=network-online.target

[Service]
WorkingDirectory=$DIR_INSTALL
Environment=PYTHONUNBUFFERED=1
# El servidor se cierra cada 7 días (código 75) y systemd lo relanza: así se actualiza yt-dlp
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
    aviso "no pude activar 'linger'. Para que arranque sin sesión abierta: sudo loginctl enable-linger ${USER:-$(id -un)}"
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
    echo "✔ Servicio activo en $URL_REAL"
  else
    echo "✘ El servicio no respondió en 90 s. Revisa: journalctl --user -u $SERVICIO -e" >&2
    exit 1
  fi
  echo "  Estado:  systemctl --user status $SERVICIO"
  echo "  Logs:    journalctl --user -u $SERVICIO -f"
  echo "  Quitarlo: $0 --uninstall"
  exit 0
fi

echo
echo "✔ Instalado en $DIR_INSTALL"
echo "  Abre KASAII o pulsa ▶ en 🧠 → Servidores MCP."
echo "  (A mano, sin KASAII:  $DIR_INSTALL/$LANZADOR_SH   — o instala con --service)"
