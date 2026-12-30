#!/usr/bin/env python3
"""Lời bài hát - biết bài đang nghe, hiện lời ngay.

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
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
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
RECORD_SCRIPT = RES_ROOT / "scripts" / "record-loopback.ps1"
USER_AGENT = "loi/1.0 (local now-playing lyrics app)"
APP_VERSION = "1.9.1"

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
    netease = cfg.get("netease") or {}
    env_netease = (os.environ.get("NETEASE_ENABLED") or "").strip().lower() in ("1", "true", "yes", "on")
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
        "netease": {
            "enabled": bool(env_netease or netease.get("enabled")),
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


def app_slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


# Some web players (e.g. NhacCuaTui) do not publish song metadata to Windows:
# the media session only carries the site's generic page title. Detect those so
# the app can say "unidentified" and offer one-tap microphone recognition
# instead of searching lyrics for a homepage slogan.
PLACEHOLDER_HINT_RE = re.compile(
    r"(?i)(nghe nhạc|nghe nhac|tải nhạc|tai nhac|nhạc mới|nhac moi|nhạc hot|nhac hot|hot nhất|hot nhat|trực tuyến|online|"
    r"miễn phí|mien phi|chất lượng cao|chat luong cao|free|listen|stream|download|trang chủ|new tab|microsoft edge|google chrome|"
    # social / video feeds (TikTok, Facebook, Instagram, X...) that play music
    # inside videos but only publish the site's own tagline to Windows
    r"make your day|what'?s happening|happening now|log ?in|sign ?up|đăng nhập|đăng ký|watch|explore|for you|reels|"
    r"bảng feed|news feed|mạng xã hội|social network)"
)
# Each entry: (display name, brand(a), brand(b)). brand(a) is the strict,
# start-anchored brand used to recognise "TikTok - Make Your Day"-style page
# titles; brand(b) also catches brand mentions anywhere in a tagline.
PLACEHOLDER_SITE_NAMES = [
    ("NhacCuaTui", re.compile(r"(?i)nhaccuatui|nhạc của tui|nhac cua tui"), re.compile(r"(?i)nhaccuatui|nhạc của tui|nhac cua tui")),
    ("Zing MP3", re.compile(r"(?i)zing\s*mp3|zingmp3"), re.compile(r"(?i)zing\s*mp3|zingmp3")),
    ("SoundCloud", re.compile(r"(?i)^soundcloud\b"), re.compile(r"(?i)soundcloud")),
    ("YouTube", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?youtube\b"), re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?youtube\b")),
    ("Spotify", re.compile(r"(?i)^spotify\b"), re.compile(r"(?i)^spotify\b")),
    ("TikTok", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?tiktok\b"), re.compile(r"(?i)tiktok")),
    ("Facebook", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?facebook\b"), re.compile(r"(?i)facebook")),
    ("Instagram", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?instagram\b"), re.compile(r"(?i)instagram")),
    ("Threads", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?threads\b"), re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?threads\b")),
    ("X", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?(?:x\.com|twitter)\b"), re.compile(r"(?i)what'?s happening|\bx\.com\b|\btwitter\b")),
    ("Twitch", re.compile(r"(?i)^(?:\(\d+\+?\)\s*)?twitch\b"), re.compile(r"(?i)twitch")),
    ("Netflix", re.compile(r"(?i)^netflix\b"), re.compile(r"(?i)netflix")),
    ("Dailymotion", re.compile(r"(?i)^dailymotion\b"), re.compile(r"(?i)dailymotion")),
    ("Bilibili", re.compile(r"(?i)^bilibili\b|^哔哩哔哩"), re.compile(r"(?i)bilibili|哔哩哔哩")),
    ("Douyin", re.compile(r"(?i)^douyin\b|^抖音"), re.compile(r"(?i)douyin|抖音")),
    ("Vimeo", re.compile(r"(?i)^vimeo\b"), re.compile(r"(?i)vimeo")),
    ("Trình duyệt", re.compile(r"(?i)microsoft edge|google chrome|new tab|trang chủ"), re.compile(r"(?i)microsoft edge|google chrome|new tab|trang chủ")),
]
# Short-video / social feeds put all sorts of text in the tab title
# ("Find 'supercar remix' on TikTok | TikTok", "TikTok - Make Your Day",
# "Reels | Facebook"...). When such a brand appears and no artist is given,
# it is a feed page, not a song. Music sites above keep the stricter rule.
SOCIAL_FEED_SITES = {"TikTok", "Facebook", "Instagram", "X", "Twitch", "Netflix", "Dailymotion", "Bilibili", "Douyin", "Vimeo"}


def placeholder_site(title, artist=""):
    """Site name when a media session only exposes a generic page title.

    Only the known site brands + a homepage-style tagline (or a brand-only
    title with no artist) count, so real songs like "Radio" are never flagged.
    """
    t = (title or "").strip()
    if not t or (artist or "").strip():
        return None
    words = len(norm(t).split())
    for name, strict_rx, brand_rx in PLACEHOLDER_SITE_NAMES:
        if not brand_rx.search(t):
            continue
        # "TikTok - Make Your Day" / "Facebook" / "X. It's what's happening":
        # starts with the brand itself and has no artist -> the page title.
        if strict_rx.match(t) and words <= 4:
            return name
        if PLACEHOLDER_HINT_RE.search(t) or words <= 3 or len(t) > 45:
            return name
        if name in SOCIAL_FEED_SITES and words <= 10:
            return name
        return None
    return None


def get_local_sessions():
    """Every media session on this PC: YouTube in a browser, Spotify app, VLC..."""
    if os.name != "nt":
        return []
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
        return []
    raw = data.get("sessions") or []
    if isinstance(raw, dict):
        raw = [raw]

    out, used = [], {}
    now = time.time()
    for item in raw:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        app = prettify_app(item.get("app"))
        base = app_slug(app) or "app"
        n = used.get(base, 0)
        used[base] = n + 1
        slug = base if n == 0 else f"{base}-{n + 1}"
        playing = bool(item.get("playing"))
        position = float(item.get("position") or 0)
        if playing:
            stamp = parse_dotnet_time(item.get("lastUpdated"))
            if stamp:
                position += now - stamp.timestamp()
        position = max(0.0, position)
        duration = float(item.get("duration") or 0)
        artist = (item.get("artist") or "").strip()
        site = placeholder_site(title, artist)
        session = {
            "source": "local",
            "title": title,
            "artist": artist,
            "album": (item.get("album") or "").strip(),
            "art": item.get("art") or None,
            "isPlaying": playing,
            "position": position if duration > 0 else None,
            "duration": duration if duration > 0 else None,
            "app": app,
            "device": "",
            # selection metadata (used by the multi-source picker)
            "key": "local:" + slug,
            "kinds": ["local"],
            "label": f"Máy này · {app}",
            "playing": playing,
            "current": bool(item.get("isCurrent")),
            "order": len(out),
            "appSlug": base,
        }
        if site:
            session["unidentified"] = True
            session["site"] = site
            session["art"] = None
        out.append(session)

    # Several tabs of the same browser look alike: number them so the picker is clear.
    counts = {}
    for c in out:
        counts[c["label"]] = counts.get(c["label"], 0) + 1
    seen = {}
    for c in out:
        label = c["label"]
        if counts.get(label, 0) > 1:
            seen[label] = seen.get(label, 0) + 1
            c["label"] = f"{label} ({seen[label]})"
    return out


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
        "version": APP_VERSION,
        "spotifyConfigured": spotify_creds,
        "spotifyConnected": bool(spotify_creds and auth and auth.get("refresh_token")),
        "lastfmConfigured": bool(cfg["lastfm"]["apiKey"] and cfg["lastfm"]["username"]),
        "auddConfigured": bool(cfg["audd"]["apiToken"]),
        "neteaseEnabled": bool(cfg["netease"]["enabled"]),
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
            "netease": dict(cfg["netease"]),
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
    netease_in = payload.get("netease") if isinstance(payload.get("netease"), dict) else None
    if netease_in is not None and "enabled" in netease_in:
        netease_enabled = bool(netease_in.get("enabled"))
    else:
        netease_enabled = bool(old["netease"]["enabled"])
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
        "netease": {
            "enabled": netease_enabled,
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


# --------------------------------------------------------------------------
# Now playing: several sources at once
# --------------------------------------------------------------------------
# Candidates come from every Windows media session (Edge/YouTube, Spotify app,
# VLC...), the Spotify Web API and Last.fm. The listener can prefer one source;
# while it is playing it wins, and when it stops the app falls back to whichever
# source is actually playing.

def make_candidate(track, key, kinds, label, order=50):
    if not track:
        return None
    c = dict(track)
    c["key"] = key
    c["kinds"] = list(kinds)
    c["label"] = label
    c["playing"] = bool(track.get("isPlaying"))
    c["current"] = bool(track.get("current", False))
    c["order"] = order
    return c


def same_song(a, b):
    ta, tb = norm(a.get("title")), norm(b.get("title"))
    if not ta or ta != tb:
        return False
    aa, ab = norm(a.get("artist")), norm(b.get("artist"))
    if not aa or not ab:
        return True
    return aa == ab or artist_sim(aa, ab) >= 0.6


def collect_candidates():
    """Every source that has something to show, as selectable candidates."""
    candidates = list(cached_now("local_sessions", 1.5, get_local_sessions) or [])

    spotify = cached_now("spotify", 3, get_spotify_now_playing)
    if spotify and spotify.get("title"):
        label = "Spotify" + (f" · {spotify['device']}" if spotify.get("device") else "")
        spot = make_candidate(spotify, "spotify", ["spotify"], label)
        # The Spotify desktop app also exposes a Windows media session for the
        # same song: merge both so it is listed once and "prefer Spotify" matches.
        merged = False
        for c in candidates:
            if "local" in c["kinds"] and c.get("appSlug") == "spotify" and same_song(c, spot):
                if "spotify" not in c["kinds"]:
                    c["kinds"].append("spotify")
                if spot["playing"] and not c["playing"]:
                    c["playing"] = True
                    c["isPlaying"] = True
                    c["position"] = spot.get("position")
                    c["duration"] = spot.get("duration") or c.get("duration")
                    c["current"] = False
                merged = True
                break
        if not merged:
            candidates.append(spot)

    lastfm = cached_now("lastfm", 10, get_lastfm_now_playing)
    if lastfm and lastfm.get("title"):
        if not any(same_song(c, lastfm) for c in candidates):
            candidates.append(make_candidate(lastfm, "lastfm", ["lastfm"], "Last.fm", 60))
    return candidates


def preference_matches(candidate, prefer):
    return prefer in candidate.get("kinds", []) or prefer == candidate.get("key")


def _candidate_rank(c):
    kinds = c.get("kinds", [])
    if "local" in kinds:
        if c.get("unidentified"):
            # playable, but Windows gave us no song name: use it only when
            # nothing identifiable is playing
            return (4, c.get("order", 9))
        return (0 if c.get("current") else 1, c.get("order", 9))
    if "spotify" in kinds:
        return (2, 0)
    return (3, 0)


def choose_candidate(candidates, prefer="auto"):
    """Pick the track to show, and say why.

    * The preferred source wins while it is actually playing.
    * If the preferred source stops (paused, closed, empty), fall back to the
      source that IS playing right now.
    * Nothing playing at all: show the preferred / paused track.
    """
    if not candidates:
        return None, "none"
    ordered = sorted(candidates, key=_candidate_rank)
    playing = [c for c in ordered if c.get("playing")]
    if prefer and prefer != "auto":
        mine = [c for c in ordered if preference_matches(c, prefer)]
        mine_playing = [c for c in mine if c.get("playing")]
        if mine_playing:
            return mine_playing[0], "preferred"
        if playing:
            return playing[0], "fallback"
        if mine:
            return mine[0], "paused"
        return ordered[0], "paused"
    if playing:
        return playing[0], "auto"
    return ordered[0], "paused"


def public_available(candidates):
    return [
        {
            "key": c["key"],
            "kinds": c["kinds"],
            "label": c["label"],
            "playing": bool(c.get("playing")),
            "title": c.get("title") or "",
            "artist": c.get("artist") or "",
            "device": c.get("device") or "",
            "app": c.get("app") or "",
            "unidentified": bool(c.get("unidentified")),
            "site": c.get("site") or "",
        }
        for c in candidates
    ]


def handle_now(query, port):
    prefer = (query.get("source") or "auto").strip()[:40] or "auto"
    candidates = collect_candidates()
    chosen, reason = choose_candidate(candidates, prefer)
    track = None
    if chosen:
        track = {k: v for k, v in chosen.items() if k not in ("current", "order")}
    return {
        "track": track,
        "chosen": (
            {"key": chosen["key"], "label": chosen["label"], "reason": reason, "playing": bool(chosen.get("playing"))}
            if chosen else None
        ),
        "preferred": prefer,
        "available": public_available(candidates),
        "sources": sources_status(port),
    }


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
    return lrclib_search_params({"q": q})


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


def artist_text_sim(a, b):
    """Character-level closeness for alias / typo tolerance.

    Mirrors ``artistNameSim`` in ``android/web/android.js``: compact normalized
    names that are identical or contain one another (>=3 chars) are close,
    otherwise the normalized Levenshtein ratio is returned.
    """
    ca = norm(a).replace(" ", "")
    cb = norm(b).replace(" ", "")
    if not ca or not cb:
        return 0.0
    if ca == cb:
        return 1.0
    if min(len(ca), len(cb)) >= 3 and (ca in cb or cb in ca):
        return 0.9
    prev = list(range(len(cb) + 1))
    for i, x in enumerate(ca, 1):
        cur = [i]
        for j, y in enumerate(cb, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return 1.0 - prev[-1] / max(len(ca), len(cb))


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


def _title_match_info(item_title, item_artist, title, artist):
    """Best title-variant comparison plus token-set extras for that pair.

    ``extraItem`` counts words on the LRCLIB title that are absent from the
    query title; ``extraQuery`` is the reverse. That distinction matters: a
    candidate with extra meaningful words ("Có cơn đau quên đặt tên" for
    "Quên đặt tên") is usually another song, while a longer noisy query that
    contains a shorter LRCLIB title is fine.
    """
    it_variants = title_variants(item_title, item_artist)
    nt_variants = title_variants(title, artist)
    if not it_variants or not nt_variants:
        return None
    best = None
    for it in it_variants:
        for nt in nt_variants:
            j, c = set_similarity(it, nt)
            e = it == nt
            key = (1 if e else 0, round(j, 6), round(c, 6))
            if best is None or key > best[0]:
                best = (key, e, j, c, len(set(it) - set(nt)), len(set(nt) - set(it)))
    _, exact, jacc, contain, extra_it, extra_nt = best
    return {
        "itVariants": it_variants, "ntVariants": nt_variants,
        "exact": exact, "jacc": jacc, "contain": contain,
        "extraItem": extra_it, "extraQuery": extra_nt,
    }


def _title_acceptable(info, artist_match, strict=False):
    """Whether a compared title is safe to treat as the same song."""
    if not info:
        return False
    if info["exact"]:
        return True
    jacc, contain = info["jacc"], info["contain"]
    extra_it, extra_nt = info["extraItem"], info["extraQuery"]
    if strict:
        if jacc < 0.9:
            return False
        # a longer LRCLIB title with 2+ extra meaningful words is another song
        if extra_nt == 0 and extra_it >= 2 and jacc < 0.95:
            return False
        return True
    if artist_match:
        if extra_nt == 0 and extra_it >= 2 and jacc < 0.78:
            return False
        if jacc >= 0.45:
            return True
        if contain >= 0.85 and extra_it == 0:
            return True
        return False
    if extra_nt == 0 and extra_it >= 2 and jacc < 0.78:
        return False
    return jacc >= 0.55 or (contain >= 0.9 and min(len(v) for v in info["itVariants"]) >= 2)


# ---- Lyric-version trust -------------------------------------------------
# LRCLIB often holds many user-submitted entries for the same song: official
# studio lyrics, live sessions, remixes, plus partial / badly synced uploads.
# The old picker treated them all alike and kept whichever entry LRCLIB's
# search happened to return first, so a truncated LRC could shadow a complete
# one. Trust is now judged from the entry itself (coverage of its declared
# duration, long gaps between lines, line density, synced/plain agreement,
# variant tags) and from how well it fits the playing track.

LRC_STAMP_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")

VARIANT_LIVE_RE = re.compile(
    r"(?i)\b(live|concert|unplugged|in\s+concert|on\s+stage|live\s+at|live\s+from|"
    r"live\s+session|studio\s+live\s+session|en\s+vivo|ao\s+vivo)\b")
VARIANT_REMIX_RE = re.compile(
    r"(?i)\b(remix|rmx|mashup|bootleg|vinahouse|nonstop|lofi|lo-fi|sped\s*up|speed(?:\s*up)?|"
    r"nightcore|slowed|extended\s+mix|club\s+mix)\b")
VARIANT_COVER_RE = re.compile(
    r"(?i)\b(cover|karaoke|parody|instrumental|piano\s+version|music\s+box|lullaby)\b")
VARIANT_ACOUSTIC_RE = re.compile(r"(?i)\b(acoustic)\b")
JUNK_ALBUM_RE = re.compile(
    r"(?i)\b(radio|playlist|videos?|chill|đề xuất|de xuat|tuyển tập|tuyen tap|compilation|"
    r"collection|top\s*\d*|hits?|nonstop|mix|lofi|lo-fi)\b")


def _lrc_stamp_time(m):
    frac = int((m.group(3) or "0").ljust(3, "0")[:3]) / 1000.0
    return int(m.group(1)) * 60 + int(m.group(2)) + frac


def parse_lrc_lines(text):
    """[(seconds, text)] for non-empty timestamped lines (first stamp per line)."""
    out = []
    for raw in (text or "").splitlines():
        stamps = list(LRC_STAMP_RE.finditer(raw))
        if not stamps:
            continue
        body = LRC_STAMP_RE.sub("", raw).strip()
        if not body:
            continue
        out.append((_lrc_stamp_time(stamps[0]), body))
    return out


def variant_tags(item):
    """Edition tags (live / remix / cover / acoustic) found on an entry."""
    text = " ".join(str((item or {}).get(k) or "") for k in ("trackName", "albumName"))
    tags = set()
    if VARIANT_LIVE_RE.search(text):
        tags.add("live")
    if VARIANT_REMIX_RE.search(text):
        tags.add("remix")
    if VARIANT_COVER_RE.search(text):
        tags.add("cover")
    if VARIANT_ACOUSTIC_RE.search(text):
        tags.add("acoustic")
    return tags


def lyric_quality(item, fallback_duration=0):
    """Trust score (0..~6.5) of one entry's lyrics, plus displayable metrics.

    Penalises lyrics that stop long before the track ends, long internal gaps
    (missing verses / broken sync), suspiciously low line density and synced
    lyrics much shorter than the plain text. All of this is computed from the
    entry itself, so the result does not depend on LRCLIB's result order.
    """
    item = item or {}
    synced = item.get("syncedLyrics") or ""
    declared = float(item.get("duration") or 0)
    ref_dur = declared or float(fallback_duration or 0)
    entries = parse_lrc_lines(synced)
    tags = variant_tags(item)
    n = len(entries)
    if not n:
        body = norm(item.get("plainLyrics") or "")
        return {
            "score": 0.0, "hasSynced": False, "lines": 0, "unique": 0,
            "coverage": None, "first": None, "last": None, "maxGap": None,
            "longGaps": 0, "density": None, "declared": declared or None,
            "variant": tags, "plainChars": len(body),
        }
    times = [t for t, _ in entries]
    texts = [b for _, b in entries]
    first, last = times[0], times[-1]
    gaps = [b - a for a, b in zip(times, times[1:])]
    soft_thr = max(12.0, 0.045 * ref_dur) if ref_dur else 12.0
    hard_thr = max(20.0, 0.075 * ref_dur) if ref_dur else 20.0
    long_gaps = sum(1 for g in gaps if g > soft_thr)
    hard_gaps = sum(1 for g in gaps if g > hard_thr)
    max_gap = max(gaps) if gaps else 0.0

    score = 0.0
    coverage = None
    trailing = None
    if ref_dur > 0:
        coverage = last / ref_dur
        # full song: coverage >= 0.9 -> 3.0; ~0.5 -> 0
        score += 3.0 * max(0.0, min(1.0, (coverage - 0.5) / 0.4))
        trailing = ref_dur - last
        if trailing > max(45.0, 0.2 * ref_dur):
            score -= 0.5
    else:
        score += 1.5
    # internal gaps: a normal song has < 12s between lines; breaks around a
    # verse change can be ~15-19s, missing chunks are >= 20s.
    score += max(0.0, 1.8 - 0.35 * long_gaps - 0.55 * hard_gaps)
    density = None
    if ref_dur > 0:
        density = n / (ref_dur / 60.0)
        score += 1.4 * max(0.0, min(1.0, (density - 4.0) / 8.0))
    else:
        score += 0.7
    # synced text should hold roughly the same lyrics as the plain text
    plain = item.get("plainLyrics") or ""
    if plain and synced:
        stoks = len(norm(" ".join(texts)).split())
        ptoks = len(norm(plain).split())
        if ptoks > 12 and stoks > 0 and ptoks > stoks * 1.3 + 8:
            score -= 0.6
    return {
        "score": round(max(0.0, score), 3),
        "hasSynced": True,
        "lines": n,
        "unique": len({norm(t) for t in texts}),
        "coverage": round(coverage, 3) if coverage is not None else None,
        "first": round(first, 2),
        "last": round(last, 2),
        "maxGap": round(max_gap, 1),
        "longGaps": long_gaps,
        "density": round(density, 2) if density is not None else None,
        "declared": declared or None,
        "trailing": round(trailing, 1) if trailing is not None else None,
        "variant": tags,
    }


def is_low_trust_quality(q):
    """True when a selected lyrics entry looks visibly incomplete / mis-synced."""
    if not q or not q.get("hasSynced"):
        return False
    cov = q.get("coverage")
    score = q.get("score", 0.0)
    if cov is not None and cov < 0.62:
        return True
    # Long instrumental breaks are legitimate in slow songs; only warn when
    # they come together with a low trust score and lyrics ending early.
    if cov is not None and cov < 0.78 and (q.get("longGaps") or 0) >= 2 and score < 2.6:
        return True
    return False


def public_quality(q):
    """Compact quality block sent to the UI (stored in the lyrics cache)."""
    if not q:
        return None
    return {
        "lines": q.get("lines", 0),
        "coverage": q.get("coverage"),
        "longGaps": q.get("longGaps", 0),
        "maxGap": q.get("maxGap"),
        "variant": sorted(q.get("variant") or []),
        "low": is_low_trust_quality(q),
    }


def score_item(item, artist, title, duration):
    """Plausibility score of one LRCLIB entry for (artist, title, duration).

    Returns None when the entry is clearly a different song. A synced-lyrics
    entry with a similar duration is not enough: without a title (or artist)
    similarity we would happily show lyrics of a totally different song,
    which is worse than showing nothing.
    """
    info = _title_match_info(item.get("trackName"), item.get("artistName"), title, artist)
    if not info:
        return None
    exact, jacc = info["exact"], info["jacc"]
    a_sim = artist_sim(norm(artist), norm(item.get("artistName")))
    artist_match = bool(norm(artist)) and a_sim >= 0.6

    if not _title_acceptable(info, artist_match, strict=False):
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


def _meaningful_token_count(text):
    """Distinctive title words (ignoring length-1/noise words and decorations)."""
    n = 0
    for tok in norm(text).split():
        if len(tok) > 1 and not tok.isdigit() and tok not in GENERIC_TITLE_WORDS:
            n += 1
    return n


def artist_state(artist, item):
    """'match' / 'mismatch' / 'unknown' for the queried artist vs the entry."""
    a_query = norm(artist)
    if not a_query:
        return "unknown", 0.0
    a_sim = artist_sim(a_query, norm(item.get("artistName")))
    return ("match" if a_sim >= 0.6 else "mismatch"), a_sim


def verify_match(item, artist, title, duration, allow_remote_artist=False):
    """Automatic confirmation: are these lyrics really for this track?

    Returns (confidence, extra_metadata) when confirmed, None otherwise.

      artist agrees     -> accept when the title matches reasonably well
                           ("high" when the title is (near) exact).
      artist unknown    -> accept only if title is (near) exact + synced
                           lyrics + duration within ~2.5% (5s min).
      artist mismatches -> accept only if title is (near) exact + synced
                           lyrics + duration within ~1.2% (3s min). Covers
                           alias / slightly misspelled artist names while
                           rejecting covers and unrelated songs with one title.
    """
    info = _title_match_info(item.get("trackName"), item.get("artistName"), title, artist)
    if not info:
        return None
    exact, jacc, contain = info["exact"], info["jacc"], info["contain"]

    state, _ = artist_state(artist, item)
    if state == "mismatch" and artist_text_sim(artist, item.get("artistName")) < 0.7 and not allow_remote_artist:
        # Same-title songs by unrelated artists are common ("Supercar" alone
        # has 20+ LRCLIB entries by different acts). A name mismatch is only
        # tolerated for typos / aliases — or when rank_candidates() has
        # confirmed this act dominates LRCLIB's results for the title.
        return None
    if state == "unknown" and _meaningful_token_count(title) < 2 and not allow_remote_artist:
        # With no artist at all, a one-word title ("Supercar", "Attention")
        # plus a similar duration is too ambiguous to pick between unrelated
        # artists' songs; only distinctive multi-word titles are safe.
        return None
    synced = bool(item.get("syncedLyrics"))
    instrumental = bool(item.get("instrumental"))
    item_dur = float(item.get("duration") or 0)
    has_dur = bool(duration and item_dur)
    diff = abs(item_dur - float(duration)) if has_dur else None

    if state == "match":
        if not _title_acceptable(info, True, strict=False):
            return None
        confidence = "high" if (exact or jacc >= 0.75 or contain >= 0.95) else "medium"
    else:
        if not _title_acceptable(info, False, strict=True):
            return None
        if not (synced or instrumental):
            return None
        if not has_dur:
            return None
        limit = max(3.0, 0.012 * float(duration)) if state == "mismatch" else max(5.0, 0.025 * float(duration))
        if diff > limit:
            return None
        confidence = "medium"
    return confidence, {
        "titleExact": exact,
        "titleJaccard": round(jacc, 2),
        "artist": state,
        "durationDiff": round(diff, 1) if diff is not None else None,
        "synced": synced,
    }


def _dominant_title_artist(results, title):
    """Normalized artist that clearly dominates strict title matches in results.

    LRCLIB results for a unique title mostly point at one act (e.g. 10 of 13
    entries for a Thai soundtrack song are by the same singer), while a heavily
    reused title ("Supercar") is split between many unrelated artists. Returns
    the dominant artist when one act holds a strict majority (>= 2 entries), or
    when there is exactly one strict-title result; otherwise "".
    """
    counts = {}
    total = 0
    for item in results or []:
        if not isinstance(item, dict):
            continue
        info = _title_match_info(item.get("trackName"), item.get("artistName"), title, "")
        if not info or not _title_acceptable(info, False, strict=True):
            continue
        a = norm(item.get("artistName"))
        if not a:
            continue
        counts[a] = counts.get(a, 0) + 1
        total += 1
    if not counts:
        return ""
    top = max(counts, key=lambda k: (counts[k], k))
    if total == 1 or (counts[top] >= 2 and counts[top] * 2 > total):
        return top
    return ""


def rank_candidates(results, artist, title, duration, album=""):
    """Every verified entry for one reading, sorted best-first.

    Ordering is deterministic (never depends on LRCLIB's result order):
      * base title / artist / synced / duration score (score_item)
      * + lyric trust score (coverage, gaps, density, plain/synced agreement)
      * - edition mismatch (studio entry for a live title, live session for a
        studio title, remix/cover extras)
      * - far-duration entries when a duration-matching entry exists
      * small bonuses for a clean canonical title and matching album
    """
    dur = float(duration or 0)
    query_tags = variant_tags({"trackName": title, "albumName": album})
    live_query = bool(query_tags & {"live"})
    tight_limit = max(10.0, 0.04 * dur) if live_query else max(4.0, 0.02 * dur)
    clean_t = norm(clean_query_title(title) or title)
    q_album = norm(album)

    dominant_artist = _dominant_title_artist(results, title)
    prelim = []
    for item in results or []:
        if not isinstance(item, dict):
            continue
        remote_ok = bool(dominant_artist) and norm(item.get("artistName")) == dominant_artist
        verdict = verify_match(item, artist, title, duration, allow_remote_artist=remote_ok)
        if not verdict:
            continue
        base = score_item(item, artist, title, duration)
        if base is None:
            continue
        q = lyric_quality(item, duration)
        item_dur = float(item.get("duration") or 0)
        dur_diff = abs(item_dur - dur) if (dur and item_dur) else None
        prelim.append((item, verdict, base, q, dur_diff))
    if not prelim:
        return []
    has_tight = dur > 0 and any(d is not None and d <= tight_limit for (_, _, _, _, d) in prelim)

    ranked = []
    for order, (item, verdict, base, q, dur_diff) in enumerate(prelim):
        total = base
        if verdict[0] == "high":
            total += 1.0
        total += min(2.5, q["score"] * 0.4)
        tags = q.get("variant") or set()
        extra = tags - query_tags
        missing = query_tags - tags
        if extra:
            total -= 3.0 if ("remix" in extra or "cover" in extra) else 2.5
        if missing:
            total -= 2.0
        if has_tight and dur_diff is not None and dur_diff > tight_limit:
            total -= 4.0
        clean_hit = 1 if (clean_t and norm(item.get("trackName")) == clean_t) else 0
        if clean_hit:
            total += 0.15
        album_raw = str(item.get("albumName") or "")
        a_it = norm(album_raw)
        if a_it and re.search(r"(?i)(https?://|www\.|\.(?:com|vn|net|org|info|io|me)\b)", album_raw):
            total -= 0.45  # scraped upload albums like "NhacCuaTui.com" / "phukienxehoi24h.vn"
        if a_it and JUNK_ALBUM_RE.search(album_raw):
            total -= 0.25  # playlists / radio rips used as album names
        if q_album and a_it:
            if a_it == q_album or a_it in q_album or q_album in a_it:
                total += 0.4
        ranked.append({
            "sort": (
                round(total, 4),
                round(q["score"], 4),
                -(dur_diff if dur_diff is not None else 99999.0),
                clean_hit,
                -len(norm(item.get("trackName") or "")),
                -len(a_it),
                a_it,
                str(item.get("id") or ""),
            ),
            "order": order,
            "total": total,
            "item": item,
            "confidence": verdict[0],
            "quality": q,
        })
    ranked.sort(key=lambda r: r["sort"], reverse=True)
    out = []
    for r in ranked:
        copy = dict(r["item"])
        copy["_confidence"] = r["confidence"]
        copy["_quality"] = r["quality"]
        copy["_rank"] = round(r["total"], 4)
        copy["_order"] = r["order"]
        out.append(copy)
    return out


def pick_best(results, artist, title, duration, album=""):
    ranked = rank_candidates(results, artist, title, duration, album)
    if not ranked:
        return None, 0.0
    best = ranked[0]
    return best, float(best.get("_rank") or 0.0)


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


def _channel_part_sim(channel, part):
    """Similarity between the channel and one title part used as artist.

    Substring matching is fine for short artist aliases, but a long title part
    that merely contains the channel name (``SPEED BY BBEATZ``) must not be
    mistaken for the artist label itself.
    """
    nc, np = norm(channel), norm(part)
    if not nc or not np:
        return 0.0
    if nc == np or nc.replace(" ", "") == np.replace(" ", ""):
        return 1.0
    if len(np.split()) > len(nc.split()) + 2:
        return 0.0
    return artist_sim(nc, np)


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
            sim = _channel_part_sim(channel, part)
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
        elif len(song_parts) >= 2:
            # Fan channels often repeat their own name in the title
            # ("Artist - Song | Lyrics | Fan Channel"). Keep the channel-anchored
            # readings first, then also try the other parts with each other.
            for i, p in enumerate(song_parts):
                for j, q in enumerate(song_parts):
                    if i != j:
                        add(p, q)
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
    best = dict(best)
    best["_confidence"] = item.get("_confidence") or "high"
    # keep the plain lyrics too when only the synced entry has them
    if not best.get("plainLyrics"):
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


def find_lrclib_item(artist, title, album, duration, search_cache=None, pool=None, reading=None):
    """Best LRCLIB entry for one (artist, title) reading, with its score.

    When ``pool`` is given, every verified candidate from the successful
    search is appended as ``(reading, ranked_item)`` so the caller can offer
    alternate lyric versions without extra network calls.
    """
    q_titles = query_title_variants(title)
    if not q_titles:
        return None, 0.0
    sc = search_cache if search_cache is not None else {}
    reading_key = reading or (artist, title)

    def search(params):
        key = tuple(sorted(params.items()))
        if key not in sc:
            sc[key] = lrclib_search_params(params)
        return sc[key]

    def consider(results):
        ranked = rank_candidates(results, artist, title, duration, album)
        if pool is not None and ranked:
            for r_item in ranked:
                pool.append((reading_key, r_item))
        if not ranked:
            return None, 0.0
        return ranked[0], float(ranked[0].get("_rank") or 0.0)

    best, best_score = None, 0.0
    pa = primary_artist(artist)
    if pa:
        for q_title in q_titles:
            item, score = consider(search({"track_name": q_title, "artist_name": pa}))
            if item and score > best_score:
                best, best_score = item, score
            if best:
                break
    if not best:
        for q_title in q_titles:
            item, score = consider(search({"track_name": q_title}))
            if item and score > best_score:
                best, best_score = item, score
    if not best and pa:
        # last resort: free-text search with cleaned tokens
        for q_title in q_titles:
            for q in (f"{pa} {q_title}",):
                key = ("q", q)
                if key not in sc:
                    sc[key] = lrclib_search(q)
                item, score = consider(sc[key])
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


def _reading_support(read_pool):
    """Number of distinct verified LRCLIB entries found for one reading."""
    keys = set()
    for entry in read_pool or ():
        it = entry[1] if isinstance(entry, tuple) and len(entry) == 2 else entry
        if not isinstance(it, dict):
            continue
        key = it.get("id")
        if key is None:
            key = (it.get("trackName"), it.get("artistName"), it.get("duration"))
        keys.add(key)
    return len(keys)


def find_best_item(artist, title, album, duration, pool=None):
    """Try every plausible reading of the track and keep the best match.

    ``pool`` (optional list) collects ``(reading, ranked_item)`` pairs from
    every reading, used to build the alternate-versions list.
    """
    channel = clean_artist(artist)
    candidates = lyrics_candidates(artist, title)
    search_cache = {}
    best, best_total = None, 0.0
    best_artist_n, best_title_n = "", ""
    best_support = 0
    for idx, (cand_artist, cand_title) in enumerate(candidates[:8]):
        read_pool = []
        item, score = find_lrclib_item(cand_artist, cand_title, album, duration, search_cache,
                                       pool=read_pool, reading=(cand_artist, cand_title))
        if pool is not None:
            pool.extend(read_pool)
        if not item:
            continue
        total = score + reading_bonus(channel, cand_artist, cand_title)
        ca_n, ct_n = norm(cand_artist), norm(cand_title)
        support = _reading_support(read_pool)
        take = total > best_total
        # When a reading and its reverse (roles swapped) both verify, a single
        # LRCLIB upload with swapped title/artist fields can out-score a real
        # song's entries. On close scores, trust the reading corroborated by
        # more distinct verified entries.
        if best is not None and ca_n == best_title_n and ct_n == best_artist_n:
            if total > best_total + 2.5:
                take = True
            elif total < best_total - 2.5:
                take = False
            else:
                take = (support, total) > (best_support, best_total)
        if take:
            best = dict(item)
            best["_reading"] = (cand_artist, cand_title)
            best_total = total
            best_artist_n, best_title_n = ca_n, ct_n
            best_support = support
        # Cannot do much better than a synced, exact, duration-matched hit
        # whose artist is the channel itself.
        if idx == 0 and score >= 11.0 and not is_generic_artist(channel) and reading_bonus(channel, cand_artist, cand_title) >= 0.5:
            break
    return best, candidates


# ---- Noisy video titles ----------------------------------------------------
# The YouTube app (and some web players) report the whole video title as the
# "song": "Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em..."
# or "Artist - Song (Official MV) | 4K". When the normal search finds nothing,
# split the title into candidates, strip leading fluff ("với 2 bản tình ca …")
# and look each piece up on LRCLIB. An entry is accepted only when its title is
# fully contained in the candidate phrase, has synced lyrics, at least two
# meaningful words and is not longer than the playing video/session.

GENERIC_TITLE_WORDS = set((
    "ban bản tinh tình ca nhac nhạc khuc khúc bai bài hat hát remix live cover official mv m/v lyric lyrics video audio full mix "
    "lien liên tuyen tuyển tap tập nhung những hay nhat nhất moi mới hot top album playlist version edit karaoke beat instrumental "
    "ost soundtrack music songs song best collection compilation nonstop vinahouse lofi edm acoustic bolero tre trẻ vpop usuk kpop "
    "label records channel entertainment tv media studio studios production group topic the and with for of in on to "
    "vol phan phần mot một hai ba bon bốn nam năm sau truoc trước tiep tiếp theo"
).split())
FLUFF_WORDS = (
    "bản tình ca|tinh ca|tình ca|ca khúc|bai hat|bài hát|nhạc phẩm|nhac pham|bản hit|hit|bản nhạc|nhạc nền|nhac nen|"
    "liên khúc|lien khuc|tổng hợp|tong hop|tuyển tập|tuyen tap|tuyển chọn|tuyen chon|những|nhung|với|voi|gồm|gom|cùng|cung|và|va|"
    "playlist|album|mix|remix|nonstop|medley|collection|compilation"
)
FLUFF_PREFIX_RE = re.compile(r"^.*?(?:(?:[\s:,\-–—|+]*(?:\d{1,2}\s*)?(?:" + FLUFF_WORDS + r")(?=$|[\s:,\-–—|+]))+)", re.I)
VIDEO_TITLE_WORD_RE = re.compile(r"\b(?:official|mv|m/v|lyric|lyrics|video|live|remix|full|mix|liên khúc|tình ca|những|tuyển tập|album|playlist|cover)\b", re.I)
TITLE_SPLIT_RE = re.compile(r"\s*(?:\||｜|•|·|//|/|–|—|\s-\s|:\s|;|\n)\s*")


def _has_meaningful_tokens(tokens):
    for t in tokens:
        if len(t) <= 1 or t.isdigit():
            continue
        if t not in GENERIC_TITLE_WORDS:
            return True
    return False


def strip_leading_fluff(text):
    t0 = (text or "").strip()
    m = FLUFF_PREFIX_RE.match(t0)
    if m and 3 <= len(m.group(0)) < len(t0):
        rest = t0[m.end():].strip(" -–—|•:,. ")
        if rest:
            return rest
    return t0


def _split_title_chunks(text):
    return [p.strip() for p in TITLE_SPLIT_RE.split(text or "") if p and p.strip()]


def looks_like_video_title(title):
    t = title or ""
    if len(norm(t).split()) >= 6:
        return True
    if re.search(r"[|｜•·–—]|\s-\s|[\"“”'‘’]|\.{2,}|…", t):
        return True
    return bool(VIDEO_TITLE_WORD_RE.search(t))


def title_candidates(raw_title):
    base = (raw_title or "").strip()
    out, seen = [], set()

    def add(text):
        t = re.sub(r"(?:\.{2,}|…+)\s*$", "", text or "").strip()
        t = re.sub(r"^\s*(?:\d{1,2}\s*[.)\-:]|track\s*\d+\s*[:.\-]?)\s*", "", t, flags=re.I)
        t = strip_quotes(t.strip(" -–—|•:,. "))
        if not t:
            return
        words = t.split()
        if len(words) < 2 or len(words) > 14:
            return
        key = norm(t)
        if not key or key in seen:
            return
        seen.add(key)
        out.append(t)

    for m in QUOTED_RE.finditer(base):
        add(m.group(1))
        add(strip_leading_fluff(m.group(1)))
    chunks = _split_title_chunks(base)
    for c in chunks:
        add(c)
    for p in [base] + chunks:
        s1 = strip_leading_fluff(p)
        if s1 and s1 != p:
            add(s1)
            for c in _split_title_chunks(s1):
                add(c)
            s2 = strip_leading_fluff(s1)
            if s2 and s2 != s1:
                add(s2)
                for c in _split_title_chunks(s2):
                    add(c)
    if not out:
        add(base)
    return out


def find_from_noisy_title(artist, raw_title, duration, search_cache=None):
    cands = title_candidates(raw_title)
    if not cands:
        return None
    sc = search_cache if search_cache is not None else {}

    def search(params):
        key = ("noisy",) + tuple(sorted(params.items()))
        if key not in sc:
            sc[key] = lrclib_search_params(params)
        return sc[key]

    best, best_score, queries = None, 0.0, 0
    for cand in cands:
        if queries >= 12:
            break
        cand_tokens = norm(cand).split()
        if len(cand_tokens) < 2 or not _has_meaningful_tokens(cand_tokens):
            continue
        results = search({"track_name": cand})
        queries += 1
        if not results and queries < 12:
            results = search({"q": cand})
            queries += 1
        if not results:
            continue
        cand_set = set(cand_tokens)
        for order, item in enumerate(results, 1):
            if not item or not item.get("syncedLyrics"):
                continue
            t_tokens = norm(item.get("trackName") or "").split()
            if len(t_tokens) < 2 or not _has_meaningful_tokens(t_tokens):
                continue
            if not all(tok in cand_set for tok in t_tokens):
                continue  # the LRCLIB title must appear in full inside the phrase
            item_dur = float(item.get("duration") or 0)
            if not item_dur:
                continue
            if duration and item_dur > float(duration) + 6:
                continue  # a song cannot be longer than the playing video/session
            a_sim = max(artist_sim(norm(artist), norm(item.get("artistName"))),
                        artist_sim(norm(primary_artist(artist)), norm(item.get("artistName"))))
            meaningful = sum(1 for tok in t_tokens
                             if len(tok) > 1 and not tok.isdigit() and tok not in GENERIC_TITLE_WORDS)
            # A short coincidental phrase inside a messy title ("SAY MY NAME",
            # "Kiss N Tell"...) is only trusted when the artist also matches;
            # otherwise require a distinctive multi-word title.
            if a_sim < 0.6 and meaningful < 4:
                continue
            score = min(8, len(t_tokens)) + a_sim * 4 + max(0.0, 1.5 - 0.06 * order)
            if duration:
                score += max(0.0, 1 - abs(float(duration) - item_dur) / max(1.0, float(duration))) * 0.5
            if score > best_score:
                best = dict(item)
                best["_confidence"] = "medium"
                best_score = score
    return best


def lrc_last_time(text):
    last = 0.0
    for m in LRC_STAMP_RE.finditer(text or ""):
        last = max(last, _lrc_stamp_time(m))
    return last


# ---- The listener's own lyrics library ------------------------------------
# Lyrics added in the app are stored locally (data/custom-lyrics.json), keyed
# by normalized artist + title, and always take priority over external sources.

CUSTOM_FILE = DATA / "custom-lyrics.json"
_custom_lock = threading.Lock()
_custom_cache = None


def custom_key(artist, title):
    return norm(artist) + "|" + norm(title)


def load_custom_store():
    global _custom_cache
    if _custom_cache is None:
        try:
            _custom_cache = json.loads(CUSTOM_FILE.read_text(encoding="utf-8"))
            if not isinstance(_custom_cache, dict):
                _custom_cache = {}
        except Exception:
            _custom_cache = {}
    return _custom_cache


def save_custom_store():
    try:
        CUSTOM_FILE.write_text(json.dumps(_custom_cache or {}, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


def custom_version():
    store = load_custom_store()
    stamps = [int(e.get("updatedAt") or 0) for e in store.values() if isinstance(e, dict)]
    return f"{len(store)}-{max(stamps or [0])}"


def custom_get(artist, title):
    a, t = (artist or "").strip(), (title or "").strip()
    if not t:
        return None, None
    key = custom_key(a, t)
    entry = load_custom_store().get(key)
    if isinstance(entry, dict) and (entry.get("text") or "").strip():
        return key, entry
    return None, None


def custom_lyrics_parts(text):
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return None, None
    if lrc_last_time(text) > 0:
        return text, strip_lrc(text) or text
    return None, text


def custom_track_result(entry, key, duration_num):
    synced, plain = custom_lyrics_parts(entry.get("text"))
    return {
        "found": True,
        "id": None,
        "track": entry.get("title") or "",
        "artist": entry.get("artist") or "",
        "album": "",
        "duration": duration_num or None,
        "synced": synced,
        "plain": plain or "",
        "instrumental": False,
        "provider": "Kho của bạn",
        "confidence": "high",
        "custom": True,
        "customKey": key,
        "live": False,
        "liveVersion": False,
        "syncReliable": True,
        "durationDiff": 0,
    }


def custom_handle_get(query):
    key = (query.get("key") or "").strip()
    if key:
        entry = load_custom_store().get(key)
        return {"entry": entry if isinstance(entry, dict) else None}
    _, entry = custom_get(query.get("artist"), query.get("title"))
    return {"entry": entry}


def custom_handle_save(payload):
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Dữ liệu không hợp lệ."}, 400
    text = str(payload.get("text") or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return {"ok": False, "error": "Chưa có lời để lưu."}, 400
    if len(text) > 100_000:
        return {"ok": False, "error": "Lời quá dài (tối đa 100.000 ký tự)."}, 400
    with _custom_lock:
        store = load_custom_store()
        key = str(payload.get("key") or "").strip()
        stamp = int(time.time())
        if key and key in store:
            store[key]["text"] = text
            store[key]["synced"] = lrc_last_time(text) > 0
            store[key]["updatedAt"] = stamp
        else:
            title = str(payload.get("title") or "").strip()[:300]
            artist = str(payload.get("artist") or "").strip()[:300]
            if not title:
                return {"ok": False, "error": "Thiếu tên bài."}, 400
            key = custom_key(artist, title)
            store[key] = {
                "key": key,
                "title": title,
                "artist": artist,
                "text": text,
                "synced": lrc_last_time(text) > 0,
                "updatedAt": stamp,
            }
        save_custom_store()
        entry = dict(store[key])
    return {"ok": True, "entry": entry, "version": custom_version()}, 200


def custom_handle_delete(payload):
    key = str((payload or {}).get("key") or "").strip()
    with _custom_lock:
        store = load_custom_store()
        existed = store.pop(key, None) is not None
        if existed:
            save_custom_store()
    return {"ok": True, "deleted": existed, "version": custom_version()}


# ---- NetEase Cloud Music: optional secondary lyrics source ----------------
# Uses NetEase's public web endpoints (not an official, supported API). Every
# candidate still has to pass the same verify_match() confirmation as LRCLIB.

NETEASE_HEADERS = {"Referer": "https://music.163.com/"}
NETEASE_CREDIT_RE = re.compile(
    r"(?i)^\s*(作词|作曲|编曲|制作人|監製|监制|混音|母带|母帶|录音|錄音|和声|和聲|配唱|出品|发行|發行|统筹|企划|策划|原唱|演唱|词|曲|"
    r"lyrics?\s*by|lyricist|composed?\s*by|composer|arrangers?|arranged\s*by|produced?\s*by|producers?|written\s*by|"
    r"mixed?\s*by|mix(ing)?|master(ed|ing)?\s*by|recording|recorded\s*(?:at|by)|vocals?|background|publisher|publishing|"
    r"label|studio|op|sp|isrc)\b\s*[:：]"
)
NETEASE_INSTRUMENTAL_RE = re.compile(r"纯音乐|請欣賞|请欣赏|没有填词的纯音乐|此歌曲为没有填词")
NETEASE_LINE_RE = re.compile(r"^((?:\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\])+)(.*)$")


def clean_netease_lrc(lrc):
    """Drop lyricist/producer credit lines NetEase prepends; reject instrumental stubs."""
    kept = []
    stamps = 0
    for raw in (lrc or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        m = NETEASE_LINE_RE.match(line)
        if not m:
            continue  # [ti:..] / [ar:..] tags are not needed
        text = m.group(2).strip()
        if not text:
            continue
        if NETEASE_INSTRUMENTAL_RE.search(text):
            return ""
        if NETEASE_CREDIT_RE.search(text):
            continue
        stamps += 1
        kept.append(line)
    return "\n".join(kept) if stamps else ""


def netease_search(query, limit=8):
    url = "https://music.163.com/api/search/get?" + urllib.parse.urlencode({"s": query, "type": 1, "limit": limit, "offset": 0})
    status, data = http_json(url, headers=NETEASE_HEADERS, timeout=8)
    songs = ((data or {}).get("result") or {}).get("songs") if isinstance(data, dict) else None
    return songs if status == 200 and isinstance(songs, list) else []


def netease_lyric(song_id):
    url = f"https://music.163.com/api/song/lyric?id={urllib.parse.quote(str(song_id))}&lv=1&kv=1&tv=-1"
    status, data = http_json(url, headers=NETEASE_HEADERS, timeout=8)
    if status != 200 or not isinstance(data, dict):
        return ""
    return clean_netease_lrc(((data.get("lrc") or {}).get("lyric")) or "")


def netease_song_to_item(song):
    artists = ", ".join(a.get("name") or "" for a in (song.get("artists") or []) if a.get("name"))
    album = ((song.get("album") or {}).get("name")) or ""
    dur_ms = song.get("duration") or 0
    return {
        "id": str(song.get("id") or ""),
        "trackName": song.get("name") or "",
        "artistName": artists,
        "albumName": album,
        "duration": float(dur_ms) / 1000.0 if dur_ms else None,
        "source": "netease",
    }


def netease_find(artist, title, duration):
    """Find confirmed lyrics on NetEase for the same track readings tried on LRCLIB."""
    queries = []
    for cand_artist, cand_title in lyrics_candidates(artist, title)[:5]:
        q = " ".join(x for x in (clean_query_title(cand_title) or cand_title, primary_artist(cand_artist)) if x).strip()
        if q and all(q != existing[0] for existing in queries):
            queries.append((q, cand_artist, cand_title))
    for q, rd_artist, rd_title in queries:
        songs = netease_search(q)
        if not songs:
            continue
        ranked = []
        seen = set()
        for song in songs:
            song_id = str(song.get("id") or "")
            if not song_id or song_id in seen:
                continue
            seen.add(song_id)
            item = netease_song_to_item(song)
            # NetEase returns LRC timestamps for every lyric we would use. Mark
            # that up-front so the confirmation rules that require synced lyrics
            # (unknown / mismatched artist) can apply; an empty lyric is skipped
            # below, so the assumption only holds for entries that really have one.
            item["syncedLyrics"] = "pending"
            # NetEase search is loose (returns unrelated songs for short titles),
            # so apply the same strict confirmation as LRCLIB.
            verdict = verify_match(item, rd_artist, rd_title, duration)
            if not verdict:
                verdict = verify_match(item, artist, title, duration)
            if not verdict:
                continue
            score = score_item(item, rd_artist, rd_title, duration) or 0.0
            if verdict[0] == "high":
                score += 1.0
            ranked.append((score, verdict[0], item))
        ranked.sort(key=lambda x: -x[0])
        for _, confidence, item in ranked[:3]:
            lrc = netease_lyric(item["id"])
            if not lrc:
                continue
            item["syncedLyrics"] = lrc
            item["plainLyrics"] = strip_lrc(lrc)
            item["_confidence"] = confidence
            return item
    return None


def shape_lyrics(item, provider="LRCLIB"):
    if not item:
        return None
    synced = item.get("syncedLyrics") or None
    # guard against broken timestamps: synced lyrics that never start or run
    # far past the song length would only highlight random lines
    if synced:
        last = lrc_last_time(synced)
        if last <= 0 or (item.get("duration") and last > float(item["duration"]) + 30):
            synced = None
    plain = item.get("plainLyrics") or strip_lrc(synced) or strip_lrc(item.get("syncedLyrics"))
    if not synced and not plain:
        return None
    return {
        "found": True,
        "id": item.get("id") if item.get("source") != "netease" else None,
        "track": item.get("trackName") or "",
        "artist": item.get("artistName") or "",
        "album": item.get("albumName") or "",
        "duration": item.get("duration"),
        "synced": synced,
        "plain": plain,
        "instrumental": bool(item.get("instrumental")),
        "provider": provider,
        "confidence": item.get("_confidence") or "high",
    }


# ---- YouTube tracklists for playlists / compilations -----------------------
# A 30–100 minute "playlist" or compilation video is not a single song: the
# video description usually lists every song with a timestamp ("Tracklist:
# 00:00 Song A - Artist / 05:43 Song B - Artist ..."). For a long video that
# has no lyrics of its own, we find the YouTube video (search by title +
# channel + duration), read that tracklist, pick the entry for the current
# playback position and show the lyrics of that song. The UI re-asks when the
# position crosses into the next chapter.

PLAYLIST_MIN_DURATION = 600  # seconds; shorter tracks never go this route
_playlist_lock = threading.Lock()
_playlist_cache = {}
PLAYLIST_TTL_FOUND = 24 * 3600
PLAYLIST_TTL_MISS = 3 * 3600
YT_HEADERS = {"Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8", "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


def yt_http(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **YT_HEADERS})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read().decode("utf-8", errors="replace")
    except Exception:
        return 0, ""


def yt_walk(obj, key):
    """Iteratively yield every value stored under `key` in a nested JSON tree."""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if k == key:
                    yield v
                stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)


def parse_clock(text):
    """'1:36:05' / '05:43' / '5:43' -> seconds (0 when not a clock)."""
    parts = re.findall(r"\d+", text or "")
    if not parts or len(parts) > 3:
        return 0
    secs = 0
    for part in parts:
        secs = secs * 60 + int(part)
    return secs


def _yt_initial_data(html):
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html or "", re.S)
    if not m:
        m = re.search(r'ytInitialData"\]\s*=\s*(\{.*?\});', html or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def yt_search_video(title, artist, duration):
    """Find the YouTube video currently playing: title + channel + duration must fit."""
    if not title or not duration:
        return None
    nt = norm(title)
    queries = [title.strip()]
    short = re.sub(r"\s{2,}", " ", title).strip()[:85]
    if short and short not in queries:
        queries.append(short)
    best = None
    for q in queries:
        if not q:
            continue
        query = f"{q} {artist}".strip() if artist and len(q) < 55 else q
        url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": query, "hl": "vi", "gl": "VN"})
        status, html = yt_http(url)
        if status != 200 or not html:
            continue
        data = _yt_initial_data(html)
        if not isinstance(data, dict):
            continue
        for vr in yt_walk(data, "videoRenderer"):
            if not isinstance(vr, dict):
                continue
            vid = vr.get("videoId")
            if not vid:
                continue
            v_title = "".join(r.get("text", "") for r in ((vr.get("title") or {}).get("runs") or []))
            owner = "".join(r.get("text", "") for r in ((vr.get("ownerText") or {}).get("runs") or []))
            secs = parse_clock(((vr.get("lengthText") or {}).get("simpleText")) or "")
            if not secs or abs(secs - duration) > max(2.0, 0.002 * duration):
                continue
            vt = set(norm(v_title).split())
            if not vt:
                continue
            t_sim = token_overlap(norm(v_title), nt)
            jacc, contain = set_similarity(vt, set(nt.split()))
            if not (t_sim >= 0.6 or jacc >= 0.6 or contain >= 0.8):
                continue
            a_sim = artist_sim(norm(owner), norm(artist)) if artist else 0.0
            if artist and a_sim < 0.5:
                continue
            score = 2 * t_sim + a_sim - abs(secs - duration) * 0.05
            if best is None or score > best["score"]:
                best = {"videoId": vid, "title": v_title, "author": owner, "duration": secs, "score": score}
        if best:
            break
    return best


def yt_video_info(video_id):
    """Title / author / description of a YouTube video (parsed from the watch page)."""
    url = f"https://www.youtube.com/watch?v={urllib.parse.quote(video_id)}&hl=vi&gl=VN"
    status, html = yt_http(url)
    if status != 200 or not html:
        return None
    m = re.search(r"var ytInitialPlayerResponse\s*=\s*(\{.*?\});(?:var|</script>)", html, re.S)
    if not m:
        return None
    try:
        pr = json.loads(m.group(1))
    except Exception:
        return None
    vd = pr.get("videoDetails") or {}
    return {
        "videoId": video_id,
        "title": vd.get("title") or "",
        "author": vd.get("author") or "",
        "length": int(float(vd.get("lengthSeconds") or 0) or 0),
        "description": vd.get("shortDescription") or "",
    }


CHAPTER_LINE_RE = re.compile(
    r"^\s*(?:[-–—•*+|]\s*)?\(?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\)?\s*(?:[-–—:|.)\]]\s*|\s+)?(.+?)\s*$"
)
CHAPTER_NUMBER_RE = re.compile(
    r"^\s*(?:(?:#|no\.?|track|bài|bai|part)\s*\d{1,3}\s*[.):\-–—]?\s*|\d{1,3}\s*[.):\-–—]\s*)",
    re.I,
)


def clean_segment_text(text):
    t = strip_quotes((text or "").strip())
    for _ in range(2):
        new = CHAPTER_NUMBER_RE.sub("", t).strip()
        if new == t or not new:
            break
        t = new
    t = re.sub(r"\s{2,}", " ", t).strip(" -–—|•")
    return t


def split_segment_song(text):
    """"Crying Over You - JustaTee, Binz" -> ("Crying Over You", "JustaTee, Binz")."""
    parts = [p.strip() for p in re.split(r"\s+[-–—|]\s+", text or "") if p.strip()]
    if not parts:
        return (text or "").strip(), ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[1]


def parse_chapter_segments(description, total_duration=0):
    """Timestamped song list from a video description, or [] if there is none."""
    raw = []
    for line in (description or "").replace("\r", "").split("\n"):
        m = CHAPTER_LINE_RE.match(line)
        if not m:
            continue
        hh = int(m.group(1) or 0)
        mm = int(m.group(2))
        ss = int(m.group(3))
        if ss > 59 or mm > 59:
            continue
        t = hh * 3600 + mm * 60 + ss
        text = m.group(4).strip()
        if not text or len(text) > 160 or re.search(r"https?://|www\.", text):
            continue
        raw.append((t, text))
    segs = []
    last_t = -1
    for t, text in raw:
        if t <= last_t:
            continue
        if not segs and t > 45:
            continue
        if total_duration and t >= total_duration - 5:
            continue
        cleaned = clean_segment_text(text)
        if not cleaned:
            continue
        segs.append({"start": t, "text": cleaned})
        last_t = t
    if len(segs) < 2:
        return []
    for i, seg in enumerate(segs):
        seg["end"] = segs[i + 1]["start"] if i + 1 < len(segs) else int(total_duration or (seg["start"] + 300))
        seg["title"], seg["artist"] = split_segment_song(seg["text"])
    return segs


def active_segment_index(segments, position):
    idx = 0
    for i, seg in enumerate(segments):
        if position + 0.5 >= seg["start"]:
            idx = i
        else:
            break
    return idx


def get_playlist_info(artist, title, duration):
    """Cached YouTube tracklist for a long playing video (None when not one)."""
    if not title or not duration or duration < PLAYLIST_MIN_DURATION:
        return None
    key = "|".join([norm(artist), norm(title), str(int(round(duration)))])
    now = time.time()
    with _playlist_lock:
        hit = _playlist_cache.get(key)
        if hit is not None:
            ttl = PLAYLIST_TTL_FOUND if hit[1] else PLAYLIST_TTL_MISS
            if now - hit[0] < ttl:
                return hit[1]
    info = None
    try:
        match = yt_search_video(title, artist, duration)
        if match:
            vinfo = yt_video_info(match["videoId"])
            if vinfo:
                length = vinfo.get("length") or int(duration)
                segs = parse_chapter_segments(vinfo.get("description") or "", length)
                if len(segs) >= 2:
                    info = {
                        "videoId": match["videoId"],
                        "videoTitle": vinfo.get("title") or match.get("title") or "",
                        "author": vinfo.get("author") or match.get("author") or "",
                        "length": length,
                        "segments": segs,
                    }
    except Exception as exc:
        log(f"playlist lookup failed: {exc}")
        info = None
    with _playlist_lock:
        _playlist_cache[key] = (now, info)
    return info


def verify_segment_match(item, artist, title, est_dur):
    """Like verify_match, but chapter lengths are estimates (intro/applause), so an
    unconfirmed artist may pass with a wider length window when the video's own
    tracklist names this exact song."""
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
    state, _ = artist_state(artist, item)
    synced = bool(item.get("syncedLyrics"))
    instrumental = bool(item.get("instrumental"))
    if state == "match":
        if not (exact or jacc >= 0.34 or contain >= 0.85):
            return None
        return "high" if (exact or jacc >= 0.75 or contain >= 0.95) else "medium"
    if not (exact or jacc >= 0.9):
        return None
    if not (synced or instrumental):
        return None
    item_dur = float(item.get("duration") or 0)
    if not est_dur or not item_dur:
        return None
    if abs(item_dur - float(est_dur)) > max(25.0, 0.12 * float(est_dur)):
        return None
    return "medium"


def find_segment_item(artist, title, est_dur, search_cache):
    best, best_score, best_conf = None, 0.0, None
    pa = primary_artist(artist)

    def search(params):
        key = tuple(sorted(params.items()))
        if key not in search_cache:
            search_cache[key] = lrclib_search_params(params)
        return search_cache[key]

    for q_title in query_title_variants(title)[:3]:
        results = search({"track_name": q_title, "artist_name": pa}) if pa else []
        if not results:
            results = search({"track_name": q_title})
        for item in results:
            conf = verify_segment_match(item, artist, title, est_dur)
            if not conf:
                continue
            score = score_item(item, artist, title, est_dur) or 0.0
            if conf == "high":
                score += 1.0
            if score > best_score:
                best, best_score, best_conf = item, score, conf
        if best:
            break
    if best:
        best = dict(best)
        best["_confidence"] = best_conf
    return best


def lookup_segment_lyrics(seg):
    """Lyrics for one tracklist entry ("Song - Artist"), using the chapter length as hint."""
    est_dur = max(1.0, float(seg.get("end") or 0) - float(seg.get("start") or 0))
    readings = []

    def add(a, t):
        a, t = (a or "").strip(), (t or "").strip()
        if t and (a, t) not in readings:
            readings.append((a, t))

    add(seg.get("artist") or "", seg.get("title") or "")
    for a, t in lyrics_candidates(seg.get("artist") or "", seg.get("title") or ""):
        add(a, t)
    add("", seg.get("text") or "")
    for a, t in lyrics_candidates("", seg.get("text") or ""):
        add(a, t)

    search_cache = {}
    for rd_artist, rd_title in readings[:5]:
        best = find_segment_item(rd_artist, rd_title, est_dur, search_cache)
        if not best:
            continue
        if not best.get("syncedLyrics"):
            alt = synced_variant(best, est_dur)
            if alt:
                best = alt
        shaped = shape_lyrics(best, provider="LRCLIB")
        if shaped:
            return shaped
    return {"found": False}


def lyric_text_identity(item):
    """Normalized lyric body used to collapse duplicate uploads into one version."""
    entries = parse_lrc_lines((item or {}).get("syncedLyrics") or "")
    if entries:
        return "\n".join(norm(t) for _, t in entries)
    return norm((item or {}).get("plainLyrics") or "")


def build_versions(pool_items, chosen_item, query_duration=0):
    """Distinct lyric versions from the candidate pool, most trusted first.

    Entries with the same normalized lyric body are merged (the best ranked
    upload represents them); each version carries trust metrics for the UI.
    """
    ranked = []
    seen = set()
    for order, item in enumerate(pool_items or []):
        if not isinstance(item, dict):
            continue
        key = str(item.get("id") or "")
        if key:
            if key in seen:
                continue
            seen.add(key)
        ranked.append((float(item.get("_rank") or 0.0), -order, item))
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    chosen_id = str((chosen_item or {}).get("id") or "")
    chosen_ident = lyric_text_identity(chosen_item) if chosen_item else ""
    by_text = {}
    clusters = []
    for _, _, item in ranked:
        identity = lyric_text_identity(item)
        if not identity:
            continue
        is_sel = (chosen_id and str(item.get("id") or "") == chosen_id) or (chosen_ident and identity == chosen_ident)
        if identity in by_text:
            if is_sel:
                by_text[identity]["selected"] = True
            continue
        q = item.get("_quality") or lyric_quality(item, query_duration)
        row = {
            "id": item.get("id"),
            "track": item.get("trackName") or "",
            "artist": item.get("artistName") or "",
            "album": item.get("albumName") or "",
            "duration": item.get("duration"),
            "synced": bool(item.get("syncedLyrics")),
            "lines": q.get("lines", 0),
            "coverage": q.get("coverage"),
            "lastTs": q.get("last"),
            "longGaps": q.get("longGaps", 0),
            "trust": q.get("score", 0.0),
            "variant": sorted(q.get("variant") or []),
            "lowQuality": is_low_trust_quality(q),
            "selected": bool(is_sel),
        }
        by_text[identity] = row
        clusters.append(row)
    return clusters[:6]


def handle_lyrics(query):
    track_id = query.get("id")
    artist = (query.get("artist") or "").strip()
    title = (query.get("title") or "").strip()
    album = (query.get("album") or "").strip()
    duration = query.get("duration")
    position = query.get("position")

    fresh = query.get("fresh") == "1"
    if track_id:
        # The cache key includes the own-lyrics version: when a song opened from
        # search results gets "Lời của bạn" added, edited or deleted, the next
        # lookup by id must reflect it immediately.
        key = "id:" + str(track_id) + "|cv" + custom_version()
        if not fresh:
            hit = cache_get(key)
            if hit is not None:
                return hit
        item = lrclib_get_by_id(track_id)
        result = shape_lyrics(item) or {"found": False}
        if item and result:
            ckey, centry = custom_get(item.get("artistName"), item.get("trackName"))
            if ckey:
                synced, plain = custom_lyrics_parts(centry.get("text"))
                patched = dict(item)
                patched["syncedLyrics"] = synced
                patched["plainLyrics"] = plain
                patched["_confidence"] = "high"
                shaped = shape_lyrics(patched, provider="Kho của bạn")
                if shaped:
                    shaped["custom"] = True
                    shaped["customKey"] = ckey
                    shaped["confidence"] = "high"
                    result = shaped
            if not result.get("custom"):
                q = lyric_quality(item)
                result["quality"] = public_quality(q)
                if is_low_trust_quality(q):
                    result["lowQuality"] = True
        cache_set(key, result)
        return result

    if not title:
        return {"found": False, "error": "missing-title"}

    try:
        duration_num = float(duration) if duration else 0
    except Exception:
        duration_num = 0
    try:
        pos_num = float(position) if position not in (None, "") else None
    except Exception:
        pos_num = None

    # 1) lyrics from the listener's own library always win for this track
    ckey, centry = custom_get(artist, title)
    if ckey:
        return custom_track_result(centry, ckey, duration_num)

    # A search result found through the NetEase lyric index (not on LRCLIB):
    # fetch its NetEase lyric directly by id.
    ne_id = (query.get("ne") or "").strip()
    if ne_id and ne_id.isdigit():
        ne_key = "ne:" + ne_id + "|cv" + custom_version()
        if not fresh:
            hit_ne = cache_get(ne_key)
            if hit_ne is not None:
                return hit_ne
        lrc = netease_lyric(ne_id)
        ne_result = {"found": False}
        if lrc:
            ne_item = {
                "id": ne_id,
                "trackName": title,
                "artistName": artist,
                "albumName": album,
                "duration": duration_num or None,
                "syncedLyrics": lrc,
                "plainLyrics": strip_lrc(lrc),
                "source": "netease",
                "_confidence": "high",
            }
            shaped_ne = shape_lyrics(ne_item, provider="NetEase")
            if shaped_ne:
                shaped_ne["neId"] = ne_id
                q_ne = lyric_quality(ne_item)
                shaped_ne["quality"] = public_quality(q_ne)
                if is_low_trust_quality(q_ne):
                    shaped_ne["lowQuality"] = True
                shaped_ne.update(live_metadata(False, False, ne_item.get("duration") or 0, duration_num))
                ne_result = shaped_ne
        cache_set(ne_key, ne_result)
        return ne_result

    ne_flag = "ne" if load_config()["netease"]["enabled"] else "-"
    prefer_id = (query.get("prefer") or "").strip()
    prefer_key = prefer_id if prefer_id.isdigit() else ""
    key = "|".join(["lr15", str(int(custom_version().split("-")[0] or 0)),
                    str(int(custom_version().split("-")[-1] or 0)), ne_flag,
                    norm(artist), norm(title), norm(album), str(round(duration_num)),
                    "p" + prefer_key])
    may_be_playlist = pos_num is not None and duration_num >= PLAYLIST_MIN_DURATION
    base_not_found = None
    if not fresh:
        hit = cache_get(key)
        if hit is not None:
            if hit.get("found") or not may_be_playlist:
                return hit
            base_not_found = hit

    pool = []
    item, candidates = find_best_item(artist, title, album, duration_num, pool=pool)
    if not item and looks_like_video_title(title):
        # messy video title from YouTube/other apps: try parsed song phrases
        item = find_from_noisy_title(artist, title, duration_num)
    provider = "LRCLIB"
    if not item and load_config()["netease"]["enabled"]:
        item = netease_find(artist, title, duration_num)
        if item:
            provider = "NetEase"

    # candidates from the reading that actually won (other readings may be
    # different songs inside a long video title / playlist)
    pool_ranked = []
    if item and pool and item.get("_reading"):
        winning = item.get("_reading")
        pool_ranked = [p for (rd, p) in pool if rd == winning and isinstance(p, dict)]

    # the listener's saved lyric version for this song (one of the candidates)
    prefer_selected = False
    if prefer_key and pool_ranked:
        for p in pool_ranked:
            if str(p.get("id") or "") == prefer_key:
                item = dict(p)
                prefer_selected = True
                break

    live_playing = is_live_track(title, artist)
    live_version = bool(live_playing and item and has_live_marker(item))
    if item and live_playing and duration_num and not prefer_selected:
        item_dur = float(item.get("duration") or 0)
        if not live_version or (item_dur and abs(item_dur - duration_num) > max(10.0, 0.04 * duration_num)):
            live_item = find_live_variant(item, artist, title, duration_num)
            if live_item:
                item = live_item
                live_version = True
                provider = "LRCLIB"

    # 2) own lyrics added under the matched song/artist (for example added while
    #    playing the studio track on Spotify) also apply when reached another way
    if item:
        ckey, centry = custom_get(item.get("artistName"), item.get("trackName"))
        if ckey:
            item = dict(item)
            synced, plain = custom_lyrics_parts(centry.get("text"))
            item["syncedLyrics"] = synced
            item["plainLyrics"] = plain
            item["_confidence"] = "high"
            item["_custom_key"] = ckey
            provider = "Kho của bạn"

    if item and item.get("id") is not None and not any(
            str(p.get("id") or "") == str(item.get("id")) for p in pool_ranked):
        # chosen outside the normal pool (live variant / synced rescue): include it
        # so the version picker can mark the active version.
        pool_ranked.append(dict(item, _quality=item.get("_quality") or lyric_quality(item, duration_num)))

    result = shape_lyrics(item, provider=provider)
    if result:
        if item.get("_custom_key"):
            result["custom"] = True
            result["customKey"] = item["_custom_key"]
            result["confidence"] = "high"
        item_dur = float(item.get("duration") or 0)
        result.update(live_metadata(live_playing, live_version, item_dur, duration_num))
        if not item.get("_custom_key"):
            q = lyric_quality(item, duration_num)
            result["quality"] = public_quality(q)
            if is_low_trust_quality(q):
                result["lowQuality"] = True
            versions = build_versions(pool_ranked, item, duration_num)
            if versions:
                result["versions"] = versions
        cache_set(key, result)
        return result

    # 3) No lyrics for the video as a whole. Long local videos may be YouTube
    #    playlists / compilations: use the tracklist in the video description and
    #    show the lyrics of the song playing at this position.
    if may_be_playlist:
        pl = get_playlist_info(artist, title, duration_num)
        if pl and pl.get("segments"):
            segs = pl["segments"]
            idx = active_segment_index(segs, pos_num)
            seg = segs[idx]
            seg_key = "|".join(["pl", pl["videoId"], str(idx)])
            seg_result = None if fresh else cache_get(seg_key)
            if seg_result is None:
                seg_result = lookup_segment_lyrics(seg)
                cache_set(seg_key, seg_result)
            result = dict(seg_result)
            result["playlist"] = {
                "videoId": pl["videoId"],
                "videoTitle": pl.get("videoTitle") or "",
                "author": pl.get("author") or "",
                "index": idx,
                "total": len(segs),
                "start": seg["start"],
                "end": seg["end"],
                "label": seg["text"],
                "song": seg.get("title") or seg["text"],
                "artist": seg.get("artist") or "",
            }
            return result

    result = base_not_found if base_not_found is not None else {"found": False}
    cache_set(key, result)
    return result


# ---- Live versions -------------------------------------------------------
# # A live recording is a different audio take: longer intro, applause, ad-libs,
# new verses. Studio timestamps will not line up with it. So:
#   1. if LRCLIB has a live entry whose duration fits the video, use it;
#   2. otherwise mark the result as "sync unreliable" so the UI can show plain
#      lyrics and let the listener re-sync by tapping the line they hear.

LIVE_TRACK_RE = re.compile(
    r"(?i)(\(\s*live\b|\[\s*live\b|\bofficial\s+live\b|"
    r"\blive\s+(?:concert|stage|at|from|in|on|performance|session|version|video|mv|show|tour|music\s+video|stream|band|20\d\d)\b|"
    r"\bconcerts?\b|\bunplugged\b|\bhomecoming\b|on\s+stage|en\s+vivo\b|ao\s+vivo\b|"
    r"đêm\s+nhạc|sân\s+khấu|đại\s+nhạc\s+hội|(?:[-–—(]\s*)live\s*[)\]]?\s*$)"
)
LIVE_MARK_RE = re.compile(
    r"(?i)\b(live|concert|unplugged|in\s+concert|on\s+stage|live\s+at|live\s+from|live\s+version|"
    r"live\s+session|en\s+vivo|en\s+directo|ao\s+vivo|现场|라이브)\b"
)
LIVE_NOISE_TOKENS = {
    "live", "concert", "unplugged", "at", "in", "from", "on", "stage", "version", "session", "sessions",
    "tour", "show", "en", "vivo", "ao", "directo", "the", "official", "video", "mv", "music",
    "performance", "recorded", "bbc", "aid", "a", "and", "of", "for", "with", "full",
}


def is_live_track(title, artist=""):
    return bool(LIVE_TRACK_RE.search(" ".join([title or "", artist or ""])))


def has_live_marker(item):
    text = " ".join([item.get("trackName") or "", item.get("albumName") or ""])
    return bool(LIVE_MARK_RE.search(text))


def live_core(title, artist):
    return {t for t in title_core(title, artist) if t not in LIVE_NOISE_TOKENS and not t.isdigit()}


def title_fits_live(base_tokens, cand_title, cand_artist):
    ct = live_core(cand_title, cand_artist)
    if not base_tokens or not ct:
        return False
    if base_tokens <= ct and len(ct - base_tokens) <= 3:
        return True
    inter = base_tokens & ct
    return len(inter) / len(base_tokens | ct) >= 0.6


def find_live_variant(item, artist, title, duration):
    """A live LRCLIB entry of the same song whose duration matches the video."""
    if not item or not duration:
        return None
    base_title = clean_query_title(item.get("trackName") or "")
    base_tokens = live_core(base_title, item.get("artistName") or "")
    if not base_tokens:
        return None
    pa = primary_artist(item.get("artistName") or "") or primary_artist(artist)
    if not pa:
        return None
    queries = []
    for q in (f"{pa} {base_title} live", f"{base_title} live"):
        q = re.sub(r"\s{2,}", " ", q).strip()
        if q and q not in queries:
            queries.append(q)

    tol = max(10.0, 0.04 * float(duration))
    seen, found = set(), []
    for q in queries:
        for cand in lrclib_search(q):
            cid = cand.get("id")
            if cid in seen or cid == item.get("id"):
                continue
            seen.add(cid)
            if not has_live_marker(cand):
                continue
            dur = cand.get("duration")
            if not isinstance(dur, (int, float)):
                continue
            diff = abs(float(dur) - float(duration))
            if diff > tol:
                continue
            if artist_sim(norm(pa), norm(cand.get("artistName"))) < 0.6:
                continue
            if not title_fits_live(base_tokens, cand.get("trackName"), cand.get("artistName")):
                continue
            if not (cand.get("syncedLyrics") or cand.get("plainLyrics")):
                continue
            found.append((0 if cand.get("syncedLyrics") else 1, diff, cand))
        # a synced live entry with a very close duration is as good as it gets
        if any(f[0] == 0 and f[1] <= 3 for f in found):
            break
    if not found:
        return None
    found.sort(key=lambda x: (x[0], x[1]))
    best = dict(found[0][2])
    best["_confidence"] = "high"
    if not best.get("plainLyrics"):
        best["plainLyrics"] = strip_lrc(best.get("syncedLyrics")) or item.get("plainLyrics")
    return best


def live_metadata(live_playing, live_version, item_dur, video_dur):
    """Sync reliability: a large duration mismatch (live take, edited video,
    sped-up clip…) means fixed timestamps cannot be trusted on their own."""
    diff = 0.0
    reliable = True
    if video_dur and item_dur:
        diff = float(item_dur) - float(video_dur)
        tol = max(8.0, 0.04 * float(video_dur))
        if abs(diff) > tol:
            reliable = False
    return {
        "live": bool(live_playing),
        "liveVersion": bool(live_version),
        "syncReliable": reliable,
        "durationDiff": round(diff, 1),
    }


# ---- Search box: song titles, artists AND lyric phrases --------------------
# The search box accepts a song/artist name or a phrase from the lyrics. Result
# sources, merged & de-duplicated:
#   1. the listener's own lyrics library (title, artist and lyric text)
#   2. LRCLIB's title/artist index
#   3. songs whose lyrics were already fetched on this device (local cache)
#   4. NetEase's lyric index (search type 1006; public but unofficial endpoint):
#      each hit is resolved to a verified LRCLIB entry when possible, otherwise
#      it is returned with its NetEase id so tapping it loads that lyric.

_SEARCH_CACHE = {}
_SEARCH_CACHE_LOCK = threading.Lock()
SEARCH_CACHE_TTL = 300


def _trim_snippet(line, max_len=140):
    line = re.sub(r"\s+", " ", str(line or "")).strip()
    if len(line) <= max_len:
        return line
    return line[:max_len - 1].rstrip() + "…"


def _clean_lyric_lines(text):
    out = []
    for raw in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = re.sub(r"^\s*(?:\[[^\]]*\]\s*)+", "", raw).strip()
        line = re.sub(r"\s+", " ", line)
        if line:
            out.append(line)
    return out


def lyric_match_snippet(text, q, max_len=140):
    """Return (score, snippet) for a query against lyric text.

    score 3 = exact (normalized) phrase on one line, 2 = most query words on a
    line (>= 70%), 0 = no match. Diacritics/case/punctuation are ignored.
    """
    qn = norm(q)
    qtoks = qn.split()
    if not qn or not text:
        return 0, ""
    lines = _clean_lyric_lines(text)
    if not lines:
        return 0, ""
    best_ratio, best_line = 0.0, ""
    for ln in lines:
        lnn = norm(ln)
        if not lnn:
            continue
        if len(qn) >= 3 and qn in lnn:
            return 3, _trim_snippet(ln, max_len)
        if len(qtoks) == 1:
            if qtoks[0] in lnn and not best_line:
                best_ratio, best_line = 2.0, ln
            continue
        lt = set(lnn.split())
        shared = sum(1 for t in qtoks if t in lt)
        if shared < min(2, len(qtoks)):
            continue
        ratio = shared / len(qtoks)
        if ratio >= 0.7 and ratio > best_ratio:
            best_ratio, best_line = ratio, ln
    if best_line:
        return 2, _trim_snippet(best_line, max_len)
    return 0, ""


def search_custom_lyrics(q, limit=5):
    """Match the listener's own lyrics library by title, artist or lyric text."""
    qn = norm(q)
    if not qn:
        return []
    found = []
    for key, entry in list(load_custom_store().items()):
        if not isinstance(entry, dict) or not str(entry.get("text") or "").strip():
            continue
        title = str(entry.get("title") or "")
        artist = str(entry.get("artist") or "")
        tn, an = norm(title), norm(artist)
        text = str(entry.get("text") or "")
        _, plain = custom_lyrics_parts(text)
        score, snippet = lyric_match_snippet(plain or text, q)
        if qn == tn:
            rank = 5.0
        elif tn and qn in tn:
            rank = 4.0
        elif an and qn in an:
            rank = 3.0
        elif score:
            rank = 1.0 + score / 10.0
        else:
            continue
        found.append((rank, {
            "id": None,
            "custom": True,
            "customKey": key,
            "track": title,
            "artist": artist,
            "album": "",
            "duration": None,
            "synced": lrc_last_time(text) > 0,
            "instrumental": False,
            "snippet": snippet,
            "matched": bool(score),
            "lyricMatch": bool(score),
            "source": "custom",
        }))
    found.sort(key=lambda x: (-x[0], (x[1].get("track") or "").lower()))
    return [r for _, r in found[:limit]]


_cached_lyrics_norm = {}
_cached_lyrics_norm_lock = threading.Lock()


def _cached_plain_norm(tid, text):
    key = (str(tid), len(text))
    with _cached_lyrics_norm_lock:
        hit = _cached_lyrics_norm.get(key)
        if hit is not None and hit[0] == text:
            return hit[1]
    nt = norm(text)
    with _cached_lyrics_norm_lock:
        if len(_cached_lyrics_norm) > 1500:
            _cached_lyrics_norm.clear()
        _cached_lyrics_norm[key] = (text, nt)
    return nt


def search_cached_lyrics(q, limit=5):
    """Lyric text search over lyrics already looked up on this device."""
    qn = norm(q)
    if not qn:
        return []
    with _lyrics_lock:
        entries = list(_lyrics_mem.items()) + list(disk_cache().items())
    found = []
    seen = set()
    for key, entry in entries:
        if not isinstance(entry, dict):
            continue
        val = entry.get("value")
        if not isinstance(val, dict) or not val.get("found") or val.get("custom"):
            continue
        tid = val.get("id")
        if tid is None or str(tid) in seen:
            continue
        text = val.get("plain") or strip_lrc(val.get("synced")) or ""
        if not text:
            continue
        if qn not in _cached_plain_norm(tid, text):
            continue
        score, snippet = lyric_match_snippet(text, q)
        if not score:
            continue
        seen.add(str(tid))
        found.append((score, entry.get("at") or 0, {
            "id": tid,
            "track": val.get("track") or "",
            "artist": val.get("artist") or "",
            "album": val.get("album") or "",
            "duration": val.get("duration"),
            "synced": bool(val.get("synced")),
            "instrumental": bool(val.get("instrumental")),
            "snippet": snippet,
            "matched": True,
            "lyricMatch": True,
            "source": "cache",
        }))
    found.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [r for _, _, r in found[:limit]]


def _netease_highlight_snippet(lines, q):
    """Validate NetEase's highlighted lyric lines against the query."""
    cleaned = []
    for raw in (lines or []):
        s = str(raw or "").replace("\r", " ").replace("</b>", "").replace("<b>", "")
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            cleaned.append(s)
    if not cleaned:
        return 0, ""
    qn = norm(q)
    qtoks = qn.split()
    if not qn:
        return 0, ""
    joined = norm(" ".join(cleaned[:3]))
    if len(qtoks) <= 1:
        if len(qn) >= 3 and qn in joined:
            return 3, _trim_snippet(cleaned[0])
        return 0, ""
    lt = set(joined.split())
    shared = sum(1 for t in qtoks if t in lt)
    ratio = shared / len(qtoks)
    if shared >= min(2, len(qtoks)) and ratio >= 0.7:
        return (3 if ratio >= 0.999 else 2), _trim_snippet(cleaned[0])
    return 0, ""


def netease_lyric_search(q, limit=8):
    """Hit list from NetEase's lyric index (search type 1006)."""
    hits = []
    seen = set()

    def push(sid, name, artist, album, dur, score, snippet):
        if not sid or not name or not score or not snippet or sid in seen:
            return
        seen.add(sid)
        hits.append({
            "id": sid, "track": name, "artist": artist, "album": album,
            "duration": dur or None, "snippet": snippet, "score": score,
        })

    body = urllib.parse.urlencode({
        "s": q, "type": "1006", "limit": str(limit), "offset": "0", "total": "true",
    }).encode("utf-8")
    status, data = http_json(
        "https://music.163.com/api/cloudsearch/pc",
        method="POST",
        headers={**NETEASE_HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
        body=body,
        timeout=8,
    )
    songs = ((data or {}).get("result") or {}).get("songs") if isinstance(data, dict) and status == 200 else None
    if isinstance(songs, list):
        for s in songs:
            if not isinstance(s, dict):
                continue
            sid = str(s.get("id") or "")
            name = str(s.get("name") or "").strip()
            artists = ", ".join(
                str(a.get("name") or "") for a in (s.get("ar") or [])
                if isinstance(a, dict) and a.get("name")
            )
            album = ((s.get("al") or {}).get("name")) or ""
            dur = float(s.get("dt") or 0) / 1000.0
            score, snippet = _netease_highlight_snippet(s.get("lyrics") or [], q)
            push(sid, name, artists, album, dur, score, snippet)
        return hits[:limit]
    # Fallback: older endpoint also accepts type=1006 and returns lyrics.txt.
    url = "https://music.163.com/api/search/get?" + urllib.parse.urlencode({
        "s": q, "type": 1006, "limit": limit, "offset": 0,
    })
    status, data = http_json(url, headers=NETEASE_HEADERS, timeout=8)
    songs = ((data or {}).get("result") or {}).get("songs") if isinstance(data, dict) and status == 200 else None
    if not isinstance(songs, list):
        return []
    for s in songs:
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or "")
        name = str(s.get("name") or "").strip()
        artists = ", ".join(
            str(a.get("name") or "") for a in (s.get("artists") or [])
            if isinstance(a, dict) and a.get("name")
        )
        album = ((s.get("album") or {}).get("name")) or ""
        dur = float(s.get("duration") or 0) / 1000.0
        lyr = s.get("lyrics")
        text = lyr.get("txt") if isinstance(lyr, dict) else ""
        score, snippet = lyric_match_snippet(text or "", q)
        push(sid, name, artists, album, dur, score, snippet)
    return hits[:limit]


_LYRIC_HIT_CACHE = {}


def _resolve_lyric_hit(hit):
    """Prefer a verified LRCLIB entry for a NetEase lyric hit; otherwise keep its NetEase id."""
    artist = hit.get("artist") or ""
    title = hit.get("track") or ""
    dur = hit.get("duration") or 0
    hkey = (norm(title), norm(artist))
    with _SEARCH_CACHE_LOCK:
        cached = _LYRIC_HIT_CACHE.get(hkey)
    if cached is not None:
        out = dict(cached)
        out["snippet"] = hit.get("snippet") or ""
        return out
    ranked = []
    try:
        pa = primary_artist(artist) or artist
        res = lrclib_search_params({"track_name": title, "artist_name": pa}) if title else []
        if res:
            ranked = rank_candidates(res, artist, title, dur, hit.get("album") or "")
    except Exception:
        ranked = []
    if ranked:
        top = ranked[0]
        meta = {
            "id": top.get("id"),
            "track": top.get("trackName") or title,
            "artist": top.get("artistName") or artist,
            "album": top.get("albumName") or hit.get("album") or "",
            "duration": top.get("duration") or hit.get("duration"),
            "synced": bool(top.get("syncedLyrics")),
            "instrumental": bool(top.get("instrumental")),
            "snippet": "",
            "matched": True,
            "lyricMatch": True,
            "source": "lyrics",
        }
    else:
        meta = {
            "id": None,
            "neId": hit.get("id"),
            "track": title,
            "artist": artist,
            "album": hit.get("album") or "",
            "duration": hit.get("duration"),
            "synced": True,
            "instrumental": False,
            "snippet": "",
            "matched": True,
            "lyricMatch": True,
            "source": "netease",
        }
    with _SEARCH_CACHE_LOCK:
        if len(_LYRIC_HIT_CACHE) > 400:
            _LYRIC_HIT_CACHE.clear()
        _LYRIC_HIT_CACHE[hkey] = meta
    out = dict(meta)
    out["snippet"] = hit.get("snippet") or ""
    return out


def search_lyrics_online(q, limit=8):
    """NetEase lyric hits, each resolved to LRCLIB when a verified entry exists."""
    hits = netease_lyric_search(q, limit=max(limit, 10))
    if not hits:
        return []
    hits.sort(key=lambda h: (-h.get("score", 0),))
    unique = []
    seen = set()
    cap = min(limit, 6)
    for h in hits:
        k = (norm(h.get("track")), norm(h.get("artist")))
        if k in seen:
            continue
        seen.add(k)
        unique.append(h)
        if len(unique) >= cap:
            break
    if len(unique) == 1:
        return [_resolve_lyric_hit(unique[0])]
    with ThreadPoolExecutor(max_workers=min(3, len(unique))) as ex:
        return list(ex.map(_resolve_lyric_hit, unique))


def handle_search(query):
    q = (query.get("q") or "").strip()[:160]
    if not q:
        return {"results": []}
    qn = norm(q)
    cache_key = qn + "|cv" + custom_version()
    now = time.time()
    with _SEARCH_CACHE_LOCK:
        hit_cache = _SEARCH_CACHE.get(cache_key)
        if hit_cache and now - hit_cache[0] < SEARCH_CACHE_TTL:
            return {"results": hit_cache[1]}
    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_lr = ex.submit(lambda: lrclib_search(q)[:12])
        fut_ly = ex.submit(lambda: search_lyrics_online(q, limit=8))
        try:
            lr_items = fut_lr.result(timeout=20) or []
        except Exception:
            lr_items = []
        try:
            lyric_results = fut_ly.result(timeout=20) or []
        except Exception:
            lyric_results = []
    custom_results = search_custom_lyrics(q, limit=5)
    cached_results = search_cached_lyrics(q, limit=5)

    results = []
    by_id = {}
    by_song = {}
    by_ne = set()

    def skey(track, artist):
        return (norm(track), norm(artist))

    def attach(existing, r):
        if not existing.get("snippet") and r.get("snippet"):
            existing["snippet"] = r["snippet"]
            existing["matched"] = True
            existing["lyricMatch"] = True
        if r.get("synced") and not existing.get("synced") and not existing.get("custom"):
            existing["synced"] = True
        if r.get("duration") and not existing.get("duration"):
            existing["duration"] = r["duration"]

    def add(r):
        rid = r.get("id")
        rid_key = str(rid) if rid is not None else ""
        sk = skey(r.get("track"), r.get("artist"))
        if rid_key and rid_key in by_id:
            attach(by_id[rid_key], r)
            return
        if sk[0] and sk in by_song:
            attach(by_song[sk], r)
            return
        if r.get("neId") and str(r["neId"]) in by_ne:
            return
        results.append(r)
        if rid_key:
            by_id[rid_key] = r
        if sk[0]:
            by_song[sk] = r
        if r.get("neId"):
            by_ne.add(str(r["neId"]))

    for r in custom_results:
        add(r)
    for i in lr_items:
        if not isinstance(i, dict) or i.get("id") is None:
            continue
        add({
            "id": i.get("id"),
            "track": i.get("trackName") or "",
            "artist": i.get("artistName") or "",
            "album": i.get("albumName") or "",
            "duration": i.get("duration"),
            "synced": bool(i.get("syncedLyrics")),
            "instrumental": bool(i.get("instrumental")),
            "source": "lrclib",
        })
    for r in cached_results:
        add(r)
    for r in lyric_results:
        add(r)
    results = results[:18]
    with _SEARCH_CACHE_LOCK:
        if len(_SEARCH_CACHE) > 64:
            _SEARCH_CACHE.clear()
        _SEARCH_CACHE[cache_key] = (now, results)
    return {"results": results}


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


_loop_lock = threading.Lock()


def recognize_system_audio(seconds=8):
    """Listen to THIS PC's own audio output (WASAPI loopback, no microphone).

    For players / sites that do not reveal the song name on the same device
    (NhacCuaTui, web players...). The clip is written to a temporary WAV, sent
    to AudD and deleted right away. The microphone stays for audio that comes
    from another device.
    """
    token = load_config()["audd"]["apiToken"]
    if not token:
        return {"ok": False, "error": "not-configured"}
    if os.name != "nt":
        return {"ok": False, "error": "unsupported", "message": "Nghe trực tiếp âm thanh hệ thống chỉ hỗ trợ Windows."}
    try:
        seconds = int(seconds)
    except Exception:
        seconds = 8
    seconds = max(3, min(10, seconds))
    if not _loop_lock.acquire(blocking=False):
        return {"ok": False, "error": "busy", "message": "Đang nghe âm thanh máy rồi — đợi vài giây nhé."}
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix="loi-loop-", suffix=".wav")
        os.close(fd)
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(RECORD_SCRIPT), "-Seconds", str(seconds), "-Out", tmp],
                capture_output=True, timeout=seconds + 25, creationflags=CREATE_NO_WINDOW,
            )
            text = proc.stdout.decode("utf-8", errors="replace").strip()
            lines = [ln for ln in text.splitlines() if ln.strip()]
            cap = json.loads(lines[-1]) if lines else {}
        except Exception as exc:
            log(f"loopback capture failed: {exc}")
            return {"ok": False, "error": "capture", "message": "Không thu được âm thanh hệ thống. Thử lại nhé."}
        if not cap.get("ok"):
            log(f"loopback capture error: {cap.get('error')}")
            return {"ok": False, "error": "capture", "message": "Không thu được âm thanh hệ thống (kiểm tra loa/tai nghe đang bật)."}
        if cap.get("silent"):
            return {"ok": False, "error": "silent", "message": "Không nghe thấy âm thanh nào đang phát trên máy. Kiểm tra loa/tai nghe rồi thử lại nhé."}
        try:
            audio = Path(tmp).read_bytes()
        except Exception:
            return {"ok": False, "error": "capture", "message": "Không đọc được bản ghi âm thanh hệ thống."}
        result = recognize_audio(audio, "audio/wav")
        result["source"] = "system"
        return result
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except Exception:
                pass
        try:
            _loop_lock.release()
        except Exception:
            pass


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
# Self-update (GitHub Releases)
# --------------------------------------------------------------------------
# Checks the latest public release of kayce310/loi-lyrics, downloads the
# LoiBaiHat.exe asset to %APPDATA%\Loi\update, verifies its size and SHA-256
# (when GitHub provides the digest), then a tiny detached PowerShell helper
# swaps the running exe after this process exits and starts the new one with
# LOI_NO_OPEN=1 so the open app window can simply reload itself.

