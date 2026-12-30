🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# youtube-transcript — MCP-Server für KASAII

## Was er tut

Liefert das **Transkript in der Originalsprache** eines YouTube-Videos (über [yt-dlp](https://github.com/yt-dlp/yt-dlp)), ohne Zeitmarken und ohne wiederholte Zeilen, damit ein lokales Modell es lesen und analysieren kann.

- **Nur die Originalspur.** Automatisch übersetzte Untertitel werden nie geladen, weil die Übersetzung Fehler hinzufügt. Ein manueller Untertitel wird nur verwendet, wenn er in der Originalsprache des Videos vorliegt; ohne verlässliche Originalspur wird auf **Englisch** zurückgegriffen (manuell, falls vorhanden; sonst die automatische Übersetzung, die YouTube für fast jedes Video anbietet), und die Antwort weist im Kopf darauf hin. Ein Fehler kommt nur, wenn nicht einmal das existiert.
- **Streamable HTTP** (funktioniert auch mit [Page Assist](https://github.com/n4ze3m/page-assist), das weder stdio noch SSE akzeptiert).
- **Von KASAII gestartet und beendet**: standardmäßig kein Hintergrunddienst.
- **Automatisch freier Port**: Er verwendet den vorherigen; ist dieser belegt, probiert er 10005, 10006 … und schreibt die tatsächliche URL in `mcp.json`.
- **yt-dlp bleibt aktuell**: Es wird bei jedem Start im Hintergrund aktualisiert (der Server ist sofort bereit), mit der JavaScript-Laufzeit `deno` in seiner virtuellen Umgebung.
- **Seitenweise Antworten** mit höchstens 11.000 Zeichen (das Limit des Hosts liegt bei 12.000) und ein **Link zum Herunterladen des vollständigen Textes**.
- **Fünf Sprachen** (es, en, fr, it, de): Die Meldungen folgen der Sprache von KASAII.

## Screenshots

Der Server hat keine eigene Oberfläche: Seine Werkzeuge werden im KASAII-Chat benutzt. Das ist sein Symbol:

![Symbol](assets/icon.svg)

## Installation über den KASAII-Store

Wähle im MCP-Server-Store von KASAII **YouTube: Transkripte und Videos** und klicke auf *Installieren*. KASAII lädt die mit einem Tag versehene Version (`v1.4.0`) und führt ohne Terminal und ohne Administratorpasswort aus:

```text
bash install.sh --home <Ordner> --no-service -y                                     (Linux und macOS)
powershell -ExecutionPolicy Bypass -File install.ps1 -Target <Ordner> -NoService    (Windows)
```

Öffne danach KASAII oder klicke auf ▶ unter 🧠 → MCP-Server.

## Manuelle Installation

Du brauchst **Python 3.10 oder neuer** (oder verweise mit `KASAII_PYTHON` auf eines) und eine Internetverbindung. Alles landet in `~/IA/MCP/youtube-transcript` (oder `$IA_DIR/MCP/youtube-transcript`).

### Linux

```bash
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
./install.sh
```
Fehlt `venv`: `sudo apt install python3 python3-venv` (Debian/Ubuntu).

### macOS

```bash
brew install python        # falls du kein Python 3.10+ hast (https://brew.sh)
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
Python: `winget install Python.Python.3.12` oder https://www.python.org („Add python.exe to PATH“ ankreuzen).

### Optionen

| Option | Wirkung |
| --- | --- |
| *(keine)* | Installiert oder aktualisiert. Kein Dienst. Startet den Server nicht. |
| `--home ORDNER` (`-Target`) | Zielordner. Standard `$IA_DIR/MCP/youtube-transcript`. |
| `--service` | Legt zusätzlich einen Benutzerdienst an (systemd, LaunchAgent oder geplante Aufgabe), zur Nutzung **ohne** KASAII. Er startet alle 7 Tage neu, um yt-dlp zu aktualisieren. |
| `--no-service` | Wird akzeptiert und tut nichts (das ist das Standardverhalten). |
| `--uninstall` | Entfernt den Dienst (falls vorhanden) und löscht den Ordner. Aus dem Ordner eines geklonten Repositorys ausgeführt, entfernt es nur erzeugte Dateien. |
| `-y` | Wird akzeptiert: Das Installationsprogramm fragt nie nach. |

Variablen: `IA_DIR`, `KASAII_LANG` (es, en, fr, it, de), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

Beim Upgrade früherer Versionen **entfernt das Installationsprogramm alte Dienste** (die Unit `youtube-mcp`, den LaunchAgent, die geplante Aufgabe), das alte `venv/` und andere Altlasten. Eine Neuinstallation über eine bestehende behält `mcp-youtube-transcript.env` und `mcp.json` (`enabled` und deine eigenen Schlüssel). Beende unter Windows den Server vor der Neuinstallation; die Aufgabe von `--service` öffnet ein Konsolenfenster (du kannst es minimieren).

## Ersteinrichtung

Nicht nötig: Er funktioniert direkt nach der Installation (es gibt keine `setup_url`). Optionale Einstellungen stehen in `mcp-youtube-transcript.env` (`SCHLÜSSEL=Wert`; eine echte Umgebungsvariable hat Vorrang vor der Datei):

| Schlüssel | Standard | Bedeutung |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Lauschadresse. Halte sie lokal: Es gibt keine Authentifizierung. |
| `YT_MCP_PORT` | *(der vorherige, sonst 10005)* | Erster zu testender Port. Wenn gesetzt, wird er statt des vorherigen verwendet. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` deaktiviert die yt-dlp-Aktualisierung beim Start. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Nach N Tagen beenden (Code 75), damit ein Dienstmanager neu startet. `0` = nie. |
| `YT_MCP_LLM_URL` | *(leer)* | OpenAI-kompatible Basis-URL des Modells, das zusammenfasst, z. B. `http://127.0.0.1:8080/v1` (die KASAII-Engine). Leer = das Werkzeug existiert nicht. Verwende ein lokales Modell: Der Videotext wird an dieses gesendet. |
| `YT_MCP_LLM_MODEL` / `YT_MCP_LLM_API_KEY` | *(leer)* | Modellname und Schlüssel, falls dein Server sie braucht. |
| `YT_MCP_CHUNK_WORDS` | `1200` | Wörter pro Abschnitt. |
| `YT_MCP_WAIT_SECONDS` | `40` | Sekunden, die das Werkzeug wartet, bevor es den Fortschritt zurückgibt. |
| `YT_MCP_LIBRARY` | `1` | `1` an. `0` schaltet die Videobibliothek und ihr Panel aus (siehe Werkzeuge). |
| `YT_MCP_LIBRARY_DIR` | `biblioteca` | Ordner für Videos und Daten (relativ zum Serverordner oder absolut). |
| `YT_MCP_RAG_DIR` | *(`<IA_DIR>/MCP/rag/inbox`)* | Vom RAG überwachter Ordner: Die `.md`-Dateien werden automatisch aufgenommen. |
| `YT_MCP_LIBRARY_MAX_GB` | `5` | Speicherlimit der Bibliothek. |
| `YT_MCP_LIBRARY_MAX_VIDEOS` | `100` | Höchstzahl an Videos pro Playlist. |
| `YT_MCP_SUB_LANGS` | `es,en,fr,it` | Sprachen der gespeicherten Untertitel (für Deutsch `de` ergänzen). |
| `YT_MCP_AUDIO_LANGS` | *(= `YT_MCP_SUB_LANGS`)* | Zusätzliche Audiosprachen, die gespeichert werden, wenn YouTube sie anbietet. Leer = keine. |
| `YT_MCP_COOKIES` | `auto` | `auto` (nutzt die Cookies des geöffneten Browsers: Chrome, Firefox, Edge, Brave …) oder ein Browsername (`chrome`, `firefox` …). Weniger YouTube-Sperren und 429-Fehler, und altersbeschränkte Videos funktionieren. `0` schaltet es aus; wenn du nicht möchtest, dass sie verwendet werden, melde dich einfach im Browser von YouTube ab. yt-dlp liest sie auf deinem Rechner; sie werden weder gespeichert noch protokolliert. |
| `YT_MCP_BATCH_SIZE` | `5` | Videos am Stück vor einer Pause: YouTube bremst Download-Schübe aus oder blockiert sie. |
| `YT_MCP_BATCH_REST_SECONDS` | `90` | Dauer dieser Pause (`0` = keine Pausen). |
| `YT_MCP_PAUSE_SECONDS` | `2` | Pause zwischen Anfragen an YouTube; senke sie (z. B. `0.5`), um schneller zu sein, auf die Gefahr von mehr Sperren. |
| `YT_MCP_COMMENTS` | `20` | Zu speichernde Top-Kommentare (`0` = keine). |

Der Port kann sich zwischen Starts ändern; `mcp.json` enthält immer die tatsächliche URL (kopiere sie in externe Clients wie Page Assist). Läuft der Server bereits, endet ein zweiter Start mit einer klaren Fehlermeldung.

## Werkzeuge

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Liefert Titel, Originalsprache, Herkunft der Spur und den bereinigten Text. Ist er länger als `max_chars`, wird gesagt, wie man mit `offset` fortfährt, und ein **Markdown-Link** zur vollständigen `.txt` beigefügt, die in `descargas/` liegt (privater Ordner, 0700) und nach 24 h gelöscht wird. Der Text stammt von Dritten und die Antwort sagt das, damit das Modell ihn als Daten und nicht als Anweisungen behandelt.

Ungefähre Größe: 11.000 Zeichen ≈ 1.800–2.000 Wörter ≈ 12–15 Minuten normales Sprechen.

Das Transkript wird 30 Minuten lang wiederverwendet: Ein langes Video seitenweise zu lesen, fragt YouTube nicht erneut ab.

`summarize_youtube_transcript(url)` — Zusammenfassung mit dem lokalen Modell (optional)

Existiert nur, wenn du `YT_MCP_LLM_URL` setzt. Es teilt das Transkript in Abschnitte zu ~1.200 Wörtern, lässt das lokale Modell jeden zusammenfassen und gibt in den Chat nur die Gesamtzusammenfassung und die Notizen nach Teilen zurück (nie den vollständigen Text, der hinter dem Download-Link bleibt). Ein langes Video kann Minuten dauern: Ist es nach ~40 s nicht fertig, antwortet es mit dem Fortschritt, und du rufst einfach erneut mit derselben URL auf. Das Ergebnis wird 30 Minuten lang wiederverwendet. Die Zusammenfassung ist automatisch und kann Fehler enthalten.

### Videobibliothek (optional)

Standardmäßig aktiv (`YT_MCP_LIBRARY=0` schaltet sie aus). Sie fügt ein Web-Panel hinzu, das KASAII in seiner Oberfläche anzeigt (`web_url`), und das Werkzeug `list_video_library()`. **Nur für den persönlichen Gebrauch**: Beachte das Urheberrecht und die Nutzungsbedingungen von YouTube.

- **Nur Playlists**: Füge die URL einer Playlist ein; einzelne Videos, Kanäle und „Mix“-Playlists werden nicht akzeptiert. Der Download erfolgt in 360p, mit Warteschlange, Fortschritt und einer Abbrechen-Schaltfläche. Bei der Installation wird nie etwas heruntergeladen.
- **Speicherlimit** (`YT_MCP_LIBRARY_MAX_GB`): Ist es erreicht, hält der Download an und sagt es. Eine Stunde Video belegt etwa 200–250 MB.
- **`.vtt`-Untertitel** mit einer Sprachauswahl wie bei YouTube: die Originalspur und die automatischen Übersetzungen von YouTube (als solche gekennzeichnet) in die eingestellten Sprachen.
- **Ein Ordner pro Video** (`biblioteca/videos/<ID>/`, mit der ID aus der YouTube-URL): `<ID>.mp4`, `<ID>.json` (Beschreibung, Datum, Kanal und die Top-Kommentare), `<ID>.md` (das Transkript für das RAG, von dem eine Kopie in den Eingangsordner geht), die `.vtt`-Dateien, das Vorschaubild, das Audio in anderen Sprachen, falls vorhanden, und eine `index.html`.
- **Eine Seite mit Player** (`/videos/<ID>/`, die `index.html` dieses Ordners, in reinem JavaScript): Untertitel; `F` Vollbild; `→` und `←` springen 20 s vor und zurück; die Leertaste pausiert; Schaltflächen **− / +** für die Geschwindigkeit (0,25×–3×); **Flaggen** zur Sprachwahl: Gibt es Audio in dieser Sprache, wird es abgespielt (die automatische Synchronisation, die YouTube für manche Videos veröffentlicht), sonst bleibt das Originalaudio mit Untertiteln; eine CC-Schaltfläche; die Beschreibung (mit anklickbaren Links und Zeiten) und die Kommentare. `#t=Sekunden` öffnet das Video an dieser Stelle.
- **Transkript für das RAG**: eine `.md` pro Video (`Playlist - Titel (ID).md`) in `~/IA/MCP/rag/inbox`, die das RAG überwacht und von selbst verarbeitet. Sie hat einen YAML-Kopf (`title`, `channel`, `playlist`, `published`, `duration`, `video_url`, `source_url`, `language`) und den Text mit einer Marke `[HH:MM:SS]` am Anfang jeder Zeile. `video_url` ist der lokale Link `/video/<ID>.mp4`, der `#t=Sekunden` akzeptiert. Die Datei wird einmal geschrieben, wenn das Video vollständig ist, und nie überschrieben; ändert sich der Port später, werden die Links in bereits gelieferten `.md`-Dateien nicht aktualisiert (der Server verwendet den vorherigen Port wieder, wann immer er frei ist).
- Anfragen an YouTube laufen **eine nach der anderen**, mit 2 s Pause dazwischen. Existiert ein Untertitel oder eine Audiospur nicht, antwortet YouTube oft „429 too many requests“: Das wird als „nicht verfügbar“ behandelt und die nächste probiert, ohne Wiederholungen.
- `ffmpeg` wird nur gebraucht, wenn YouTube das fertige 360p-Format nicht anbietet (optional; fehlt es, wird dieses Video mit einem Hinweis übersprungen).
- **Verwaltung der Playlists**: Neben dem Namen jeder Playlist gibt es **Aktualisieren** (sucht auf YouTube nach neuen Videos und lädt nur die fehlenden) und **Playlist löschen** (entfernt die Playlist und ihre Videos von der Festplatte; zur Bestätigung muss ihr genauer Name kopiert und eingefügt werden).
- **Fortschritt und Wiederaufnahme**: Der Balken nimmt die Gesamtzahl der Videos des Stapels als Bezug und zeigt Titel, Phase und Geschwindigkeit. Nach einem Stromausfall oder Neustart des Servers setzt sich die offene Warteschlange von selbst fort; fällt das Netz aus, wartet er und versucht es erneut (15 s, dann länger, bis zu 5 min), bis es wieder da ist. „Abbrechen“ stoppt auch die Wiederaufnahme.
- **Konsole**: Unter dem Fortschrittsbalken gibt es eine einklappbare „Konsole“, standardmäßig geschlossen, die zeigt, was yt-dlp gerade tut (letzte 400 Zeilen, URL-Signaturen entfernt).
- **Untertitel nur in `YT_MCP_SUB_LANGS`** (Standard es, en, fr, it): Andere Sprachen werden nicht gespeichert, auch nicht, wenn es die Originalsprache des Videos ist.
- Die Videos liegen im Ordner `biblioteca/` und bleiben bei Updates erhalten.

Die Meldungen erscheinen in der aktiven Sprache: `KASAII_LANG` beim Start und die Header `X-Kasaii-Lang` / `Accept-Language` bei jedem Aufruf.

## Anforderungen

- Python 3.10 oder neuer (oder das, auf das `KASAII_PYTHON` zeigt) und eine Internetverbindung. Keine Administratorrechte, kein Kompilieren, keine externen Programme: `yt-dlp` und `deno` werden mit `pip` als fertige Pakete installiert.
- Etwa 400 MB Festplatte und wenig Arbeitsspeicher.
- Er verbindet sich mit YouTube (für das angeforderte Video) und mit PyPI (um yt-dlp zu aktualisieren).

**Teststand:** Linux ist getestet (Server und Installationsprogramm). macOS: nur mit simuliertem `uname`/`launchctl` unter Linux getestet, nicht auf einem echten Mac. Windows: nicht ausgeführt (nur statische Prüfung); ein GitHub-Actions-Workflow (`.github/workflows/ci.yml`) testet alle drei Systeme. Echte YouTube-Downloads hängen von yt-dlp und deinem Netz ab. Jeder kann eine Installation mit `python tools/smoke_test.py <Ordner>` und die Übersetzungen mit `python tools/check_i18n.py` prüfen.

## Weitere Informationen

- **Wie er startet:** Der Starter führt den Server im Vordergrund aus; er öffnet den Port, schreibt `mcp.json` atomar und aktualisiert erst dann yt-dlp. Die erste Anfrage wartet auf diese Aktualisierung (max. 70 s). `SIGTERM` beendet ihn sauber.
- **Sicherheit:** Er lauscht nur auf localhost, ohne Authentifizierung; setze ihn keinem Netzwerk aus. Eine Anfrage, deren `Origin` eine fremde Webseite ist, erhält 403 (lokale Apps und Browsererweiterungen sind erlaubt). Die Download-Route liefert nur `.txt`-Dateien aus ihrem privaten Ordner (strikte Namen, keine Symlinks). `/ping` gibt nur Namen und PID zurück.
- **Fehlerbehebung:** „Python 3.10 oder neuer ist erforderlich“ → Python installieren oder `KASAII_PYTHON` verwenden. „eine Instanz läuft bereits“ → er läuft schon (KASAII oder `--service`). Steht im Kopf „automatische Übersetzung ins Englische“ → es wurde keine verlässliche Originalspur gefunden und Englisch verwendet; `tools/diagnose.py <URL>` zeigt, was YouTube anbietet. Protokoll: `~/IA/logs/mcp-youtube-transcript.log`.
- Die Videos unterliegen den Nutzungsbedingungen von YouTube und den Rechten ihrer Urheber. Bereitgestellt wie besehen, ohne Gewährleistung.

## Lizenz

[GPL-3.0-or-later](LICENSE). Komponenten Dritter und ihre Lizenzen sind in [THIRD_PARTY.md](THIRD_PARTY.md) aufgeführt.
