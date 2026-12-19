🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md)

# youtube-transcript — server MCP per KASAII

## Cosa fa

Restituisce la **trascrizione nella lingua originale** di un video di YouTube (tramite [yt-dlp](https://github.com/yt-dlp/yt-dlp)), senza marcatori temporali né righe ripetute, così un modello locale può leggerla e analizzarla.

- **Solo la traccia originale.** Non scarica mai sottotitoli tradotti automaticamente, perché la traduzione aggiunge errori. Un sottotitolo manuale si usa solo se è nella lingua originale del video; senza una traccia originale affidabile ripiega sull'**inglese** (manuale se esiste; altrimenti la traduzione automatica che YouTube offre per quasi ogni video) e lo segnala nell'intestazione della risposta. Restituisce un errore solo se nemmeno questo esiste.
- **Streamable HTTP** (funziona anche con [Page Assist](https://github.com/n4ze3m/page-assist), che non accetta né stdio né SSE).
- **Avviato e fermato da KASAII**: nessun servizio in background per impostazione predefinita.
- **Porta libera automatica**: riusa la precedente; se è occupata prova 10005, 10006… e scrive l'URL reale in `mcp.json`.
- **yt-dlp sempre aggiornato**: si aggiorna a ogni avvio, in background (il server è pronto subito), con il motore JavaScript `deno` nel suo ambiente virtuale.
- **Risposte a pagine** di al massimo 11.000 caratteri (il limite dell'host è 12.000) e un **link per scaricare il testo completo**.
- **Quattro lingue** (es, en, fr, it): i messaggi seguono la lingua di KASAII.

## Schermate

Il server non ha un'interfaccia propria: i suoi strumenti si usano dalla chat di KASAII. Questa è la sua icona:

![Icona](assets/icon.svg)

## Installazione dallo store di KASAII

Nello store dei server MCP di KASAII scegli **Trascrizione YouTube** e premi *Installa*. KASAII scarica la versione con tag (`v1.0.0`) ed esegue, senza terminale e senza password di amministratore:

```text
bash install.sh --home <cartella> --no-service -y                                   (Linux e macOS)
powershell -ExecutionPolicy Bypass -File install.ps1 -Target <cartella> -NoService  (Windows)
```

Poi apri KASAII o premi ▶ in 🧠 → Server MCP.

## Installazione manuale

Serve **Python 3.10 o superiore** (o indicarne uno con `KASAII_PYTHON`) e una connessione a Internet. Tutto finisce in `~/IA/MCP/youtube-transcript` (oppure `$IA_DIR/MCP/youtube-transcript`).

### Linux

```bash
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
./install.sh
```
Se manca `venv`: `sudo apt install python3 python3-venv` (Debian/Ubuntu).

### macOS

```bash
brew install python        # se non hai Python 3.10+ (https://brew.sh)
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
Python: `winget install Python.Python.3.12` oppure https://www.python.org (spunta «Add python.exe to PATH»).

### Opzioni

| Opzione | Effetto |
| --- | --- |
| *(nessuna)* | Installa o aggiorna. Senza servizio. Non avvia il server. |
| `--home CARTELLA` (`-Target`) | Cartella di destinazione. Predefinita `$IA_DIR/MCP/youtube-transcript`. |
| `--service` | Crea anche un servizio utente (systemd, LaunchAgent o attività pianificata) per usarlo **senza** KASAII. Si riavvia ogni 7 giorni per aggiornare yt-dlp. |
| `--no-service` | Accettata, non fa nulla (è il comportamento predefinito). |
| `--uninstall` | Rimuove il servizio (se esiste) ed elimina la cartella. Eseguita dentro la cartella di un repository clonato, elimina solo ciò che è stato generato. |
| `-y` | Accettata: l'installer non fa mai domande. |

Variabili: `IA_DIR`, `KASAII_LANG` (es, en, fr, it), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

Aggiornando da versioni precedenti, l'installer **rimuove i vecchi servizi** (unità `youtube-mcp`, LaunchAgent, attività pianificata), il vecchio `venv/` e altri residui. Reinstallare sopra conserva `mcp-youtube-transcript.env` e `mcp.json` (`enabled` e le tue chiavi). Su Windows ferma il server prima di reinstallare; l'attività di `--service` apre una finestra di console (puoi ridurla a icona).

## Configurazione iniziale

Non serve: funziona subito dopo l'installazione (non c'è `setup_url`). Le impostazioni facoltative sono in `mcp-youtube-transcript.env` (`CHIAVE=valore`; una vera variabile d'ambiente ha la precedenza sul file):

| Chiave | Predefinito | Significato |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Indirizzo di ascolto. Lascialo locale: non c'è autenticazione. |
| `YT_MCP_PORT` | *(la precedente, altrimenti 10005)* | Prima porta da provare. Se definita, sostituisce la precedente. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` disattiva l'aggiornamento di yt-dlp all'avvio. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Si chiude dopo N giorni (codice 75) perché un gestore di servizi lo rilanci. `0` = mai. |

La porta può cambiare da un avvio all'altro; `mcp.json` contiene sempre l'URL reale (copialo nei client esterni come Page Assist). Se il server è già in esecuzione, un secondo avvio termina con un errore chiaro.

## Strumenti

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Restituisce titolo, lingua originale, origine della traccia e il testo pulito. Se supera `max_chars`, la risposta indica come proseguire con `offset` e include un **link Markdown** al `.txt` completo, salvato in `descargas/` (cartella privata, 0700) e cancellato dopo 24 ore. Il testo è di terzi e la risposta lo segnala, così il modello lo tratta come dati e non come istruzioni.

Ordine di grandezza: 11.000 caratteri ≈ 1.800–2.000 parole ≈ 12–15 minuti di parlato normale.

La trascrizione viene riutilizzata per 30 minuti: leggere un video lungo a pagine non interroga di nuovo YouTube.

I messaggi escono nella lingua attiva: `KASAII_LANG` all'avvio e le intestazioni `X-Kasaii-Lang` / `Accept-Language` a ogni chiamata.

## Requisiti

- Python 3.10 o superiore (o quello indicato da `KASAII_PYTHON`) e una connessione a Internet. Niente diritti di amministratore, compilazione o programmi esterni: `yt-dlp` e `deno` si installano con `pip`, come pacchetti già compilati.
- Circa 400 MB di disco e poca memoria.
- Si collega a YouTube (per il video richiesto) e a PyPI (per aggiornare yt-dlp).

**Stato dei test:** Linux è testato (server e installer). macOS: testato solo con `uname`/`launchctl` simulati su Linux, non su un Mac reale. Windows: non eseguito (solo revisione statica); un workflow di GitHub Actions (`.github/workflows/ci.yml`) lo proverà sui tre sistemi. I download reali da YouTube dipendono da yt-dlp e dalla tua rete. Chiunque può verificare un'installazione con `python tools/smoke_test.py <cartella>` e le traduzioni con `python tools/check_i18n.py`.

## Maggiori informazioni

- **Come parte:** il launcher esegue il server in primo piano; questo apre la porta, scrive `mcp.json` in modo atomico e solo dopo aggiorna yt-dlp. La prima richiesta aspetta l'aggiornamento (max. 70 s). `SIGTERM` lo ferma in modo pulito.
- **Sicurezza:** ascolta solo su localhost, senza autenticazione; non esporlo a una rete. Una richiesta con `Origin` di una pagina web esterna riceve 403 (sono ammesse le app locali e le estensioni del browser). Il percorso di download serve solo file `.txt` della sua cartella privata (nomi rigidi, niente link simbolici). `/ping` dà solo il nome e il PID.
- **Problemi frequenti:** «serve Python 3.10 o superiore» → installa Python o usa `KASAII_PYTHON`. «c'è già un'istanza» → è già attivo (KASAII o `--service`). Se l'intestazione dice «traduzione automatica in inglese» → non è stata trovata una traccia originale affidabile ed è stato usato l'inglese; `tools/diagnose.py <URL>` mostra cosa offre YouTube. Registro: `~/IA/logs/mcp-youtube-transcript.log`.
- I video sono soggetti alle condizioni di YouTube e ai diritti dei loro autori. Fornito così com'è, senza garanzia.

## Licenza

[GPL-3.0-or-later](LICENSE). I componenti di terze parti e le loro licenze sono elencati in [THIRD_PARTY.md](THIRD_PARTY.md).