REPO_RELEASES_API = "https://api.github.com/repos/kayce310/loi-lyrics/releases/latest"
UPDATE_ASSET_NAME = "LoiBaiHat.exe"
UPDATE_DOWNLOAD_PREFIX = "https://github.com/kayce310/loi-lyrics/releases/download/"
UPDATE_CHECK_TTL = 6 * 3600
_update_lock = threading.Lock()
_update_cache = {"at": 0.0, "release": None}
_update_job = {"state": "idle", "percent": 0, "version": "", "message": "", "error": "", "file": None}

UPDATE_PS1 = r"""param([int]$OldPid,[string]$NewFile,[string]$Target)
try { Wait-Process -Id $OldPid -Timeout 25 -ErrorAction SilentlyContinue } catch {}
Start-Sleep -Milliseconds 500
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        Copy-Item -LiteralPath $NewFile -Destination $Target -Force -ErrorAction Stop
        $ok = $true
        break
    } catch {
        Start-Sleep -Milliseconds 500
    }
}
try { Remove-Item -LiteralPath $NewFile -Force -ErrorAction SilentlyContinue } catch {}
if ($ok) { $env:LOI_NO_OPEN = '1' }
# Nếu ghi đè thất bại (thư mục chỉ đọc, antivirus…), tệp cũ vẫn còn nguyên và
# được mở lại để ứng dụng không biến mất.
try { Start-Process -FilePath $Target } catch {}
try { Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue } catch {}
"""


