🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# youtube-transcript — MCP server for KASAII

## What it does

Returns the **original-language transcript** of a YouTube video (via [yt-dlp](https://github.com/yt-dlp/yt-dlp)), without timestamps or repeated lines, so a local model can read and analyze it.

- **Original track only.** It never downloads auto-translated subtitles, because translation adds errors. A manual subtitle is used only if it is in the video's original language; with no reliable original track it falls back to **English** (manual if it exists; otherwise the automatic translation YouTube offers for almost any video) and says so in the answer header. It only returns an error if not even that exists.
- **Streamable HTTP** (also works with [Page Assist](https://github.com/n4ze3m/page-assist), which accepts neither stdio nor SSE).
- **Started and stopped by KASAII**: no background service by default.
- **Automatic free port**: it reuses the previous one; if busy, it tries 10005, 10006… and writes the real URL to `mcp.json`.
- **yt-dlp kept current**: updated at every start, in the background (the server is ready at once), with the `deno` JavaScript runtime inside its virtual environment.
- **Paged answers** of at most 11,000 characters (the host limit is 12,000) and a **link to download the full text**.
- **Five languages** (es, en, fr, it, de): messages follow KASAII's language.

## Screenshots

The server has no interface of its own: its tools are used from the KASAII chat. This is its icon:

![Icon](assets/icon.svg)

## Installing from the KASAII store

In KASAII's MCP server store, pick **YouTube: transcripts and videos** and press *Install*. KASAII downloads the tagged version (`v1.4.0`) and runs, with no terminal and no administrator password:

```text
bash install.sh --home <folder> --no-service -y                                     (Linux and macOS)
powershell -ExecutionPolicy Bypass -File install.ps1 -Target <folder> -NoService    (Windows)
```

Then open KASAII or press ▶ in 🧠 → MCP Servers.

## Manual installation

You need **Python 3.10 or newer** (or point `KASAII_PYTHON` at one) and an Internet connection. Everything goes to `~/IA/MCP/youtube-transcript` (or `$IA_DIR/MCP/youtube-transcript`).

### Linux

```bash
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
./install.sh
```
If `venv` is missing: `sudo apt install python3 python3-venv` (Debian/Ubuntu).

### macOS

```bash
brew install python        # if you have no Python 3.10+ (https://brew.sh)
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
Python: `winget install Python.Python.3.12` or https://www.python.org (tick “Add python.exe to PATH”).

### Options

| Option | Effect |
| --- | --- |
| *(none)* | Installs or updates. No service. Does not start the server. |
| `--home FOLDER` (`-Target`) | Destination folder. Default `$IA_DIR/MCP/youtube-transcript`. |
| `--service` | Also creates a user service (systemd, LaunchAgent or scheduled task) for use **without** KASAII. It restarts every 7 days to update yt-dlp. |
| `--no-service` | Accepted, does nothing (this is the default behaviour). |
| `--uninstall` | Removes the service (if any) and deletes the folder. Run from inside a cloned repository's folder, it only removes generated files. |
| `-y` | Accepted: the installer never asks anything. |

Variables: `IA_DIR`, `KASAII_LANG` (es, en, fr, it, de), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

When upgrading from earlier versions, the installer **removes old services** (the `youtube-mcp` unit, LaunchAgent, scheduled task), the old `venv/` and other leftovers. Reinstalling over an existing install keeps `mcp-youtube-transcript.env` and `mcp.json` (`enabled` and your own keys). On Windows, stop the server before reinstalling; the `--service` task opens a console window (you can minimize it).

## Initial setup

None needed: it works right after installing (there is no `setup_url`). Optional settings live in `mcp-youtube-transcript.env` (`KEY=value`; a real environment variable wins over the file):

| Key | Default | Meaning |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Listen address. Keep it local: there is no authentication. |
| `YT_MCP_PORT` | *(previous one, else 10005)* | First port to try. If set, it is used instead of the previous one. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` disables the yt-dlp update at start. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Exit after N days (code 75) so a service manager relaunches it. `0` = never. |
| `YT_MCP_LLM_URL` | *(empty)* | OpenAI-compatible base URL of the model that summarizes, e.g. `http://127.0.0.1:8080/v1` (KASAII's engine). Empty = the tool does not exist. Use a local model: the video text is sent to it. |
| `YT_MCP_LLM_MODEL` / `YT_MCP_LLM_API_KEY` | *(empty)* | Model name and key, if your server needs them. |
| `YT_MCP_CHUNK_WORDS` | `1200` | Words per chunk. |
| `YT_MCP_WAIT_SECONDS` | `40` | Seconds the tool waits before returning the progress. |
| `YT_MCP_LIBRARY` | `1` | `1` on. `0` turns off the video library and its panel (see Tools). |
| `YT_MCP_LIBRARY_DIR` | `biblioteca` | Folder for videos and data (relative to the server's folder, or absolute). |
| `YT_MCP_RAG_DIR` | *(`<IA_DIR>/MCP/rag/inbox`)* | Folder watched by the RAG: the `.md` files are picked up automatically. |
| `YT_MCP_LIBRARY_MAX_GB` | `5` | Space limit of the library. |
| `YT_MCP_LIBRARY_MAX_VIDEOS` | `100` | Maximum videos per playlist. |
| `YT_MCP_SUB_LANGS` | `es,en,fr,it` | Languages of the subtitles that are saved. |
| `YT_MCP_AUDIO_LANGS` | *(= `YT_MCP_SUB_LANGS`)* | Extra audio languages to save if YouTube offers them. Empty = none. |
| `YT_MCP_COOKIES` | `auto` | `auto` (uses the cookies of the browser that is open: Chrome, Firefox, Edge, Brave…) or a browser name (`chrome`, `firefox`…). Fewer YouTube blocks and 429 errors, and age-restricted videos work. `0` turns it off; if you do not want them used, just log out of YouTube in the browser. yt-dlp reads them on your machine; they are not stored or logged. |
| `YT_MCP_BATCH_SIZE` | `5` | Videos in a row before a rest: YouTube throttles or blocks bursts of downloads. |
| `YT_MCP_BATCH_REST_SECONDS` | `90` | Length of that rest (`0` = no rests). |
| `YT_MCP_PAUSE_SECONDS` | `2` | Pause between requests to YouTube; lower it (e.g. `0.5`) to go faster, at the risk of more blocks. |
| `YT_MCP_COMMENTS` | `20` | Top comments to save (`0` = none). |

The port can change between starts; `mcp.json` always holds the real URL (copy it into external clients such as Page Assist). If the server is already running, a second start exits with a clear error.

## Tools

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Returns the title, original language, track source and the cleaned text. If it is longer than `max_chars`, it says how to continue with `offset` and includes a **Markdown link** to the complete `.txt`, stored in `descargas/` (private folder, 0700) and deleted after 24 h. The text is third-party content and the answer says so, so the model treats it as data, not as instructions.

Rough size: 11,000 characters ≈ 1,800–2,000 words ≈ 12–15 minutes of normal speech.

The transcript is reused for 30 minutes: reading a long video page by page does not query YouTube again.

`summarize_youtube_transcript(url)` — Summary with the local model (optional)

Only exists if you set `YT_MCP_LLM_URL`. It splits the transcript into chunks of ~1,200 words, has the local model summarize each one and returns to the chat only the overall summary and the notes by part (never the full text, which stays behind the download link). A long video can take minutes: if it is not done in ~40 s it answers with the progress and you just call again with the same URL. The result is reused for 30 minutes. The summary is automatic and may contain errors.

### Video library (optional)

On by default (`YT_MCP_LIBRARY=0` turns it off), it adds a web panel that KASAII shows inside its interface (`web_url`) and the `list_video_library()` tool. **For personal use only**: respect copyright and YouTube's terms.

- **Playlists only**: paste a playlist URL; single videos, channels and "Mix" playlists are not accepted. It downloads in 360p, with a queue, progress and a cancel button. It never downloads anything at install time.
- **Space limit** (`YT_MCP_LIBRARY_MAX_GB`): when reached, the download stops and says so. One hour of video takes about 200–250 MB.
- **`.vtt` subtitles** with a language selector like YouTube's: the original track and YouTube's automatic translations (marked as such) into the configured languages.
- **One folder per video** (`biblioteca/videos/<ID>/`, with the ID from the YouTube URL): `<ID>.mp4`, `<ID>.json` (description, date, channel and the top comments), `<ID>.md` (the transcript for the RAG, a copy of which is sent to the inbox), the `.vtt` files, the thumbnail, the audio in other languages if it exists and an `index.html`.
- **A page with a player** (`/videos/<ID>/`, that folder's `index.html`, in plain JavaScript): subtitles; `F` full screen; `→` and `←` skip forward and back 20 s; space pauses; **− / +** buttons for speed (0.25×–3×); **flags** to choose the language: if there is audio in that language it plays (the automatic dubbing YouTube publishes for some videos), otherwise the original audio stays with subtitles; a CC button; the description (with clickable links and times) and the comments. `#t=seconds` opens the video at that point.
- **Transcript for the RAG**: one `.md` per video (`Playlist - Title (ID).md`) in `~/IA/MCP/rag/inbox`, which the RAG watches and processes by itself. It has a YAML header (`title`, `channel`, `playlist`, `published`, `duration`, `video_url`, `source_url`, `language`) and the text with a `[HH:MM:SS]` mark at the start of each line. `video_url` is the local link `/video/<ID>.mp4`, which accepts `#t=seconds`. The file is written once, when the video is complete, and never rewritten; if the port changes later, the links in `.md` files already delivered are not updated (the server reuses the previous port whenever it is free).
- Requests to YouTube go **one at a time**, with a 2 s pause between them. When a subtitle or audio track does not exist, YouTube often answers "429 too many requests": it is treated as "not available" and the next one is tried, with no retries.
- `ffmpeg` is only needed if YouTube does not offer the ready-made 360p format (optional; if missing, that video is skipped with a notice).
- **List management**: next to each list name there is a **Refresh** button (looks for new videos on YouTube and downloads only the missing ones) and **Delete list** (removes the list and its videos from disk; to confirm you must copy and paste its exact name).
- **Progress and resume**: the bar uses the total number of videos in the batch as its reference and shows the title, the phase and the speed. After a power cut or server restart the pending queue resumes by itself; if the network drops it waits and retries (15 s, then longer, up to 5 min) until it is back. «Cancel» also stops the resuming.
- **Console**: below the progress bar there is a «Console» expander, closed by default, showing what yt-dlp is doing (last 400 lines, URL signatures removed).
- **Subtitles only in `YT_MCP_SUB_LANGS`** (default es, en, fr, it): other languages are not saved, even if it is the video's original one.
- Videos live in the `biblioteca/` folder and are kept on update.

Messages come out in the active language: `KASAII_LANG` at start and the `X-Kasaii-Lang` / `Accept-Language` headers on every call.

## Requirements

- Python 3.10 or newer (or the one `KASAII_PYTHON` points to) and an Internet connection. No administrator rights, no compiling, no external programs: `yt-dlp` and `deno` are installed with `pip`, as prebuilt packages.
- About 400 MB of disk and little memory.
- It connects to YouTube (for the video you ask for) and to PyPI (to update yt-dlp).

**Test status:** Linux is tested (server and installer). macOS: tested only with simulated `uname`/`launchctl` on Linux, not on a real Mac. Windows: not executed (static review only); a GitHub Actions workflow (`.github/workflows/ci.yml`) will test all three systems. Real YouTube downloads depend on yt-dlp and your network. Anyone can check an installation with `python tools/smoke_test.py <folder>` and the translations with `python tools/check_i18n.py`.

## More information

- **How it starts:** the launcher runs the server in the foreground; it opens the port, writes `mcp.json` atomically and only then updates yt-dlp. The first request waits for that update (max. 70 s). `SIGTERM` stops it cleanly.
- **Security:** it listens on localhost only, with no authentication; do not expose it to a network. A request whose `Origin` is a foreign web page gets 403 (local apps and browser extensions are allowed). The download route only serves `.txt` files from its private folder (strict names, no symlinks). `/ping` only gives the name and PID.
- **Troubleshooting:** “Python 3.10 or newer is required” → install Python or use `KASAII_PYTHON`. “an instance is already running” → it is already up (KASAII or `--service`). If the header says “automatic translation into English” → no reliable original track was found and English was used; `tools/diagnose.py <URL>` shows what YouTube offers. Log: `~/IA/logs/mcp-youtube-transcript.log`.
- Videos are subject to YouTube's terms and their authors' rights. Provided as is, without warranty.

## License

[GPL-3.0-or-later](LICENSE). Third-party components and their licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
