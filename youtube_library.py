# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 maxlinux2000
"""Biblioteca de vídeos (opcional): playlists de YouTube en 360p para uso personal.

Activada por defecto (YT_MCP_LIBRARY=0 la desactiva). Por cada vídeo guarda el .mp4, los subtítulos .vtt (la pista
original y las traducciones automáticas de YouTube a los idiomas europeos principales), una
página HTML5 con reproductor (/videos/<ID>.html) y un .md con la transcripción con marcas
[HH:MM:SS] para el RAG (se deja en su carpeta inbox, que el RAG vigila). El .md se escribe UNA
sola vez, cuando el vídeo ya está completo; el RAG lo consume y no se vuelve a tocar. Todo se ve desde un panel web (web_url) que KASAII incrusta.

Este módulo no se ejecuta solo: youtube_transcript_server.py lo carga con iniciar(<módulo>)
y le presta sus utilidades (t, _log, yt-dlp, elegir_pista...). Así no hay dos copias del estado.

Ajustes (en el .env del servidor):
    YT_MCP_LIBRARY            1         0 = desactivar la biblioteca (y su panel)
    YT_MCP_LIBRARY_DIR        biblioteca  carpeta de vídeos y datos (relativa a la del servidor)
    YT_MCP_RAG_DIR            <IA_DIR>/MCP/rag/inbox  carpeta que vigila el RAG: los .md entran solos
    YT_MCP_LIBRARY_MAX_GB     5         límite de espacio de la biblioteca
    YT_MCP_LIBRARY_MAX_VIDEOS 100       máximo de vídeos por lista
    YT_MCP_SUB_LANGS          es,en,fr,it   subtítulos a guardar
    YT_MCP_AUDIO_LANGS        (= YT_MCP_SUB_LANGS)   audio extra si YouTube lo ofrece; vacío = ninguno
    YT_MCP_COMMENTS           20        comentarios más votados que se guardan (0 = ninguno)
    YT_MCP_COOKIES            auto      auto | chrome | firefox | edge | brave | chromium | vivaldi | opera | safari:
                                        yt-dlp usa las cookies de ese navegador (menos bloqueos y 429).
                                        auto = el navegador que esté abierto. 0 = no usarlas (o cerrar
                                        la sesión de YouTube en el navegador).
    YT_MCP_BATCH_SIZE         5         vídeos seguidos antes de hacer un descanso largo (YouTube frena
                                        o bloquea las descargas en ráfaga)
    YT_MCP_BATCH_REST_SECONDS 90        duración de ese descanso
    YT_MCP_PAUSE_SECONDS      2         pausa entre peticiones a YouTube (mínimo 0)
"""
import asyncio
import collections
import copy
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

S = None          # módulo del servidor (lo fija iniciar)
RAIZ = DIR_VIDEOS = DIR_RAG = ARCHIVO_DB = DIR_WEB = None
LIMITE_GB = 5.0
MAX_VIDEOS = 100
SUB_LANGS = ["es", "en", "fr", "it"]
AUDIO_LANGS = list(SUB_LANGS)   # idiomas de audio extra que se guardan si YouTube los ofrece
COMENTARIOS = 20                # comentarios más votados que se guardan (0 = ninguno)
LOTE = 5          # vídeos seguidos antes de un descanso largo
DESCANSO_S = 90.0 # duración de ese descanso
PAUSA_S = 2.0     # entre peticiones a YouTube (una a la vez), para no saturarlo
BYTES_POR_SEGUNDO = 62_000      # 360p ≈ 0,5 Mbit/s: solo para estimar

NOMBRES_IDIOMA = {   # nombres propios de cada idioma: no se traducen
    "es": "Español", "en": "English", "fr": "Français", "it": "Italiano", "de": "Deutsch",
    "pt": "Português", "ru": "Русский", "pl": "Polski", "nl": "Nederlands", "ca": "Català",
    "sv": "Svenska", "uk": "Українська", "ro": "Română", "cs": "Čeština", "el": "Ελληνικά"}

_DB_LOCK = threading.RLock()
_E_LOCK = threading.Lock()
_CANCELAR = threading.Event()
_E = {"cola": [], "actual": None, "hilo": None, "titulo": "", "hecho": 0, "total": 0,
      "pct": 0.0, "errores": [], "aviso": None, "velocidad": 0.0, "fase": ("", {}),
      "espera_hasta": 0.0, "espera_motivo": "red", "seguidos": 0, "preparadas": {}}
ESPERA_RED_MIN = 15.0     # sin conexión: primer reintento a los 15 s, luego se duplica...
ESPERA_RED_MAX = 300.0    # ...hasta 5 minutos entre intentos
MAX_REINTENTOS = 60       # ≈ 5 horas sin red antes de rendirse con ese vídeo
_ID_VIDEO = re.compile(r"^[\w-]{11}$")
_ID_LISTA = re.compile(r"^[\w-]{10,64}$")
_ID_LENGUA = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}


def t(clave: str, **datos) -> str:
    return S.t(clave, **datos)


class Cancelado(Exception):
    pass


# ---------- Consola: lo que hace yt-dlp, visible en el panel ----------
_CONSOLA = collections.deque(maxlen=400)
_CONSOLA_LOCK = threading.Lock()
_CONSOLA_SEQ = [0]
_RE_URL_FIRMA = re.compile(r"(https?://[^\s?]+)\?\S+")


def _consola(texto: str) -> None:
    """Guarda una línea en el anillo de la consola (sin firmas de URL, máx. 300 caracteres)."""
    for linea in str(texto).splitlines():
        linea = _RE_URL_FIRMA.sub(r"\1?…", linea).strip()
        if not linea or linea.startswith("[debug]"):
            continue
        with _CONSOLA_LOCK:
            _CONSOLA_SEQ[0] += 1
            _CONSOLA.append((_CONSOLA_SEQ[0], time.strftime("%H:%M:%S"), linea[:300]))


def _log(texto: str) -> None:
    S._log(texto)
    _consola(texto)


class _LogYtdlp:
    """Logger que se le pasa a yt-dlp: sus mensajes van a la consola del panel."""
    def debug(self, m): _consola(m)
    def info(self, m): _consola(m)
    def warning(self, m): _consola("AVISO: " + str(m))
    def error(self, m): _consola("ERROR: " + str(m).removeprefix("ERROR: "))


def consola(desde: int = 0) -> dict:
    with _CONSOLA_LOCK:
        lineas = [f"{h} {m}" for n, h, m in _CONSOLA if n > desde]
        return {"seq": _CONSOLA_SEQ[0], "lineas": lineas[-400:]}


# Mensajes de «no hay red» (o YouTube nos frena): se espera y se reintenta solo
_ERRORES_RED = ("urlopen error", "timed out", "timeout", "connection", "temporary failure",
                "name resolution", "network is unreachable", "getaddrinfo", "remote end closed",
                "incompleteread", "no route to host", "http error 429", "http error 5", "not a bot",
                "too many requests", "rate-limit", "rate limit",
                "transporterror", "ssl:", "eof occurred")
# Los que de verdad significan «sin conexión» (para no confundirlos con una pista inexistente)
_SIN_RED = ("temporary failure", "name resolution", "network is unreachable", "getaddrinfo",
            "no route to host")


def _es_error_red(ex: BaseException, estricto: bool = False) -> bool:
    texto = f"{type(ex).__name__} {ex}".lower()
    return any(m in texto for m in (_SIN_RED if estricto else _ERRORES_RED))


