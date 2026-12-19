🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md)

# youtube-transcript — MCP server for KASAII

## What it does

Returns the **original-language transcript** of a YouTube video (via [yt-dlp](https://github.com/yt-dlp/yt-dlp)), without timestamps or repeated lines, so a local model can read and analyze it.

- **Original track only.** It never downloads auto-translated subtitles, because translation adds errors. A manual subtitle is used only if it is in the video's original language; with no reliable original track it falls back to **English** (manual if it exists; otherwise the automatic translation YouTube offers for almost any video) and says so in the answer header. It only returns an error if not even that exists.
- **Streamable HTTP** (also works with [Page Assist](https://github.com/n4ze3m/page-assist), which accepts neither stdio nor SSE).
- **Started and stopped by KASAII**: no background service by default.
- **Automatic free port**: it reuses the previous one; if busy, it tries 10005, 10006… and writes the real URL to `mcp.json`.
- **yt-dlp kept current**: updated at every start, in the background (the server is ready at once), with the `deno` JavaScript runtime inside its virtual environment.
- **Paged answers** of at most 11,000 characters (the host limit is 12,000) and a **link to download the full text**.
- **Four languages** (es, en, fr, it): messages follow KASAII's language.

## Screenshots

The server has no interface of its own: its tools are used from the KASAII chat. This is its icon:

![Icon](assets/icon.svg)

## Installing from the KASAII store

In KASAII's MCP server store, pick **YouTube Transcript** and press *Install*. KASAII downloads the tagged version (`v1.0.0`) and runs, with no terminal and no administrator password:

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

Variables: `IA_DIR`, `KASAII_LANG` (es, en, fr, it), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

When upgrading from earlier versions, the installer **removes old services** (the `youtube-mcp` unit, LaunchAgent, scheduled task), the old `venv/` and other leftovers. Reinstalling over an existing install keeps `mcp-youtube-transcript.env` and `mcp.json` (`enabled` and your own keys). On Windows, stop the server before reinstalling; the `--service` task opens a console window (you can minimize it).

## Initial setup

None needed: it works right after installing (there is no `setup_url`). Optional settings live in `mcp-youtube-transcript.env` (`KEY=value`; a real environment variable wins over the file):

| Key | Default | Meaning |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Listen address. Keep it local: there is no authentication. |
| `YT_MCP_PORT` | *(previous one, else 10005)* | First port to try. If set, it is used instead of the previous one. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` disables the yt-dlp update at start. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Exit after N days (code 75) so a service manager relaunches it. `0` = never. |

The port can change between starts; `mcp.json` always holds the real URL (copy it into external clients such as Page Assist). If the server is already running, a second start exits with a clear error.

## Tools

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Returns the title, original language, track source and the cleaned text. If it is longer than `max_chars`, it says how to continue with `offset` and includes a **Markdown link** to the complete `.txt`, stored in `descargas/` (private folder, 0700) and deleted after 24 h. The text is third-party content and the answer says so, so the model treats it as data, not as instructions.

Rough size: 11,000 characters ≈ 1,800–2,000 words ≈ 12–15 minutes of normal speech.

The transcript is reused for 30 minutes: reading a long video page by page does not query YouTube again.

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
