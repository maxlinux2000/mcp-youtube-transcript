🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# youtube-transcript — serveur MCP pour KASAII

## Ce que ça fait

Renvoie la **transcription dans la langue originale** d'une vidéo YouTube (via [yt-dlp](https://github.com/yt-dlp/yt-dlp)), sans horodatage ni lignes répétées, pour qu'un modèle local puisse la lire et l'analyser.

- **Piste originale uniquement.** Il ne télécharge jamais de sous-titres traduits automatiquement, car la traduction ajoute des erreurs. Un sous-titre manuel n'est utilisé que s'il est dans la langue originale de la vidéo ; sans piste originale fiable, il se rabat sur l'**anglais** (manuel s'il existe ; sinon la traduction automatique que YouTube propose pour presque toute vidéo) et l'indique dans l'en-tête de la réponse. Il ne renvoie une erreur que si même cela n'existe pas.
- **Streamable HTTP** (fonctionne aussi avec [Page Assist](https://github.com/n4ze3m/page-assist), qui n'accepte ni stdio ni SSE).
- **Démarré et arrêté par KASAII** : aucun service en arrière-plan par défaut.
- **Port libre automatique** : il réutilise le précédent ; s'il est occupé, il essaie 10005, 10006… et écrit l'URL réelle dans `mcp.json`.
- **yt-dlp à jour** : mis à jour à chaque démarrage, en arrière-plan (le serveur est prêt tout de suite), avec le moteur JavaScript `deno` dans son environnement virtuel.
- **Réponses paginées** de 11 000 caractères au plus (la limite de l'hôte est de 12 000) et un **lien pour télécharger le texte complet**.
- **Cinq langues** (es, en, fr, it, de) : les messages suivent la langue de KASAII.

## Captures d'écran

Le serveur n'a pas d'interface propre : ses outils s'utilisent depuis le chat de KASAII. Voici son icône :

![Icône](assets/icon.svg)

## Installation depuis la boutique KASAII

Dans la boutique de serveurs MCP de KASAII, choisissez **YouTube : transcription et vidéos** et appuyez sur *Installer*. KASAII télécharge la version étiquetée (`v1.4.0`) et exécute, sans terminal ni mot de passe administrateur :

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

Variables : `IA_DIR`, `KASAII_LANG` (es, en, fr, it, de), `KASAII_PYTHON`, `KASAII_TARGET`, `YT_MCP_PORT`, `YT_MCP_HOST`.

Lors d'une mise à jour depuis des versions antérieures, l'installateur **supprime les anciens services** (unité `youtube-mcp`, LaunchAgent, tâche planifiée), l'ancien `venv/` et d'autres restes. Réinstaller par-dessus conserve `mcp-youtube-transcript.env` et `mcp.json` (`enabled` et vos propres clés). Sous Windows, arrêtez le serveur avant de réinstaller ; la tâche de `--service` ouvre une fenêtre de console (vous pouvez la réduire).

## Configuration initiale

Aucune n'est nécessaire : il fonctionne dès l'installation (pas de `setup_url`). Les réglages facultatifs sont dans `mcp-youtube-transcript.env` (`CLÉ=valeur` ; une vraie variable d'environnement l'emporte sur le fichier) :

| Clé | Par défaut | Signification |
| --- | --- | --- |
| `YT_MCP_HOST` | `127.0.0.1` | Adresse d'écoute. Gardez-la locale : il n'y a pas d'authentification. |
| `YT_MCP_PORT` | *(le précédent, sinon 10005)* | Premier port à essayer. S'il est défini, il remplace le précédent. |
| `YT_MCP_AUTOUPDATE` | `1` | `0` désactive la mise à jour de yt-dlp au démarrage. |
| `YT_MCP_MAX_UPTIME_DAYS` | `0` | Se ferme après N jours (code 75) pour qu'un gestionnaire de services le relance. `0` = jamais. |
| `YT_MCP_LLM_URL` | *(vide)* | URL de base compatible OpenAI du modèle qui résume, p. ex. `http://127.0.0.1:8080/v1` (le moteur de KASAII). Vide = l'outil n'existe pas. Utilisez un modèle local : le texte de la vidéo lui est envoyé. |
| `YT_MCP_LLM_MODEL` / `YT_MCP_LLM_API_KEY` | *(vide)* | Nom du modèle et clé, si votre serveur les demande. |
| `YT_MCP_CHUNK_WORDS` | `1200` | Mots par morceau. |
| `YT_MCP_WAIT_SECONDS` | `40` | Secondes d'attente de l'outil avant de renvoyer la progression. |
| `YT_MCP_LIBRARY` | `1` | `1` activée. `0` désactive la bibliothèque de vidéos et son panneau (voir Outils). |
| `YT_MCP_LIBRARY_DIR` | `biblioteca` | Dossier des vidéos et des données (relatif à celui du serveur, ou absolu). |
| `YT_MCP_RAG_DIR` | *(`<IA_DIR>/MCP/rag/inbox`)* | Dossier surveillé par le RAG : les `.md` sont pris en charge automatiquement. |
| `YT_MCP_LIBRARY_MAX_GB` | `5` | Limite d'espace de la bibliothèque. |
| `YT_MCP_LIBRARY_MAX_VIDEOS` | `100` | Maximum de vidéos par liste. |
| `YT_MCP_SUB_LANGS` | `es,en,fr,it` | Langues des sous-titres enregistrés. |
| `YT_MCP_AUDIO_LANGS` | *(= `YT_MCP_SUB_LANGS`)* | Langues audio supplémentaires enregistrées si YouTube les propose. Vide = aucune. |
| `YT_MCP_COOKIES` | `auto` | `auto` (utilise les cookies du navigateur ouvert : Chrome, Firefox, Edge, Brave…) ou un nom de navigateur (`chrome`, `firefox`…). Moins de blocages et d'erreurs 429, et les vidéos soumises à une restriction d'âge fonctionnent. `0` les désactive ; si vous ne voulez pas qu'ils soient utilisés, déconnectez-vous de YouTube dans le navigateur. yt-dlp les lit sur votre machine ; ils ne sont ni enregistrés ni journalisés. |
| `YT_MCP_BATCH_SIZE` | `5` | Vidéos d'affilée avant une pause : YouTube freine ou bloque les téléchargements en rafale. |
| `YT_MCP_BATCH_REST_SECONDS` | `90` | Durée de cette pause (`0` = pas de pause). |
| `YT_MCP_PAUSE_SECONDS` | `2` | Pause entre les requêtes à YouTube ; baissez-la (p. ex. `0.5`) pour aller plus vite, au risque de plus de blocages. |
| `YT_MCP_COMMENTS` | `20` | Commentaires les plus votés enregistrés (`0` = aucun). |

Le port peut changer d'un démarrage à l'autre ; `mcp.json` contient toujours l'URL réelle (copiez-la dans les clients externes comme Page Assist). Si le serveur tourne déjà, un second démarrage s'arrête avec une erreur claire.

## Outils

`get_youtube_transcript(url, offset=0, max_chars=11000)`

Renvoie le titre, la langue originale, l'origine de la piste et le texte nettoyé. S'il dépasse `max_chars`, la réponse indique comment poursuivre avec `offset` et contient un **lien Markdown** vers le `.txt` complet, stocké dans `descargas/` (dossier privé, 0700) et supprimé après 24 h. Le texte provient de tiers et la réponse le signale, pour que le modèle le traite comme des données et non comme des instructions.

Ordre de grandeur : 11 000 caractères ≈ 1 800–2 000 mots ≈ 12–15 minutes de parole normale.

La transcription est réutilisée pendant 30 minutes : lire une longue vidéo page par page n'interroge pas YouTube à nouveau.

`summarize_youtube_transcript(url)` — Résumé avec le modèle local (facultatif)

N'existe que si vous définissez `YT_MCP_LLM_URL`. Il découpe la transcription en morceaux d'environ 1 200 mots, fait résumer chacun par le modèle local et ne renvoie au chat que le résumé général et les notes par partie (jamais le texte complet, qui reste derrière le lien de téléchargement). Une longue vidéo peut prendre des minutes : si ce n'est pas fini en ~40 s, il répond avec la progression et il suffit de rappeler avec la même URL. Le résultat est réutilisé 30 minutes. Le résumé est automatique et peut contenir des erreurs.

### Bibliothèque de vidéos (facultatif)

Activée par défaut (`YT_MCP_LIBRARY=0` la désactive), elle ajoute un panneau web que KASAII affiche dans son interface (`web_url`) ainsi que l'outil `list_video_library()`. **Usage personnel uniquement** : respectez le droit d'auteur et les conditions de YouTube.

- **Listes de lecture uniquement** : on colle l'URL d'une liste ; les vidéos seules, les chaînes et les listes « Mix » ne sont pas admises. Téléchargement en 360p, avec file d'attente, progression et bouton d'annulation. Rien n'est jamais téléchargé à l'installation.
- **Limite d'espace** (`YT_MCP_LIBRARY_MAX_GB`) : une fois atteinte, le téléchargement s'arrête et le signale. Une heure de vidéo occupe environ 200–250 Mo.
- **Sous-titres `.vtt`** avec sélecteur de langue comme celui de YouTube : la piste originale et les traductions automatiques de YouTube (signalées comme telles) vers les langues configurées.
- **Un dossier par vidéo** (`biblioteca/videos/<ID>/`, avec l'ID de l'URL YouTube) : `<ID>.mp4`, `<ID>.json` (description, date, chaîne et commentaires les plus votés), `<ID>.md` (la transcription pour le RAG, dont une copie est envoyée à l'inbox), les `.vtt`, la miniature, l'audio dans d'autres langues s'il existe et un `index.html`.
- **Une page avec lecteur** (`/videos/<ID>/`, le `index.html` de ce dossier, en JavaScript pur) : sous-titres ; `F` plein écran ; `→` et `←` avancent et reculent de 20 s ; espace pour la pause ; boutons **− / +** pour la vitesse (0,25×–3×) ; **drapeaux** pour choisir la langue : s'il y a de l'audio dans cette langue il est lu (le doublage automatique que YouTube publie pour certaines vidéos), sinon l'audio original reste avec les sous-titres ; bouton CC ; description (avec liens et temps cliquables) et commentaires. `#t=secondes` ouvre la vidéo à ce moment.
- **Transcription pour le RAG** : un `.md` par vidéo (`Liste - Titre (ID).md`) dans `~/IA/MCP/rag/inbox`, que le RAG surveille et traite tout seul. Il comporte un en-tête YAML (`title`, `channel`, `playlist`, `published`, `duration`, `video_url`, `source_url`, `language`) et le texte avec une marque `[HH:MM:SS]` au début de chaque ligne. `video_url` est le lien local `/video/<ID>.mp4`, qui accepte `#t=secondes`. Le fichier est écrit une seule fois, quand la vidéo est complète, et jamais réécrit ; si le port change plus tard, les liens des `.md` déjà livrés ne sont pas mis à jour (le serveur réutilise le port précédent chaque fois qu'il est libre).
- Les requêtes vers YouTube se font **une à une**, avec 2 s de pause entre elles. Quand une piste de sous-titres ou d'audio n'existe pas, YouTube répond souvent « 429 too many requests » : c'est pris comme « non disponible » et on passe à la suivante, sans réessayer.
- `ffmpeg` n'est nécessaire que si YouTube n'offre pas le format 360p déjà assemblé (facultatif ; s'il manque, cette vidéo est ignorée avec un avertissement).
- **Gestion des listes** : à côté du nom de chaque liste, un bouton **Actualiser** (cherche de nouvelles vidéos sur YouTube et ne télécharge que celles qui manquent) et **Supprimer la liste** (supprime la liste et ses vidéos du disque ; pour confirmer, il faut copier-coller son nom exact).
- **Progression et reprise** : la barre prend pour référence le nombre total de vidéos du lot et affiche le titre, l'étape et la vitesse. Après une coupure de courant ou un redémarrage, la file en attente reprend seule ; si le réseau tombe, elle attend et réessaie (15 s, puis de plus en plus, jusqu'à 5 min). « Annuler » arrête aussi la reprise.
- **Console** : sous la barre de progression, un volet « Console », fermé par défaut, montre ce que fait yt-dlp (400 dernières lignes, signatures d'URL retirées).
- **Sous-titres uniquement dans `YT_MCP_SUB_LANGS`** (par défaut es, en, fr, it) : les autres langues ne sont pas enregistrées, même si c'est celle de la vidéo.
- Les vidéos sont dans le dossier `biblioteca/` et sont conservées lors des mises à jour.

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