def parse_app_version(text):
    m = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(text or ""))
    if not m:
        return None
    return tuple(int(x or 0) for x in m.groups())


def latest_release(force=False):
    now = time.time()
    with _update_lock:
        cached = _update_cache.get("release")
        if not force and cached is not None and now - _update_cache.get("at", 0) < UPDATE_CHECK_TTL:
            return cached
    req = urllib.request.Request(REPO_RELEASES_API, headers={
        "User-Agent": f"LoiBaiHat/{APP_VERSION}",
        "Accept": "application/vnd.github+json",
    })
    try:
        with urllib.request.urlopen(req, timeout=12) as res:
            data = json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Không kiểm tra được bản cập nhật mới.") from exc
    if not isinstance(data, dict) or not data.get("tag_name"):
        raise RuntimeError("Phản hồi cập nhật không hợp lệ.")
    tag = str(data.get("tag_name") or "").strip()
    asset = None
    for a in data.get("assets") or []:
        if isinstance(a, dict) and a.get("name") == UPDATE_ASSET_NAME:
            asset = a
            break
    if not asset:
        raise RuntimeError("Bản phát hành mới chưa có tệp LoiBaiHat.exe.")
    url = str(asset.get("browser_download_url") or "")
    if not url.startswith(UPDATE_DOWNLOAD_PREFIX):
        raise RuntimeError("Liên kết tải bản cập nhật không hợp lệ.")
    digest = str(asset.get("digest") or "")
    sha256 = digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else ""
    release = {
        "tag": tag,
        "version": tag.lstrip("vV"),
        "name": str(data.get("name") or tag),
        "notes": str(data.get("body") or "").strip()[:800],
        "pageUrl": str(data.get("html_url") or "https://github.com/kayce310/loi-lyrics/releases/latest"),
        "publishedAt": str(data.get("published_at") or ""),
        "asset": {
            "name": UPDATE_ASSET_NAME,
            "size": int(asset.get("size") or 0),
            "url": url,
            "sha256": sha256,
        },
    }
    with _update_lock:
        _update_cache["release"] = release
        _update_cache["at"] = now
    return release


