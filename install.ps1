# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
<#
.SYNOPSIS
Installer for the youtube-transcript MCP server on Windows (usually run through install.bat).

.DESCRIPTION
Leaves the server ready in  %IA_DIR%\MCP\youtube-transcript  (default %USERPROFILE%\IA\MCP\...)
for KASAII to start. It does NOT start it and creates NO service by default.
Messages are in KASAII_LANG (es, en, fr, it, de; English by default): see i18n\installer.*.txt

  -Target FOLDER   destination folder (what KASAII passes as {target}); also --home FOLDER
  -Service         also create a scheduled task at logon (use without KASAII); also --service
  -NoService       accepted, does nothing; also --no-service
  -Uninstall       remove the task and delete the folder; also --uninstall
  -Y               accepted (the installer never asks anything)

Variables: IA_DIR, KASAII_LANG, KASAII_PYTHON, KASAII_TARGET, YT_MCP_PORT, YT_MCP_HOST.
Requires Python 3.10 or newer.
#>
[CmdletBinding()]
param(
    [string]$Target,
    [switch]$Service,
    [switch]$NoService,
    [switch]$Uninstall,
    [switch]$Y,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Resto
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$Carpeta     = 'youtube-transcript'
$LanzadorBat = "start-mcp-$Carpeta.bat"
$LanzadorSh  = "start-mcp-$Carpeta.sh"
$EnvFile     = "mcp-$Carpeta.env"
$Tarea       = 'youtube-mcp'
if ($env:IA_DIR) { $IaDir = $env:IA_DIR } else { $IaDir = Join-Path $env:USERPROFILE 'IA' }
$DirOrigen   = $PSScriptRoot
$Log         = Join-Path (Join-Path $IaDir 'logs') "mcp-$Carpeta.log"
$Archivos    = @('youtube_transcript_server.py', 'youtube_library.py', 'web\index.html', 'web\player.html', 'requirements.txt', $LanzadorBat, $LanzadorSh)
$Ok = [string][char]0x2714
$Ko = [string][char]0x2718
$Flecha = [string][char]0x2192

# ---------- Mensajes en el idioma de KASAII (i18n\installer.<idioma>.txt) ----------
$LangK = 'en'
if ($env:KASAII_LANG) { $LangK = $env:KASAII_LANG.Split('-')[0].Split('_')[0].ToLower() }
if (@('es', 'en', 'fr', 'it', 'de') -notcontains $LangK) { $LangK = 'en' }

function T {
    $clave = $args[0]
    $vals = @()
    if ($args.Count -gt 1) { $vals = $args[1..($args.Count - 1)] }
    $fila = $null
    foreach ($l in @($LangK, 'en', 'es')) {
        $f = Join-Path $DirOrigen "i18n\installer.$l.txt"
        if (Test-Path -LiteralPath $f) {
            foreach ($linea in [System.IO.File]::ReadAllLines($f, [System.Text.Encoding]::UTF8)) {
                if ($linea.StartsWith($clave + '=')) { $fila = $linea.Substring($clave.Length + 1); break }
            }
        }
        if ($null -ne $fila) { break }
    }
    if ($null -eq $fila) { $fila = $clave }
    $fila = $fila.Replace('\n', "`n")
    $partes = $fila -split '%s'
    $res = $partes[0]
    for ($i = 1; $i -lt $partes.Count; $i++) {
        $v = ''
        if (($i - 1) -lt $vals.Count) { $v = [string]$vals[$i - 1] }
        $res = $res + $v + $partes[$i]
    }
    return $res
}

function Info($m)  { Write-Host "$Flecha $m" }
function Aviso($m) { Write-Host ((T 'p_warn') + ': ' + $m) -ForegroundColor Yellow }
function Fallo($m) { Write-Host ((T 'p_error') + ': ' + $m) -ForegroundColor Red; exit 1 }

# Acepta tambien la forma --service / --no-service / --uninstall / --home X del resto de instaladores
for ($i = 0; $i -lt $Resto.Count; $i++) {
    $a = $Resto[$i]
    if ($a -eq '--service')         { $Service = $true }
    elseif ($a -eq '--no-service')  { $NoService = $true }
    elseif ($a -eq '--uninstall')   { $Uninstall = $true }
    elseif ($a -eq '-y' -or $a -eq '--yes') { $Y = $true }
    elseif ($a -eq '--home') {
        $i++
        if ($i -ge $Resto.Count) { Fallo (T 'bad_option' $a) }
        $Target = $Resto[$i]
    }
    elseif ($a.StartsWith('--home=')) { $Target = $a.Substring(7) }
    elseif ($a -eq '--help' -or $a -eq '-h') { Write-Host (T 'usage'); exit 0 }
    else { Fallo (T 'bad_option' $a) }
}

# ---------- Carpeta de destino ----------
if (-not $Target) { $Target = $env:KASAII_TARGET }
if (-not $Target) { $Target = Join-Path (Join-Path $IaDir 'MCP') $Carpeta }
if (-not [System.IO.Path]::IsPathRooted($Target)) { $Target = Join-Path (Get-Location).Path $Target }
$DirInstall = [System.IO.Path]::GetFullPath($Target).TrimEnd('\')
$prohibidas = @($env:USERPROFILE, $IaDir, (Join-Path $IaDir 'MCP'), [System.IO.Path]::GetPathRoot($DirInstall))
foreach ($p in $prohibidas) {
    if ($p -and ($DirInstall.TrimEnd('\') -ieq $p.TrimEnd('\'))) { Fallo (T 'bad_path' $DirInstall) }
}
if (-not (($DirInstall -like '*\MCP\*') -or ((Split-Path -Leaf $DirInstall) -ieq $Carpeta))) {
    Fallo (T 'bad_path' $DirInstall)
}

function Misma-Ruta($a, $b) {
    if (-not (Test-Path -LiteralPath $a)) { return $false }
    if (-not (Test-Path -LiteralPath $b)) { return $false }
    $ra = (Resolve-Path -LiteralPath $a).ProviderPath.TrimEnd('\')
    $rb = (Resolve-Path -LiteralPath $b).ProviderPath.TrimEnd('\')
    return ($ra -ieq $rb)
}

function Escribir-Texto($ruta, $texto) {
    # UTF-8 sin BOM (Set-Content -Encoding UTF8 lo anade en Windows PowerShell 5.1)
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($ruta, $texto, $utf8)
}

function Procesos-Del-Venv {
    # Procesos cuyo ejecutable esta en el .venv del servidor (el propio servidor, deno...)
    $venv = (Join-Path $DirInstall '.venv') + '\'
    foreach ($p in @(Get-Process -ErrorAction SilentlyContinue)) {
        $ruta = $null
        try { $ruta = $p.Path } catch { }     # algunos procesos protegidos no dejan leer la ruta
        if ($ruta -and $ruta.StartsWith($venv, [System.StringComparison]::OrdinalIgnoreCase)) { $p }
    }
}

function Quitar-Tarea {
    if (Get-Command Get-ScheduledTask -ErrorAction SilentlyContinue) {
        $t = Get-ScheduledTask -TaskName $Tarea -ErrorAction SilentlyContinue
        if ($t) {
            Stop-ScheduledTask -TaskName $Tarea -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskName $Tarea -Confirm:$false
        }
    }
    # Restos de un script de arranque en la carpeta Inicio
    $inicio = [Environment]::GetFolderPath('Startup')
    if ($inicio) {
        Get-ChildItem -LiteralPath $inicio -Filter 'youtube-mcp*' -ErrorAction SilentlyContinue |
            Remove-Item -Force -ErrorAction SilentlyContinue
    }
}

# ---------- Desinstalar ----------
if ($Uninstall) {
    Quitar-Tarea
    Procesos-Del-Venv | ForEach-Object { try { $_.Kill() } catch { } }
    Start-Sleep -Seconds 1
    try {
        if ((Misma-Ruta $DirOrigen $DirInstall) -or (Test-Path -LiteralPath (Join-Path $DirInstall '.git'))) {
            # La carpeta es una copia del repositorio: se borra solo lo generado
            foreach ($n in @('.venv', 'venv', 'descargas', '__pycache__')) {
                Remove-Item -LiteralPath (Join-Path $DirInstall $n) -Recurse -Force -ErrorAction SilentlyContinue
            }
            foreach ($n in @('mcp.json', 'mcp.json.invalido')) {
                Remove-Item -LiteralPath (Join-Path $DirInstall $n) -Force -ErrorAction SilentlyContinue
            }
            Write-Host (T 'uninst_keep1')
            Write-Host (T 'uninst_keep2' $DirInstall)
        } else {
            if (Test-Path -LiteralPath $DirInstall) {
                Remove-Item -LiteralPath $DirInstall -Recurse -Force
            }
            Write-Host (T 'uninst_all' $DirInstall)
        }
    } catch {
        Fallo (T 'uninst_fail_win' $_.Exception.Message)
    }
    exit 0
}

# ---------- Requisitos ----------
function Buscar-Python {
    $candidatos = @()
    if ($env:KASAII_PYTHON) { $candidatos += @{ Exe = $env:KASAII_PYTHON; Extra = @() } }
    $candidatos += @{ Exe = 'py';      Extra = @('-3') }
    $candidatos += @{ Exe = 'python';  Extra = @() }
    $candidatos += @{ Exe = 'python3'; Extra = @() }
    foreach ($c in $candidatos) {
        if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
        $extra = $c.Extra
        try {
            $v = & $c.Exe @extra -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if (($LASTEXITCODE -eq 0) -and $v -and ([version]"$v" -ge [version]'3.10')) { return $c }
        } catch { }
    }
    return $null
}

$Py = Buscar-Python
if (-not $Py) { Fallo (T 'no_python_win') }
$PyExtra = $Py.Extra

foreach ($f in $Archivos) {
    if (-not (Test-Path -LiteralPath (Join-Path $DirOrigen $f))) {
        Fallo (T 'missing_file' (Join-Path $DirOrigen $f))
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $DirOrigen 'i18n\en.json'))) {
    Fallo (T 'missing_file' (Join-Path $DirOrigen 'i18n'))
}

# Si ya habia una tarea nuestra (de un --service anterior), se conserva y se recrea al final
if (Get-Command Get-ScheduledTask -ErrorAction SilentlyContinue) {
    if (Get-ScheduledTask -TaskName $Tarea -ErrorAction SilentlyContinue) {
        $Service = $true
        Stop-ScheduledTask -TaskName $Tarea -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 1
    }
}

# En Windows no se pueden reemplazar los paquetes de un entorno virtual en uso
if (@(Procesos-Del-Venv).Count -gt 0) {
    Fallo (T 'win_running' $Carpeta)
}

# ---------- Archivos ----------
Info (T 'installing_in' $DirInstall)
New-Item -ItemType Directory -Force -Path $DirInstall | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DirInstall 'i18n') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DirInstall 'web') | Out-Null
foreach ($f in $Archivos) {
    $origen = Join-Path $DirOrigen $f
    $destino = Join-Path $DirInstall $f
    if (-not (Misma-Ruta $origen $destino)) {
        Copy-Item -LiteralPath $origen -Destination $destino -Force
    }
}
foreach ($f in @(Get-ChildItem -LiteralPath (Join-Path $DirOrigen 'i18n') -File)) {
    $destino = Join-Path (Join-Path $DirInstall 'i18n') $f.Name
    if (-not (Misma-Ruta $f.FullName $destino)) {
        Copy-Item -LiteralPath $f.FullName -Destination $destino -Force
    }
}
Remove-Item -LiteralPath (Join-Path $DirInstall '__pycache__') -Recurse -Force -ErrorAction SilentlyContinue

# ---------- Entorno virtual ----------
$VenvDir = Join-Path $DirInstall '.venv'
$VenvPy  = Join-Path $VenvDir 'Scripts\python.exe'
if (Test-Path -LiteralPath $VenvPy) {
    $ok = $false
    try {
        & $VenvPy -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null
        $ok = ($LASTEXITCODE -eq 0)
    } catch { }
    if (-not $ok) {
        Info (T 'venv_bad')
        Remove-Item -LiteralPath $VenvDir -Recurse -Force
    }
}
if (-not (Test-Path -LiteralPath $VenvPy)) {
    Info (T 'venv_create')
    & $Py.Exe @PyExtra -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { Fallo (T 'venv_fail') }
}
Info (T 'deps')
& $VenvPy -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { Fallo (T 'pip_fail') }
& $VenvPy -m pip install --quiet --upgrade -r (Join-Path $DirInstall 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fallo (T 'pip_fail') }
$Deno = Join-Path $VenvDir 'Scripts\deno.exe'
if (Test-Path -LiteralPath $Deno) { Write-Host ("  " + ((& $Deno --version) | Select-Object -First 1)) }

# ---------- Configuracion (.env) y mcp.json ----------
$HostCfg = $env:YT_MCP_HOST
$PortCfg = $env:YT_MCP_PORT
$RutaEnv = Join-Path $DirInstall $EnvFile
if (-not (Test-Path -LiteralPath $RutaEnv)) {
    $l = New-Object System.Collections.Generic.List[string]
    $l.Add((T 'env_c1'))
    $l.Add((T 'env_c2'))
    $l.Add('')
    $l.Add((T 'env_c3'))
    if ($HostCfg) { $l.Add("YT_MCP_HOST=$HostCfg") } else { $l.Add('# YT_MCP_HOST=127.0.0.1') }
    $l.Add((T 'env_c4'))
    $l.Add((T 'env_c5'))
    if ($PortCfg) { $l.Add("YT_MCP_PORT=$PortCfg") } else { $l.Add('# YT_MCP_PORT=10005') }
    $l.Add((T 'env_c6'))
    $l.Add('# YT_MCP_AUTOUPDATE=1')
    $l.Add((T 'env_c7'))
    $l.Add('# YT_MCP_MAX_UPTIME_DAYS=0')
    $l.Add((T 'env_c8'))
    $l.Add('# YT_MCP_LLM_URL=http://127.0.0.1:8080/v1')
    $l.Add((T 'env_c9'))
    $l.Add('# YT_MCP_LIBRARY=1')
    $l.Add('# YT_MCP_LIBRARY_MAX_GB=5')
    Escribir-Texto $RutaEnv (($l -join "`r`n") + "`r`n")
    Info (T 'env_created' $EnvFile)
}

$RutaJson = Join-Path $DirInstall 'mcp.json'
if (-not (Test-Path -LiteralPath $RutaJson)) {
    if (-not $HostCfg) { $HostCfg = '127.0.0.1' }
    if (-not $PortCfg) { $PortCfg = '10005' }
    # Textos y emoji con escapes \u para que este fichero siga siendo ASCII
    $json = @"
{
  "name": "youtube-transcript",
  "display_name": {"es": "V\u00eddeos", "en": "Videos", "fr": "Vid\u00e9os", "it": "Video", "de": "Videos"},
  "description": {"es": "Transcripci\u00f3n original de videos de YouTube, sin marcas de tiempo ni traducciones", "en": "Original transcript of YouTube videos, without timestamps or translations", "fr": "Transcription originale des vid\u00e9os YouTube, sans horodatage ni traduction", "it": "Trascrizione originale dei video di YouTube, senza marcatori temporali n\u00e9 traduzioni", "de": "Originaltranskript von YouTube-Videos, ohne Zeitmarken und ohne \u00dcbersetzungen"},
  "icon": "\ud83d\udcdd",
  "url": "http://${HostCfg}:${PortCfg}/mcp",
  "transport": "streamable-http",
  "enabled": true
}
"@
    Escribir-Texto $RutaJson ($json + "`r`n")
    Info (T 'mcp_created')
}

# ---------- Servicio (solo con -Service) ----------
if ($Service) {
    if (-not (Get-Command Register-ScheduledTask -ErrorAction SilentlyContinue)) {
        Fallo (T 'need_scheduler')
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Log) | Out-Null
    $bat = Join-Path $DirInstall $LanzadorBat
    Info (T 'svc_creating_win' $Tarea)
    # cmd /c "set ...&& "lanzador" >> "registro" 2>&1"   (las comillas externas las quita cmd)
    $argumento = '/c "set PYTHONUNBUFFERED=1&& set YT_MCP_MAX_UPTIME_DAYS=7&& "{0}" >> "{1}" 2>&1"' -f $bat, $Log
    $accion     = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument $argumento -WorkingDirectory $DirInstall
    $usuario    = "$env:USERDOMAIN\$env:USERNAME"
    $disparador = New-ScheduledTaskTrigger -AtLogOn -User $usuario
    $ajustes    = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                      -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
                      -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -MultipleInstances IgnoreNew
    $principal  = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $Tarea -Action $accion -Trigger $disparador -Settings $ajustes `
        -Principal $principal -Description 'youtube-transcript MCP server' -Force | Out-Null

    $desde = Get-Date
    Start-ScheduledTask -TaskName $Tarea

    $urlReal = $null
    for ($i = 0; $i -lt 90 -and -not $urlReal; $i++) {
        try {
            if ((Get-Item -LiteralPath $RutaJson).LastWriteTime -ge $desde) {
                $url = (Get-Content -LiteralPath $RutaJson -Raw | ConvertFrom-Json).url
                $u = [Uri]$url
                $c = New-Object System.Net.Sockets.TcpClient
                $c.Connect($u.Host, $u.Port)
                $c.Close()
                $urlReal = $url
            }
        } catch { }
        if (-not $urlReal) { Start-Sleep -Seconds 1 }
    }
    Write-Host ''
    if ($urlReal) {
        Write-Host ($Ok + ' ' + (T 'svc_ok' $urlReal))
    } else {
        Write-Host ($Ko + ' ' + (T 'svc_timeout_log' $Log)) -ForegroundColor Red
        exit 1
    }
    Write-Host ('  ' + (T 'svc_log' $Log))
    Write-Host ('  ' + (T 'win_console_note'))
    Write-Host ('  ' + (T 'svc_remove' 'install.bat'))
    exit 0
}

Write-Host ''
Write-Host ($Ok + ' ' + (T 'done_installed' $DirInstall))
Write-Host ('  ' + (T 'done_open'))
Write-Host ('  ' + (T 'done_manual' (Join-Path $DirInstall $LanzadorBat)))
