<#
.SYNOPSIS
Instalador de youtube-transcript (servidor MCP) para Windows.

.DESCRIPTION
Deja el servidor listo en  %IA_DIR%\MCP\youtube-transcript  (por defecto %USERPROFILE%\IA\MCP\...)
para que lo arranque KASAII. NO lo arranca ni crea ningun servicio.

Uso (desde installer-windows.bat, o con powershell -ExecutionPolicy Bypass -File ...):
  installer-windows.bat                 instala o actualiza
  installer-windows.bat --service       ademas crea una tarea programada (al iniciar sesion)
                                        que lo mantiene en marcha, para usarlo sin KASAII
  installer-windows.bat --no-service    se acepta y no hace nada (es lo que ocurre por defecto)
  installer-windows.bat --uninstall     quita la tarea y borra la carpeta

Variables opcionales: IA_DIR (carpeta base, %USERPROFILE%\IA). Al instalar por primera vez,
YT_MCP_PORT y YT_MCP_HOST se guardan en mcp-youtube-transcript.env.

Requiere Python 3.10 o superior (https://www.python.org o "winget install Python.Python.3.12").
#>
[CmdletBinding()]
param(
    [switch]$Service,
    [switch]$NoService,
    [switch]$Uninstall,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Resto
)

$ErrorActionPreference = 'Stop'

# Acepta tambien la forma --service / --no-service / --uninstall del resto de instaladores
foreach ($a in $Resto) {
    switch ($a) {
        '--service'    { $Service = $true }
        '--no-service' { $NoService = $true }
        '--uninstall'  { $Uninstall = $true }
        '--help'       { Get-Help $PSCommandPath -Detailed; exit 0 }
        '-h'           { Get-Help $PSCommandPath -Detailed; exit 0 }
        default        { Write-Host "Error: opcion desconocida: $a" -ForegroundColor Red; exit 1 }
    }
}

$Carpeta     = 'youtube-transcript'
$LanzadorBat = "start-mcp-$Carpeta.bat"
$LanzadorSh  = "start-mcp-$Carpeta.sh"
$EnvFile     = "mcp-$Carpeta.env"
$Tarea       = 'youtube-mcp'
if ($env:IA_DIR) { $IaDir = $env:IA_DIR } else { $IaDir = Join-Path $env:USERPROFILE 'IA' }
$DirInstall  = Join-Path (Join-Path $IaDir 'MCP') $Carpeta
$DirOrigen   = $PSScriptRoot
$Log         = Join-Path (Join-Path $IaDir 'logs') "mcp-$Carpeta.log"
$Archivos    = @('youtube_transcript_server.py', 'requirements.txt', $LanzadorBat, $LanzadorSh)

function Info($m)  { Write-Host "-> $m" }
function Aviso($m) { Write-Host "Aviso: $m" -ForegroundColor Yellow }
function Fallo($m) { Write-Host "Error: $m" -ForegroundColor Red; exit 1 }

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

if (-not $DirInstall.EndsWith("\MCP\$Carpeta", [System.StringComparison]::OrdinalIgnoreCase)) {
    Fallo "ruta de instalacion inesperada: $DirInstall"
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
            Write-Host 'Desinstalado: tarea, entorno virtual y archivos generados eliminados.'
            Write-Host "El codigo sigue en $DirInstall (es una copia del repositorio); borralo a mano si no lo quieres."
        } else {
            if (Test-Path -LiteralPath $DirInstall) {
                Remove-Item -LiteralPath $DirInstall -Recurse -Force
            }
            Write-Host "Desinstalado: tarea y carpeta $DirInstall eliminadas."
        }
    } catch {
        Fallo "no pude borrar todo ($($_.Exception.Message)). Cierra KASAII o para el servidor y vuelve a intentarlo."
    }
    exit 0
}

