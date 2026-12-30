<p align="center">
  <img src="docs/icon.png" width="104" height="104" alt="Lời bài hát logo">
</p>

<h1 align="center">Lời bài hát</h1>

<p align="center"><b>Know what's playing. See the lyrics right away.</b></p>

<p align="center">
  An open-source Windows and Android app that shows synced, line-by-line highlighted lyrics for everything you listen to —<br>
  music on your PC, a song playing in a café, music from your phone, or sound coming out of a speaker.
</p>

<p align="center">
  <a href="https://github.com/kayce310/loi-lyrics/releases/latest"><img src="https://img.shields.io/github/v/release/kayce310/loi-lyrics?style=flat-square&label=release&color=7c5cff" alt="Latest release"></a>
  <a href="https://github.com/kayce310/loi-lyrics/actions/workflows/build.yml"><img src="https://github.com/kayce310/loi-lyrics/actions/workflows/build.yml/badge.svg" alt="Build status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/kayce310/loi-lyrics?style=flat-square&color=38bdf8" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-2563eb?style=flat-square" alt="Windows 10 | 11">
  <img src="https://img.shields.io/badge/Android-7.0%2B-3DDC84?style=flat-square&logo=android&logoColor=white" alt="Android 7.0+">
  <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+">
</p>

<p align="center">
  <a href="README.md">Tiếng Việt</a> · <b>English</b>
</p>

![Lời bài hát on Windows](docs/screenshot.png)

