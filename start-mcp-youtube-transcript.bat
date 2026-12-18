@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 autor / author
rem start-mcp-youtube-transcript.bat: runs the server in the foreground.
rem KASAII starts it (and stops it with taskkill /T /F); it can also be run by hand.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto sinvenv
".venv\Scripts\python.exe" -X utf8 youtube_transcript_server.py %*
exit /b %ERRORLEVEL%
:sinvenv
setlocal
if not defined KASAII_LANG set "KASAII_LANG=en"
set "L=%KASAII_LANG%"
if /i "%L:~0,2%"=="es" (
  echo [youtube-mcp] falta el entorno virtual .venv: ejecuta el instalador ^(install.bat^). 1>&2
) else if /i "%L:~0,2%"=="fr" (
  echo [youtube-mcp] l'environnement virtuel .venv est introuvable : lancez l'installateur ^(install.bat^). 1>&2
) else if /i "%L:~0,2%"=="it" (
  echo [youtube-mcp] manca l'ambiente virtuale .venv: esegui l'installer ^(install.bat^). 1>&2
) else (
  echo [youtube-mcp] the .venv virtual environment is missing: run the installer ^(install.bat^). 1>&2
)
exit /b 1