def _dormir(segundos: float, motivo: str = "red") -> None:
    """Espera troceada: la cancelación se nota en menos de un segundo."""
    fin = time.monotonic() + segundos
    with _E_LOCK:
        _E["espera_hasta"] = time.time() + segundos
        _E["espera_motivo"] = motivo
    try:
        while time.monotonic() < fin:
            if _CANCELAR.is_set():
                raise Cancelado()
            time.sleep(min(0.5, max(0.0, fin - time.monotonic())))
    finally:
        with _E_LOCK:
            _E["espera_hasta"] = 0.0


def _reintentar(funcion, que: str):
    """Ejecuta funcion(); si falla por falta de red la repite sola (con pausas crecientes) hasta
    que vuelva la conexión. Cualquier otro error se propaga tal cual."""
    espera = ESPERA_RED_MIN
    for intento in range(1, MAX_REINTENTOS + 1):
        try:
            return funcion()
        except Cancelado:
            raise
        except Exception as ex:
            if intento >= MAX_REINTENTOS or not _es_error_red(ex):
                raise
            _log(f"Sin red en «{que}» ({type(ex).__name__}: {str(ex)[:120]}); "
                   f"reintento en {int(espera)} s.")
            _dormir(espera)
            espera = min(espera * 2, ESPERA_RED_MAX)


def _fase(texto: str, **datos) -> None:
    with _E_LOCK:
        _E["fase"] = (texto, datos)


# ---------- Ajustes y arranque ----------
def iniciar(servidor) -> None:
    global S, RAIZ, DIR_VIDEOS, DIR_RAG, ARCHIVO_DB, DIR_WEB, LIMITE_GB, MAX_VIDEOS, SUB_LANGS
    global AUDIO_LANGS, COMENTARIOS, PAUSA_S, LOTE, DESCANSO_S
    S = servidor
    raiz = Path(os.environ.get("YT_MCP_LIBRARY_DIR") or "biblioteca").expanduser()
    RAIZ = raiz if raiz.is_absolute() else S.DIR_SERVIDOR / raiz
    rag = os.environ.get("YT_MCP_RAG_DIR")
    ia = Path(os.environ.get("IA_DIR") or Path.home() / "IA").expanduser()
    DIR_RAG = Path(rag).expanduser() if rag else ia / "MCP" / "rag" / "inbox"
    if not DIR_RAG.is_absolute():
        DIR_RAG = S.DIR_SERVIDOR / DIR_RAG
    DIR_VIDEOS = RAIZ / "videos"
    ARCHIVO_DB = RAIZ / "biblioteca.json"
    DIR_WEB = S.DIR_SERVIDOR / "web"
    LIMITE_GB = max(0.1, S._decimal("YT_MCP_LIBRARY_MAX_GB", 5.0))
    MAX_VIDEOS = max(1, S._entero("YT_MCP_LIBRARY_MAX_VIDEOS", 100))
    langs = [x.strip() for x in os.environ.get("YT_MCP_SUB_LANGS", "").split(",") if x.strip()]
    langs = [x for x in langs if _ID_LENGUA.match(x)][:12]
    if langs:
        SUB_LANGS = langs
    audio = os.environ.get("YT_MCP_AUDIO_LANGS")
    AUDIO_LANGS = (list(SUB_LANGS) if audio is None else
                   [x.strip() for x in audio.split(",") if _ID_LENGUA.match(x.strip())][:12])
    COMENTARIOS = max(0, min(100, S._entero("YT_MCP_COMMENTS", 20)))
    PAUSA_S = max(0.0, min(30.0, S._decimal("YT_MCP_PAUSE_SECONDS", 2.0)))
    LOTE = max(1, S._entero("YT_MCP_BATCH_SIZE", 5))
    DESCANSO_S = max(0.0, min(900.0, S._decimal("YT_MCP_BATCH_REST_SECONDS", 90.0)))
    DIR_VIDEOS.mkdir(parents=True, exist_ok=True)   # el inbox del RAG se crea al escribir el primer .md


def al_arrancar() -> None:
    """Con el puerto ya abierto: borra las descargas a medias. Los .md NO se reescriben: el RAG
    ya los consumió y volver a dejarlos en el inbox los procesaría otra vez."""
    def tarea():
        try:
            with _DB_LOCK:
                db = _leer()
            if DIR_VIDEOS.is_dir():
                for d in DIR_VIDEOS.iterdir():
                    if d.is_dir() and d.name not in db["videos"]:
                        shutil.rmtree(d, ignore_errors=True)
            for vid in db["videos"]:        # que una versión nueva de la página llegue a las viejas
                try:
                    escribir_pagina(vid, json.loads((_carpeta(vid) / f"{vid}.json").read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    pass
        except Exception as e:  # nunca debe tumbar el servidor
            _log(f"AVISO: no se pudo preparar la biblioteca: {type(e).__name__}: {e}")
            return
        try:        # si se cortó la luz o el proceso a medias, sigue donde se quedó
            pendientes = [p for p in db.get("cola", []) if _ID_LISTA.match(str(p))]
            if pendientes:
                _log(f"Reanudando {len(pendientes)} lista(s) que quedaron a medias.")
                for pid in pendientes:
                    _encolar_pid(pid, reanudar=True)
        except Exception as e:
            _log(f"AVISO: no se pudo reanudar la cola: {type(e).__name__}: {e}")
    threading.Thread(target=tarea, daemon=True, name="biblioteca-inicio").start()


# ---------- Datos ----------
def _leer() -> dict:
    try:
        db = json.loads(ARCHIVO_DB.read_text(encoding="utf-8"))
        if isinstance(db, dict):
            db.setdefault("videos", {})
            db.setdefault("listas", {})
            db.setdefault("cola", [])
            return db
    except (OSError, ValueError):
        pass
    return {"videos": {}, "listas": {}, "cola": []}


def _guardar(db: dict) -> None:
    S._escribir_json(ARCHIVO_DB, db)


def uso_bytes(db: dict | None = None) -> int:
    db = db or _leer()
    return sum(int(v.get("bytes", 0)) for v in db["videos"].values())


def _formato_duracion(seg, horas: bool = False) -> str:
    seg = int(seg or 0)
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    if horas:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _nombre_idioma(codigo: str) -> str:
    return NOMBRES_IDIOMA.get(S._base(codigo), codigo)


# ---------- Validación de la URL ----------
def id_lista(url: str) -> str:
    """Devuelve el id de una lista de reproducción de YouTube o lanza ValueError.
    No se admiten vídeos sueltos, canales ni listas «Mix»."""
    p = urlparse((url or "").strip())
    if p.scheme not in ("http", "https") or p.hostname not in _HOSTS:
        raise ValueError(t("Pega la URL de una lista de reproducción de YouTube "
                           "(no un vídeo suelto ni un canal)."))
    lista = (parse_qs(p.query).get("list") or [""])[0]
    if not lista:
        raise ValueError(t("Pega la URL de una lista de reproducción de YouTube "
                           "(no un vídeo suelto ni un canal)."))
    if not _ID_LISTA.match(lista) or lista[:2] in ("RD", "UU", "UC", "LL", "WL", "LM"):
        raise ValueError(t("Esa lista no se puede descargar (no se admiten las listas «Mix», "
                           "los canales ni las listas privadas)."))
    return lista


# ---------- Subtítulos ----------
_TIEMPO = re.compile(r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*"
                     r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})")


def _seg(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def _hora(x: float) -> str:
    x = max(0.0, x)
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _cues_limpias(vtt: str) -> list:
    """[[inicio, fin, [líneas]]]: sin etiquetas, sin la repetición «en cascada» de los
    subtítulos automáticos de YouTube y sin solapes."""
    cues = []
    for bloque in re.split(r"\n\s*\n", vtt.replace("\r\n", "\n").replace("\r", "\n")):
        lineas = bloque.strip().split("\n")
        for i, linea in enumerate(lineas):
            m = _TIEMPO.search(linea)
            if m:
                break
        else:
            continue
        ini, fin = _seg(*m.group(1, 2, 3, 4)), _seg(*m.group(5, 6, 7, 8))
        texto = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in lineas[i + 1:]]
        cues.append((ini, fin, [x for x in texto if x]))
    salida, previas = [], set()
    for ini, fin, texto in cues:
        nuevas = [x for x in texto if x not in previas]
        previas = set(texto)
        if not nuevas:
            continue
        if salida and salida[-1][1] > ini >= salida[-1][0]:
            salida[-1][1] = ini
        salida.append([ini, max(fin, ini + 0.5), nuevas])
    return [c for c in salida if c[1] > c[0]]


def vtt_para_reproductor(vtt: str) -> str:
    """VTT limpio para mostrar en el reproductor."""
    partes = ["WEBVTT", ""]
    for ini, fin, texto in _cues_limpias(vtt):
        partes += [f"{_hora(ini)} --> {_hora(fin)}", *texto, ""]
    return "\n".join(partes)


def _marca(x: float) -> str:
    x = int(x)
    return f"[{x // 3600:02d}:{x % 3600 // 60:02d}:{x % 60:02d}]"


def lineas_con_tiempo(vtt: str, min_seg: float = 8.0) -> str:
    """Texto con una marca [HH:MM:SS] al inicio de cada línea (unos 8 s o más de texto)."""
    lineas, inicio, actual = [], 0.0, []
    for ini, _fin, texto in _cues_limpias(vtt):
        if actual and ini - inicio >= min_seg:
            lineas.append(f"{_marca(inicio)} {' '.join(actual)}")
            actual = []
        if not actual:
            inicio = ini
        actual += texto
    if actual:
        lineas.append(f"{_marca(inicio)} {' '.join(actual)}")
    return "\n".join(lineas)


def _pistas_deseadas(info: dict) -> dict:
    """{idioma: (url, tipo)}; tipo = original | manual | auto (traducción automática)."""
    manuales = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}
    res, original = {}, None
    pista = S.elegir_pista(info)
    if pista:
        url, idioma, origen = pista
        base = S._base(idioma)
        if base not in SUB_LANGS:       # p. ej. un vídeo en árabe: no se guarda ese idioma
            pass
        elif origen.startswith("fallback"):
            res[base] = (url, "auto")
        else:
            original = base
            res[original] = (url, "original")
    for lang in SUB_LANGS:
        if lang in res:
            continue
        f = S._vtt(manuales.get(lang) or [])
        if f:
            res[lang] = (f["url"], "manual")
            continue
        f = S._vtt(auto.get(lang) or [])
        if f:
            res[lang] = (f["url"], "auto")
    return res, original, pista