**Lời bài hát** — Vietnamese for “Lyrics” — is a small, free and open-source app that shows synced lyrics for whatever is playing: YouTube or Spotify on your computer, a song in a café that you want to identify by listening, music from your phone, or audio coming from an external speaker. No account, no ads, no tracking.

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Download](#download)
- [How it works](#how-it-works)
- [Optional setup](#optional-setup)
- [Shortcuts](#shortcuts)
- [Tips and troubleshooting](#tips-and-troubleshooting)
- [Privacy](#privacy)
- [Build and test](#build-and-test)
- [Project structure](#project-structure)
- [Android](#android)
- [Contributing](#contributing)
- [Credits](#credits)
- [License](#license)

## Features

### Detecting what is playing

- **Every Windows media session** — Spotify, YouTube, Zing MP3, NhacCuaTui, Apple Music, VLC… any app or web player that exposes a media session. Each playing tab is its own source (`Edge (1)`, `Edge (2)`…).
- **Multiple sources at once** — pick a *preferred source*; when it stops (paused, app closed), the app falls back to another playing source and returns automatically when the preferred one resumes. Sources without a real title are ranked after identifiable ones.
- **Pages that only expose a generic title (NhacCuaTui, TikTok, Facebook, Instagram…)** — many web players and social networks do not give Windows a song title. Lời bài hát recognises the page title, never guesses lyrics from it, and offers *Listen directly to this PC* (identifies the actual audio), *Listen with the microphone* or *Search manually*.
- **Phone or another device** — connect Spotify (Web API, PKCE) or Last.fm to use what is playing on another device (Windows build).

### Synced lyrics and accuracy

- **Synced lyrics from [LRCLIB](https://lrclib.net)** — auto-scroll with the line being sung highlighted; the UI palette follows the album art.
- **Automatic confirmation before showing lyrics** — lyrics are shown only when title, artist and duration agree; when evidence is weak, Lời bài hát says "no lyrics found" and offers alternatives (re-listen to identify the song, add your own lyrics, search another version…) instead of showing another song's lyrics. When the matched lyrics agree on title + artist but the duration differs a lot (edited video, sped-up clip, live take without a matching entry), lyrics open as plain text with a notice and a **Vẫn bật đồng bộ** ("Sync anyway") button instead of auto-highlighting the wrong lines.
- **The right lyric version, not just the first hit** (Windows and Android) — LRCLIB can hold many uploads for one song (studio, live, remix, truncated). Lời bài hát scores every candidate by timestamp coverage, unusual gaps, line density, edition tags (live/remix/cover) and duration fit, so the complete, trustworthy version wins. The **Đổi bản lời (N)** ("Change lyric version") button lists the alternatives, remembers your choice per song, and shows a clear warning when the active version looks incomplete or mis-synced.
- **Multilingual YouTube title parsing** (Windows) — strips `(Official MV)`, `[Lyrics]`, `Clip Officiel`, `Ost. …`, splits `Artist - Song` / `Song | Artist`, K-pop/J-pop/C-pop quote styles, `VEVO` and `- Topic` channels…
- **YouTube playlist / compilation videos** (Windows) — for long videos without lyrics of their own, Lời bài hát finds the video (title + channel + duration), reads the timestamped tracklist in its description, shows the song at the current position and switches automatically when the video moves on (also when seeking back).
- **Live recordings and concerts** (Windows) — a matching live LRCLIB entry is used when available; otherwise lyrics are shown as plain text with a notice and can be re-aligned from the line being sung.
- **Tap-to-sync** — tap any line being sung to re-align lyrics from that line; offsets are stored per track (and per playlist segment). `−0.5s` / `+0.5s` buttons remain for fine tuning.
- **Optional NetEase Cloud Music fallback** (off by default, Windows) — used only when LRCLIB has no lyrics. NetEase's lyric index also powers the search box on both Windows and Android (even when the toggle is off); tapping a NetEase-only result loads its lyrics from NetEase.
- **Search by song title, artist or lyric phrase** — the search box accepts a phrase from the lyrics too (accents optional): it checks **your own lyrics library** and lyrics already looked up on this device first (Windows: cached lyrics; Android: up to the last 120 songs), then the NetEase Cloud Music lyric index and LRCLIB's title/artist catalogue. Results show the matching lyric line; tapping one opens synced lyrics from LRCLIB (or NetEase lyrics when LRCLIB does not have that song).
- **Copy lyrics**.

### Your own lyrics library

- **Add your own lyrics to any track** — plain text or LRC with `[00:12.50]` timestamps for synced highlighting. Stored locally, always preferred over online sources (including for songs opened from search results), editable or removable at any time, and applied again whenever the song comes from another source.

### Audio recognition (AudD)

- **Listen directly to this PC** (Windows) — captures 8 seconds of the system audio output (WASAPI loopback, no microphone) for same-device players that hide the song title; detects silence and tells you instead of uploading an empty clip.
- **Listen with the microphone** — for any audio playing out loud: on Android, hold the phone near the speaker in a café, restaurant or party; on Windows, for audio from another device.

### A real Android app (`LoiBaiHat-android.apk`)

- **Identify songs around you** — tap the microphone, record 8 seconds, Lời bài hát identifies title + artist and fetches synced lyrics.
- **Quick lyrics lookup for singing along** — type a song or artist and get synced lyrics; *Recent* history for quick access; launcher shortcuts **Find lyrics** and **Sing now**.
- **Automatic lyrics for phone playback** — after granting notification access once, Lời bài hát reads media sessions of **every music app and browser** (Spotify, YouTube Music, YouTube, Zing MP3, music players, Chrome, Cốc Cốc…, modded clients too) and **never reads notification content, messages or social apps**. It queries the system's active sessions directly, so auto-detect keeps working right after installing an update over the old version. Multiple sources get preference and automatic fallback.
- **Singing & livestream mode** — full-screen focus mode (screen kept awake) and **Float lyrics**: a draggable lyric overlay on top of other apps that follows playback or steps manually — handy for livestreams, recording videos and karaoke.
- **Smart lyric version selection** — the same trust scoring and **Đổi bản lời** version picker as Windows; the active version and your choice are remembered on the phone.
- **Your own lyrics**, **copy lyrics**, a dark one-handed UI. Details: [`docs/ANDROID.md`](docs/ANDROID.md) (Vietnamese).

### Interface and platforms

- Dark glass UI, colours derived from album art; *Recent* history with thumbnails; full-screen **focus mode**; respects `prefers-reduced-motion`.
- **One `LoiBaiHat.exe`** for Windows — no installation or Python required; or run it from source.
- **In-app self-update (Windows and Android)** — on launch the app checks GitHub Releases for a newer build and shows an **Cập nhật ngay** ("Update now") button (also available under *Cập nhật ứng dụng* in Settings). The Windows build downloads `LoiBaiHat.exe`, verifies its size and SHA-256, replaces the running file and restarts itself. The Android build downloads `LoiBaiHat-android.apk` (resuming an interrupted download), verifies SHA-256, package name, signing certificate (must match the installed app) and newer versionCode, then installs it through **PackageInstaller** — the same mechanism app stores use: the first time the app explains why and opens the "install unknown apps" page for Lời bài hát (required for any app that installs APKs on Android 8+); after that, on Android 12+, the update installs silently without another prompt and the app reopens itself. On **Xiaomi (MIUI/HyperOS)** the system blocks silent installs, so the app goes straight to the vendor's confirmation screen (tap Update/Install); other devices/ROMs that still require confirmation show Android's own dialog, and if a ROM refuses a silent session the app retries once through the confirmation screen with the same already-downloaded APK (no re-download). Your data, own lyrics and granted permissions are kept; a source checkout simply opens the Releases page.
- **Installable as an app (PWA)** in Edge/Chrome with "Find lyrics" and "Focus mode" shortcuts.

## Screenshots

| Change lyric version (Windows) | Phone (Android) |
| :---: | :---: |
| ![Change lyric version on Windows](docs/versions.png) | <img src="docs/mobile.png" width="260" alt="Lời bài hát on a phone"> |
| Studio, live and other lyric versions with duration, line count and coverage | Lyrics right under the now-playing card, with **Đổi bản lời** and **Float lyrics** for livestreams |

## Download

### Windows — `LoiBaiHat.exe`

**[Download the latest `LoiBaiHat.exe`](https://github.com/kayce310/loi-lyrics/releases/latest)** from the Releases page.

1. Double-click to run — the app opens in its own window (Edge/Chrome in app mode); nothing to install.
2. Requires Windows 10/11. Python is not needed for the `.exe`.
3. On first launch Windows SmartScreen may warn because the file is not code-signed — click **More info → Run anyway**.
4. When a new version is out, the app notifies you and updates itself in place (downloads `LoiBaiHat.exe` from GitHub Releases, verifies SHA-256, swaps the file and restarts — no manual download needed); *Cập nhật ứng dụng* in Settings also has check/update buttons.

To start Lời bài hát with Windows: press `Win + R`, type `shell:startup`, and drop a shortcut to `LoiBaiHat.exe` into that folder.

### Android — `LoiBaiHat-android.apk`

**[Download the latest `LoiBaiHat-android.apk`](https://github.com/kayce310/loi-lyrics/releases/latest)** (same Releases page, about 1 MB); requires Android 7.0 or newer.

1. Open the `.apk` on your phone; the first time, Android asks to allow **installing from unknown sources** — allow it for the file manager/browser you opened the file with, then tap **Install**.
2. Open **Lời bài hát**. To use *Identify songs*: open **Settings** (gear) and paste an AudD token (free trial available at [dashboard.audd.io](https://dashboard.audd.io/)), then tap **Save**.
3. Grant **Microphone** (identify songs), **Display over other apps** (for *Float lyrics*) and **Notification access** (for *Automatic lyrics from phone playback*) when asked. The app is still useful without them: search, your own lyrics and focus mode all work.

> **Updating:** Android builds since 1.6.0 share the same package (`app.loi.lyrics`) and signing key, so installing a newer APK over an older one keeps your AudD token, own lyrics, recent history and granted permissions. Since 1.8.0 the app checks for a newer release itself and offers **Cập nhật ngay** (or Settings → *Cập nhật ứng dụng*). Since 1.8.2 the Android build installs through `PackageInstaller` like an app store: you only need to allow **installing unknown apps** for Lời bài hát once (the app explains it in a dialog, then opens the right settings page); after that, on Android 12+, tapping **Cập nhật ngay** downloads, verifies the signature, installs silently and reopens the new version — no installer screen. **Xiaomi/Redmi/POCO (MIUI/HyperOS)** blocks silent installs: the app requests the vendor's confirmation screen instead, so you just tap **Update/Install** — it is still an in-place update that keeps your data and permissions. Android 11 and older, or ROMs that still require confirmation, show Android's own dialog. You can still download releases manually if you prefer. The display name is **Lời bài hát** (installer file `LoiBaiHat-android.apk`). If the home screen shows **“Cấp lại quyền tự nhận nhạc”** after an update, tap it and toggle **Lời bài hát** off and on under Notification access — no uninstall needed.

### Run from source (Windows)

Requires Python 3.9+ (standard library only, no extra packages):

```bat
python server.py
```

or double-click `start.bat`. Then open <http://127.0.0.1:4783>. The default port is `4783`; if it is busy the app tries the next one. Override it with the `PORT` environment variable.

### Install as a desktop app (PWA)

Open <http://127.0.0.1:4783> and click **Install app** in the address bar (or menu ⋯ → *Apps* → *Install this site as an app*). Lời bài hát gets its own icon, window and "Find lyrics" / "Focus mode" shortcuts. The service worker caches only the app shell using a network-first strategy; `/api/*` calls are never cached.

## How it works

1. **Detect the source** — on Windows, `scripts/now-playing.ps1` reads every media session through SMTC (other sources come from Spotify/Last.fm); on Android, `MediaSessionService` reads the system's media sessions. Hidden-title sources and real-world audio are handled by AudD recognition (loopback on Windows, microphone on the phone).
2. **Look up lyrics** — clean the title, search LRCLIB (and NetEase when enabled on Windows), always preferring your own lyrics library. For long YouTube videos without lyrics, the timestamped tracklist in the public description is used (Windows).
3. **Auto-confirm and pick the right version** — score title, artist and duration, then rank lyric candidates by content trust (timestamp coverage, unusual gaps, line density, live/remix/cover tags) so the most complete version wins; live recordings and playlist segments are handled separately on Windows.
4. **Display** — highlight the current line in real time; offsets and tap-to-sync adjustments are stored per track.

The Windows build is a small Python HTTP server (standard library only) serving a plain HTML/CSS/JS interface, packaged by PyInstaller into a single `LoiBaiHat.exe`. The Android build is a `WebView` bundling the same interface: `android/web/android.js` reimplements the `/api/*` endpoints on-device (LRCLIB, AudD, own lyrics), while `LoiBridge` and `MediaSessionService` provide networking, media sessions, microphone, clipboard and the floating lyric overlay — no server and no Gradle required.

## Optional setup

On **Windows**, open **Settings** (gear) — every section includes step-by-step instructions. On **Android**, Settings only needs an AudD token.

| Service | Used for | What you need | Build |
| --- | --- | --- | --- |
| **AudD** | 8-second audio recognition (system audio loopback or microphone) | API token from [dashboard.audd.io](https://dashboard.audd.io/) (trial available) | Windows, Android |
| **Spotify Web API** | What is playing on your phone or another device | Free Client ID from [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) (choose Web API); PKCE, no Client Secret needed | Windows |
| **Last.fm** | Alternative to Spotify if you scrobble from your phone | API key from [last.fm/api/account/create](https://www.last.fm/api/account/create) and your username | Windows |
| **NetEase Cloud Music** | Secondary lyrics source when LRCLIB has nothing (off by default) | Just flip the switch — unofficial web API, may change or stop working | Windows |

Why does Spotify need a Client ID? Spotify does not let other apps read the browser session — every app registers its own. Lời bài hát keeps this minimal: paste the Redirect URI shown by the app (copy button provided), paste the Client ID, click **Connect Spotify →** and **Agree** on Spotify's page.

Windows configuration lives in `config.json` (`%APPDATA%\Loi\config.json` for the `.exe` — the data folder keeps the legacy `Loi` name for upgrade compatibility); the Android AudD token is stored in the app's private storage on the phone. Environment variables (Windows) take precedence over the file:

| Variable | Purpose |
| --- | --- |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REDIRECT_URI` | Spotify application credentials |
| `LASTFM_API_KEY`, `LASTFM_USERNAME` | Last.fm account |
| `AUDD_API_TOKEN` | AudD token |
| `NETEASE_ENABLED=1` | Enable the NetEase lyrics fallback |
| `PORT`, `HOST` | Port (default `4783`) and bind address (default `127.0.0.1`) |
| `LOI_NO_OPEN=1`, `LOI_DEBUG=1`, `OPEN_BROWSER=1` | Do not open the app window, log requests, open in the default browser |

## Shortcuts

| Key | Action |
| --- | --- |
| `/` or `Ctrl+K` | Find a song |
| `M` | Identify audio with the microphone |
| `F` | Toggle focus mode |
| `[` / `]` | Show lyrics 0.5 s earlier / later |
| `C` | Copy lyrics |
| `Esc` | Close dialogs / leave focus mode |

On Android, the system **Back** button closes an open dialog first and then sends the app to the background; long-press the **Lời bài hát** icon on the home screen for the **Find lyrics** / **Sing now** shortcuts.

## Tips and troubleshooting

| Symptom | What to do |
| --- | --- |
| Nothing playing is detected | Start playback in your music app — many apps register a media session only while playing. On Android, enable **Automatic lyrics from phone playback** (notification access). |
| Music in TikTok, Facebook or Instagram videos finds no lyrics | These sites usually expose only the page title or video caption to the OS. Lời bài hát detects that and offers **Listen directly to this PC** (Windows) / **Listen with the microphone** (phone) to identify the actual song; the listen button is also on the "No lyrics found" screen. |
| Lyrics are out of sync | Tap the line being sung to re-align from there; fine-tune with `−0.5s` / `+0.5s` or `[` `]`. Offsets are remembered per track. |
| Lyrics look incomplete or wrong for the playing track | Tap **Đổi bản lời (N)** at the bottom of the lyrics panel to switch versions (full, live, …). Incomplete or mis-synced versions show a yellow warning; your choice is remembered per song. |
| No lyrics found | New releases may not be in LRCLIB yet. Try **Retry** (skip cache), **Search another version** (try an unaccented or English title), **Search on Google**, or add your own with **Add your own lyrics**. |
| No playlist "segment" bar | The video description has no timestamped tracklist (or YouTube did not return it). You can still use **Add your own lyrics**. |
| Microphone recognition fails | Move the phone/speaker closer, raise the volume, avoid noise and tap **Retry**. On Android, check Microphone permission in Phone settings → Apps → **Lời bài hát** → Permissions. |
| "No audio is playing on this PC" (Windows) | Check the speakers/headphones are on and playback is audible, then tap **Retry**. |
| "Float lyrics" does nothing (Android) | The first tap opens the system setting: allow **Display over other apps** for **Lời bài hát** and come back — the overlay appears automatically. |
| Several browser tabs are playing (Windows) | Each tab appears separately under **Playing sources** (`Edge (1)`, `Edge (2)`…); sources with hidden titles are ranked last in automatic mode. |
| Home screen shows “Cấp lại quyền tự nhận nhạc” after an Android update | Tap it and toggle **Lời bài hát** off and on under Notification access — no uninstall needed. |
| In-app update fails or cannot download | Check your connection and tap **Thử lại** (Retry; already-downloaded bytes are kept for resuming). On Android, if the app asks you to allow “installing unknown apps”, enable it for **Lời bài hát** and come back to finish installing. If it still fails, download the new file manually from the Releases page — your data and granted permissions are kept. |
| Spotify reports a Redirect URI error (Windows) | Make sure the Redirect URI in the Spotify Dashboard matches the one shown in Settings (use **Copy**). If you change the port, update the URI in the Dashboard as well. |

## Privacy

- **Local first** — the Windows build only listens on `127.0.0.1`; the Android build has no server at all. No telemetry, no ads, no accounts.
- **Network requests only when needed** — title, artist and duration to LRCLIB (and NetEase if enabled on Windows); search-box queries to LRCLIB and to the NetEase Cloud Music lyric index (unofficial web API — even when the NetEase toggle is off, for search only; tapping a NetEase result downloads its lyrics from NetEase); video title, channel and duration to YouTube for videos of 10+ minutes without lyrics to read the public description (Windows); the 8-second audio clip to AudD when you ask for recognition; data to Spotify/Last.fm when you connect them; requests to GitHub Releases when checking for or downloading an update (no song data or tokens are sent).
- **Data on your device** — Windows: your lyrics in `data/custom-lyrics.json`, tokens in `config.json`, lyrics cache in `data/` (`%APPDATA%\Loi` for the `.exe`); lyric version choices live in the browser's `localStorage`. Android: token, lyrics library, recent history and lyric version choices live in the app's private storage. Tokens are never sent anywhere except the service they belong to and are never embedded in the APK.
- **Android privacy** — Android's "Notification access" switch is app-wide, but Lời bài hát **never reads notification content**: it does not listen to notifications and only reads media sessions (title, artist, artwork, play state) of music apps and browsers; messages and social apps (Facebook, Zalo, Messenger, TikTok, Telegram, Gmail…) are skipped before any data is read. The microphone is captured directly with Android's `MediaRecorder` and only sent to AudD when you ask to identify a song.
- **Audio** — the 8-second clip is sent to AudD for recognition only and is not stored; the temporary recording (WAV on Windows, `.m4a` on Android) is deleted right after upload.

## Build and test

### Windows — `LoiBaiHat.exe`

Requires Python 3.9+, PyInstaller and Pillow (`pip install pyinstaller pillow` — Pillow is only used to re-render icons from `assets/logo.svg`; without Pillow or Edge/Chrome the script keeps the committed icons).

```bat
build.bat
```

or manually:

```bat
python tools\make_logo.py
python -m PyInstaller --noconfirm --clean Loi.spec
```

The result is `dist\LoiBaiHat.exe`, a single file that does not need Python. To change the logo, edit `assets/logo.svg` and run `python tools\make_logo.py` — it regenerates `assets/loi.ico`, `assets/loi-256.png`, `docs/icon.png`, all of `public/icons/` (192/512, maskable, Apple, `logo.svg`) and the Android mipmaps (`android/res/mipmap-*/`).

### Android — `LoiBaiHat-android.apk`

No Gradle, Node or Android Studio needed; requires **JDK 17+** and the **Android SDK** with platform `android-35` and build-tools `35.0.0` (installable via `sdkmanager`):

```bat
python android\build_apk.py --sdk "%ANDROID_SDK_ROOT%" --jdk "%JAVA_HOME%"
```

The result is `dist\LoiBaiHat-android.apk` (~1 MB), signed with `android/loi-release.keystore` (a public keystore committed on purpose so updates install over older versions). The Android version lives in `android/version.properties`. Architecture and limitations: [`docs/ANDROID.md`](docs/ANDROID.md) (Vietnamese).

### Tests

```bat
python -m unittest discover -s tests -p "test_*.py"
python tests\qa_live.py
```

- **107 offline unit tests** (`tests/test_matching.py`, `tests/test_search.py`, `tests/test_pwa.py`, `tests/test_update.py`): title parsing, lyrics auto-confirmation, trust-based lyric version selection (coverage, gaps, live/remix variants, incomplete-version warnings), live recordings, source preference, generic-title page detection (NhacCuaTui, TikTok, Facebook…), own lyrics library (including songs opened by `id`), NetEase, playlist tracklists, PKCE, lyric search (snippet matching, own library, cached lyrics, NetEase lyric index, merging/de-duplication, loading a NetEase lyric by id, UI/Android wiring), the PWA layer (manifest, service worker, MIME, mobile layout), the Android package (manifest, project files, `android.js` `/api/*` contract, versions) and in-app self-update (version comparison, download size/SHA-256 verification, Windows/Android install flow, UI wiring to the update endpoints).
- **Live QA corpus of 90 cases** (`tests/qa_live.py` + `tests/corpus.json`): 84 songs in 18 languages, 5 negative controls that must not match and 1 song with no data, using realistic YouTube titles, channels and durations. Latest run: **90/90 passed**. The 24-case realistic YouTube/Spotify metadata set also passes **24/24** on both the Windows and Android backends. Randomized QA on real YouTube/Spotify data (3 seeds × 40 samples per source via `random_qa.py`) found no wrong-song matches; remaining misses are compilations, karaoke/beat videos or covers with no LRCLIB lyrics.
- **CI** — [`.github/workflows/build.yml`](.github/workflows/build.yml) runs two jobs: `build` (Windows: unit tests, `LoiBaiHat.exe`) and `build-android` (Ubuntu + JDK 17 + Android SDK: `LoiBaiHat-android.apk`); pushing a `v*` tag attaches both files to the GitHub Release.

## Project structure

```text
loi/
├─ server.py                      HTTP server + API for Windows (Python, standard library only)
├─ public/                        plain HTML/CSS/JS interface (shared by Windows, PWA, Android)
│  ├─ manifest.webmanifest, sw.js PWA: installable app shell, network-first cache
│  └─ icons/                      icons rendered from assets/logo.svg
├─ scripts/
│  ├─ now-playing.ps1             reads Windows media sessions (SMTC)
│  └─ record-loopback.ps1         captures system audio output (WASAPI loopback)
├─ android/
│  ├─ AndroidManifest.xml         app.loi.lyrics, Android 7.0+ (minSdk 24, targetSdk 35)
│  ├─ build_apk.py                Gradle-free APK build (aapt2, javac, d8, zipalign, apksigner)
│  ├─ version.properties          versionName / versionCode / SDK levels
│  ├─ loi-release.keystore        public signing key so updates install in place
│  ├─ java/app/loi/lyrics/        MainActivity (WebView, permissions, floating overlay), LoiBridge, MediaSessionService
│  ├─ web/android.js              on-device backend: /api/now, /api/lyrics, /api/search, /api/custom, /api/recognize…
│  └─ res/                        system theme, adaptive icons, launcher shortcuts
├─ assets/
│  ├─ logo.svg                    single source of truth for the logo
│  └─ loi.ico, loi-256.png        app icons
├─ tools/make_logo.py             renders logo.svg → .ico, PNGs, PWA icons, Android mipmaps
├─ packaging/version_info.txt     Windows file metadata for LoiBaiHat.exe
├─ docs/
│  ├─ ANDROID.md                  Android app: features, architecture, build, limitations (Vietnamese)
│  └─ *.png                       README screenshots
├─ tests/                         unit tests + multilingual live QA corpus
├─ .github/workflows/build.yml    CI: LoiBaiHat.exe + LoiBaiHat-android.apk, attached to Releases on v* tags
├─ Loi.spec, build.bat, start.bat packaging and quick start
├─ config.example.json            sample configuration
├─ data/, config.json, loi.log    created at runtime (not committed)
└─ LICENSE                        MIT
```

## Android

**A ready-to-use APK is available** (`LoiBaiHat-android.apk`, Android 7.0+, ~1 MB) on the Releases page. It includes: microphone song identification (AudD) → title + synced lyrics; quick lyrics search for singing along; automatic lyrics for Spotify, YouTube Music and browser playback; trust-based lyric versions with the **Đổi bản lời** picker; your own lyrics library; **Float lyrics** — a draggable lyric overlay for livestreams and videos; launcher shortcuts *Find lyrics* / *Sing now*.

Not on Android yet: Spotify/Last.fm via Web API, the automatic NetEase fallback when LRCLIB has no lyrics (Android uses the NetEase lyric index only for the search box and to open lyrics from NetEase results), multi-segment YouTube playlist videos, direct system-audio capture. Architecture, permissions, build steps and testing notes are in [`docs/ANDROID.md`](docs/ANDROID.md) (Vietnamese).

## Contributing

Contributions are welcome — bug reports, feature ideas and pull requests alike.

- **Bugs / ideas** — open an [Issue](https://github.com/kayce310/loi-lyrics/issues) with the version, device/OS, the app or page that was playing and (on Windows) `loi.log` (`%APPDATA%\Loi\loi.log`).
- **Pull requests** — keep `server.py` on the Python standard library, keep the interface free of build steps, run the test suite before submitting; UI changes should include before/after screenshots.
- **Language** — the source code and UI are in Vietnamese; issues and pull requests are welcome in Vietnamese or English.

## Credits

- [LRCLIB](https://lrclib.net) — synced lyrics
- [AudD](https://audd.io) — audio recognition
- [Spotify Web API](https://developer.spotify.com/documentation/web-api), [Last.fm API](https://www.last.fm/api) — now-playing data
- NetEase Cloud Music — optional secondary lyrics source (unofficial web API)
- Playlist tracklists are read from public YouTube pages (no official API, no key) and may stop working if YouTube changes or blocks them

Lyrics belong to their respective authors and rights holders. Lời bài hát displays lyrics from LRCLIB or from the library you add yourself and is not affiliated with any of the services above.

## License

[MIT](LICENSE) — free to use, modify and share.

---

<sub>Tài liệu tiếng Việt: [README.md](README.md)</sub>
