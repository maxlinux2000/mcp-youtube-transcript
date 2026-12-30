🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# youtube-transcript — servidor MCP para KASAII

## Qué hace

Devuelve la **transcripción en el idioma original** de un vídeo de YouTube (con [yt-dlp](https://github.com/yt-dlp/yt-dlp)), sin marcas de tiempo ni líneas repetidas, para que un modelo local pueda leerla y analizarla.

- **Solo la pista original.** Nunca descarga subtítulos autotraducidos, porque la traducción suma errores. Un subtítulo manual solo se usa si está en el idioma original del vídeo; si no hay una pista original fiable, recurre al **inglés** (manual si existe; si no, la traducción automática que YouTube ofrece de casi cualquier vídeo) y lo indica en la cabecera de la respuesta. Solo devuelve un error si ni eso existe.
- **Streamable HTTP** (también sirve para [Page Assist](https://github.com/n4ze3m/page-assist), que no admite stdio ni SSE).
- **Lo arranca y lo para KASAII**: sin servicios en segundo plano por defecto.
- **Puerto libre automático**: reutiliza el de la vez anterior; si está ocupado, prueba 10005, 10006… y escribe la URL real en `mcp.json`.
- **yt-dlp al día**: se actualiza en cada arranque, en segundo plano (el servidor está listo al instante), con el motor JavaScript `deno` dentro de su entorno virtual.
- **Respuestas paginadas** de 11.000 caracteres como máximo (el límite del anfitrión es 12.000) y un **enlace para descargar el texto completo**.
- **Cinco idiomas** (es, en, fr, it, de): los mensajes siguen el idioma de KASAII.

## Capturas

El servidor no tiene interfaz propia: sus herramientas se usan desde el chat de KASAII. Este es su icono:

![Icono](assets/icon.svg)

## Instalación desde la tienda de KASAII

En la tienda de servidores MCP de KASAII, elige **YouTube: transcripción y vídeos** y pulsa *Instalar*. KASAII descarga la versión etiquetada (`v1.4.0`) y ejecuta, sin terminal y sin contraseña de administrador:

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

Variables: `IA_DIR`, `KASAII_LANG` (es, en, fr, it, de), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

Al actualizar desde versiones anteriores, el instalador **quita los servicios antiguos** (unidad `youtube-mcp`, LaunchAgent, tarea programada), el `venv/` viejo y otros restos. Reinstalar encima conserva `mcp-youtube-transcript.env` y `mcp.json` (`enabled` y claves propias). En Windows hay que parar el servidor antes de reinstalar; la tarea de `--service` abre una ventana de consola (se puede minimizar).

## Configuración inicial

No necesita: funciona nada más instalarlo (no hay `setup_url`). Los ajustes opcionales están en `mcp-youtube-transcript.env` (`CLAVE=valor`; una variable de entorno real manda sobre el fichero):

| Clave | Por defecto | Significado |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Dirección de escucha. Déjala local: no hay autenticación. |
| `YT_MCP_PORT` | *(el anterior; si no, 10005)* | Primer puerto a probar. Si lo defines, se usa en lugar del anterior. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` desactiva la actualización de yt-dlp al arrancar. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Se cierra tras N días (código 75) para que un gestor de servicios lo relance. `0` = nunca. |
| `YT_MCP_LLM_URL` | *(vacío)* | URL base compatible con OpenAI del modelo que resume, p. ej. `http://127.0.0.1:8080/v1` (el motor de KASAII). Vacío = la herramienta no existe. Usa un modelo local: el texto del vídeo se le envía. |
| `YT_MCP_LLM_MODEL` / `YT_MCP_LLM_API_KEY` | *(vacío)* | Nombre del modelo y clave, si tu servidor los pide. |
| `YT_MCP_CHUNK_WORDS` | `1200` | Palabras por trozo. |
| `YT_MCP_WAIT_SECONDS` | `40` | Segundos que espera la herramienta antes de devolver el progreso. |
| `YT_MCP_LIBRARY` | `1` | `1` activada. `0` desactiva la biblioteca de vídeos y su panel (ver Herramientas). |
| `YT_MCP_LIBRARY_DIR` | `biblioteca` | Carpeta de los vídeos y datos (relativa a la del servidor, o absoluta). |
| `YT_MCP_RAG_DIR` | *(`<IA_DIR>/MCP/rag/inbox`)* | Carpeta que vigila el RAG: los `.md` entran solos. |
| `YT_MCP_LIBRARY_MAX_GB` | `5` | Límite de espacio de la biblioteca. |
| `YT_MCP_LIBRARY_MAX_VIDEOS` | `100` | Máximo de vídeos por lista. |
| `YT_MCP_SUB_LANGS` | `es,en,fr,it` | Idiomas de los subtítulos que se guardan. |
| `YT_MCP_AUDIO_LANGS` | *(= `YT_MCP_SUB_LANGS`)* | Idiomas de audio extra que se guardan si YouTube los ofrece. Vacío = ninguno. |
| `YT_MCP_COOKIES` | `auto` | `auto` (usa las cookies del navegador que esté abierto: Chrome, Firefox, Edge, Brave…) o el nombre de uno (`chrome`, `firefox`…). Reduce los bloqueos y errores 429 de YouTube y permite vídeos con restricción de edad. `0` las desactiva; si no quieres que se usen, basta con cerrar la sesión de YouTube en el navegador. Las lee yt-dlp en tu equipo; no se guardan ni se registran. |
| `YT_MCP_BATCH_SIZE` | `5` | Vídeos seguidos antes de un descanso: YouTube frena o bloquea las descargas en ráfaga. |
| `YT_MCP_BATCH_REST_SECONDS` | `90` | Duración de ese descanso (`0` = sin descansos). |
| `YT_MCP_PAUSE_SECONDS` | `2` | Pausa entre peticiones a YouTube; bájala (p. ej. `0.5`) para ir más rápido, a riesgo de más bloqueos. |
| `YT_MCP_COMMENTS` | `20` | Comentarios más votados que se guardan (`0` = ninguno). |

El puerto puede cambiar entre arranques; `mcp.json` siempre lleva la URL real (cópiala en clientes externos como Page Assist). Si el servidor ya está en marcha, un segundo arranque sale con un error claro.

## Herramientas

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Devuelve título, idioma original, origen de la pista y el texto limpio. Si es más largo que `max_chars`, indica cómo seguir con `offset` e incluye un **enlace Markdown** al `.txt` completo, que se guarda en `descargas/` (carpeta privada, 0700) y se borra a las 24 h. El texto es de terceros y la respuesta lo avisa para que el modelo lo trate como datos, no como instrucciones.

Orden de magnitud: 11.000 caracteres ≈ 1.800–2.000 palabras ≈ 12–15 minutos de habla normal.

La transcripción se reutiliza 30 minutos: leer un vídeo largo por páginas no vuelve a consultar a YouTube.

`summarize_youtube_transcript(url)` — Resumen con el modelo local (opcional)

Solo existe si defines `YT_MCP_LLM_URL`. Parte la transcripción en trozos de ~1.200 palabras, hace resumir cada uno al modelo local y devuelve al chat solo el resumen general y las notas por partes (nunca el texto completo, que queda en el enlace de descarga). Un vídeo largo puede tardar minutos: si no termina en ~40 s responde con el progreso y basta volver a llamar con la misma URL. El resultado se reutiliza 30 minutos. El resumen es automático y puede contener errores.

### Biblioteca de vídeos (opcional)

Está activada por defecto (`YT_MCP_LIBRARY=0` la desactiva) y añade un panel web que KASAII muestra dentro de su interfaz (`web_url`) y la herramienta `list_video_library()`. **Solo para uso personal**: respeta los derechos de autor y las condiciones de YouTube.

- **Solo listas de reproducción**: se pega la URL de una lista; no se admiten vídeos sueltos, canales ni listas «Mix». Descarga en 360p, con cola, progreso y botón de cancelar. Nunca descarga nada al instalar.
- **Límite de espacio** (`YT_MCP_LIBRARY_MAX_GB`): al llegar a él se detiene la descarga y lo avisa. Una hora de vídeo ocupa unos 200–250 MB.
- **Subtítulos `.vtt`** con selector de idioma como el de YouTube: la pista original y las traducciones automáticas de YouTube (marcadas como tales) a los idiomas configurados.
- **Una carpeta por vídeo** (`biblioteca/videos/<ID>/`, con el ID de la URL de YouTube): `<ID>.mp4`, `<ID>.json` (descripción, fecha, canal y los comentarios más votados), `<ID>.md` (la transcripción para el RAG, de la que se manda una copia al inbox), los `.vtt`, la miniatura, el audio en otros idiomas si existe y un `index.html`.
- **Página con reproductor** (`/videos/<ID>/`, el `index.html` de esa carpeta, en JavaScript puro): subtítulos; `F` pantalla completa; `→` y `←` avanzan y retroceden 20 s; espacio pausa; botones **− / +** para la velocidad (0,25×–3×); **banderas** para elegir el idioma: si hay audio en ese idioma se escucha (el doblaje automático que YouTube publica en algunos vídeos), y si no, se queda el audio original con subtítulos; botón CC; descripción (con enlaces y tiempos clicables) y comentarios. `#t=segundos` abre el vídeo en ese punto.
- **Transcripción para el RAG**: un `.md` por vídeo (`Lista - Título (ID).md`) en `~/IA/MCP/rag/inbox`, que el RAG vigila y procesa solo. Lleva una cabecera YAML (`title`, `channel`, `playlist`, `published`, `duration`, `video_url`, `source_url`, `language`) y el texto con una marca `[HH:MM:SS]` al inicio de cada línea. `video_url` es el enlace local `/video/<ID>.mp4`, que admite `#t=segundos`. El fichero se escribe una sola vez, cuando el vídeo ya está completo, y nunca se reescribe; si el puerto cambia más tarde, los enlaces de los `.md` ya entregados no se actualizan (el servidor reutiliza el puerto anterior siempre que está libre).
- Las peticiones a YouTube van **de una en una**, con una pausa de 2 s entre ellas. Si una pista de subtítulos o de audio no existe, YouTube suele responder «429 too many requests»: se toma como «no disponible» y se sigue con la siguiente, sin reintentar.
- `ffmpeg` solo hace falta si YouTube no ofrece el formato 360p ya unido (opcional; si falta, ese vídeo se salta con un aviso).
- **Gestión de listas**: junto al nombre de cada lista hay un botón **Actualizar** (busca vídeos nuevos en YouTube y baja solo los que faltan;) y **Borrar lista** (borra la lista y sus vídeos del disco; para confirmar hay que copiar y pegar su nombre exacto).
- **Progreso y reanudación**: la barra usa el total de vídeos de la tanda como referencia y muestra el título, la fase y la velocidad. Si se corta la luz o el servidor, al arrancar retoma solo la cola pendiente; si se cae la red, espera y reintenta (15 s, luego cada vez más, hasta 5 min) hasta que vuelva. «Cancelar» detiene también la reanudación.
- **Consola**: bajo la barra de progreso hay un desplegable «Consola», cerrado por defecto, con lo que está haciendo yt-dlp (últimas 400 líneas, sin firmas de URL).
- **Subtítulos solo en `YT_MCP_SUB_LANGS`** (por defecto es, en, fr, it): no se guardan otros idiomas, aunque sea el original del vídeo.
- Los vídeos están en la carpeta `biblioteca/` y se conservan al actualizar.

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
