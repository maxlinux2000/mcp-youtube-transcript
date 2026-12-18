@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem Copyright (C) 2026 autor / author
rem Launches install.ps1 without fighting PowerShell's execution policy.
rem Accepts --service, --no-service, --uninstall, --home FOLDER, -y and --help.
setlocal
set "ARGS="
:siguiente
if "%~1"=="" goto ejecutar
if /i "%~1"=="--service" (
  set "ARGS=%ARGS% -Service"
) else if /i "%~1"=="--no-service" (
  set "ARGS=%ARGS% -NoService"
) else if /i "%~1"=="--uninstall" (
  set "ARGS=%ARGS% -Uninstall"
) else (
  set "ARGS=%ARGS% %1"
)
shift
goto siguiente
:ejecutar
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"%ARGS%
exit /b %ERRORLEVEL%