def handle_update_check(query=None):
    force = str((query or {}).get("force") or "") == "1"
    try:
        rel = latest_release(force)
    except Exception as exc:
        return {"ok": False, "current": APP_VERSION, "error": str(exc) or "Không kiểm tra được bản cập nhật."}
    cur = parse_app_version(APP_VERSION) or (0,)
    lat = parse_app_version(rel.get("version")) or (0,)
    out = dict(rel)
    out.update({"ok": True, "current": APP_VERSION, "latest": rel.get("version"), "available": lat > cur})
    return out


def _download_update_asset(rel):
    asset = rel.get("asset") or {}
    url = str(asset.get("url") or "")
    expected_size = int(asset.get("size") or 0)
    expected_sha = str(asset.get("sha256") or "").lower()
    update_dir = APP_HOME / "update"
    target = update_dir / UPDATE_ASSET_NAME
    tmp = update_dir / (UPDATE_ASSET_NAME + ".download")
    try:
        update_dir.mkdir(parents=True, exist_ok=True)
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
        req = urllib.request.Request(url, headers={"User-Agent": f"LoiBaiHat/{APP_VERSION}"})
        hasher = hashlib.sha256()
        done = 0
        with urllib.request.urlopen(req, timeout=60) as res, open(tmp, "wb") as fh:
            total = int(res.headers.get("Content-Length") or expected_size or 0)
            while True:
                chunk = res.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
                hasher.update(chunk)
                done += len(chunk)
                pct = min(99, int(done * 100 / total)) if total else 0
                with _update_lock:
                    _update_job["percent"] = pct
        actual_size = tmp.stat().st_size
        if expected_size and actual_size != expected_size:
            raise RuntimeError("Tệp cập nhật tải về không đủ dung lượng.")
        if actual_size < 1024 * 1024:
            raise RuntimeError("Tệp cập nhật quá nhỏ.")
        if expected_sha and hasher.hexdigest().lower() != expected_sha:
            raise RuntimeError("Mã kiểm tra SHA-256 của bản cập nhật không khớp.")
        with open(tmp, "rb") as f:
            if f.read(2) != b"MZ":
                raise RuntimeError("Tệp cập nhật không phải ứng dụng Windows hợp lệ.")
        try:
            if target.exists():
                target.unlink()
        except Exception:
            pass
        tmp.replace(target)
        with _update_lock:
            _update_job.update({
                "state": "ready", "percent": 100, "version": rel.get("version") or "",
                "message": "", "error": "", "file": str(target),
            })
    except Exception as exc:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
        with _update_lock:
            _update_job.update({
                "state": "error", "percent": 0, "file": None,
                "error": str(exc) or "Tải bản cập nhật thất bại.",
            })


