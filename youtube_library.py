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
    YT_MCP_LIBRARY_MAX_VIDEOS 40        máximo de vídeos por lista
    YT_MCP_SUB_LANGS          es,en,fr,it   subtítulos a guardar
    YT_MCP_AUDIO_LANGS        (= YT_MCP_SUB_LANGS)   audio extra si YouTube lo ofrece; vacío = ninguno
    YT_MCP_COMMENTS           20        comentarios más votados que se guardan (0 = ninguno)
"""
import asyncio
import copy
import html
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

S = None          # módulo del servidor (lo fija iniciar)
RAIZ = DIR_VIDEOS = DIR_RAG = ARCHIVO_DB = DIR_WEB = None
LIMITE_GB = 5.0
MAX_VIDEOS = 40
SUB_LANGS = ["es", "en", "fr", "it"]
AUDIO_LANGS = list(SUB_LANGS)   # idiomas de audio extra que se guardan si YouTube los ofrece
COMENTARIOS = 20                # comentarios más votados que se guardan (0 = ninguno)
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
      "pct": 0.0, "errores": [], "aviso": None}
_ID_VIDEO = re.compile(r"^[\w-]{11}$")
_ID_LISTA = re.compile(r"^[\w-]{10,64}$")
_ID_LENGUA = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}


def t(clave: str, **datos) -> str:
    return S.t(clave, **datos)


class Cancelado(Exception):
    pass


# ---------- Ajustes y arranque ----------
def iniciar(servidor) -> None:
    global S, RAIZ, DIR_VIDEOS, DIR_RAG, ARCHIVO_DB, DIR_WEB, LIMITE_GB, MAX_VIDEOS, SUB_LANGS
    global AUDIO_LANGS, COMENTARIOS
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
    MAX_VIDEOS = max(1, S._entero("YT_MCP_LIBRARY_MAX_VIDEOS", 40))
    langs = [x.strip() for x in os.environ.get("YT_MCP_SUB_LANGS", "").split(",") if x.strip()]
    langs = [x for x in langs if _ID_LENGUA.match(x)][:12]
    if langs:
        SUB_LANGS = langs
    audio = os.environ.get("YT_MCP_AUDIO_LANGS")
    AUDIO_LANGS = (list(SUB_LANGS) if audio is None else
                   [x.strip() for x in audio.split(",") if _ID_LENGUA.match(x.strip())][:12])
    COMENTARIOS = max(0, min(100, S._entero("YT_MCP_COMMENTS", 20)))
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
            S._log(f"AVISO: no se pudo preparar la biblioteca: {type(e).__name__}: {e}")
    threading.Thread(target=tarea, daemon=True, name="biblioteca-inicio").start()


# ---------- Datos ----------
def _leer() -> dict:
    try:
        db = json.loads(ARCHIVO_DB.read_text(encoding="utf-8"))
        if isinstance(db, dict):
            db.setdefault("videos", {})
            db.setdefault("listas", {})
            return db
    except (OSError, ValueError):
        pass
    return {"videos": {}, "listas": {}}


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
        if origen.startswith("fallback"):
            res[S._base(idioma)] = (url, "auto")
        else:
            original = S._base(idioma)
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
        S._log(f"AVISO: sin comentarios de {vid}: {type(e).__name__}: {str(e)[:150]}")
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
            total = h.get("total_bytes") or h.get("total_bytes_estimate") or 0
            if total:
                _E["pct"] = round(100.0 * (h.get("downloaded_bytes") or 0) / total, 1)

    url_video_yt = f"https://www.youtube.com/watch?v={vid}"
    opts = dict(opts_base)
    opts.update({
        "outtmpl": str(d / f"{vid}.%(ext)s"), "noplaylist": True, "progress_hooks": [gancho],
        # 18 = mp4 de 360p con audio, sin necesitar ffmpeg; el resto exige unir pistas
        "format": ("18/best[height<=360][ext=mp4]/bv*[height<=360][ext=mp4]+ba[ext=m4a]/"
                   "bv*[height<=360]+ba/b[height<=360]"),
        "merge_output_format": "mp4", "writesubtitles": False})
    with ydl_clase(opts) as ydl:
        info = ydl.extract_info(url_video_yt, download=True)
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
                # YouTube contesta 429 «too many requests» cuando esa pista no existe: no es un
                # error de verdad. Se sigue con el siguiente idioma, sin reintentar.
                S._log(f"Subtítulo {lang} de {vid} no disponible ({str(e)[:120]}); sigo con el siguiente.")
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
                S._log(f"AVISO: audio {lang} de {vid} no disponible: "
                       f"{type(e).__name__}: {str(e)[:200]}")
            time.sleep(PAUSA_S)
    comentarios = _comentarios(ydl_clase, opts_base, vid)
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


def _procesar_lista(pid: str) -> None:
    yt_dlp, runtime_js = S._cargar_yt_dlp()
    base = {"quiet": True, "no_warnings": True, "noprogress": True, "retries": 3, "fragment_retries": 3,
            "socket_timeout": 30, "sleep_interval": 1}
    if runtime_js:
        base["js_runtimes"] = runtime_js
    try:
        with yt_dlp.YoutubeDL(dict(base, extract_flat="in_playlist", skip_download=True)) as y:
            info = y.extract_info(f"https://www.youtube.com/playlist?list={pid}",
                                  download=False)
        entradas = [e for e in (info.get("entries") or [])
                    if e and _ID_VIDEO.match(str(e.get("id", "")))
                    and not str(e.get("title", "")).startswith("[")]
    except Exception as e:
        S._log(f"Lista {pid}: {type(e).__name__}: {str(e)[:300]}")
        _error("lista", exc=e)
        return
    if not entradas:
        _error("lista_vacia")
        return
    recortada = len(entradas) > MAX_VIDEOS
    entradas = entradas[:MAX_VIDEOS]
    with _DB_LOCK:
        db = _leer()
        db["listas"][pid] = {"titulo": (info.get("title") or pid)[:200],
                             "ids": [e["id"] for e in entradas],
                             "actualizada": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        _guardar(db)
    pendientes = [e for e in entradas if e["id"] not in _leer()["videos"]]
    with _E_LOCK:
        _E.update(total=len(entradas), hecho=len(entradas) - len(pendientes), aviso=None)
        if recortada:
            _E["aviso"] = {"codigo": "recortada", "max": MAX_VIDEOS}
    limite = int(LIMITE_GB * 1024 ** 3)
    for e in pendientes:
        vid, titulo = e["id"], str(e.get("title") or e["id"])
        if _CANCELAR.is_set():
            return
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
            _E.update(titulo=titulo, pct=0.0)
        try:
            _descargar_video(yt_dlp.YoutubeDL, base, vid, pid)
        except Cancelado:
            shutil.rmtree(_carpeta(vid), ignore_errors=True)
            return
        except Exception as ex:
            S._log(f"Vídeo {vid}: {type(ex).__name__}: {str(ex)[:300]}")
            shutil.rmtree(_carpeta(vid), ignore_errors=True)
            _error("ffmpeg" if "ffmpeg" in str(ex).lower() else "video", vid, titulo, exc=ex)
        with _E_LOCK:
            _E["hecho"] += 1
        time.sleep(PAUSA_S)


def _trabajador() -> None:
    while True:
        with _E_LOCK:
            if not _E["cola"] or _CANCELAR.is_set():
                _E.update(actual=None, hilo=None, titulo="", pct=0.0)
                _E["cola"].clear() if _CANCELAR.is_set() else None
                return
            pid = _E["cola"].pop(0)
            _E.update(actual=pid, hecho=0, total=0, titulo="", pct=0.0)
        try:
            _procesar_lista(pid)
        except Exception as e:      # el hilo nunca muere en silencio
            S._log(f"Biblioteca: {type(e).__name__}: {e}")
            _error("lista", exc=e)


def encolar(url: str) -> str:
    """Añade una lista a la cola. Devuelve 'añadida' o 'repetida'."""
    pid = id_lista(url)
    with _E_LOCK:
        if pid == _E["actual"] or pid in _E["cola"]:
            return "repetida"
        _CANCELAR.clear()
        _E["cola"].append(pid)
        _E["errores"].clear() if _E["hilo"] is None else None
        if _E["hilo"] is None or not _E["hilo"].is_alive():
            _E["hilo"] = threading.Thread(target=_trabajador, daemon=True, name="biblioteca")
            _E["hilo"].start()
    return "añadida"


def cancelar() -> None:
    _CANCELAR.set()


def quitar(vid: str) -> bool:
    d = _carpeta(vid)
    with _DB_LOCK:
        db = _leer()
        previo = db["videos"].pop(vid, None)
        existe = previo is not None
        if previo and previo.get("md"):      # si el RAG aún no lo recogió, se retira del inbox
            try:
                (DIR_RAG / previo["md"]).unlink()
            except OSError:
                pass
        for lista in db["listas"].values():
            if vid in lista["ids"]:
                lista["ids"].remove(vid)
        db["listas"] = {k: v for k, v in db["listas"].items() if v["ids"]}
        _guardar(db)
    shutil.rmtree(d, ignore_errors=True)
    return existe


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
            "atajos": t("Atajos: F pantalla completa · ← → ±20 s · espacio pausa · + − velocidad"),
            "original": t("original"), "auto": t("traducción automática"),
            "audio": t("audio"), "solo_subs": t("solo subtítulos"),
            "doblaje": t("doblaje automático"), "sin_soporte": t("Tu navegador no puede reproducir este vídeo.")}


def pagina_html(datos: dict) -> str:
    """index.html del vídeo: reproductor, velocidad, banderas de idioma, descripción y
    comentarios. Lleva los datos y los textos de los cuatro idiomas dentro, así que funciona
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
            listas.append({"id": pid, "titulo": lista["titulo"], "videos": [
                {"id": v["id"], "titulo": v["titulo"], "duracion": _formato_duracion(v.get("duracion")),
                 "subs": len(v["subs"]), "miniatura": v.get("miniatura", False),
                 "bytes": v.get("bytes", 0)} for v in vids]})
        return {"listas": listas, "uso": uso_bytes(db), "limite": int(LIMITE_GB * 1024 ** 3),
                "libre": libre, "rag": str(DIR_RAG), "ocupado": e["actual"] is not None,
                "descarga": {"titulo": e["titulo"], "hecho": e["hecho"], "total": e["total"],
                             "pct": e["pct"]}, "cola": len(cola), "aviso": aviso,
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
