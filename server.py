#!/usr/bin/env python3
"""Lời - biết bài đang nghe, hiện lời ngay.

A tiny zero-dependency local web app that:
  * detects what is playing on this PC (Windows media sessions) or on your
    other devices (Spotify, Last.fm),
  * looks the lyrics up (LRCLIB, lyrics.ovh fallback),
  * shows them in a nice synced-lyrics web UI.

Run:  python server.py
"""

import base64
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

FROZEN = bool(getattr(sys, "frozen", False))
RES_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if FROZEN:
    # packaged app: read-only resources live inside the exe, user data in %APPDATA%\Loi
    APP_HOME = Path(os.environ.get("APPDATA") or Path.home()) / "Loi"
else:
    APP_HOME = Path(__file__).resolve().parent
PUBLIC = RES_ROOT / "public"
DATA = APP_HOME / "data"
DATA.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = APP_HOME / "config.json"
PS_SCRIPT = RES_ROOT / "scripts" / "now-playing.ps1"
USER_AGENT = "loi/1.0 (local now-playing lyrics app)"

HOST = os.environ.get("HOST") or "127.0.0.1"
DEFAULT_PORT = int(os.environ.get("PORT") or 4783)

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def log(msg):
    """Print when a console exists; always append to loi.log in packaged mode."""
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    try:
        with open(APP_HOME / "loi.log", "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass
    try:
        if sys.stdout is not None:
            print(msg)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

def load_config():
    cfg = {}
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    spotify = cfg.get("spotify") or {}
    lastfm = cfg.get("lastfm") or {}
    audd = cfg.get("audd") or {}
    return {
        "spotify": {
            "clientId": os.environ.get("SPOTIFY_CLIENT_ID") or spotify.get("clientId") or "",
            "clientSecret": os.environ.get("SPOTIFY_CLIENT_SECRET") or spotify.get("clientSecret") or "",
            "redirectUri": os.environ.get("SPOTIFY_REDIRECT_URI") or spotify.get("redirectUri") or "",
        },
        "lastfm": {
            "apiKey": os.environ.get("LASTFM_API_KEY") or lastfm.get("apiKey") or "",
            "username": os.environ.get("LASTFM_USERNAME") or lastfm.get("username") or "",
        },
        "audd": {
            "apiToken": os.environ.get("AUDD_API_TOKEN") or audd.get("apiToken") or "",
        },
    }


def spotify_redirect_uri(port):
    cfg = load_config()["spotify"]
    return cfg["redirectUri"] or f"http://{HOST}:{port}/auth/spotify/callback"


# --------------------------------------------------------------------------
# Small HTTP client
# --------------------------------------------------------------------------

def http_json(url, method="GET", headers=None, body=None, timeout=15):
    """Returns (status, parsed_json). status 0 means network failure."""
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
            try:
                return res.status, json.loads(raw.decode("utf-8")) if raw else None
            except Exception:
                return res.status, None
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read()
            return exc.code, json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            return exc.code, None
    except Exception:
        return 0, None


# --------------------------------------------------------------------------
# Now playing
# --------------------------------------------------------------------------

_now_cache = {}
_now_lock = threading.Lock()


def cached_now(key, ttl, fn):
    with _now_lock:
        hit = _now_cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    value = fn()
    with _now_lock:
        _now_cache[key] = (time.time(), value)
    return value


def prettify_app(app):
    if not app:
        return ""
    name = app.split("!")[0].split("\\")[-1]
    name = re.sub(r"\.exe$", "", name, flags=re.I)
    name = re.sub(r"_[a-z0-9]{13}$", "", name, flags=re.I)
    low = name.lower()
    known = {
        "spotify": "Spotify",
        "chrome": "Chrome",
        "msedge": "Edge",
        "firefox": "Firefox",
        "vlc": "VLC",
        "zune": "Media Player",
        "wmplayer": "Media Player",
        "applemusic": "Apple Music",
        "music.ui": "Media Player",
        "screensketch": "Snipping Tool",
        "browser": "Trình duyệt",
    }
    for key, label in known.items():
        if key in low:
            return label
    return name


def parse_dotnet_time(value):
    """Parse a .NET DateTimeOffset round-trip string ('o' format)."""
    if not value:
        return None
    text = re.sub(r"(\.\d{6})\d+", r"\1", value)  # python supports max 6 fraction digits
    try:
        return datetime.fromisoformat(text)
    except Exception:
        return None


def get_local_now_playing():
    if os.name != "nt":
        return None
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(PS_SCRIPT)],
            capture_output=True,
            timeout=15,
            creationflags=CREATE_NO_WINDOW,
        )
        text = proc.stdout.decode("utf-8", errors="replace").strip()
        lines = [ln for ln in text.splitlines() if ln.strip()]
        data = json.loads(lines[-1]) if lines else {}
    except Exception:
        return None

    if not data.get("ok") or not (data.get("title") or "").strip():
        return None

    position = float(data.get("position") or 0)
    if data.get("playing"):
        stamp = parse_dotnet_time(data.get("lastUpdated"))
        if stamp:
            position += time.time() - stamp.timestamp()
    position = max(0.0, position)
    duration = float(data.get("duration") or 0)

    return {
        "source": "local",
        "title": data.get("title") or "",
        "artist": data.get("artist") or "",
        "album": data.get("album") or "",
        "art": data.get("art") or None,
        "isPlaying": bool(data.get("playing")),
        "position": position if duration > 0 else None,
        "duration": duration if duration > 0 else None,
        "app": prettify_app(data.get("app")),
        "device": "",
    }


# ---- Spotify (works across devices) ----

SPOTIFY_AUTH_FILE = DATA / "spotify.json"