def handle_update_install():
    if not FROZEN:
        page = "https://github.com/kayce310/loi-lyrics/releases/latest"
        try:
            page = latest_release(False).get("pageUrl") or page
        except Exception:
            pass
        return {
            "ok": False, "error": "dev-mode", "pageUrl": page,
            "message": "Bản chạy từ mã nguồn — mở trang Releases để tải bản mới.",
        }
    try:
        rel = latest_release(False)
    except Exception as exc:
        return {"ok": False, "error": str(exc) or "Không kiểm tra được bản cập nhật."}
    cur = parse_app_version(APP_VERSION) or (0,)
    lat = parse_app_version(rel.get("version")) or (0,)
    if lat <= cur:
        return {"ok": False, "error": "up-to-date", "message": "Bạn đang dùng bản mới nhất."}
    with _update_lock:
        if _update_job.get("state") == "downloading":
            return {"ok": True, "already": True}
        _update_job.update({
            "state": "downloading", "percent": 0, "version": rel.get("version") or "",
            "message": "", "error": "", "file": None,
        })
    threading.Thread(target=_download_update_asset, args=(dict(rel),), daemon=True).start()
    return {"ok": True}


def handle_update_progress():
    with _update_lock:
        st = dict(_update_job)
    st.pop("file", None)
    return {
        "ok": True, "state": st.get("state") or "idle", "percent": st.get("percent") or 0,
        "version": st.get("version") or "", "message": st.get("message") or "",
        "error": st.get("error") or "", "current": APP_VERSION,
    }


