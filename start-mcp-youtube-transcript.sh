#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 <autor / author>
# start-mcp-youtube-transcript.sh: runs the server in the foreground.
# KASAII starts it (and stops it with SIGTERM); it can also be run by hand.
cd "$(dirname "$0")" || exit 1
if [ ! -x ./.venv/bin/python ]; then
  case "${KASAII_LANG:-en}" in
    es*) m="falta el entorno virtual .venv: ejecuta el instalador (install.sh)." ;;
    fr*) m="l'environnement virtuel .venv est introuvable : lancez l'installateur (install.sh)." ;;
    it*) m="manca l'ambiente virtuale .venv: esegui l'installer (install.sh)." ;;
    *)   m="the .venv virtual environment is missing: run the installer (install.sh)." ;;
  esac
  echo "[youtube-mcp] $m" >&2
  exit 1
fi
exec ./.venv/bin/python -X utf8 youtube_transcript_server.py "$@"