def read_spotify_auth():
    try:
        return json.loads(SPOTIFY_AUTH_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def write_spotify_auth(auth):
    SPOTIFY_AUTH_FILE.write_text(json.dumps(auth, indent=2), encoding="utf-8")


def spotify_access_token():
    cfg = load_config()["spotify"]
    auth = read_spotify_auth()
    if not auth or not cfg["clientId"]:
        return None
    if auth.get("access_token") and auth.get("expires_at", 0) > time.time() + 60:
        return auth["access_token"]
    params = {"grant_type": "refresh_token", "refresh_token": auth.get("refresh_token", "")}
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if cfg["clientSecret"]:
        basic = base64.b64encode(f"{cfg['clientId']}:{cfg['clientSecret']}".encode()).decode()
        headers["Authorization"] = f"Basic {basic}"
    else:
        # public client (PKCE): the client id goes in the body, no secret needed
        params["client_id"] = cfg["clientId"]
    status, data = http_json(
        "https://accounts.spotify.com/api/token",
        method="POST",
        headers=headers,
        body=urllib.parse.urlencode(params).encode(),
    )
    if status != 200 or not data or not data.get("access_token"):
        return None
    auth["access_token"] = data["access_token"]
    auth["expires_at"] = time.time() + int(data.get("expires_in") or 3600)
    if data.get("refresh_token"):
        auth["refresh_token"] = data["refresh_token"]
    write_spotify_auth(auth)
    return auth["access_token"]


def get_spotify_now_playing():
    token = spotify_access_token()
    if not token:
        return None
    status, data = http_json(
        "https://api.spotify.com/v1/me/player",
        headers={"Authorization": f"Bearer {token}"},
    )
    if status != 200 or not data:
        return None
    item = data.get("item")
    if not item:
        return None
    album = item.get("album") or {}
    images = album.get("images") or []
    return {
        "source": "spotify",
        "title": item.get("name") or "",
        "artist": ", ".join(a.get("name", "") for a in item.get("artists") or []),
        "album": album.get("name") or "",
        "art": images[0].get("url") if images else None,
        "isPlaying": bool(data.get("is_playing")),
        "position": (data.get("progress_ms") or 0) / 1000,
        "duration": (item.get("duration_ms") or 0) / 1000,
        "app": "Spotify",
        "device": (data.get("device") or {}).get("name") or "",
    }


# ---- Last.fm (works across devices via scrobbles) ----

def get_lastfm_now_playing():
    cfg = load_config()["lastfm"]
    if not cfg["apiKey"] or not cfg["username"]:
        return None
    url = (
        "https://ws.audioscrobbler.com/2.0/?method=user.getrecenttracks"
        f"&user={urllib.parse.quote(cfg['username'])}"
        f"&api_key={urllib.parse.quote(cfg['apiKey'])}&format=json&limit=1"
    )
    status, data = http_json(url)
    if status != 200 or not data:
        return None
    tracks = ((data.get("recenttracks") or {}).get("track")) or []
    if isinstance(tracks, dict):
        tracks = [tracks]
    if not tracks:
        return None
    t = tracks[0]
    now_playing = ((t.get("@attr") or {}).get("nowplaying") == "true")
    images = t.get("image") or []
    art = next((i.get("#text") for i in reversed(images) if i.get("#text")), None)
    try:
        duration = float(t.get("duration") or 0)
    except Exception:
        duration = 0
    return {
        "source": "lastfm",
        "title": t.get("name") or "",
        "artist": (t.get("artist") or {}).get("#text") or "",
        "album": (t.get("album") or {}).get("#text") or "",
        "art": art or None,
        "isPlaying": now_playing,
        "position": None,
        "duration": duration or None,
        "app": "Last.fm",
        "device": "",
    }


def sources_status(port):
    cfg = load_config()
    auth = read_spotify_auth()
    spotify_creds = bool(cfg["spotify"]["clientId"])
    return {
        "local": os.name == "nt",
        "spotifyConfigured": spotify_creds,
        "spotifyConnected": bool(spotify_creds and auth and auth.get("refresh_token")),
        "lastfmConfigured": bool(cfg["lastfm"]["apiKey"] and cfg["lastfm"]["username"]),
        "auddConfigured": bool(cfg["audd"]["apiToken"]),
    }


def clean_setting(value, limit=400):
    return str(value or "").strip()[:limit]


def handle_get_config(port):
    cfg = load_config()
    return {
        "config": {
            "spotify": dict(cfg["spotify"]),
            "lastfm": dict(cfg["lastfm"]),
            "audd": dict(cfg["audd"]),
        },
        "redirectUri": spotify_redirect_uri(port),
        "configPath": str(CONFIG_PATH),
        "status": sources_status(port),
    }


def handle_save_config(payload, port):
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Dữ liệu không hợp lệ."}
    spotify = payload.get("spotify") or {}
    lastfm = payload.get("lastfm") or {}
    audd = payload.get("audd") or {}
    if not all(isinstance(x, dict) for x in (spotify, lastfm, audd)):
        return {"ok": False, "error": "Dữ liệu không hợp lệ."}

    old = load_config()
    if "redirectUri" in spotify:
        redirect = clean_setting(spotify.get("redirectUri"))
    else:
        redirect = old["spotify"]["redirectUri"]
    if redirect and not re.match(r"^https?://", redirect):
        return {"ok": False, "error": "Redirect URI phải bắt đầu bằng http:// hoặc https://"}

    # The Client Secret is optional (PKCE). When the caller does not send it,
    # keep whatever was saved before instead of wiping it.
    if "clientSecret" in spotify:
        client_secret = clean_setting(spotify.get("clientSecret"))
    else:
        client_secret = old["spotify"]["clientSecret"]
    cfg = {
        "spotify": {
            "clientId": clean_setting(spotify.get("clientId")),
            "clientSecret": client_secret,
            "redirectUri": redirect,
        },
        "lastfm": {
            "apiKey": clean_setting(lastfm.get("apiKey")),
            "username": clean_setting(lastfm.get("username"), 100),
        },
        "audd": {
            "apiToken": clean_setting(audd.get("apiToken")),
        },
    }
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        return {"ok": False, "error": f"Không ghi được config.json: {exc}"}

    # credentials changed -> drop any old Spotify session and cached "now playing"
    if (old["spotify"]["clientId"], old["spotify"]["clientSecret"]) != (cfg["spotify"]["clientId"], cfg["spotify"]["clientSecret"]):
        try:
            SPOTIFY_AUTH_FILE.unlink()
        except Exception:
            pass
    with _now_lock:
        _now_cache.clear()
    return {"ok": True, "status": sources_status(port), "redirectUri": spotify_redirect_uri(port)}


def handle_now(query, port):
    source = query.get("source") or "auto"
    track = None
    if source in ("auto", "spotify"):
        track = cached_now("spotify", 3, get_spotify_now_playing)
    if not track and source in ("auto", "local"):
        track = cached_now("local", 1.5, get_local_now_playing)
    if not track and source in ("auto", "lastfm"):
        track = cached_now("lastfm", 10, get_lastfm_now_playing)
    return {"track": track, "sources": sources_status(port)}


# --------------------------------------------------------------------------
# Lyrics
# --------------------------------------------------------------------------

_lyrics_mem = {}
_lyrics_lock = threading.Lock()
LYRICS_CACHE_FILE = DATA / "lyrics-cache.json"
HIT_TTL = 14 * 24 * 3600
MISS_TTL = 6 * 3600

_disk_cache = None


def disk_cache():
    global _disk_cache
    if _disk_cache is None:
        try:
            _disk_cache = json.loads(LYRICS_CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            _disk_cache = {}
    return _disk_cache


def save_disk_cache():
    try:
        LYRICS_CACHE_FILE.write_text(json.dumps(_disk_cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def cache_get(key):
    with _lyrics_lock:
        entry = _lyrics_mem.get(key) or disk_cache().get(key)
    if not entry:
        return None
    ttl = HIT_TTL if entry.get("value", {}).get("found") else MISS_TTL
    if time.time() - entry.get("at", 0) > ttl:
        return None
    return entry.get("value")


def cache_set(key, value):
    entry = {"at": time.time(), "value": value}
    with _lyrics_lock:
        _lyrics_mem[key] = entry
        disk_cache()[key] = entry
    save_disk_cache()


def norm(text):
    text = (text or "").lower().replace("đ", "d")
    text = re.sub(r"['’‘`]", "", text)
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = re.sub(r"\b(feat|ft|featuring)\b", " ", text)
    # keep letters and digits of every script (Latin, CJK, Hangul, Thai...)
    text = re.sub(r"[^\w]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def token_overlap(a, b):
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(len(ta), len(tb))


def set_similarity(ta, tb):
    if not ta or not tb:
        return 0.0, 0.0
    inter = len(ta & tb)
    return inter / max(len(ta), len(tb)), inter / min(len(ta), len(tb))


def title_token_set(title, artist):
    """Title tokens with the artist name removed.

    LRCLIB entries are often titled "Song - Artist", so leaving the artist in
    the title makes any song by the same artist look similar.
    """
    tt = set(norm(title).split())
    rest = tt - set(norm(artist).split())
    return rest or tt


def strip_lrc(text):
    if not text:
        return None
    out = "\n".join(re.sub(r"\[[^\]]*\]", "", line).strip() for line in text.splitlines()).strip()
    return out or None


def lrclib_get(params):
    url = "https://lrclib.net/api/get?" + urllib.parse.urlencode({k: v for k, v in params.items() if v})
    status, data = http_json(url)
    return data if status == 200 else None


def lrclib_get_by_id(track_id):
    status, data = http_json(f"https://lrclib.net/api/get/{urllib.parse.quote(str(track_id))}")
    return data if status == 200 else None


def lrclib_search(q):
    status, data = http_json("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q}))
    return data if status == 200 and isinstance(data, list) else []


def artist_sim(a, b):
    """Similarity of two already-normalized artist strings."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ca, cb = a.replace(" ", ""), b.replace(" ", "")
    if ca == cb:
        return 1.0
    if min(len(ca), len(cb)) >= 5 and (ca in cb or cb in ca):
        return 0.85
    ta, tb = set(a.split()), set(b.split())
    inter = len(ta & tb)
    if not inter:
        return 0.0
    return inter / min(len(ta), len(tb))


def title_core(title, artist):
    """Title tokens with the artist name removed.

    LRCLIB entries are often titled "Song - Artist", so leaving the artist in
    the title makes any song by the same artist look similar.
    """
    tt = set(norm(title).split())
    rest = tt - set(norm(artist).split())
    return rest or tt


def title_variants(title, artist):
    """Full title tokens plus the short form before any bracketed suffix.

    LRCLIB titles are noisy: "รักแรก (First Love) [เพลงประกอบ...]", or
    "See Tình (Cukak Remix)". Comparing both the full title and the part
    before the first bracket catches those.
    """
    out = []

    def add(t):
        v = title_core(t, artist)
        if v and v not in out:
            out.append(v)

    add(title)
    base_text = re.split(r"[(\[{]", title or "", maxsplit=1)[0]
    if base_text.strip() and base_text.strip() != (title or "").strip():
        add(base_text)
    return out or [set(norm(title).split())]


def score_item(item, artist, title, duration):
    """Plausibility score of one LRCLIB entry for (artist, title, duration).

    Returns None when the entry is clearly a different song. A synced-lyrics
    entry with a similar duration is not enough: without a title (or artist)
    similarity we would happily show lyrics of a totally different song,
    which is worse than showing nothing.
    """
    query_title = clean_query_title(title) or title
    it_variants = title_variants(item.get("trackName"), item.get("artistName"))
    nt_variants = title_variants(title, artist)
    if not it_variants or not nt_variants:
        return None
    exact, jacc, contain = False, 0.0, 0.0
    for it in it_variants:
        for nt in nt_variants:
            j, c = set_similarity(it, nt)
            e = it == nt
            if (e, j, c) > (exact, jacc, contain):
                exact, jacc, contain = e, j, c
    a_sim = artist_sim(norm(artist), norm(item.get("artistName")))
    artist_match = bool(norm(artist)) and a_sim >= 0.6

    if exact:
        title_ok = True
    elif artist_match:
        title_ok = jacc >= 0.34 or contain >= 0.85
    else:
        title_ok = jacc >= 0.55 or (contain >= 0.9 and min(len(v) for v in it_variants) >= 2)
    if not title_ok:
        return None

    score = 5.0 if exact else 4.0 * jacc
    if artist_match:
        score += 3.0 * a_sim
    elif norm(artist) and norm(item.get("artistName")) and a_sim > 0:
        score += 0.5 * a_sim
    if item.get("syncedLyrics"):
        score += 1.5
    if item.get("instrumental"):
        score += 0.3
    if duration and item.get("duration"):
        diff = abs(float(item["duration"]) - float(duration))
        if diff <= 3:
            score += 2.0
        elif diff <= 8:
            score += 1.2
        elif diff <= 20:
            score += 0.5
        elif diff > 45:
            score -= 0.5
    return score


def acceptance_threshold(artist, item):
    """How sure we need to be, depending on whether the artist agrees.

    * artist agrees: a reasonable title match is enough.
    * no artist known (re-upload channels): need a strong title and duration.
    * artist given but different in LRCLIB: only accept a near-exact hit, so
      that e.g. a cover or another song sharing the same title is not shown.
    """
    if not norm(artist):
        return 7.0
    if artist_sim(norm(artist), norm(item.get("artistName"))) >= 0.6:
        return 4.0
    return 8.0


def pick_best(results, artist, title, duration):
    best, best_score = None, 0.0
    for item in results:
        score = score_item(item, artist, title, duration)
        if score is None or score < acceptance_threshold(artist, item):
            continue
        if score > best_score:
            best, best_score = item, score
    return best, best_score


# YouTube hands us video titles like "Artist - Song (Official Music Video) | 4K"
# and a channel name that is often not the artist. Clean both up, then try the
# plausible (artist, song) readings against LRCLIB.

DECOR_TOKENS = {
    "official", "music", "video", "videos", "mv", "m", "v", "lyric", "lyrics", "audio",
    "visualizer", "visualiser", "art", "track", "only", "hd", "hq", "4k", "8k", "uhd", "fhd",
    "1080p", "720p", "480p", "2160p", "60fps", "remaster", "remastered", "live", "performance",
    "stage", "acoustic", "cover", "karaoke", "instrumental", "beat", "vietsub", "engsub", "sub",
    "phu", "de", "loi", "viet", "chinh", "thuc", "teaser", "trailer", "short", "film", "dance",
    "practice", "choreography", "prod", "produced", "by", "from", "the", "album", "full",
    "explicit", "clean", "radio", "edit", "extended", "version", "bonus", "color", "coded",
    "letra", "traducao", "legendado", "mmsub", "amv", "op", "ed", "ost", "soundtrack", "theme",
    "remix", "mashup", "full", "new", "hot", "trending", "premiere", "exclusive", "reaction",
    "officiel", "officielle", "clip", "clips", "paroles", "parole", "chanson", "nouveaute",
}
DECOR_STRONG = {
    "official", "video", "videos", "mv", "lyric", "lyrics", "audio", "visualizer", "visualiser",
    "vietsub", "engsub", "sub", "remaster", "remastered", "live", "acoustic", "cover", "karaoke",
    "instrumental", "performance", "teaser", "trailer", "choreography", "prod", "produced",
    "version", "edit", "remix", "mashup", "legendado", "letra", "traducao", "mmsub", "ost",
    "soundtrack", "exclusive", "premiere", "4k", "8k", "hd", "hq", "1080p", "720p",
    "officiel", "officielle", "clip", "clips", "paroles",
}
GENERIC_ARTISTS = {"youtube", "youtube music", "vevo", "topic", "soundcloud", "spotify", "unknown"}
GENERIC_ARTIST_WORDS = re.compile(
    r"\b(records|entertainment|official|channel|labels?|music|network|media|studio|studios|"
    r"production|productions|film|group|tv|vevo|topic|soundcloud|spotify|youtube|unknown|"
    r"1thek|smtown|weverse|stone)\b"
)

TRAILING_DECOR_RE = re.compile(
    r"(?i)\s*(?:[-–—|]\s*)?\b(?:official\s+)?(?:music\s+video|lyric\s+video|lyrics?\s+video|"
    r"video\s*lyrics|visuali[sz]er|audio\s+only|audio|m/v|mv|video)\b"
    r"(?:\s+(?:hd|hq|4k|8k|uhd|1080p|720p|60fps|official|version|remastered|lyric|lyrics|visualizer))?\s*$"
)
TITLE_SEP_RE = re.compile(r"\s*(?:\||｜|•|·|//)\s*|\s+/\s+|\s+_\s+|\s+[-–—]\s+|\s*[–—]\s*")
FEAT_RE = re.compile(r"(?i)\s*[\(\[]?\s*\b(?:ft|feat|featuring)\.?\s+[^)\]}]*[)\]]?")
OST_TAIL_RE = re.compile(r"(?i)\s*[-–—|:]?\s*\b(?:ost|original\s+soundtrack)\b\.?\s*[:.\-–—]?\s*\S.*$")
QUOTE_CHARS = "'\"“”‘’`「」『』【】"
QUOTED_RE = re.compile(r"[" + re.escape(QUOTE_CHARS) + r"]([^" + re.escape(QUOTE_CHARS) + r"]{2,})[" + re.escape(QUOTE_CHARS) + r"]")
SCRIPT_CHUNK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]+(?:\s+[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]+)*")


def strip_quotes(text):
    t = (text or "").strip()
    while len(t) >= 2 and t[0] in QUOTE_CHARS and t[-1] in QUOTE_CHARS:
        t = t[1:-1].strip()
    return t


def strip_ost(text):
    t = text or ""
    m = OST_TAIL_RE.search(t)
    if m and m.start() > 0:
        t = t[:m.start()].rstrip(" -–—|:(")
    return t


def is_decoration(text):
    if re.search(r"(?i)\b(bonus\s+track|full\s+album|out\s+now|streaming\s+now|available\s+now)\b", text or ""):
        return True
    if re.match(r"(?i)^\s*(ost|original\s+soundtrack)\b", text or ""):
        return True
    tokens = norm(text).split()
    if not tokens:
        return True
    if any(t in DECOR_STRONG for t in tokens):
        return all(t in DECOR_TOKENS or t.isdigit() for t in tokens)
    return False


def strip_decor_brackets(text):
    return re.sub(
        r"[(\[{]([^)\]}]*)[)\}\]]",
        lambda m: "" if is_decoration(m.group(1)) else m.group(0),
        text or "",
    )


def strip_trailing_decor(text):
    t = (text or "").strip()
    for _ in range(4):
        new = TRAILING_DECOR_RE.sub("", t).strip(" -–—|•")
        if new == t:
            break
        t = new
    return t


def strip_feat(text):
    t = FEAT_RE.sub(" ", text or "")
    return re.sub(r"\s{2,}", " ", t).strip(" -–—|•")


def clean_query_title(title):
    s = strip_ost(title or "")
    s = strip_decor_brackets(s)
    s = strip_trailing_decor(s)
    s = strip_feat(s)
    s = re.sub(r"[()\[\]{}]", " ", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" -–—|•")
    return strip_quotes(s)


def clean_track_name(title):
    t = strip_decor_brackets((title or "").strip())
    t = strip_trailing_decor(t)
    return re.sub(r"\s{2,}", " ", t).strip(" -–—|•")


def clean_artist(artist):
    a = (artist or "").strip()
    a = re.sub(r"(?i)\s*[-–—]\s*topic\s*$", "", a)
    a = re.sub(r"(?i)\s*\bofficial\b\s*$", "", a)
    a = re.sub(r"(?i)\s*vevo\s*$", "", a)
    return a.strip(" -–—|•")


def is_generic_artist(artist):
    a = norm(clean_artist(artist))
    if not a or a in GENERIC_ARTISTS:
        return True
    return bool(GENERIC_ARTIST_WORDS.search(a))


def primary_artist(artist):
    """First real artist of a possibly messy credit string."""
    a = strip_decor_brackets(clean_artist(artist))
    a = re.sub(r"[(\[{][^)\]}]*[)\]} ]", " ", a)
    a = strip_feat(a)
    a = re.sub(r"\s{2,}", " ", a).strip()
    parts = re.split(r"(?i)\s+x\s+|\s*&\s*|\s*[,;/]\s*|\s+and\s+", a)
    for part in parts:
        part = part.strip(" -–—|•")
        if part:
            return part
    return ""


def split_title_parts(title):
    parts = []
    for raw in TITLE_SEP_RE.split(title or ""):
        part = strip_ost(raw)
        part = strip_decor_brackets(part).strip()
        part = strip_trailing_decor(part)
        part = strip_quotes(re.sub(r"\s{2,}", " ", part).strip(" -–—|•"))
        if not part or is_decoration(part):
            continue
        m = QUOTED_RE.search(part)
        if m and part[m.end():].strip() == "" and part[:m.start()].strip():
            # K-pop style: "Artist (alias) 'Song'" -> two parts
            rest = strip_quotes(part[:m.start()])
            parts.append(rest)
            parts.append(strip_quotes(m.group(1)))
        else:
            parts.append(part)
    return parts


def lyrics_candidates(artist, title):
    """Ordered (artist, title) readings of a track, most plausible first."""
    raw_artist = (artist or "").strip()
    channel = clean_artist(raw_artist)
    channel_specific = not is_generic_artist(channel)
    parts = split_title_parts(title)
    pairs = []

    def add(a, t):
        a, t = (a or "").strip(), (t or "").strip()
        if t and not is_decoration(t) and (a, t) not in pairs:
            pairs.append((a, t))

    if not parts:
        if channel_specific:
            add(channel, title)
        else:
            add("", title)
        return pairs or [("", title)]

    if len(parts) == 1:
        if channel_specific:
            add(channel, parts[0])
        else:
            add("", parts[0])
        return pairs

    # Several parts: work out which part is the artist, when possible.
    artist_idx = None
    artist_from_channel = False
    if channel_specific:
        best_sim, best_i = 0.0, None
        for i, part in enumerate(parts):
            sim = artist_sim(norm(channel), norm(part))
            if sim > best_sim:
                best_sim, best_i = sim, i
        if best_sim >= 0.6:
            artist_idx = best_i
            artist_from_channel = True
    if artist_idx is None:
        for i, part in enumerate(parts):
            if re.search(r"(?i)\s+x\s+|\s&\s", part):
                artist_idx = i
                break

    if artist_idx is not None:
        song_parts = [p for i, p in enumerate(parts) if i != artist_idx]
        a = parts[artist_idx]
        for song in song_parts:
            add(a, song)
            if channel_specific and clean_artist(a) != channel:
                add(channel, song)
            if not channel_specific:
                add("", song)
        if not artist_from_channel:
            for song in song_parts:
                for other in song_parts:
                    if other != song:
                        add(other, song)
            for a2, s2 in [(p, q) for p in parts for q in parts if p != q]:
                add(a2, s2)
        return pairs

    # Unknown roles.
    first, second = parts[0], parts[1]
    if len(parts) >= 3:
        # Music-video titles often list "Song | Movie | Singer | Actors...".
        # The song is usually first; try each later part as the artist.
        for p in parts[1:]:
            add(p, first)
            if channel_specific:
                add(channel, first)
        if not channel_specific:
            add("", first)
        for other in parts[2:]:
            add(first, other)
            add(second, other)
            if not channel_specific:
                add("", other)
        return pairs

    # Two parts: "Artist - Song" first, then "Song - Artist".
    for a, s in [(first, second), (second, first)]:
        if channel_specific and a != channel:
            add(channel, s)
        add(a, s)
        if not channel_specific:
            add("", s)
    return pairs


def lrclib_search_params(params):
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({k: v for k, v in params.items() if v})
    for attempt in range(3):
        status, data = http_json(url)
        if status == 200 and isinstance(data, list):
            return data
        if status in (0, 429, 500, 502, 503, 504):
            time.sleep(1.0 + attempt)
            continue
        return []
    return []


def synced_variant(item, duration):
    """A synced version of the same song, if LRCLIB has one."""
    results = []
    for q in query_title_variants(item.get("trackName") or ""):
        results = lrclib_search_params({"track_name": q})
        if results:
            break
    target_title = title_core(item.get("trackName"), item.get("artistName"))
    target_artist = norm(item.get("artistName"))
    target_duration = duration or item.get("duration") or 0
    best, best_diff = None, 1e9
    for cand in results:
        if not cand.get("syncedLyrics"):
            continue
        c_title = title_core(cand.get("trackName"), cand.get("artistName"))
        c_artist = norm(cand.get("artistName"))
        if set_similarity(c_title, target_title)[0] < 0.6:
            continue
        if target_artist and c_artist and artist_sim(c_artist, target_artist) < 0.6:
            continue
        diff = abs((cand.get("duration") or 0) - target_duration)
        if diff <= 12 and diff < best_diff:
            best, best_diff = cand, diff
    if not best:
        return None
    # keep the plain lyrics too when only the synced entry has them
    if not best.get("plainLyrics"):
        best = dict(best)
        best["plainLyrics"] = item.get("plainLyrics") or strip_lrc(best.get("syncedLyrics"))
    return best


def query_title_variants(title):
    """Different ways to look a title up in LRCLIB's search."""
    q_full = clean_query_title(title) or (title or "").strip()
    out = []

    def add(t):
        t = strip_quotes((t or "").strip(" -–—|•"))
        if t and t not in out:
            out.append(t)

    add(q_full)
    raw = strip_quotes(title or "")
    for base in (
        re.split(r"[(\[{]", raw, maxsplit=1)[0],
        re.split(r"[(\[{]", q_full, maxsplit=1)[0],
    ):
        base = base.strip(" -–—|•")
        if len(base) >= 2:
            add(base)
    # CJK/Thai script chunk of a mixed-script title: "晴天 Sunny Day" -> "晴天"
    for t in list(out):
        m = SCRIPT_CHUNK_RE.search(t)
        if m and m.group(0).strip() and m.group(0).strip() != t:
            add(m.group(0))
    return out[:4]


def find_lrclib_item(artist, title, album, duration, search_cache=None):
    """Best LRCLIB entry for one (artist, title) reading, with its score."""
    q_titles = query_title_variants(title)
    if not q_titles:
        return None, 0.0
    sc = search_cache if search_cache is not None else {}

    def search(params):
        key = tuple(sorted(params.items()))
        if key not in sc:
            sc[key] = lrclib_search_params(params)
        return sc[key]

    best, best_score = None, 0.0
    pa = primary_artist(artist)
    if pa:
        for q_title in q_titles:
            item, score = pick_best(search({"track_name": q_title, "artist_name": pa}), artist, title, duration)
            if item and score > best_score:
                best, best_score = item, score
            if best:
                break
    if not best:
        for q_title in q_titles:
            item, score = pick_best(search({"track_name": q_title}), artist, title, duration)
            if item and score > best_score:
                best, best_score = item, score
    if not best and pa:
        # last resort: free-text search with cleaned tokens
        for q_title in q_titles:
            for q in (f"{pa} {q_title}",):
                key = ("q", q)
                if key not in sc:
                    sc[key] = lrclib_search(q)
                item, score = pick_best(sc[key], artist, title, duration)
                if item and score > best_score:
                    best, best_score = item, score
            if best:
                break

    if best and not best.get("syncedLyrics"):
        alt = synced_variant(best, duration)
        if alt:
            best = alt
    return best, best_score


def reading_bonus(channel, artist, title):
    """Tiny tie-breaker between readings that fit LRCLIB equally well."""
    bonus = 0.0
    if channel and not is_generic_artist(channel):
        if artist_sim(norm(clean_artist(channel)), norm(artist)) >= 0.6:
            bonus += 0.5
    if len(norm(artist).replace(" ", "")) < len(norm(title).replace(" ", "")):
        bonus += 0.2
    return bonus


def find_best_item(artist, title, album, duration):
    """Try every plausible reading of the track and keep the best match."""
    channel = clean_artist(artist)
    candidates = lyrics_candidates(artist, title)
    search_cache = {}
    best, best_total = None, 0.0
    for idx, (cand_artist, cand_title) in enumerate(candidates[:8]):
        item, score = find_lrclib_item(cand_artist, cand_title, album, duration, search_cache)
        if not item:
            continue
        total = score + reading_bonus(channel, cand_artist, cand_title)
        if total > best_total:
            best, best_total = item, total
        # Cannot do much better than a synced, exact, duration-matched hit
        # whose artist is the channel itself.
        if idx == 0 and score >= 11.0 and not is_generic_artist(channel) and reading_bonus(channel, cand_artist, cand_title) >= 0.5:
            break
    return best, candidates


def lyrics_ovh(artist, title):
    if not artist or not title:
        return None
    url = f"https://api.lyrics.ovh/v1/{urllib.parse.quote(artist)}/{urllib.parse.quote(title)}"
    status, data = http_json(url)
    if status == 200 and data and (data.get("lyrics") or "").strip():
        return data["lyrics"].strip()
    return None


def shape_lyrics(item, provider="LRCLIB"):
    if not item:
        return None
    synced = item.get("syncedLyrics") or None
    plain = item.get("plainLyrics") or strip_lrc(synced)
    if not synced and not plain:
        return None
    return {
        "found": True,
        "id": item.get("id"),
        "track": item.get("trackName") or "",
        "artist": item.get("artistName") or "",
        "album": item.get("albumName") or "",
        "duration": item.get("duration"),
        "synced": synced,
        "plain": plain,
        "instrumental": bool(item.get("instrumental")),
        "provider": provider,
    }


def handle_lyrics(query):
    track_id = query.get("id")
    artist = (query.get("artist") or "").strip()
    title = (query.get("title") or "").strip()
    album = (query.get("album") or "").strip()
    duration = query.get("duration")

    if track_id:
        key = "id:" + str(track_id)
        hit = cache_get(key)
        if hit is not None:
            return hit
        result = shape_lyrics(lrclib_get_by_id(track_id)) or {"found": False}
        cache_set(key, result)
        return result

    if not title:
        return {"found": False, "error": "missing-title"}

    try:
        duration_num = float(duration) if duration else 0
    except Exception:
        duration_num = 0
    key = "|".join(["lr10", norm(artist), norm(title), norm(album), str(round(duration_num))])
    hit = cache_get(key)
    if hit is not None:
        return hit

    item, candidates = find_best_item(artist, title, album, duration_num)

    result = shape_lyrics(item)
    if not result:
        fb_artist, fb_title = candidates[0]
        fallback = lyrics_ovh(primary_artist(fb_artist) or fb_artist, clean_query_title(fb_title) or fb_title)
        if fallback:
            result = {
                "found": True,
                "id": None,
                "track": title,
                "artist": artist,
                "album": album,
                "duration": duration_num or None,
                "synced": None,
                "plain": fallback,
                "instrumental": False,
                "provider": "lyrics.ovh",
            }
    if not result:
        result = {"found": False}
    cache_set(key, result)
    return result


def handle_search(query):
    q = (query.get("q") or "").strip()
    if not q:
        return {"results": []}
    items = lrclib_search(q)[:15]
    return {
        "results": [
            {
                "id": i.get("id"),
                "track": i.get("trackName") or "",
                "artist": i.get("artistName") or "",
                "album": i.get("albumName") or "",
                "duration": i.get("duration"),
                "synced": bool(i.get("syncedLyrics")),
                "instrumental": bool(i.get("instrumental")),
            }
            for i in items
        ]
    }


# --------------------------------------------------------------------------
# Audio recognition (microphone -> AudD)
# --------------------------------------------------------------------------

def recognize_audio(audio, content_type):
    token = load_config()["audd"]["apiToken"]
    if not token:
        return {"ok": False, "error": "not-configured"}

    ctype = (content_type or "audio/wav").split(";")[0].strip() or "audio/wav"
    ext = {
        "audio/wav": "wav",
        "audio/x-wav": "wav",
        "audio/wave": "wav",
        "audio/webm": "webm",
        "audio/ogg": "ogg",
        "audio/mp4": "m4a",
        "audio/mpeg": "mp3",
    }.get(ctype, "wav")

    boundary = "----loi" + secrets.token_hex(10)

    def field(name, value):
        return (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        ).encode()

    body = b"".join([
        field("api_token", token),
        field("return", "spotify"),
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip.{ext}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode(),
        audio,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])

    status, data = http_json(
        "https://api.audd.io/",
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        body=body,
        timeout=30,
    )
    if status != 200 or not data:
        return {"ok": False, "error": "network", "message": "Không gọi được dịch vụ nhận diện."}
    if data.get("status") != "success":
        err = data.get("error") or {}
        return {"ok": False, "error": "provider", "message": err.get("error_message") or "Dịch vụ nhận diện báo lỗi."}

    result = data.get("result")
    if not result:
        return {"ok": True, "match": None}

    spotify = result.get("spotify") or {}
    images = (spotify.get("album") or {}).get("images") or []
    return {
        "ok": True,
        "match": {
            "title": result.get("title") or "",
            "artist": result.get("artist") or "",
            "album": result.get("album") or "",
            "art": images[0].get("url") if images else None,
        },
    }


# --------------------------------------------------------------------------
# Spotify OAuth
# --------------------------------------------------------------------------

_oauth_states = {}


def pkce_pair():
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def spotify_authorize_url(port):
    cfg = load_config()["spotify"]
    state = secrets.token_urlsafe(16)
    verifier, challenge = pkce_pair()
    _oauth_states[state] = {"at": time.time(), "verifier": verifier}
    for s in [k for k, v in _oauth_states.items() if time.time() - v["at"] > 600]:
        _oauth_states.pop(s, None)
    params = urllib.parse.urlencode({
        "client_id": cfg["clientId"],
        "response_type": "code",
        "redirect_uri": spotify_redirect_uri(port),
        "scope": "user-read-currently-playing user-read-playback-state",
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
    })
    return "https://accounts.spotify.com/authorize?" + params


def spotify_exchange_code(code, port, verifier=""):
    cfg = load_config()["spotify"]
    params = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": spotify_redirect_uri(port),
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if cfg["clientSecret"]:
        basic = base64.b64encode(f"{cfg['clientId']}:{cfg['clientSecret']}".encode()).decode()
        headers["Authorization"] = f"Basic {basic}"
    else:
        params["client_id"] = cfg["clientId"]
        params["code_verifier"] = verifier
    status, data = http_json(
        "https://accounts.spotify.com/api/token",
        method="POST",
        headers=headers,
        body=urllib.parse.urlencode(params).encode(),
    )
    if status != 200 or not data or not data.get("refresh_token"):
        return False
    write_spotify_auth({
        "refresh_token": data["refresh_token"],
        "access_token": data.get("access_token"),
        "expires_at": time.time() + int(data.get("expires_in") or 3600),
    })
    with _now_lock:
        _now_cache.pop("spotify", None)
    return True


# --------------------------------------------------------------------------
# HTTP server
# --------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "Loi/1.0"
    protocol_version = "HTTP/1.1"
    port = DEFAULT_PORT

    # -- helpers -----------------------------------------------------------

    def is_loopback(self):
        try:
            return self.client_address[0] in ("127.0.0.1", "::1")
        except Exception:
            return False

    def read_json_body(self, limit=65536):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > limit:
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return None

    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def serve_static(self, pathname):
        if pathname == "/":
            pathname = "/index.html"
        rel = urllib.parse.unquote(pathname).lstrip("/")
        file = (PUBLIC / rel).resolve()
        try:
            file.relative_to(PUBLIC.resolve())
        except ValueError:
            return self.send_json({"error": "not found"}, 404)
        if not file.is_file():
            return self.send_json({"error": "not found"}, 404)
        body = file.read_bytes()
        mime = mimetypes.guess_type(str(file))[0] or "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    # -- routing -----------------------------------------------------------

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items()}
        try:
            if path == "/api/now":
                return self.send_json(handle_now(query, self.port))
            if path == "/api/lyrics":
                return self.send_json(handle_lyrics(query))
            if path == "/api/search":
                return self.send_json(handle_search(query))
            if path == "/api/status":
                return self.send_json(sources_status(self.port))
            if path == "/api/config":
                if not self.is_loopback():
                    return self.send_json({"error": "Chỉ chỉnh được cài đặt từ chính máy này."}, 403)
                return self.send_json(handle_get_config(self.port))
            if path == "/auth/spotify":
                cfg = load_config()["spotify"]
                if not cfg["clientId"]:
                    return self.redirect("/?spotify=no-setup")
                return self.redirect(spotify_authorize_url(self.port))
            if path == "/auth/spotify/callback":
                if query.get("error"):
                    return self.redirect("/?spotify=denied")
                state = query.get("state") or ""
                code = query.get("code") or ""
                entry = _oauth_states.get(state)
                if not code or not entry:
                    return self.redirect("/?spotify=error")
                _oauth_states.pop(state, None)
                ok = spotify_exchange_code(code, self.port, entry.get("verifier", ""))
                return self.redirect("/?spotify=connected" if ok else "/?spotify=error")
            if path == "/auth/spotify/logout":
                try:
                    SPOTIFY_AUTH_FILE.unlink()
                except Exception:
                    pass
                with _now_lock:
                    _now_cache.pop("spotify", None)
                return self.redirect("/?spotify=disconnected")
            if path.startswith("/api/"):
                return self.send_json({"error": "not found"}, 404)
            return self.serve_static(path)
        except Exception as exc:  # keep the server alive on any bug
            try:
                self.send_json({"error": str(exc)}, 500)
            except Exception:
                pass

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/api/recognize":
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                if length <= 0:
                    return self.send_json({"ok": False, "error": "empty"}, 400)
                if length > 12_000_000:
                    return self.send_json({"ok": False, "error": "too-large"}, 413)
                audio = self.rfile.read(length)
                return self.send_json(recognize_audio(audio, self.headers.get("Content-Type")))
            if parsed.path == "/api/config":
                if not self.is_loopback():
                    return self.send_json({"ok": False, "error": "Chỉ chỉnh được cài đặt từ chính máy này."}, 403)
                payload = self.read_json_body()
                if payload is None:
                    return self.send_json({"ok": False, "error": "Dữ liệu không hợp lệ."}, 400)
                result = handle_save_config(payload, self.port)
                return self.send_json(result, 200 if result.get("ok") else 400)
            return self.send_json({"error": "not found"}, 404)
        except Exception as exc:
            try:
                self.send_json({"ok": False, "error": "server", "message": str(exc)}, 500)
            except Exception:
                pass

    def log_message(self, fmt, *args):
        if os.environ.get("LOI_DEBUG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        # browsers abort keep-alive sockets all the time; that is not an error
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def find_app_browser():
    """Edge/Chrome can host the app in a clean window without tabs or address bar."""
    if os.name != "nt":
        return None
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def open_app_window(url):
    if os.environ.get("LOI_NO_OPEN") == "1":
        return
    browser = find_app_browser()
    if browser:
        try:
            subprocess.Popen(
                [browser, f"--app={url}", "--window-size=1320,900", "--no-first-run"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
            )
            return
        except Exception as exc:
            log(f"app window failed: {exc}")
    try:
        webbrowser.open(url)
    except Exception as exc:
        log(f"browser open failed: {exc}")


def existing_instance_url():
    """URL of an already running Lời on the default port (single-instance)."""
    url = f"http://{HOST}:{DEFAULT_PORT}"
    try:
        req = urllib.request.Request(url + "/api/status", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=0.8) as res:
            data = json.loads(res.read().decode("utf-8"))
        if isinstance(data, dict) and "local" in data and "spotifyConfigured" in data:
            return url
    except Exception:
        pass
    return None


def main():
    if FROZEN and os.environ.get("LOI_NO_OPEN") != "1":
        running = existing_instance_url()
        if running:
            open_app_window(running)
            return

    port = DEFAULT_PORT
    httpd = None
    for candidate in range(port, port + 20):
        try:
            httpd = Server((HOST, candidate), Handler)
            port = candidate
            break
        except OSError:
            continue
    if not httpd:
        log("Không mở được cổng. Thử đặt biến môi trường PORT khác.")
        sys.exit(1)

    Handler.port = port
    display_host = "127.0.0.1" if HOST in ("0.0.0.0", "::") else HOST
    url = f"http://{display_host}:{port}"
    log(f"Lời đang chạy tại {url}")
    if FROZEN:
        threading.Timer(0.7, lambda: open_app_window(url)).start()
    elif os.environ.get("OPEN_BROWSER") == "1":
        threading.Timer(0.6, lambda: open_app_window(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("Đã dừng.")


if __name__ == "__main__":
    main()