def handle_update_apply():
    if not FROZEN:
        return {
            "ok": False, "error": "dev-mode",
            "message": "Bản chạy từ mã nguồn không tự ghi đè được — hãy tải bản mới trên GitHub.",
        }
    with _update_lock:
        st = dict(_update_job)
    if st.get("state") != "ready" or not st.get("file"):
        return {"ok": False, "error": "not-ready", "message": "Bản cập nhật chưa tải xong."}
    new_file = Path(st["file"])
    if not new_file.is_file():
        return {"ok": False, "error": "missing-file", "message": "Không tìm thấy tệp cập nhật."}
    target = Path(sys.executable).resolve()
    script = APP_HOME / "update" / "apply-update.ps1"
    try:
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(UPDATE_PS1, encoding="utf-8-sig")
        flags = getattr(subprocess, "DETACHED_PROCESS", 0x8) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
             "-File", str(script), "-OldPid", str(os.getpid()), "-NewFile", str(new_file), "-Target", str(target)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=flags, close_fds=True,
        )
    except Exception as exc:
        return {"ok": False, "error": str(exc) or "Không khởi động được trình cập nhật."}
    with _update_lock:
        _update_job["state"] = "applying"
    threading.Timer(1.0, lambda: os._exit(0)).start()
    return {"ok": True, "restarting": True}


