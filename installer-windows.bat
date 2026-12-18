@echo off
rem Lanza installer-windows.ps1 sin pelearse con la politica de ejecucion de PowerShell.
rem Acepta --service, --no-service, --uninstall y --help (se traducen a los parametros de PowerShell).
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
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer-windows.ps1"%ARGS%
exit /b %ERRORLEVEL%
