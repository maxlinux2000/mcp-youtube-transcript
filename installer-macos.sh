#!/bin/bash
# Instalador de youtube-transcript (servidor MCP) para macOS.
#
# Deja el servidor listo en  $IA_DIR/MCP/youtube-transcript  (por defecto ~/IA/MCP/...)
# para que lo arranque KASAII. NO lo arranca ni crea ningún servicio.
#
# Uso:
#   ./installer-macos.sh               instala o actualiza
#   ./installer-macos.sh --service     además crea un LaunchAgent (launchd) que lo mantiene
#                                      en marcha, para usarlo sin KASAII
#   ./installer-macos.sh --no-service  se acepta y no hace nada (es lo que ocurre por defecto)
#   ./installer-macos.sh --uninstall   quita el servicio y borra la carpeta
#
# Variables opcionales: IA_DIR (carpeta base, ~/IA). Al instalar por primera vez,
# YT_MCP_PORT y YT_MCP_HOST se guardan en mcp-youtube-transcript.env.
#
# Requiere Python 3.10 o superior (el que trae macOS es más antiguo):
#   brew install python     (https://brew.sh)   o el instalador de https://www.python.org
# Escrito para el bash 3.2 que incluye macOS.
set -euo pipefail

CARPETA="youtube-transcript"
LANZADOR_SH="start-mcp-$CARPETA.sh"
LANZADOR_BAT="start-mcp-$CARPETA.bat"
ENV_FILE="mcp-$CARPETA.env"
ETIQUETA="local.youtube-mcp"                  # etiqueta del LaunchAgent
IA_DIR="${IA_DIR:-$HOME/IA}"
DIR_INSTALL="$IA_DIR/MCP/$CARPETA"
DIR_ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR_AGENTES="$HOME/Library/LaunchAgents"
PLIST="$DIR_AGENTES/$ETIQUETA.plist"
LOG="$IA_DIR/logs/mcp-$CARPETA.log"
DOMINIO="gui/$(id -u)"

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

[[ "$(uname -s)" == "Darwin" ]] || fallo "este instalador es para macOS (usa installer-linux.sh o installer-windows.ps1)."
[[ "$DIR_INSTALL" == */MCP/"$CARPETA" ]] || fallo "ruta de instalación inesperada: $DIR_INSTALL"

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
    echo "Desinstalado: servicio, entorno virtual y archivos generados eliminados."
    echo "El código sigue en $DIR_INSTALL (es una copia del repositorio); bórralo a mano si no lo quieres."
  else
    rm -rf "$DIR_INSTALL"
    echo "Desinstalado: servicio y carpeta $DIR_INSTALL eliminados."
  fi
  exit 0
fi

# ---------- Requisitos ----------
PYTHON=""
for c in /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
         /opt/homebrew/bin/python3.10 /usr/local/bin/python3.13 /usr/local/bin/python3.12 \
         /usr/local/bin/python3.11 /usr/local/bin/python3.10 \
         python3.13 python3.12 python3.11 python3.10 python3; do
  command -v "$c" >/dev/null 2>&1 || continue
  # El python3 de /usr/bin es un atajo que abre el instalador de las Command Line Tools
  if [[ "$(command -v "$c")" == "/usr/bin/python3" ]] && ! xcode-select -p >/dev/null 2>&1; then
    continue
  fi
  if "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PYTHON="$c"; break
  fi
done
[[ -n "$PYTHON" ]] || fallo "hace falta Python 3.10 o superior. Instálalo con 'brew install python' (https://brew.sh) o desde https://www.python.org y vuelve a ejecutar."

for f in youtube_transcript_server.py requirements.txt "$LANZADOR_SH" "$LANZADOR_BAT"; do
  [[ -f "$DIR_ORIGEN/$f" ]] || fallo "no encuentro $DIR_ORIGEN/$f (el instalador debe estar junto a los demás archivos)."
done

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
rm -rf "$DIR_INSTALL/__pycache__"

# ---------- Entorno virtual ----------
VENV_PY="$DIR_INSTALL/.venv/bin/python"
if [[ -e "$VENV_PY" ]] && ! "$VENV_PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
  info "El entorno virtual existente no sirve; lo recreo"
  rm -rf "$DIR_INSTALL/.venv"
fi
if [[ ! -x "$VENV_PY" ]]; then
  info "Creando el entorno virtual (.venv)"
  "$PYTHON" -m venv "$DIR_INSTALL/.venv" || fallo "no pude crear el entorno virtual."
fi
info "Instalando dependencias (mcp, yt-dlp, deno)"
"$VENV_PY" -m pip install --quiet --upgrade pip
"$VENV_PY" -m pip install --quiet --upgrade -r "$DIR_INSTALL/requirements.txt"
info "  $("$DIR_INSTALL/.venv/bin/deno" --version | head -1)"

# ---------- Configuración (.env) y mcp.json ----------
HOST_CFG="${YT_MCP_HOST:-}"
PORT_CFG="${YT_MCP_PORT:-}"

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
  mkdir -p "$DIR_AGENTES" "$IA_DIR/logs"
  info "Creando el LaunchAgent $ETIQUETA"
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
  launchctl bootstrap "$DOMINIO" "$PLIST" || fallo "launchctl no pudo cargar $PLIST"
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
    echo "✔ Servicio activo en $URL_REAL"
  else
    echo "✘ El servicio no respondió en 90 s. Revisa el registro: $LOG" >&2
    exit 1
  fi
  echo "  Estado:  launchctl print $DOMINIO/$ETIQUETA"
  echo "  Registro: $LOG"
  echo "  Quitarlo: $0 --uninstall"
  exit 0
fi

echo
echo "✔ Instalado en $DIR_INSTALL"
echo "  Abre KASAII o pulsa ▶ en 🧠 → Servidores MCP."
echo "  (A mano, sin KASAII:  $DIR_INSTALL/$LANZADOR_SH   — o instala con --service)"
