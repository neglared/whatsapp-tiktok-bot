"""Téléchargement TikTok via yt-dlp + compression via ffmpeg."""
from __future__ import annotations

import glob
import json
import logging
import os
import re
import shutil
import subprocess
import time

import imageio_ffmpeg
import requests
import yt_dlp

log = logging.getLogger("downloader")

# curl_cffi (optionnel) permet à yt-dlp d'imiter un vrai navigateur.
# Désactivé par défaut : sur un serveur, l'imitation se fait parfois "piéger"
# par TikTok (connexion volontairement ralentie). Activable via IMPERSONATE=1.
_IMPERSONATE = None
if os.getenv("IMPERSONATE", "0") == "1":
    try:  # pragma: no cover
        import curl_cffi  # noqa: F401

        from yt_dlp.networking.impersonate import ImpersonateTarget

        _IMPERSONATE = ImpersonateTarget("chrome")
    except Exception:  # pragma: no cover
        _IMPERSONATE = None

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Reconnaît les liens TikTok (tiktok.com, vm.tiktok.com, vt.tiktok.com, m.tiktok.com...)
_TIKTOK_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?tiktok\.com/\S+",
    re.IGNORECASE,
)

# Reconnaît les liens X / Twitter (x.com, twitter.com, mobile.twitter.com...).
_X_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?(?:x|twitter)\.com/\S+",
    re.IGNORECASE,
)

# Instagram (reels, posts, tv) et Facebook (watch, reel, fb.watch).
_IG_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?instagram\.com/\S+",
    re.IGNORECASE,
)
_FB_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?(?:facebook\.com|fb\.watch|fb\.com)/\S+",
    re.IGNORECASE,
)

_TRAILING = ".,;:!?)]}'\"»"


def _clean(match: re.Match | None) -> str | None:
    if not match:
        return None
    return match.group(0).rstrip(_TRAILING)


def extract_tiktok_url(text: str) -> str | None:
    """Extrait le premier lien TikTok présent dans un texte."""
    if not text:
        return None
    return _clean(_TIKTOK_RE.search(text))


def extract_x_url(text: str) -> str | None:
    """Extrait le premier lien X/Twitter présent dans un texte."""
    if not text:
        return None
    return _clean(_X_RE.search(text))


def extract_video_url(text: str) -> tuple[str, str] | None:
    """Retourne (source, url) pour le premier lien vidéo reconnu.

    source vaut "tiktok", "instagram", "facebook" ou "x".
    """
    if not text:
        return None
    for source, pattern in (
        ("tiktok", _TIKTOK_RE),
        ("instagram", _IG_RE),
        ("facebook", _FB_RE),
        ("x", _X_RE),
    ):
        url = _clean(pattern.search(text))
        if url:
            return source, url
    return None


def _ffmpeg_exe() -> str:
    """Utilise ffmpeg du système s'il existe, sinon celui fourni par imageio."""
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def _ffmpeg_dir() -> str:
    return os.path.dirname(_ffmpeg_exe())


def _ydl_options(workdir: str) -> dict:
    options = {
        "outtmpl": os.path.join(workdir, "%(id)s.%(ext)s"),
        "format": (
            "best[height<=720][ext=mp4][vcodec^=h264]/"
            "bestvideo[height<=720][vcodec^=h264]+bestaudio/"
            "best[height<=720][ext=mp4]/"
            "best[ext=mp4][vcodec^=h264]/"
            "best[ext=mp4]/best"
        ),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "restrictfilenames": True,
        "ffmpeg_location": _ffmpeg_dir(),
        # Bornes volontairement courtes : mieux vaut échouer vite et réessayer
        # plus tard que bloquer l'utilisateur plusieurs minutes.
        "socket_timeout": 25,
        "retries": 2,
        "fragment_retries": 2,
        "extractor_retries": 2,
        "http_headers": {
            "User-Agent": _BROWSER_UA,
            "Accept-Language": "en-US,en;q=0.9",
        },
    }
    if _IMPERSONATE:
        options["impersonate"] = _IMPERSONATE
    return options


# Erreurs qui méritent une nouvelle tentative (réseau, lenteur, blocage passager).
_RETRY_HINTS = (
    "timed out",
    "timeout",
    "transport",
    "connection",
    "temporarily",
    "429",
    "500",
    "502",
    "503",
    "504",
    "unable to download webpage",
    "unable to download video data",
)