# ---------- Descarga ----------
def _carpeta(vid: str) -> Path:
    if not _ID_VIDEO.match(vid):
        raise ValueError("id")
    return DIR_VIDEOS / vid


def _guardar_texto(ruta: Path, texto: str) -> None:
    tmp = ruta.with_name(f".{ruta.name}.tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)


def _pistas_audio(info: dict) -> dict:
    """Pistas de audio en otros idiomas (p. ej. el doblaje automático de YouTube, si el creador
    lo activó): {idioma: (format_id, tipo)}. La pista original ya va dentro del mp4."""
    if not AUDIO_LANGS:
        return {}
    original = S._base(info.get("language") or "")
    mejores = {}
    for f in info.get("formats") or []:
        if f.get("vcodec") not in (None, "none") or f.get("acodec") in (None, "none"):
            continue
        idioma, nota = f.get("language"), str(f.get("format_note") or "").lower()
        if not idioma or not f.get("format_id"):
            continue
        base = S._base(idioma)
        if base not in AUDIO_LANGS or base == original or "original" in nota:
            continue
        # preferir m4a, sin compresión dinámica (drc) y el más ligero
        peso = (f.get("ext") != "m4a", "drc" in str(f["format_id"]).lower(),
                float(f.get("abr") or f.get("tbr") or 9999))
        if base not in mejores or peso < mejores[base][0]:
            mejores[base] = (peso, f["format_id"], "doblaje" if "dub" in nota else "otro")
    return {b: (v[1], v[2]) for b, v in list(mejores.items())[:8]}


def _comentarios(ydl_clase, base: dict, vid: str) -> list:
    """Los comentarios más votados, si hay. Es un paso aparte y opcional: un fallo no cuenta."""
    if COMENTARIOS <= 0:
        return []
    try:
        opts = dict(base, skip_download=True, getcomments=True, noplaylist=True,
                    extractor_args={"youtube": {"max_comments": [f"{COMENTARIOS},{COMENTARIOS},0,0"],
                                                "comment_sort": ["top"]}})
        with ydl_clase(opts) as y:
            info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
        salida = []
        for c in (info.get("comments") or [])[:COMENTARIOS]:
            if c.get("parent") not in (None, "root") or not c.get("text"):
                continue
            salida.append({"autor": str(c.get("author") or "")[:80], "texto": str(c["text"])[:1500],
                           "likes": int(c.get("like_count") or 0),
                           "cuando": str(c.get("_time_text") or "")[:40]})
        return salida
    except Exception as e:
        _log(f"AVISO: sin comentarios de {vid}: {type(e).__name__}: {str(e)[:150]}")
        return []


def _descargar_video(ydl_clase, opts_base: dict, vid: str, lista: str) -> None:
    """Crea la carpeta <ID>/ y deja dentro: <ID>.mp4, <ID>.json (descripción, fecha,
    comentarios...), <ID>.md (transcripción para el RAG), los .vtt, el audio en otros idiomas
    si lo hay, la miniatura y un index.html con el reproductor."""
    d = _carpeta(vid)
    d.mkdir(parents=True, exist_ok=True)

    def gancho(h):
        if _CANCELAR.is_set():
            raise Cancelado()
        if h.get("status") == "downloading":
            _E["velocidad"] = float(h.get("speed") or 0)
            total = h.get("total_bytes") or h.get("total_bytes_estimate") or 0
            if total and _E["fase"][0] == "video":      # el audio extra no mueve la barra
                _E["pct"] = round(100.0 * (h.get("downloaded_bytes") or 0) / total, 1)
        elif h.get("status") == "finished":
            _E["velocidad"] = 0.0

    url_video_yt = f"https://www.youtube.com/watch?v={vid}"
    opts = dict(opts_base)
    opts.update({
        "outtmpl": str(d / f"{vid}.%(ext)s"), "noplaylist": True, "progress_hooks": [gancho],
        # 18 = mp4 de 360p con audio, sin necesitar ffmpeg; el resto exige unir pistas
        "format": ("18/best[height<=360][ext=mp4]/bv*[height<=360][ext=mp4]+ba[ext=m4a]/"
                   "bv*[height<=360]+ba/b[height<=360]"),
        "merge_output_format": "mp4", "writesubtitles": False})
    _fase("video")
    with ydl_clase(opts) as ydl:
        info = ydl.extract_info(url_video_yt, download=True)
        _E["pct"] = 100.0
        _fase("subs")
        videos = [p for p in d.glob(f"{vid}.*")
                  if p.suffix.lower() in (".mp4", ".webm", ".mkv", ".m4v")]
        if not videos:
            raise RuntimeError("no se creó el archivo de vídeo")
        archivo = videos[0]
        # Subtítulos: la original y las traducciones. Un fallo aquí no tira el vídeo.
        subs, limpios, idioma_original = {}, {}, None
        pistas, original, elegida = _pistas_deseadas(info)
        for lang, (url, tipo) in pistas.items():
            if _CANCELAR.is_set():
                raise Cancelado()
            try:
                bruto = ydl.urlopen(url).read().decode("utf-8", "replace")
                limpio = vtt_para_reproductor(bruto)
                if "-->" not in limpio:
                    continue
                _guardar_texto(d / f"{lang}.vtt", limpio)
                subs[lang] = tipo
                limpios[lang] = limpio
                if tipo == "original":
                    idioma_original = lang
            except Exception as e:
                if _es_error_red(e, estricto=True):     # sin red de verdad: se reintenta el vídeo
                    raise
                # YouTube contesta 429 «too many requests» cuando esa pista no existe: no es un
                # error de verdad. Se sigue con el siguiente idioma, sin reintentar.
                _log(f"Subtítulo {lang} de {vid} no disponible ({str(e)[:120]}); sigo con el siguiente.")
            time.sleep(PAUSA_S)
        # Texto del RAG: el original; si no hay, el inglés o el primero que haya
        idioma_texto = idioma_original or ("en" if "en" in limpios else next(iter(limpios), None))
        texto = lineas_con_tiempo(limpios[idioma_texto]) if idioma_texto else ""
        try:
            mini = ydl.urlopen(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg").read()
            (d / "thumb.jpg").write_bytes(mini)
        except Exception:
            pass
        # Audio en otros idiomas (doblaje automático de YouTube, si existe)
        audios = {}
        for lang, (formato, tipo) in _pistas_audio(info).items():
            if _CANCELAR.is_set():
                raise Cancelado()
            _fase("audio", idioma=_nombre_idioma(lang))
            try:
                oa = dict(opts, format=formato, outtmpl=str(d / f"audio-{lang}.%(ext)s"))
                with ydl_clase(oa) as ya:
                    try:       # con la información que ya tenemos: sin otra consulta a YouTube
                        ya.process_ie_result(copy.deepcopy(info), download=True)
                    except Cancelado:
                        raise
                    except Exception:
                        ya.extract_info(url_video_yt, download=True)
                f = next((p for p in d.glob(f"audio-{lang}.*")
                          if p.suffix.lower() not in (".part", ".ytdl")), None)
                if f:
                    audios[lang] = {"archivo": f.name, "tipo": tipo}
            except Cancelado:
                raise
            except Exception as e:
                if _es_error_red(e, estricto=True):
                    raise
                _log(f"AVISO: audio {lang} de {vid} no disponible: "
                       f"{type(e).__name__}: {str(e)[:200]}")
            time.sleep(PAUSA_S)
    _fase("comentarios")
    comentarios = _comentarios(ydl_clase, opts_base, vid)
    _fase("guardando")
    idioma_audio = (info.get("language") or idioma_original or None)
    datos = {"id": vid, "titulo": (info.get("title") or vid)[:200],
             "descripcion": str(info.get("description") or "")[:8000],
             "publicado": _fecha(info.get("upload_date")),
             "canal": (info.get("channel") or info.get("uploader") or "")[:120],
             "duracion": int(info.get("duration") or 0),
             "idioma": idioma_audio, "subs": subs, "audios": audios,
             "archivo": archivo.name, "miniatura": (d / "thumb.jpg").is_file(),
             "comentarios": comentarios, "url_original": url_video_yt,
             "lista": (_leer()["listas"].get(lista) or {}).get("titulo", "")}
    _guardar_texto(d / f"{vid}.json", json.dumps(datos, ensure_ascii=False, indent=2) + "\n")
    escribir_pagina(vid, datos)
    tam = sum(p.stat().st_size for p in d.iterdir() if p.is_file())
    entrada = {"id": vid, "titulo": datos["titulo"], "canal": datos["canal"],
               "publicado": datos["publicado"], "duracion": datos["duracion"],
               "idioma": idioma_original or idioma_audio,
               "idioma_texto": idioma_texto if texto else None,
               "subs": subs, "audios": audios, "archivo": archivo.name, "bytes": tam,
               "lista": lista, "miniatura": datos["miniatura"],
               "añadido": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with _DB_LOCK:
        db = _leer()
        db["videos"][vid] = entrada     # el vídeo existe para la biblioteca solo ahora
        _guardar(db)
    escribir_md(vid, texto)


def _error(codigo: str, vid: str = "", titulo: str = "", **datos) -> None:
    with _E_LOCK:
        _E["errores"].append({"id": vid, "titulo": titulo, "codigo": codigo, **datos})
        del _E["errores"][:-30]


# Títulos con los que YouTube marca los vídeos de una lista que ya no se pueden ver
_NO_DISPONIBLE = re.compile(
    r"^\[(private video|deleted video|unavailable video|vídeo privado|vídeo eliminado|"
    r"vídeo no disponible|vidéo privée|vidéo supprimée|vidéo non disponible|video privato|"
    r"video eliminato|video non disponibile|privates video|gelöschtes video)\]$", re.I)


def _entrada_valida(e) -> bool:
    """Una entrada de la lista que se puede intentar bajar. Ojo: un título que empieza por «[»
    (p. ej. «[Curso] Intro») es normal; solo se descartan los marcadores de vídeo no disponible."""
    return bool(e) and bool(_ID_VIDEO.match(str(e.get("id", "")))) \
        and not _NO_DISPONIBLE.match(str(e.get("title", "")).strip())


# ---------- Cookies del navegador (opcional) ----------
_NAVEGADORES = ("chrome", "firefox", "edge", "brave", "chromium", "vivaldi", "opera", "safari")
# fragmentos de nombre de proceso -> nombre que entiende yt-dlp (el orden es la prioridad)
_PROCESOS = (("firefox", "firefox"), ("msedge", "edge"), ("microsoft-edge", "edge"),
             ("brave", "brave"), ("vivaldi", "vivaldi"), ("opera", "opera"),
             ("chromium", "chromium"), ("google chrome", "chrome"), ("google-chrome", "chrome"),
             ("chrome", "chrome"), ("safari", "safari"))
_COOKIES = {"hasta": 0.0, "valor": None}


def _procesos_en_marcha() -> list:
    nombres = []
    try:
        if sys.platform.startswith("linux"):
            for d in Path("/proc").iterdir():
                if d.name.isdigit():
                    try:
                        nombres.append((d / "comm").read_text().strip().lower())
                    except OSError:
                        pass
        elif sys.platform == "darwin":
            r = subprocess.run(["ps", "-axo", "comm="], capture_output=True, text=True, timeout=10)
            nombres = [Path(x).name.lower() for x in r.stdout.splitlines()]
        elif sys.platform.startswith("win"):
            r = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                               timeout=15)
            nombres = [x.split('","')[0].strip('"').lower().removesuffix(".exe")
                       for x in r.stdout.splitlines() if x]
    except Exception:
        pass
    return nombres


def navegador_abierto() -> str | None:
    """El navegador que está en marcha ahora, con el nombre que usa yt-dlp (o None)."""
    nombres = _procesos_en_marcha()
    for fragmento, nombre in _PROCESOS:
        if any(fragmento in n for n in nombres):
            return nombre
    return None


def _cookies_navegador(yt_dlp):
    """Valor para la opción cookiesfrombrowser de yt-dlp, o None si no se pidieron o no se pueden
    leer (entonces se sigue sin cookies). Las cookies solo las lee yt-dlp en esta máquina: no se
    guardan, no se registran y no se envían a nadie más que a YouTube."""
    ajuste = (os.environ.get("YT_MCP_COOKIES") or "auto").strip().lower()   # por defecto: auto
    if ajuste in ("0", "no", "off", "false", "none"):
        return None
    if time.time() < _COOKIES["hasta"]:
        return _COOKIES["valor"]
    nav = navegador_abierto() if ajuste in ("auto", "1", "yes", "true", "on") else ajuste
    valor = None
    if nav in _NAVEGADORES:
        try:
            from yt_dlp.cookies import extract_cookies_from_browser
            extract_cookies_from_browser(nav)          # solo para comprobar que se pueden leer
            valor = (nav,)
            _log(f"Usando las cookies de {nav}.")
        except Exception as e:
            _log(f"AVISO: no se pudieron leer las cookies de {nav} ({type(e).__name__}: "
                   f"{str(e)[:150]}); sigo sin cookies. Prueba a cerrar el navegador o a elegir otro.")
    elif ajuste not in ("auto", "1", "yes", "true", "on"):
        _log(f"AVISO: YT_MCP_COOKIES={ajuste!r} no es un navegador conocido: {', '.join(_NAVEGADORES)}.")
    else:
        _log("AVISO: YT_MCP_COOKIES=auto, pero no se detecta ningún navegador abierto; sigo sin cookies.")
    _COOKIES.update(hasta=time.time() + 600, valor=valor)
    return valor


def _opciones_base(runtime_js, yt_dlp=None) -> dict:
    base = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": _LogYtdlp(), "retries": 3,
            "fragment_retries": 3, "socket_timeout": 30, "sleep_interval": min(1, PAUSA_S)}
    if runtime_js:
        base["js_runtimes"] = runtime_js
    cookies = _cookies_navegador(yt_dlp) if yt_dlp else None
    if cookies:
        base["cookiesfrombrowser"] = cookies
    return base


def _preparar(pid: str):
    """Lee la lista (rápido, sin descargar nada) y suma sus vídeos al total de la tanda, para que
    la barra de progreso tenga siempre una referencia fija. Devuelve los datos o None."""
    yt_dlp, runtime_js = S._cargar_yt_dlp()
    base = _opciones_base(runtime_js, yt_dlp)
    _fase("lista")
    _consola(f"── Leyendo la lista {pid}")

    def leer():
        with yt_dlp.YoutubeDL(dict(base, extract_flat="in_playlist", skip_download=True)) as y:
            return y.extract_info(f"https://www.youtube.com/playlist?list={pid}", download=False)
    try:
        info = _reintentar(leer, "lista")
        entradas = [e for e in (info.get("entries") or []) if _entrada_valida(e)]
    except Cancelado:
        return None
    except Exception as e:
        _log(f"Lista {pid}: {type(e).__name__}: {str(e)[:300]}")
        _error("lista", exc=e)
        return None
    if not entradas:
        _error("lista_vacia")
        return None
    with _DB_LOCK:
        db = _leer()
        recortada = len(entradas) > MAX_VIDEOS
        entradas = entradas[:MAX_VIDEOS]
        db["listas"][pid] = {"titulo": (info.get("title") or pid)[:200],
                             "ids": [e["id"] for e in entradas],
                             "actualizada": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        _guardar(db)
        ya = sum(1 for e in entradas if e["id"] in db["videos"])
    _consola(f"── Lista «{db['listas'][pid]['titulo']}»: {len(entradas)} vídeos ({ya} ya guardados)")
    return {"entradas": entradas, "yt_dlp": yt_dlp, "base": base, "ya": ya,
            "recortada": recortada, "contada": False}


def _contar(datos) -> None:
    """Suma una lista leída al total de la tanda (una sola vez)."""
    if not datos or datos["contada"]:
        return
    with _E_LOCK:
        datos["contada"] = True
        _E["total"] += len(datos["entradas"])
        _E["hecho"] += datos["ya"]
        if datos["recortada"]:
            _E["aviso"] = {"codigo": "recortada", "max": MAX_VIDEOS}


def _descargar_lista(pid: str, datos: dict) -> None:
    yt_dlp, base = datos["yt_dlp"], datos["base"]
    with _DB_LOCK:
        presentes = set(_leer()["videos"])
    pendientes = [e for e in datos["entradas"] if e["id"] not in presentes]
    limite = int(LIMITE_GB * 1024 ** 3)
    for e in pendientes:
        vid, titulo = e["id"], str(e.get("title") or e["id"])
        if _CANCELAR.is_set():
            return
        with _E_LOCK:
            hechos = _E["seguidos"]
        if hechos and hechos % LOTE == 0 and DESCANSO_S > 0:
            # YouTube frena (o bloquea) las descargas en ráfaga: cada LOTE vídeos se descansa un rato
            with _E_LOCK:
                _E.update(titulo="", pct=0.0, velocidad=0.0)
            _fase("descanso")
            _consola(f"── Descanso de {int(DESCANSO_S)} s tras {hechos} vídeos seguidos (YouTube frena las ráfagas)")
            _dormir(DESCANSO_S, "descanso")
        estimado = int(float(e.get("duration") or 0) * BYTES_POR_SEGUNDO)
        if uso_bytes() + estimado > limite:
            _error("limite", vid, titulo, usado=round(uso_bytes() / 1024 ** 3, 2),
                   limite=round(LIMITE_GB, 2))
            return
        try:
            if shutil.disk_usage(RAIZ).free < max(estimado, 50_000_000) * 1.2:
                _error("disco", vid, titulo)
                return
        except OSError:
            pass
        with _E_LOCK:
            _E.update(titulo=titulo, pct=0.0, velocidad=0.0)
        _consola(f"── Vídeo {vid}: {titulo}")
        try:
            _reintentar(lambda: _descargar_video(yt_dlp.YoutubeDL, base, vid, pid), vid)
        except Cancelado:
            shutil.rmtree(_carpeta(vid), ignore_errors=True)
            return
        except Exception as ex:
            _log(f"Vídeo {vid}: {type(ex).__name__}: {str(ex)[:300]}")
            shutil.rmtree(_carpeta(vid), ignore_errors=True)
            _error("ffmpeg" if "ffmpeg" in str(ex).lower() else "video", vid, titulo, exc=ex)
        with _E_LOCK:
            _E["hecho"] += 1
            _E["seguidos"] += 1
        time.sleep(PAUSA_S)


def _persistir_cola() -> None:
    """La cola pendiente (incluida la lista en curso) queda en disco: si se corta la luz o se
    cierra el servidor, al arrancar se retoma sola."""
    with _E_LOCK:
        pend = ([_E["actual"]] if _E["actual"] else []) + list(_E["cola"])
    with _DB_LOCK:
        db = _leer()
        if db.get("cola") != pend:
            db["cola"] = pend
            _guardar(db)


def _trabajador() -> None:
    while True:
        with _E_LOCK:
            if not _E["cola"] or _CANCELAR.is_set():
                cancelado = _CANCELAR.is_set()
                if cancelado:
                    _E["cola"].clear()
                _E.update(actual=None, hilo=None, titulo="", pct=0.0, velocidad=0.0, hecho=0,
                          total=0, preparadas={}, fase=("", {}), espera_hasta=0.0, seguidos=0)
                fin = True
            else:
                fin = False
                pid = _E["cola"].pop(0)
                _E.update(actual=pid, titulo="", pct=0.0, velocidad=0.0)
        if fin:
            _persistir_cola()
            return
        try:
            datos = _E["preparadas"].pop(pid, None) or _preparar(pid)
            # el resto de la cola se lee ya: así el total es el de toda la tanda, no solo el de esta lista
            for otra in list(_E["cola"]):
                if _CANCELAR.is_set():
                    break
                if otra not in _E["preparadas"]:
                    d2 = _preparar(otra)
                    with _E_LOCK:
                        if d2:
                            _E["preparadas"][otra] = d2
                        elif otra in _E["cola"] and not _CANCELAR.is_set():
                            _E["cola"].remove(otra)
            # el total se publica de golpe, con todas las listas leídas: nunca «1 de 7» y luego «1 de 14»
            for d in [datos, *_E["preparadas"].values()]:
                _contar(d)
            if datos and not _CANCELAR.is_set():
                _descargar_lista(pid, datos)
        except Cancelado:
            pass
        except Exception as e:      # el hilo nunca muere en silencio
            _log(f"Biblioteca: {type(e).__name__}: {e}")
            _error("lista", exc=e)
        with _E_LOCK:
            _E["actual"] = None
        _persistir_cola()


def _encolar_pid(pid: str, reanudar: bool = False) -> str:
    with _E_LOCK:
        if pid == _E["actual"] or pid in _E["cola"]:
            return "repetida"
        _CANCELAR.clear()
        _E["cola"].append(pid)
        if _E["hilo"] is None and not reanudar:
            _E["errores"].clear()
        if _E["hilo"] is None or not _E["hilo"].is_alive():
            _E.update(hecho=0, total=0, preparadas={}, aviso=None)
            _E["hilo"] = threading.Thread(target=_trabajador, daemon=True, name="biblioteca")
            _E["hilo"].start()
    _persistir_cola()
    return "añadida"


def encolar(url: str) -> str:
    """Añade una lista a la cola. Devuelve 'añadida' o 'repetida'."""
    return _encolar_pid(id_lista(url))


def refrescar(pid: str) -> str:
    """Vuelve a leer una lista que ya está en la biblioteca y baja solo los vídeos que faltan."""
    if not _ID_LISTA.match(str(pid)) or pid not in _leer()["listas"]:
        raise KeyError(pid)
    return _encolar_pid(pid)


def cancelar() -> None:
    _CANCELAR.set()
    with _DB_LOCK:          # cancelar también olvida lo pendiente: no se reanuda al reiniciar
        db = _leer()
        if db.get("cola"):
            db["cola"] = []
            _guardar(db)


def _ocupada(pid: str) -> bool:
    with _E_LOCK:
        return pid == _E["actual"] or pid in _E["cola"]


def _retirar(db: dict, vid: str) -> bool:
    """Quita un vídeo del registro y del inbox del RAG (si aún no lo recogió). No toca el disco."""
    previo = db["videos"].pop(vid, None)
    if previo and previo.get("md"):
        try:
            (DIR_RAG / previo["md"]).unlink()
        except OSError:
            pass
    for lista in db["listas"].values():
        if vid in lista["ids"]:
            lista["ids"].remove(vid)
    return previo is not None


def quitar(vid: str) -> bool:
    d = _carpeta(vid)
    with _DB_LOCK:
        db = _leer()
        existe = _retirar(db, vid)
        db["listas"] = {k: v for k, v in db["listas"].items() if v["ids"]}
        _guardar(db)
    shutil.rmtree(d, ignore_errors=True)
    return existe


def borrar_lista(pid: str, nombre: str) -> int:
    """Borra por completo una lista: sus vídeos, carpetas y .md. Exige el nombre exacto.
    Lanza KeyError (no existe), RuntimeError (se está descargando) o ValueError (nombre)."""
    if not _ID_LISTA.match(str(pid)):
        raise KeyError(pid)
    if _ocupada(pid):
        raise RuntimeError("ocupada")
    with _DB_LOCK:
        db = _leer()
        lista = db["listas"].get(pid)
        if lista is None:
            raise KeyError(pid)
        norm = lambda x: unicodedata.normalize("NFC", str(x)).strip()
        if norm(nombre) != norm(lista["titulo"]):
            raise ValueError("nombre")
        propios = [v for v, d in db["videos"].items() if d.get("lista") == pid]
        for vid in propios:
            _retirar(db, vid)
        db["listas"].pop(pid, None)
        _guardar(db)
    for vid in propios:
        shutil.rmtree(_carpeta(vid), ignore_errors=True)
    return len(propios)


# ---------- Markdown para el RAG ----------
def url_pagina(vid: str) -> str:
    return f"{S.ESTADO.get('url_base', 'http://127.0.0.1')}/videos/{vid}/"


def url_video(vid: str, archivo: str) -> str:
    return f"{S.ESTADO.get('url_base', 'http://127.0.0.1')}/video/{vid}{Path(archivo).suffix}"


def _fecha(valor) -> str:
    v = str(valor or "")
    return f"{v[:4]}-{v[4:6]}-{v[6:8]}" if re.fullmatch(r"\d{8}", v) else ""


def _yaml(texto: str) -> str:
    texto = re.sub(r"[\x00-\x1f]", " ", str(texto)).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{texto}"'


def _sin_prohibidos(texto: str, largo: int) -> str:
    texto = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(texto))
    texto = re.sub(r"\s+", " ", texto).strip(" .")
    return texto[:largo].strip(" .") or "video"


def nombre_md(v: dict, lista: str) -> str:
    """Lista - Título (ID).md: el ID evita duplicados si dos vídeos se llaman igual."""
    return f"{_sin_prohibidos(lista or 'Sin lista', 60)} - {_sin_prohibidos(v['titulo'], 90)} ({v['id']}).md"


def escribir_md(vid: str, texto: str) -> None:
    """Escribe <ID>/<ID>.md y le manda una copia al inbox del RAG, UNA sola vez y con el vídeo
    ya completo. La copia es atómica (temporal oculto + os.replace): el RAG, que vigila la
    carpeta, nunca ve un fichero a medias."""
    with _DB_LOCK:
        db = _leer()
        v = db["videos"].get(vid)
        if not v:
            return
        lista = db["listas"].get(v.get("lista", ""), {}).get("titulo", "")
        cabecera = ["---", f"title: {_yaml(v['titulo'])}"]
        if v.get("canal"):
            cabecera.append(f"channel: {_yaml(v['canal'])}")
        if lista:
            cabecera.append(f"playlist: {_yaml(lista)}")
        if v.get("publicado"):
            cabecera.append(f"published: {v['publicado']}")
        cabecera += [f"duration: {_formato_duracion(v.get('duracion'), True)}",
                     f"video_url: {_yaml(url_video(vid, v['archivo']))}",
                     f"source_url: {_yaml('https://www.youtube.com/watch?v=' + vid)}"]
        if v.get("idioma_texto"):
            cabecera.append(f"language: {v['idioma_texto']}")
        cabecera.append("---")
        contenido = "\n".join(cabecera) + f"\n\n# {v['titulo']}\n\n{texto}\n"
        _guardar_texto(_carpeta(vid) / f"{vid}.md", contenido)
        nombre = nombre_md(v, lista)
        DIR_RAG.mkdir(parents=True, exist_ok=True)
        _guardar_texto(DIR_RAG / nombre, contenido)
        v["md"] = nombre
        _guardar(db)


# ---------- Página del vídeo ----------
CSP_PAGINA = ("default-src 'none'; media-src 'self'; img-src 'self' data:; "
              "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
              "frame-ancestors http://127.0.0.1:* http://localhost:*")


def _consulta(request) -> tuple:
    lang = S.idioma_valido(request.query_params.get("lang"), S.idioma_actual())
    tema = request.query_params.get("theme", "")
    return lang, tema if tema in ("dark", "light") else ""


def _textos_pagina() -> dict:
    return {"volver": t("Volver a la biblioteca"), "velocidad": t("Velocidad"),
            "idioma": t("Idioma"), "subtitulos": t("Subtítulos"), "volumen": t("Volumen"),
            "descripcion": t("Descripción"), "comentarios": t("Comentarios"),
            "sin_descripcion": t("Sin descripción."), "sin_comentarios": t("Sin comentarios."),
            "atajos": t("Atajos: F pantalla completa · Esc salir · ← → ±20 s · espacio pausa · + − velocidad"),
            "pantalla_completa": t("Pantalla completa (F)"), "salir_fs": t("Salir de pantalla completa (Esc)"),
            "nueva_pestana": t("Abrir en una pestaña nueva (pantalla completa del navegador)"),
            "original": t("original"), "auto": t("traducción automática"),
            "audio": t("audio"), "solo_subs": t("solo subtítulos"),
            "doblaje": t("doblaje automático"), "sin_soporte": t("Tu navegador no puede reproducir este vídeo.")}


def pagina_html(datos: dict) -> str:
    """index.html del vídeo: reproductor, velocidad, banderas de idioma, descripción y
    comentarios. Lleva los datos y los textos de los cinco idiomas dentro, así que funciona
    sin servidor ni peticiones extra; las rutas son relativas a su carpeta."""
    textos = {}
    for lang in S.IDIOMAS:
        ficha = S._IDIOMA.set(lang)
        try:
            textos[lang] = _textos_pagina()
        finally:
            S._IDIOMA.reset(ficha)
    plantilla = (DIR_WEB / "player.html").read_text(encoding="utf-8")

    def seguro(obj) -> str:      # JSON dentro de <script>: que nada pueda cerrar la etiqueta
        return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    return (plantilla.replace("__TITULO__", html.escape(datos["titulo"]))
            .replace("__DATOS__", seguro(datos)).replace("__TEXTOS__", seguro(textos)))


def escribir_pagina(vid: str, datos: dict) -> None:
    _guardar_texto(_carpeta(vid) / "index.html", pagina_html(datos))


# ---------- Rutas ----------
def _es_panel(request) -> bool:
    """Las acciones solo las puede pedir el propio panel (cabecera propia + Origin igual al Host)."""
    if request.headers.get("x-yt-ui") != "1":
        return False
    origen = request.headers.get("origin")
    return origen is not None and origen.split("://", 1)[-1] == request.headers.get("host")


def _texto_error(e: dict) -> str:
    codigo = e.get("codigo")
    if codigo == "limite":
        return t("Límite de espacio alcanzado ({usado} de {limite} GB): se detiene la descarga.",
                 usado=e["usado"], limite=e["limite"])
    if codigo == "disco":
        return t("No hay suficiente espacio libre en el disco.")
    if codigo == "ffmpeg":
        return t("Falta ffmpeg para unir el audio y el vídeo de este vídeo.")
    if codigo == "lista_vacia":
        return t("No se pudo leer la lista (¿es privada o está vacía?).")
    exc = e.get("exc")
    return S.mensaje_de_error(exc) if exc else t("No se pudo descargar este vídeo.")


def _formato_velocidad(bps: float) -> str:
    if not bps or bps < 1:
        return ""
    texto = f"{bps / 1048576:.1f} MB/s" if bps >= 1048576 else f"{bps / 1024:.0f} KB/s"
    return texto if S.idioma_actual() == "en" else texto.replace(".", ",")   # coma decimal salvo en inglés


def _texto_fase(codigo: str, datos: dict) -> str:
    return {"lista": lambda: t("Leyendo la lista"),
            "video": lambda: t("Descargando vídeo"),
            "subs": lambda: t("Descargando subtítulos"),
            "audio": lambda: t("Descargando audio en {idioma}", **datos),
            "comentarios": lambda: t("Descargando comentarios"),
            "guardando": lambda: t("Guardando"),
            "descanso": lambda: t("Descanso para no saturar a YouTube"),
            }.get(codigo, lambda: "")()


def estado(lang: str) -> dict:
    ficha = S._IDIOMA.set(lang)
    try:
        with _DB_LOCK:
            db = _leer()
        try:
            libre = shutil.disk_usage(RAIZ).free
        except OSError:
            libre = 0
        with _E_LOCK:
            e = dict(_E)
            errores = [dict(x) for x in _E["errores"]]
            cola = list(_E["cola"])
        aviso = None
        if e["aviso"]:
            aviso = t("La lista tiene más vídeos de los permitidos: solo se descargan los "
                      "{max} primeros.", max=e["aviso"]["max"])
        listas = []
        for pid, lista in db["listas"].items():
            vids = [db["videos"][i] for i in lista["ids"] if i in db["videos"]]
            if not vids:        # una lista sin ningún vídeo guardado no se enseña
                continue
            listas.append({"id": pid, "titulo": lista["titulo"],
                           "ocupada": pid == e["actual"] or pid in cola,
                           "url": f"https://www.youtube.com/playlist?list={quote(pid)}", "videos": [
                {"id": v["id"], "titulo": v["titulo"], "duracion": _formato_duracion(v.get("duracion")),
                 "subs": len(v["subs"]), "miniatura": v.get("miniatura", False),
                 "bytes": v.get("bytes", 0)} for v in vids]})
        return {"listas": listas, "uso": uso_bytes(db), "limite": int(LIMITE_GB * 1024 ** 3),
                "libre": libre, "rag": str(DIR_RAG), "ocupado": e["actual"] is not None,
                "descarga": {"titulo": e["titulo"], "hecho": e["hecho"], "total": e["total"],
                             "pct": e["pct"], "velocidad": _formato_velocidad(e["velocidad"]),
                             "fase": _texto_fase(*e["fase"]),
                             "espera": max(0, int(e["espera_hasta"] - time.time() + 0.99))
                             if e["espera_hasta"] else 0, "motivo": e["espera_motivo"]},
                "cola": len(cola), "aviso": aviso, "log_n": _CONSOLA_SEQ[0],
                "errores": [{"titulo": x.get("titulo", ""), "texto": _texto_error(x)}
                            for x in errores]}
    finally:
        S._IDIOMA.reset(ficha)


def _json(datos, codigo=200):
    from starlette.responses import JSONResponse
    return JSONResponse(datos, status_code=codigo, headers={"Cache-Control": "no-store"})


def registrar_rutas(app) -> None:
    from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, Response

    CSP_PANEL = ("default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; "
                 "script-src 'unsafe-inline'; connect-src 'self'; media-src 'self'; "
                 "frame-ancestors http://127.0.0.1:* http://localhost:*")

    async def panel(request):
        try:
            texto = (DIR_WEB / "index.html").read_text(encoding="utf-8")
        except OSError:
            return PlainTextResponse("web/index.html", status_code=404)
        return HTMLResponse(texto, headers={"Content-Security-Policy": CSP_PANEL,
                                            "Cache-Control": "no-store"})

    async def api_i18n(request):
        lang = request.path_params["lang"]
        if lang not in S.IDIOMAS:
            return _json({}, 404)
        return _json({} if lang == "es" else S._catalogo(lang))

    async def api_estado(request):
        lang, _ = _consulta(request)
        return _json(await asyncio.to_thread(estado, lang))

    async def api_consola(request):
        try:
            desde = int(request.query_params.get("desde", "0"))
        except ValueError:
            desde = 0
        return _json(consola(desde))

    async def api_accion(request):
        lang, _ = _consulta(request)
        ficha = S._IDIOMA.set(lang)
        try:
            if not _es_panel(request):
                return _json({"error": t("Petición no permitida.")}, 403)
            try:
                cuerpo = await request.json()
            except ValueError:
                cuerpo = {}
            accion = request.path_params["accion"]
            if accion == "add":
                try:
                    r = encolar(str(cuerpo.get("url", "")))
                except ValueError as e:
                    return _json({"error": str(e)}, 400)
                return _json({"mensaje": t("La lista ya está en la cola.") if r == "repetida"
                              else t("Lista añadida a la cola.")})
            if accion == "refresh":
                try:
                    r = refrescar(str(cuerpo.get("id", "")))
                except KeyError:
                    return _json({"error": t("Lista no encontrada.")}, 404)
                return _json({"mensaje": t("La lista ya está en la cola.") if r == "repetida"
                              else t("Buscando vídeos nuevos…")})
            if accion == "remove_list":
                try:
                    n = borrar_lista(str(cuerpo.get("id", "")), str(cuerpo.get("nombre", "")))
                except KeyError:
                    return _json({"error": t("Lista no encontrada.")}, 404)
                except RuntimeError:
                    return _json({"error": t("Esa lista se está descargando. Cancela la descarga primero.")}, 409)
                except ValueError:
                    return _json({"error": t("El nombre no coincide.")}, 400)
                return _json({"mensaje": t("Lista borrada ({n} vídeos).", n=n)})
            if accion == "cancel":
                cancelar()
                return _json({"mensaje": t("Cancelando…")})
            if accion == "remove":
                try:
                    quitar(str(cuerpo.get("id", "")))
                except ValueError:
                    return _json({"error": t("Vídeo no encontrado.")}, 404)
                return _json({"mensaje": ""})
            return _json({"error": t("Petición no permitida.")}, 404)
        finally:
            S._IDIOMA.reset(ficha)

    def _archivos_permitidos(vid: str, v: dict) -> dict:
        """Solo se sirven estos ficheros de la carpeta del vídeo."""
        ok = {"index.html": "text/html; charset=utf-8", f"{vid}.json": "application/json",
              v["archivo"]: {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm",
                             ".mkv": "video/x-matroska"}.get(Path(v["archivo"]).suffix.lower(), "video/mp4")}
        if v.get("miniatura"):
            ok["thumb.jpg"] = "image/jpeg"
        for lang in v["subs"]:
            ok[f"{lang}.vtt"] = "text/vtt; charset=utf-8"
        for a in (v.get("audios") or {}).values():
            ok[a["archivo"]] = {".m4a": "audio/mp4", ".mp4": "audio/mp4", ".webm": "audio/webm",
                                ".opus": "audio/ogg"}.get(Path(a["archivo"]).suffix.lower(),
                                                          "application/octet-stream")
        return ok

    async def servir(vid, nombre):
        v = _leer()["videos"].get(vid) if _ID_VIDEO.match(vid) else None
        tipo = _archivos_permitidos(vid, v).get(nombre) if v else None
        ruta = _carpeta(vid) / nombre if tipo else None
        if not ruta or not ruta.is_file():
            return PlainTextResponse("404", status_code=404)
        cabeceras = {"Content-Security-Policy": CSP_PAGINA if nombre == "index.html" else "sandbox"}
        return FileResponse(ruta, media_type=tipo, headers=cabeceras)

    async def carpeta_video(request):
        return await servir(request.path_params["vid"], "index.html")

    async def archivo_video(request):
        return await servir(request.path_params["vid"], request.path_params["nombre"])

    async def pagina_antigua(request):
        from starlette.responses import RedirectResponse
        q = request.url.query
        return RedirectResponse(f"/videos/{request.path_params['vid']}/" + (f"?{q}" if q else ""),
                                status_code=307)

    async def video_directo(request):
        """Enlace estable para el RAG: /video/<ID>.mp4 (con #t=segundos abre en ese punto)."""
        nombre = request.path_params["nombre"]
        vid = nombre.rsplit(".", 1)[0]
        v = _leer()["videos"].get(vid) if _ID_VIDEO.match(vid) else None
        if not v or nombre != v["archivo"]:
            return PlainTextResponse("404", status_code=404)
        return await servir(vid, nombre)

    async def miniatura(request):
        vid = request.path_params["vid"]
        ruta = _carpeta(vid) / "thumb.jpg" if _ID_VIDEO.match(vid) else None
        if not ruta or not ruta.is_file():
            return Response(status_code=404)
        return FileResponse(ruta, media_type="image/jpeg",
                            headers={"Cache-Control": "max-age=86400"})

    async def favicon(request):
        return Response(status_code=204)

    app.add_route("/favicon.ico", favicon, methods=["GET"])
    app.add_route("/", panel, methods=["GET"])
    app.add_route("/api/i18n/{lang}", api_i18n, methods=["GET"])
    app.add_route("/api/state", api_estado, methods=["GET"])
    app.add_route("/api/console", api_consola, methods=["GET"])
    app.add_route("/api/{accion}", api_accion, methods=["POST"])
    app.add_route("/videos/{vid}.html", pagina_antigua, methods=["GET"])
    app.add_route("/videos/{vid}/", carpeta_video, methods=["GET"])
    app.add_route("/videos/{vid}/{nombre}", archivo_video, methods=["GET"])
    app.add_route("/video/{nombre}", video_directo, methods=["GET"])
    app.add_route("/thumb/{vid}.jpg", miniatura, methods=["GET"])


# ---------- Herramienta MCP ----------
def listar_texto() -> str:
    with _DB_LOCK:
        db = _leer()
    panel = f"{S.ESTADO.get('url_base', 'http://127.0.0.1')}/"
    if not db["videos"]:
        return t("La biblioteca de vídeos está vacía.") + f" {panel}"
    lineas = [t("Biblioteca de vídeos: {n} vídeos. Sus transcripciones están en el RAG.",
                n=len(db["videos"])), ""]
    for vid, v in db["videos"].items():
        lineas.append(f"- {v['titulo']} · {_formato_duracion(v.get('duracion'))} · "
                      f"{v.get('idioma') or '?'} · {url_pagina(vid)}")
    lineas += ["", f"Panel: {panel}"]
    texto = "\n".join(lineas)
    return texto[:S.MAX_CHARS]


def registrar_herramientas(mcp) -> None:
    @mcp.tool()
    async def list_video_library() -> str:
        """Lists the videos in the user's local video library (downloaded playlists).

        Each line has the title, duration, language and the local page where the user can
        watch it with subtitles. The transcripts are indexed in the RAG; to read a video that
        is not there, use get_youtube_transcript with its YouTube URL.
        """
        return await asyncio.to_thread(listar_texto)
