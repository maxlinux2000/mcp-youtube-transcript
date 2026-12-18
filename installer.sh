#!/bin/sh
# Elige el instalador de este sistema (Linux o macOS) y le pasa los mismos argumentos.
# En Windows usa installer-windows.bat (o installer-windows.ps1).
d="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -s)" in
  Linux)  exec bash "$d/installer-linux.sh" "$@" ;;
  Darwin) exec bash "$d/installer-macos.sh" "$@" ;;
  *)      echo "Sistema no soportado por installer.sh: $(uname -s). En Windows usa installer-windows.bat." >&2
          exit 1 ;;
esac