# --------------------------------------------------------------------------
# HTTP server
# --------------------------------------------------------------------------

# Explicit MIME types for the web client: service workers refuse to register
# unless app.js/sw.js are served as JavaScript, and the PWA manifest needs
# application/manifest+json (Windows' registry mimetypes are unreliable).
STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}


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
        mime = STATIC_MIME.get(file.suffix.lower())
        if not mime:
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
            if path == "/api/custom":
                return self.send_json(custom_handle_get(query))
            if path == "/api/status":
                return self.send_json(sources_status(self.port))
            if path == "/api/update/check":
                return self.send_json(handle_update_check(query))
            if path == "/api/update/progress":
                return self.send_json(handle_update_progress())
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
            if parsed.path == "/api/recognize/system":
                if not self.is_loopback():
                    return self.send_json({"ok": False, "error": "forbidden", "message": "Nghe trực tiếp âm thanh hệ thống chỉ dùng được từ chính máy này."}, 403)
                payload = self.read_json_body() or {}
                seconds = payload.get("seconds", 8) if isinstance(payload, dict) else 8
                return self.send_json(recognize_system_audio(seconds))
            if parsed.path == "/api/config":
                if not self.is_loopback():
                    return self.send_json({"ok": False, "error": "Chỉ chỉnh được cài đặt từ chính máy này."}, 403)
                payload = self.read_json_body()
                if payload is None:
                    return self.send_json({"ok": False, "error": "Dữ liệu không hợp lệ."}, 400)
                result = handle_save_config(payload, self.port)
                return self.send_json(result, 200 if result.get("ok") else 400)
            if parsed.path == "/api/custom":
                payload = self.read_json_body(limit=600_000)
                if payload is None:
                    return self.send_json({"ok": False, "error": "Dữ liệu không hợp lệ."}, 400)
                result, status = custom_handle_save(payload)
                return self.send_json(result, status)
            if parsed.path == "/api/custom/delete":
                payload = self.read_json_body()
                if payload is None:
                    return self.send_json({"ok": False, "error": "Dữ liệu không hợp lệ."}, 400)
                return self.send_json(custom_handle_delete(payload))
            if parsed.path == "/api/update/install":
                if not self.is_loopback():
                    return self.send_json({"ok": False, "error": "Chỉ cập nhật được từ chính máy này."}, 403)
                return self.send_json(handle_update_install())
            if parsed.path == "/api/update/apply":
                if not self.is_loopback():
                    return self.send_json({"ok": False, "error": "Chỉ cập nhật được từ chính máy này."}, 403)
                return self.send_json(handle_update_apply())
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
    log(f"Lời bài hát đang chạy tại {url}")
    if FROZEN and os.environ.get("LOI_NO_OPEN") != "1":
        threading.Timer(0.7, lambda: open_app_window(url)).start()
    elif os.environ.get("OPEN_BROWSER") == "1":
        threading.Timer(0.6, lambda: open_app_window(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("Đã dừng.")


if __name__ == "__main__":
    main()