def _should_retry(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(hint in text for hint in _RETRY_HINTS)


def _find_video(workdir: str, video_id: str) -> str:
    """Retourne le fichier vidéo téléchargé."""
    extensions = {".mp4", ".mkv", ".webm", ".mov"}
    candidates = [
        p
        for p in glob.glob(os.path.join(workdir, f"{video_id}.*"))
        if os.path.splitext(p)[1].lower() in extensions
    ]
    if not candidates:
        candidates = [
            p
            for p in glob.glob(os.path.join(workdir, "*"))
            if os.path.splitext(p)[1].lower() in extensions
        ]
    if not candidates:
        raise RuntimeError("Fichier vidéo introuvable après téléchargement.")

    candidates.sort(key=os.path.getsize, reverse=True)
    return candidates[0]


def _yt_dlp_download(url: str, workdir: str, extra: dict | None = None, attempts: int = 2) -> str:
    """Télécharge avec yt-dlp, en réessayant si le réseau est capricieux."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        started = time.time()
        try:
            options = _ydl_options(workdir)
            if extra:
                options.update(extra)
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=True)
                video_id = (info or {}).get("id") or "video"
            path = _find_video(workdir, video_id)
            log.info("yt-dlp OK en %.1fs", time.time() - started)
            return path
        except Exception as exc:  # noqa: BLE001
            last = exc
            log.info("yt-dlp essai %d échoué en %.1fs", attempt, time.time() - started)
            if attempt >= attempts or not _should_retry(exc):
                raise
            time.sleep(2 * attempt)
    raise last  # pragma: no cover


def _tiktok_mobile_api(url: str, workdir: str) -> str:
    """Deuxième chance : on passe par l'API mobile de TikTok.

    Quand le site web renvoie 504 depuis un serveur, l'API mobile répond souvent.
    """
    return _yt_dlp_download(
        url,
        workdir,
        {
            "extractor_args": {
                "tiktok": {
                    "api_hostname": ["api22-normal-c-useast2a.tiktokv.com"],
                }
            }
        },
    )


def _download_direct(link: str, path: str) -> None:
    headers = {"User-Agent": _BROWSER_UA, "Referer": "https://www.tiktok.com/"}
    with requests.get(link, headers=headers, stream=True, timeout=90) as response:
        response.raise_for_status()
        with open(path, "wb") as handle:
            for chunk in response.iter_content(1 << 16):
                if chunk:
                    handle.write(chunk)


def _tikwm_download(url: str, workdir: str) -> str:
    """Dernier recours : service public tikwm.com qui renvoie un lien direct."""
    response = requests.get(
        "https://tikwm.com/api/",
        params={"url": url, "hd": 1},
        headers={
            "User-Agent": _BROWSER_UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://tikwm.com/",
            "Origin": "https://tikwm.com",
        },
        timeout=45,
    )
    response.raise_for_status()
    data = (response.json() or {}).get("data") or {}
    link = data.get("hdplay") or data.get("play") or data.get("wmplay")
    if not link:
        raise RuntimeError("tikwm : aucun lien vidéo renvoyé")

    if link.startswith("/"):
        link = "https://tikwm.com" + link

    path = os.path.join(workdir, "tikwm.mp4")
    _download_direct(link, path)
    if os.path.getsize(path) < 20_000:
        raise RuntimeError("tikwm : fichier reçu trop petit")
    return path


def _collect_video_urls(node, out: list[str]) -> None:
    """Parcourt un JSON TikTok et récupère tous les liens de vidéo."""
    if isinstance(node, str):
        if node.startswith("http") and "video/tos" in node:
            out.append(node)
    elif isinstance(node, dict):
        for value in node.values():
            _collect_video_urls(value, out)
    elif isinstance(node, list):
        for value in node:
            _collect_video_urls(value, out)


def _unescape(text: str) -> str:
    return text.replace("\\u002F", "/").replace("\\/", "/")


def _page_json(html: str) -> dict | None:
    """Retourne les données JSON embarquées dans la page TikTok."""
    for script_id in (
        "__UNIVERSAL_DATA_FOR_REHYDRATION__",
        "SIGI_STATE",
        "__NEXT_DATA__",
    ):
        match = re.search(
            r'<script id="' + script_id + r'"[^>]*>(.*?)</script>', html, re.S
        )
        if not match:
            continue
        try:
            data = json.loads(match.group(1))
        except Exception:
            continue
        if isinstance(data, dict):
            return data
    return None


def _bitrate_variants(node, out: list[dict]) -> None:
    """Récupère les variantes proposées par TikTok : codec, taille, lien.

    TikTok publie plusieurs fichiers pour la même vidéo (h264, bytevc1/hevc,
    bytevc2, 540p, 720p, 1080p...). Le codec est indiqué soit dans CodecType,
    soit dans PlayAddr.UrlKey (ex. v14044g50000..._h264_540p_412345).
    """
    if isinstance(node, dict):
        play = node.get("PlayAddr") or node.get("play_addr")
        if isinstance(play, dict):
            urls = play.get("UrlList") or play.get("url_list") or []
            url = next(
                (u for u in urls if isinstance(u, str) and u.startswith("http")),
                None,
            )
            if url and not url.rstrip("/").endswith("/media-video-hvc1"):
                codec = str(
                    node.get("CodecType")
                    or play.get("CodecType")
                    or node.get("codec_type")
                    or ""
                ).lower()
                url_key = str(play.get("UrlKey") or play.get("url_key") or "").lower()
                tag = f"{codec} {url_key}"
                if "bytevc2" not in tag:
                    is_hevc = any(k in tag for k in ("bytevc1", "h265", "hevc", "hvc1"))
                    is_h264 = ("h264" in tag) and not is_hevc
                    raw_size = (
                        node.get("DataSize")
                        or play.get("DataSize")
                        or play.get("data_size")
                        or 0
                    )
                    try:
                        size = int(raw_size)
                    except (TypeError, ValueError):
                        size = 0
                    out.append(
                        {
                            "codec": "h264" if is_h264 else ("hevc" if is_hevc else codec),
                            "is_h264": is_h264,
                            "size": size,
                            "url": url,
                        }
                    )
        for value in node.values():
            _bitrate_variants(value, out)
    elif isinstance(node, list):
        for value in node:
            _bitrate_variants(value, out)


def _video_links_from_html(html: str) -> list[str]:
    """Extrait les liens de vidéo depuis la page TikTok, sans JS challenge."""
    urls: list[str] = []

    for script_id in (
        "__UNIVERSAL_DATA_FOR_REHYDRATION__",
        "SIGI_STATE",
        "__NEXT_DATA__",
    ):
        match = re.search(
            r'<script id="' + script_id + r'"[^>]*>(.*?)</script>', html, re.S
        )
        if not match:
            continue
        try:
            data = json.loads(match.group(1))
        except Exception:
            continue
        _collect_video_urls(data, urls)
        if urls:
            break

    if not urls:
        # Filet de sécurité : recherche brute dans le HTML.
        for raw in re.findall(r'"playAddr":"(https:[^"]+)"', html):
            urls.append(_unescape(raw))
        for raw in re.findall(r'"downloadAddr":"(https:[^"]+)"', html):
            urls.append(_unescape(raw))

    # On écarte les versions avec filigrane et les doublons.
    cleaned: list[str] = []
    for link in urls:
        link = _unescape(link)
        if "/logo/" in link or "mps/logo" in link:
            continue
        if link not in cleaned:
            cleaned.append(link)
    return cleaned


def _download_with_session(
    session: requests.Session, link: str, referer: str, path: str
) -> None:
    """Télécharge le fichier vidéo en gardant les cookies et le référent.

    Le CDN de TikTok renvoie 403 si la requête ne ressemble pas à celle
    d'un navigateur qui vient de lire la page.
    """
    headers = {
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": referer or "https://www.tiktok.com/",
        "Origin": "https://www.tiktok.com",
        "Range": "bytes=0-",
    }
    with session.get(link, headers=headers, stream=True, timeout=90) as response:
        response.raise_for_status()
        with open(path, "wb") as handle:
            for chunk in response.iter_content(1 << 16):
                if chunk:
                    handle.write(chunk)


def _link_size(session: requests.Session, link: str, referer: str) -> int | None:
    """Taille annoncée d'un fichier vidéo, sans le télécharger entièrement."""
    headers = {
        "Accept": "*/*",
        "Referer": referer or "https://www.tiktok.com/",
        "Range": "bytes=0-0",
    }
    try:
        with session.get(link, headers=headers, stream=True, timeout=10) as r:
            content_range = r.headers.get("Content-Range", "")
            if "/" in content_range:
                return int(content_range.rsplit("/", 1)[1])
            length = r.headers.get("Content-Length")
            if length:
                return int(length)
    except Exception:  # noqa: BLE001
        pass
    return None


def _page_scrape(url: str, workdir: str) -> str:
    """Extrait la vidéo en lisant directement les données de la page TikTok.

    Beaucoup plus rapide et plus fiable que yt-dlp depuis un serveur :
    aucune résolution de défi JavaScript.
    """
    session = requests.Session()
    session.headers.update(
        {"User-Agent": _BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"}
    )

    response = session.get(url, timeout=25, allow_redirects=True)
    response.raise_for_status()
    html = response.text

    if "cross_border_violation" in html:
        raise RuntimeError("cross_border : vidéo bloquée dans cette région")

    links = _video_links_from_html(html)
    if not links:
        raise RuntimeError("page TikTok : aucun lien vidéo trouvé")

    log.info("page TikTok : %d lien(s) vidéo trouvé(s)", len(links))

    # 1) On classe les variantes connues :
    #    a) H.264 déjà sous 15 Mo -> aucune conversion nécessaire (idéal)
    #    b) H.264 plus lourd       -> décodage rapide et léger pour ffmpeg
    #    c) HEVC                   -> dernier recours
    limit_bytes = 15 * 1024 * 1024
    data = _page_json(html) or {}
    variants: list[dict] = []
    _bitrate_variants(data, variants)

    seen: set[str] = set()
    unique_variants: list[dict] = []
    hevc_urls: set[str] = set()
    for variant in variants:
        vurl = variant["url"]
        if variant["codec"] == "hevc":
            hevc_urls.add(vurl)
        if vurl in seen:
            continue
        seen.add(vurl)
        unique_variants.append(variant)

    light_h264 = sorted(
        [v for v in unique_variants if v["is_h264"] and 0 < v["size"] <= limit_bytes],
        key=lambda v: v["size"],
    )
    heavy_h264 = sorted(
        [
            v
            for v in unique_variants
            if v["is_h264"] and (v["size"] <= 0 or v["size"] > limit_bytes)
        ],
        key=lambda v: v["size"] if v["size"] > 0 else 50 * 1024 * 1024,
    )

    for index, variant in enumerate((light_h264 + heavy_h264)[:4]):
        path = os.path.join(workdir, f"h264_{index}.mp4")
        try:
            _download_with_session(session, variant["url"], response.url, path)
            if os.path.getsize(path) > 20_000:
                log.info(
                    "page TikTok : version H.264 %d Ko retenue",
                    os.path.getsize(path) // 1024,
                )
                return path
        except Exception as exc:  # noqa: BLE001
            log.info("version H.264 %d échouée : %s", index, str(exc)[:100])

    # 2) Filet de sécurité : on écarte d'abord les liens identifiés comme HEVC.
    non_hevc_links = [l for l in links if l not in hevc_urls] or links
    candidates: list[tuple[int, int, str]] = []
    for index, link in enumerate(non_hevc_links[:8]):
        size = _link_size(session, link, response.url)
        if size is None:
            size = 50 * 1024 * 1024  # taille inconnue : on la met en dernier
        if size > 80 * 1024 * 1024:
            continue
        candidates.append((size, index, link))

    if not candidates:
        candidates = [(0, i, link) for i, link in enumerate(non_hevc_links[:6])]
    candidates.sort()

    errors = []
    for size, index, link in candidates:
        path = os.path.join(workdir, f"page_{index}.mp4")
        try:
            _download_with_session(session, link, response.url, path)
            if os.path.getsize(path) > 20_000:
                log.info("page TikTok : lien %d retenu (%d Ko annoncés)", index, size // 1024)
                return path
            errors.append(f"lien {index} trop petit")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"lien {index}: {str(exc)[:80]}")

    raise RuntimeError("page TikTok : téléchargement impossible -> " + " | ".join(errors))


# Les stratégies sont essayées dans l'ordre, jusqu'à ce qu'une réussisse.
_STRATEGIES = (
    ("page", _page_scrape),
    ("yt-dlp", _yt_dlp_download),
)

# Nom public, utilisé par le diagnostic du bot.
STRATEGIES = _STRATEGIES


_STATUS_RE = re.compile(r"/status/(\d+)")


def _normalize_x_url(url: str) -> str:
    """Enlève les paramètres et le suffixe /video/N que l'app X ajoute."""
    url = url.split("?")[0].split("#")[0].rstrip("/")
    return re.sub(r"/video/\d+$", "", url)


def _fxtwitter_download(url: str, workdir: str) -> str:
    """Deuxième chance pour les posts que X cache aux visiteurs anonymes.

    Les posts marqués « sensibles » sont invisibles pour yt-dlp. L'API
    publique fxtwitter les voit et renvoie un lien mp4 direct.
    """
    match = _STATUS_RE.search(url)
    if not match:
        raise RuntimeError("lien X sans identifiant de post")
    status_id = match.group(1)
    response = requests.get(
        f"https://api.fxtwitter.com/status/{status_id}",
        headers={"User-Agent": _BROWSER_UA, "Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("code") != 200:
        raise RuntimeError(data.get("message") or "post X inaccessible")

    videos = ((data.get("tweet") or {}).get("media") or {}).get("videos") or []
    if not videos:
        raise RuntimeError("Ce post X ne contient pas de vidéo.")

    index_match = re.search(r"/video/(\d+)", url)
    chosen = videos[0]
    if index_match and len(videos) > 1:
        wanted = int(index_match.group(1))
        if 1 <= wanted <= len(videos):
            chosen = videos[wanted - 1]

    candidates = [
        (fmt.get("bitrate") or 0, fmt.get("url"))
        for fmt in chosen.get("formats") or []
        if fmt.get("url") and ".mp4" in fmt["url"]
    ]
    if not candidates and chosen.get("url") and ".mp4" in chosen["url"]:
        candidates = [(0, chosen["url"])]
    if not candidates:
        raise RuntimeError("X : aucune version mp4 disponible")

    # La plus nette. prepare_for_whatsapp compressera si c'est trop lourd.
    link = max(candidates)[1]
    path = os.path.join(workdir, f"x_{status_id}.mp4")
    headers = {"User-Agent": _BROWSER_UA, "Referer": "https://x.com/"}
    with requests.get(link, headers=headers, stream=True, timeout=90) as resp:
        resp.raise_for_status()
        with open(path, "wb") as handle:
            for chunk in resp.iter_content(1 << 16):
                if chunk:
                    handle.write(chunk)
    if os.path.getsize(path) < 20_000:
        raise RuntimeError("X : vidéo téléchargée trop petite, probablement un échec.")
    log.info("Téléchargement X réussi via fxtwitter")
    return path


def _picked_video(workdir: str, before: set[str]) -> str | None:
    created = [name for name in os.listdir(workdir) if name not in before]
    videos = [
        name
        for name in created
        if name.lower().endswith((".mp4", ".mkv", ".webm", ".mov"))
    ]
    if not videos:
        return None
    path = os.path.join(workdir, videos[0])
    if os.path.getsize(path) < 20_000:
        return None
    return path


def download_ytdlp(url: str, workdir: str) -> str:
    """Télécharge une vidéo Instagram ou Facebook via yt-dlp."""
    os.makedirs(workdir, exist_ok=True)
    clean = url.split("?")[0].split("#")[0] if "instagram.com" in url.lower() else url
    before = set(os.listdir(workdir))
    try:
        with yt_dlp.YoutubeDL(_ydl_options(workdir)) as ydl:
            ydl.download([clean])
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"lien : {exc}") from exc
    path = _picked_video(workdir, before)
    if not path:
        raise RuntimeError("Cette publication n'a pas de vidéo téléchargeable.")
    log.info("Téléchargement yt-dlp réussi")
    return path


def download_video(source: str, url: str, workdir: str) -> str:
    """Choisit la bonne méthode selon la source du lien."""
    if source == "tiktok":
        return download_tiktok(url, workdir)
    if source == "x":
        return download_x(url, workdir)
    return download_ytdlp(url, workdir)


def download_x(url: str, workdir: str) -> str:
    """Télécharge la vidéo d'un post X/Twitter."""
    os.makedirs(workdir, exist_ok=True)
    clean = _normalize_x_url(url)
    before = set(os.listdir(workdir))
    try:
        with yt_dlp.YoutubeDL(_ydl_options(workdir)) as ydl:
            ydl.download([clean])
    except Exception as exc:  # noqa: BLE001
        log.warning("X via yt-dlp en échec : %s", str(exc)[:200])
        return _fxtwitter_download(url, workdir)

    created = [f for f in os.listdir(workdir) if f not in before]
    videos = [f for f in created if f.lower().endswith((".mp4", ".mkv", ".webm", ".mov"))]
    if not videos:
        return _fxtwitter_download(url, workdir)
    path = os.path.join(workdir, videos[0])
    if os.path.getsize(path) < 20_000:
        return _fxtwitter_download(url, workdir)
    log.info("Téléchargement X réussi")
    return path


def download_tiktok(url: str, workdir: str) -> str:
    """Télécharge une vidéo TikTok en essayant plusieurs méthodes."""
    os.makedirs(workdir, exist_ok=True)

    errors: list[str] = []
    for name, strategy in _STRATEGIES:
        try:
            path = strategy(url, workdir)
            log.info("Téléchargement réussi via %s", name)
            return path
        except Exception as exc:  # noqa: BLE001
            log.warning("Méthode %s en échec : %s", name, str(exc)[:250])
            errors.append(f"{name}: {exc}")

    raise RuntimeError("Toutes les méthodes ont échoué -> " + " | ".join(errors)[:600])


def _probe(path: str) -> str:
    """Retourne les informations techniques affichées par ffmpeg."""
    result = subprocess.run(
        [_ffmpeg_exe(), "-i", path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=60,
    )
    return result.stderr.decode("utf-8", "ignore")


def _transcode(
    src: str, dst: str, height: int | None, crf: int, copy_audio: bool = False
) -> None:
    cmd = [_ffmpeg_exe(), "-y", "-threads", "1", "-i", src]
    if height:
        cmd += ["-vf", f"scale=-2:{height}"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        # Un seul thread + ultrafast : ~50 à 70 Mo de RAM réelle (RSS),
        # indispensable sur l'offre gratuite de Render (512 Mo).
        "-threads",
        "1",
        "-filter_threads",
        "1",
        "-crf",
        str(crf),
        "-profile:v",
        "main",
        "-pix_fmt",
        "yuv420p",
    ]
    if copy_audio:
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    cmd += [
        "-movflags",
        "+faststart",
        dst,
    ]
    result = subprocess.run(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=240,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "ffmpeg a échoué : " + result.stderr.decode("utf-8", "ignore")[-400:]
        )


def prepare_for_whatsapp(path: str, max_mb: int, workdir: str) -> str:
    """Garantit une vidéo compatible WhatsApp : H.264 + AAC, sous max_mb Mo."""
    limit = max_mb * 1024 * 1024
    info = _probe(path)

    video_ok = "Video: h264" in info
    has_aac = "Audio: aac" in info
    audio_ok = has_aac or ("Audio:" not in info)
    size_ok = os.path.getsize(path) <= limit

    if video_ok and audio_ok and size_ok:
        return path

    # Fichier énorme : on ne tente pas la conversion, le serveur gratuit
    # manquerait de mémoire. L'appelant préviendra l'utilisateur.
    if os.path.getsize(path) > 60 * 1024 * 1024:
        if not video_ok:
            raise RuntimeError("format vidéo non compatible (hevc) : conversion impossible")
        log.info("Fichier trop lourd pour conversion : %d Mo", os.path.getsize(path) // 1048576)
        return path

    # On convertit en commençant à 540p (ou 480p pour du HEVC) : rapide (~5s)
    # et très économe en mémoire sur un serveur gratuit.
    if video_ok:
        presets: list[tuple[int | None, int]] = [(540, 30), (480, 32), (360, 35)]
    else:
        presets = [(480, 30), (360, 33)]

    best = path
    for index, (height, crf) in enumerate(presets):
        out = os.path.join(workdir, f"conv_{index}.mp4")
        try:
            _transcode(path, out, height, crf, copy_audio=has_aac)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "Conversion %sp échouée : %s", height, str(exc)[-200:].replace("\n", " ")
            )
            continue
        if os.path.getsize(out) <= limit:
            return out
        best = out

    # WhatsApp n'accepte que le H.264. Renvoyer un HEVC ne produirait qu'une
    # erreur côté Meta : on prévient clairement l'appelant.
    if not video_ok and "Video: h264" not in _probe(best):
        raise RuntimeError("format vidéo non compatible (hevc) : conversion impossible")

    return best


# Ancien nom conservé pour compatibilité.
compress_if_needed = prepare_for_whatsapp


def codec_summary(path: str) -> dict:
    """Résumé technique d'un fichier (pour le diagnostic /selftest)."""
    info = _probe(path)
    if "Video: h264" in info:
        video = "h264"
    elif "Video: hevc" in info:
        video = "hevc"
    else:
        video = "autre"
    if "Audio: aac" in info:
        audio = "aac"
    elif "Audio:" not in info:
        audio = "aucun"
    else:
        audio = "autre"
    return {
        "video": video,
        "audio": audio,
        "mo": round(os.path.getsize(path) / 1048576, 2),
    }
