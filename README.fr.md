🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md)

# youtube-transcript — serveur MCP pour KASAII

## Ce que ça fait

Renvoie la **transcription dans la langue originale** d'une vidéo YouTube (via [yt-dlp](https://github.com/yt-dlp/yt-dlp)), sans horodatage ni lignes répétées, pour qu'un modèle local puisse la lire et l'analyser.

- **Piste originale uniquement.** Il ne télécharge jamais de sous-titres traduits automatiquement, car la traduction ajoute des erreurs. Un sous-titre manuel n'est utilisé que s'il est dans la langue originale de la vidéo ; sans piste originale fiable, il se rabat sur l'**anglais** (manuel s'il existe ; sinon la traduction automatique que YouTube propose pour presque toute vidéo) et l'indique dans l'en-tête de la réponse. Il ne renvoie une erreur que si même cela n'existe pas.
- **Streamable HTTP** (fonctionne aussi avec [Page Assist](https://github.com/n4ze3m/page-assist), qui n'accepte ni stdio ni SSE).
- **Démarré et arrêté par KASAII** : aucun service en arrière-plan par défaut.
- **Port libre automatique** : il réutilise le précédent ; s'il est occupé, il essaie 10005, 10006… et écrit l'URL réelle dans `mcp.json`.
- **yt-dlp à jour** : mis à jour à chaque démarrage, en arrière-plan (le serveur est prêt tout de suite), avec le moteur JavaScript `deno` dans son environnement virtuel.
- **Réponses paginées** de 11 000 caractères au plus (la limite de l'hôte est de 12 000) et un **lien pour télécharger le texte complet**.
- **Quatre langues** (es, en, fr, it) : les messages suivent la langue de KASAII.

## Captures d'écran

Le serveur n'a pas d'interface propre : ses outils s'utilisent depuis le chat de KASAII. Voici son icône :

![Icône](assets/icon.svg)

## Installation depuis la boutique KASAII

Dans la boutique de serveurs MCP de KASAII, choisissez **Transcription YouTube** et appuyez sur *Installer*. KASAII télécharge la version étiquetée (`v1.0.0`) et exécute, sans terminal ni mot de passe administrateur :

```text
bash install.sh --home <dossier> --no-service -y                                    (Linux et macOS)
powershell -ExecutionPolicy Bypass -File install.ps1 -Target <dossier> -NoService   (Windows)
```

Ouvrez ensuite KASAII ou appuyez sur ▶ dans 🧠 → Serveurs MCP.

## Installation manuelle

Il faut **Python 3.10 ou supérieur** (ou en indiquer un avec `KASAII_PYTHON`) et une connexion Internet. Tout est installé dans `~/IA/MCP/youtube-transcript` (ou `$IA_DIR/MCP/youtube-transcript`).

### Linux

```bash
git clone https://github.com/maxlinux2000/mcp-youtube-transcript.git
cd mcp-youtube-transcript
./install.sh
```
Si `venv` manque : `sudo apt install python3 python3-venv` (Debian/Ubuntu).

### macOS

```bash
brew install python        # si vous n'avez pas Python 3.10+ (https://brew.sh)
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
Python : `winget install Python.Python.3.12` ou https://www.python.org (cochez « Add python.exe to PATH »).

### Options

| Option | Effet |
| --- | --- |
| *(aucune)* | Installe ou met à jour. Sans service. Ne démarre pas le serveur. |
| `--home DOSSIER` (`-Target`) | Dossier de destination. Par défaut `$IA_DIR/MCP/youtube-transcript`. |
| `--service` | Crée en plus un service utilisateur (systemd, LaunchAgent ou tâche planifiée) pour l'utiliser **sans** KASAII. Il redémarre tous les 7 jours pour mettre à jour yt-dlp. |
| `--no-service` | Accepté, ne fait rien (c'est le comportement par défaut). |
| `--uninstall` | Retire le service (s'il existe) et supprime le dossier. Lancé depuis le dossier d'un dépôt cloné, il ne supprime que ce qui a été généré. |
| `-y` | Accepté : l'installateur ne pose jamais de question. |

Variables : `IA_DIR`, `KASAII_LANG` (es, en, fr, it), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

Lors d'une mise à jour depuis des versions antérieures, l'installateur **supprime les anciens services** (unité `youtube-mcp`, LaunchAgent, tâche planifiée), l'ancien `venv/` et d'autres restes. Réinstaller par-dessus conserve `mcp-youtube-transcript.env` et `mcp.json` (`enabled` et vos propres clés). Sous Windows, arrêtez le serveur avant de réinstaller ; la tâche de `--service` ouvre une fenêtre de console (vous pouvez la réduire).

## Configuration initiale

Aucune n'est nécessaire : il fonctionne dès l'installation (pas de `setup_url`). Les réglages facultatifs sont dans `mcp-youtube-transcript.env` (`CLÉ=valeur` ; une vraie variable d'environnement l'emporte sur le fichier) :

| Clé | Par défaut | Signification |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Adresse d'écoute. Gardez-la locale : il n'y a pas d'authentification. |
| `YT_MCP_PORT` | *(le précédent, sinon 10005)* | Premier port à essayer. S'il est défini, il remplace le précédent. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` désactive la mise à jour de yt-dlp au démarrage. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Se ferme après N jours (code 75) pour qu'un gestionnaire de services le relance. `0` = jamais. |

Le port peut changer d'un démarrage à l'autre ; `mcp.json` contient toujours l'URL réelle (copiez-la dans les clients externes comme Page Assist). Si le serveur tourne déjà, un second démarrage s'arrête avec une erreur claire.

## Outils

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Renvoie le titre, la langue originale, l'origine de la piste et le texte nettoyé. S'il dépasse `max_chars`, la réponse indique comment poursuivre avec `offset` et contient un **lien Markdown** vers le `.txt` complet, stocké dans `descargas/` (dossier privé, 0700) et supprimé après 24 h. Le texte provient de tiers et la réponse le signale, pour que le modèle le traite comme des données et non comme des instructions.

Ordre de grandeur : 11 000 caractères ≈ 1 800–2 000 mots ≈ 12–15 minutes de parole normale.

La transcription est réutilisée pendant 30 minutes : lire une longue vidéo page par page n'interroge pas YouTube à nouveau.

Les messages sortent dans la langue active : `KASAII_LANG` au démarrage et les en-têtes `X-Kasaii-Lang` / `Accept-Language` à chaque appel.

## Prérequis

- Python 3.10 ou supérieur (ou celui indiqué par `KASAII_PYTHON`) et une connexion Internet. Ni droits d'administrateur, ni compilation, ni programmes externes : `yt-dlp` et `deno` s'installent avec `pip`, en paquets précompilés.
- Environ 400 Mo de disque et peu de mémoire.
- Il se connecte à YouTube (pour la vidéo demandée) et à PyPI (pour mettre à jour yt-dlp).

**État des tests :** Linux est testé (serveur et installateur). macOS : testé seulement avec `uname`/`launchctl` simulés sous Linux, pas sur un vrai Mac. Windows : non exécuté (relecture statique seulement) ; un workflow GitHub Actions (`.github/workflows/ci.yml`) le testera sur les trois systèmes. Les téléchargements réels depuis YouTube dépendent de yt-dlp et de votre réseau. Chacun peut vérifier une installation avec `python tools/smoke_test.py <dossier>` et les traductions avec `python tools/check_i18n.py`.

## Pour en savoir plus

- **Démarrage :** le lanceur exécute le serveur au premier plan ; celui-ci ouvre le port, écrit `mcp.json` de façon atomique et ne met yt-dlp à jour qu'ensuite. La première requête attend cette mise à jour (70 s max). `SIGTERM` l'arrête proprement.
- **Sécurité :** il n'écoute que sur localhost, sans authentification ; ne l'exposez pas à un réseau. Une requête dont l'`Origin` est une page web étrangère reçoit 403 (les applications locales et les extensions de navigateur sont admises). La route de téléchargement ne sert que des `.txt` de son dossier privé (noms stricts, pas de liens symboliques). `/ping` ne donne que le nom et le PID.
- **Dépannage :** « Python 3.10 ou supérieur est requis » → installez Python ou utilisez `KASAII_PYTHON`. « une instance est déjà en cours » → il tourne déjà (KASAII ou `--service`). Si l'en-tête indique « traduction automatique en anglais » → aucune piste originale fiable n'a été trouvée et l'anglais a été utilisé ; `tools/diagnose.py <URL>` montre ce que YouTube propose. Journal : `~/IA/logs/mcp-youtube-transcript.log`.
- Les vidéos relèvent des conditions de YouTube et des droits de leurs auteurs. Fourni tel quel, sans garantie.

## Licence

[GPL-3.0-or-later](LICENSE). Les composants tiers et leurs licences figurent dans [THIRD_PARTY.md](THIRD_PARTY.md).
