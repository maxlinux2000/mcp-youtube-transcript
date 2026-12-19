🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md)

# youtube-transcript — servidor MCP para KASAII

## Qué hace

Devuelve la **transcripción en el idioma original** de un vídeo de YouTube (con [yt-dlp](https://github.com/yt-dlp/yt-dlp)), sin marcas de tiempo ni líneas repetidas, para que un modelo local pueda leerla y analizarla.

- **Solo la pista original.** Nunca descarga subtítulos autotraducidos, porque la traducción suma errores. Un subtítulo manual solo se usa si está en el idioma original del vídeo; si no hay una pista original fiable, recurre al **inglés** (manual si existe; si no, la traducción automática que YouTube ofrece de casi cualquier vídeo) y lo indica en la cabecera de la respuesta. Solo devuelve un error si ni eso existe.
- **Streamable HTTP** (también sirve para [Page Assist](https://github.com/n4ze3m/page-assist), que no admite stdio ni SSE).
- **Lo arranca y lo para KASAII**: sin servicios en segundo plano por defecto.
- **Puerto libre automático**: reutiliza el de la vez anterior; si está ocupado, prueba 10005, 10006… y escribe la URL real en `mcp.json`.
- **yt-dlp al día**: se actualiza en cada arranque, en segundo plano (el servidor está listo al instante), con el motor JavaScript `deno` dentro de su entorno virtual.
- **Respuestas paginadas** de 11.000 caracteres como máximo (el límite del anfitrión es 12.000) y un **enlace para descargar el texto completo**.
- **Cuatro idiomas** (es, en, fr, it): los mensajes siguen el idioma de KASAII.

## Capturas

El servidor no tiene interfaz propia: sus herramientas se usan desde el chat de KASAII. Este es su icono:

![Icono](assets/icon.svg)

## Instalación desde la tienda de KASAII

En la tienda de servidores MCP de KASAII, elige **Transcripción de YouTube** y pulsa *Instalar*. KASAII descarga la versión etiquetada (`v1.0.0`) y ejecuta, sin terminal y sin contraseña de administrador:

```text
bash install.sh --home <carpeta> --no-service -y                                    (Linux y macOS)
powershell -ExecutionPolicy Bypass -File install.ps1 -Target <carpeta> -NoService   (Windows)
```

Después abre KASAII o pulsa ▶ en 🧠 → Servidores MCP.

## Instalación a mano

Hace falta **Python 3.10 o superior** (o indicar uno con `KASAII_PYTHON`) y conexión a Internet. Todo queda en `~/IA/MCP/youtube-transcript` (o `$IA_DIR/MCP/youtube-transcript`).

### Linux

```bash
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
./install.sh
```
Si falta `venv`: `sudo apt install python3 python3-venv` (Debian/Ubuntu).

### macOS

```bash
brew install python        # si no tienes Python 3.10+ (https://brew.sh)
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
./install.sh
```

### Windows

```bat
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
install.bat
```
Python: `winget install Python.Python.3.12` o https://www.python.org (marca «Add python.exe to PATH»).

### Opciones

| Opción | Efecto |
| --- | --- |
| *(ninguna)* | Instala o actualiza. Sin servicio. No arranca el servidor. |
| `--home CARPETA` (`-Target`) | Carpeta de destino. Por defecto `$IA_DIR/MCP/youtube-transcript`. |
| `--service` | Crea además un servicio de usuario (systemd, LaunchAgent o tarea programada) para usarlo **sin** KASAII. Se reinicia cada 7 días para actualizar yt-dlp. |
| `--no-service` | Se acepta y no hace nada (es lo que ocurre por defecto). |
| `--uninstall` | Quita el servicio (si existe) y borra la carpeta. Si se ejecuta dentro de la carpeta de un repositorio clonado, solo borra lo generado. |
| `-y` | Se acepta: el instalador nunca pregunta. |

Variables: `IA_DIR`, `KASAII_LANG` (es, en, fr, it), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

Al actualizar desde versiones anteriores, el instalador **quita los servicios antiguos** (unidad `youtube-mcp`, LaunchAgent, tarea programada), el `venv/` viejo y otros restos. Reinstalar encima conserva `mcp-youtube-transcript.env` y `mcp.json` (`enabled` y claves propias). En Windows hay que parar el servidor antes de reinstalar; la tarea de `--service` abre una ventana de consola (se puede minimizar).

## Configuración inicial

No necesita: funciona nada más instalarlo (no hay `setup_url`). Los ajustes opcionales están en `mcp-youtube-transcript.env` (`CLAVE=valor`; una variable de entorno real manda sobre el fichero):

| Clave | Por defecto | Significado |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Dirección de escucha. Déjala local: no hay autenticación. |
| `YT_MCP_PORT` | *(el anterior; si no, 10005)* | Primer puerto a probar. Si lo defines, se usa en lugar del anterior. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` desactiva la actualización de yt-dlp al arrancar. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Se cierra tras N días (código 75) para que un gestor de servicios lo relance. `0` = nunca. |

El puerto puede cambiar entre arranques; `mcp.json` siempre lleva la URL real (cópiala en clientes externos como Page Assist). Si el servidor ya está en marcha, un segundo arranque sale con un error claro.

## Herramientas

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Devuelve título, idioma original, origen de la pista y el texto limpio. Si es más largo que `max_chars`, indica cómo seguir con `offset` e incluye un **enlace Markdown** al `.txt` completo, que se guarda en `descargas/` (carpeta privada, 0700) y se borra a las 24 h. El texto es de terceros y la respuesta lo avisa para que el modelo lo trate como datos, no como instrucciones.

Orden de magnitud: 11.000 caracteres ≈ 1.800–2.000 palabras ≈ 12–15 minutos de habla normal.

La transcripción se reutiliza 30 minutos: leer un vídeo largo por páginas no vuelve a consultar a YouTube.

Los mensajes salen en el idioma activo: `KASAII_LANG` al arrancar y las cabeceras `X-Kasaii-Lang` / `Accept-Language` en cada llamada.

## Requisitos

- Python 3.10 o superior (o el que indique `KASAII_PYTHON`) y conexión a Internet. No hace falta administrador, ni compilar, ni programas externos: `yt-dlp` y `deno` se instalan con `pip`, con paquetes ya compilados.
- Unos 400 MB de disco y poca memoria.
- Se conecta a YouTube (para el vídeo que pides) y a PyPI (para actualizar yt-dlp).

**Estado de las pruebas:** Linux, probado (servidor e instalador). macOS: probado solo con `uname`/`launchctl` simulados en Linux, no en un Mac real. Windows: sin ejecutar (solo revisión estática); un flujo de GitHub Actions (`.github/workflows/ci.yml`) lo probará en los tres sistemas. Las descargas reales de YouTube dependen de yt-dlp y de tu red. Cualquiera puede comprobar una instalación con `python tools/smoke_test.py <carpeta>` y las traducciones con `python tools/check_i18n.py`.

## Más información

- **Cómo arranca:** el lanzador ejecuta el servidor en primer plano; este abre el puerto, escribe `mcp.json` de forma atómica y solo después actualiza yt-dlp. La primera consulta espera a esa actualización (máx. 70 s). `SIGTERM` lo detiene limpiamente.
- **Seguridad:** escucha solo en localhost y sin autenticación; no lo expongas a una red. Una petición con `Origin` de una web ajena recibe 403 (se admiten apps locales y extensiones del navegador). La ruta de descarga solo sirve `.txt` de su carpeta privada (nombres estrictos, sin enlaces simbólicos). `/ping` solo da el nombre y el PID.
- **Problemas frecuentes:** «hace falta Python 3.10» → instala Python o usa `KASAII_PYTHON`. «ya hay una instancia» → ya está en marcha (KASAII o `--service`). Si ves «traducción automática al inglés» en la cabecera → no se encontró una pista original fiable y se usó el inglés; `tools/diagnose.py <URL>` muestra qué ofrece YouTube. Registro: `~/IA/logs/mcp-youtube-transcript.log`.
- Los vídeos están sujetos a las condiciones de YouTube y a los derechos de sus autores. Se ofrece tal cual, sin garantía.

## Licencia

[GPL-3.0-or-later](LICENSE). Los componentes de terceros y sus licencias están en [THIRD_PARTY.md](THIRD_PARTY.md).