# ---------- Requisitos ----------
function Buscar-Python {
    $candidatos = @(
        @{ Exe = 'py';      Extra = @('-3') },
        @{ Exe = 'python';  Extra = @() },
        @{ Exe = 'python3'; Extra = @() }
    )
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
if (-not $Py) {
    Fallo 'hace falta Python 3.10 o superior. Instalalo desde https://www.python.org (marca "Add python.exe to PATH") o con: winget install Python.Python.3.12'
}
$PyExtra = $Py.Extra

foreach ($f in $Archivos) {
    if (-not (Test-Path -LiteralPath (Join-Path $DirOrigen $f))) {
        Fallo "no encuentro $(Join-Path $DirOrigen $f) (el instalador debe estar junto a los demas archivos)."
    }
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
    Fallo "el servidor esta en marcha. Paralo antes de reinstalar (maple mcp stop $Carpeta, o cierra KASAII) y vuelve a ejecutar."
}

# ---------- Archivos ----------
Info "Instalando en $DirInstall"
New-Item -ItemType Directory -Force -Path $DirInstall | Out-Null
foreach ($f in $Archivos) {
    $origen = Join-Path $DirOrigen $f
    $destino = Join-Path $DirInstall $f
    if (-not (Misma-Ruta $origen $destino)) {
        Copy-Item -LiteralPath $origen -Destination $destino -Force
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
        Info 'El entorno virtual existente no sirve; lo recreo'
        Remove-Item -LiteralPath $VenvDir -Recurse -Force
    }
}
if (-not (Test-Path -LiteralPath $VenvPy)) {
    Info 'Creando el entorno virtual (.venv)'
    & $Py.Exe @PyExtra -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { Fallo 'no pude crear el entorno virtual.' }
}
Info 'Instalando dependencias (mcp, yt-dlp, deno)'
& $VenvPy -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { Fallo 'pip no pudo actualizarse (comprueba la conexion a Internet).' }
& $VenvPy -m pip install --quiet --upgrade -r (Join-Path $DirInstall 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fallo 'no pude instalar las dependencias (comprueba la conexion a Internet).' }
$Deno = Join-Path $VenvDir 'Scripts\deno.exe'
if (Test-Path -LiteralPath $Deno) { Info ("  " + ((& $Deno --version) | Select-Object -First 1)) }

# ---------- Configuracion (.env) y mcp.json ----------
$HostCfg = $env:YT_MCP_HOST
$PortCfg = $env:YT_MCP_PORT
$RutaEnv = Join-Path $DirInstall $EnvFile
if (-not (Test-Path -LiteralPath $RutaEnv)) {
    $l = New-Object System.Collections.Generic.List[string]
    $l.Add('# Configuracion de youtube-transcript: una linea CLAVE=valor por ajuste.')
    $l.Add('# Las variables de entorno tienen prioridad sobre este fichero.')
    $l.Add('')
    $l.Add('# Direccion en la que escucha (solo local: el servidor no tiene autenticacion)')
    if ($HostCfg) { $l.Add("YT_MCP_HOST=$HostCfg") } else { $l.Add('# YT_MCP_HOST=127.0.0.1') }
    $l.Add('# Primer puerto a probar; si esta ocupado usa el siguiente libre.')
    $l.Add('# Sin definir, reutiliza el de la vez anterior.')
    if ($PortCfg) { $l.Add("YT_MCP_PORT=$PortCfg") } else { $l.Add('# YT_MCP_PORT=10005') }
    $l.Add('# 0 = no actualizar yt-dlp al arrancar')
    $l.Add('# YT_MCP_AUTOUPDATE=1')
    $l.Add('# Cerrarse solo pasados N dias (solo util como servicio; 0 = nunca)')
    $l.Add('# YT_MCP_MAX_UPTIME_DAYS=0')
    Escribir-Texto $RutaEnv (($l -join "`r`n") + "`r`n")
    Info "Creado $EnvFile"
}

$RutaJson = Join-Path $DirInstall 'mcp.json'
if (-not (Test-Path -LiteralPath $RutaJson)) {
    if (-not $HostCfg) { $HostCfg = '127.0.0.1' }
    if (-not $PortCfg) { $PortCfg = '10005' }
    $json = @"
{
  "name": "youtube-transcript",
  "display_name": "YouTube Transcript",
  "description": "Transcripcion original de videos de YouTube (sin marcas de tiempo ni traducciones)",
  "url": "http://${HostCfg}:${PortCfg}/mcp",
  "transport": "streamable-http",
  "enabled": true
}
"@
    Escribir-Texto $RutaJson ($json + "`r`n")
    Info 'Creado mcp.json (el servidor lo reescribe en cada arranque con el puerto real)'
}

# ---------- Servicio (solo con --service) ----------
if ($Service) {
    if (-not (Get-Command Register-ScheduledTask -ErrorAction SilentlyContinue)) {
        Fallo '--service necesita el Programador de tareas (Windows 8 / Server 2012 o posterior).'
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Log) | Out-Null
    $bat = Join-Path $DirInstall $LanzadorBat
    Info "Creando la tarea programada $Tarea (al iniciar sesion)"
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
        -Principal $principal -Description 'Servidor MCP youtube-transcript' -Force | Out-Null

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
        Write-Host "OK Servicio activo en $urlReal"
    } else {
        Write-Host "Error: el servicio no respondio en 90 s. Revisa el registro: $Log" -ForegroundColor Red
        exit 1
    }
    Write-Host "  Registro: $Log"
    Write-Host '  Nota: la tarea abre una ventana de consola al iniciar sesion (puedes minimizarla).'
    Write-Host '  Quitarlo: installer-windows.bat --uninstall'
    exit 0
}

Write-Host ''
Write-Host "OK Instalado en $DirInstall"
Write-Host '  Abre KASAII o arranca el servidor desde Servidores MCP (boton de arrancar).'
Write-Host "  (A mano, sin KASAII:  $(Join-Path $DirInstall $LanzadorBat)   - o instala con --service)"
