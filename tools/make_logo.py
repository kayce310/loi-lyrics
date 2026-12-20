#!/usr/bin/env python3
"""Rasterises assets/logo.svg into the app icon, Windows .ico, README icon and
PWA / Android icons (public/icons/).

The icons are committed to the repo, so this only needs to be re-run when
assets/logo.svg changes.

Needs: Microsoft Edge or Chrome (headless screenshot of the SVG) and Pillow
(`pip install pillow`). Run:  python tools/make_logo.py

If Edge/Chrome or Pillow is missing the committed icons are left untouched
(the script still exits 0 so the Windows build keeps working).
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - only on machines without Pillow
    Image = None

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "assets" / "logo.svg"
ASSETS = ROOT / "assets"
DOCS = ROOT / "docs"
ICONS = ROOT / "public" / "icons"
ANDROID_RES = ROOT / "android" / "res"


def find_browser():
    if os.name == "nt":
        candidates = [
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
            shutil.which("msedge"),
            shutil.which("chrome"),
        ]
    else:
        candidates = [
            shutil.which("chromium"),
            shutil.which("chromium-browser"),
            shutil.which("google-chrome"),
            shutil.which("msedge"),
        ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def rasterise(browser, out_png):
    """Render assets/logo.svg headlessly with a transparent background (512 px)."""
    if out_png.exists():
        out_png.unlink()
    # the SVG is 256 CSS px; render at 256 css px with 2x DPR -> 512 device px
    args = [
        browser,
        "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
        "--default-background-color=00000000",
        "--force-device-scale-factor=2",
        "--window-size=256,256",
        f"--screenshot={out_png}",
        SVG.as_uri(),
    ]
    subprocess.run(args, check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    img = Image.open(out_png).convert("RGBA")
    if img.size != (512, 512):
        img = img.resize((512, 512), Image.LANCZOS)
    return img


def full_bleed(icon, size, crop_ratio=0.80):
    """Maskable / Apple icon: crop the centre of the tile so the artwork bleeds
    to every edge (the launcher applies its own mask — no double frame) while
    the note stays well inside Android's circular safe zone."""
    w = icon.size[0]
    c = int(round(w * crop_ratio))
    off = (w - c) // 2
    crop = icon.crop((off, off, off + c, off + c))
    return crop.resize((size, size), Image.LANCZOS)


def main():
    outputs = [
        ASSETS / "loi.ico", ASSETS / "loi-256.png", DOCS / "icon.png",
        ICONS / "icon-192.png", ICONS / "icon-512.png", ICONS / "logo.svg",
        ICONS / "icon-maskable-192.png", ICONS / "icon-maskable-512.png",
        ICONS / "apple-touch-icon.png",
    ]
    browser = find_browser()
    if Image is None or not browser:
        reason = "thiếu Pillow (pip install pillow)" if Image is None else "không tìm thấy Edge/Chrome"
        if all(p.exists() for p in outputs):
            print(f"make_logo: {reason} — giữ nguyên bộ icon đã commit.")
            return 0
        print(f"make_logo: {reason} và chưa có icon nào được tạo.", file=sys.stderr)
        return 1

    ASSETS.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    ICONS.mkdir(parents=True, exist_ok=True)

    try:
        with tempfile.TemporaryDirectory(prefix="loi-logo-") as tmp:
            base = rasterise(browser, Path(tmp) / "logo-512.png")  # 512 px RGBA

        # Windows exe / taskbar icon: multi-size .ico
        ico_sizes = [256, 128, 64, 48, 32, 24, 16]
        base.resize((256, 256), Image.LANCZOS).save(ASSETS / "loi.ico", format="ICO", sizes=[(s, s) for s in ico_sizes])

        # PNG assets
        base.resize((256, 256), Image.LANCZOS).save(ASSETS / "loi-256.png")
        base.resize((256, 256), Image.LANCZOS).save(DOCS / "icon.png")

        # PWA / Android icons
        shutil.copyfile(SVG, ICONS / "logo.svg")
        base.resize((512, 512), Image.LANCZOS).save(ICONS / "icon-512.png")
        base.resize((192, 192), Image.LANCZOS).save(ICONS / "icon-192.png")
        # maskable: full-bleed artwork, note inside the circular safe zone
        full_bleed(base, 512, crop_ratio=0.80).save(ICONS / "icon-maskable-512.png")
        full_bleed(base, 192, crop_ratio=0.80).save(ICONS / "icon-maskable-192.png")
        full_bleed(base, 180, crop_ratio=0.84).save(ICONS / "apple-touch-icon.png")

        # Android launcher icons: legacy PNGs + adaptive-icon foreground layers
        # (108 dp canvas, the note stays inside the 72 dp safe zone).
        for density, scale in {"mdpi": 1.0, "hdpi": 1.5, "xhdpi": 2.0, "xxhdpi": 3.0, "xxxhdpi": 4.0}.items():
            folder = ANDROID_RES / f"mipmap-{density}"
            folder.mkdir(parents=True, exist_ok=True)
            legacy = int(round(48 * scale))
            base.resize((legacy, legacy), Image.LANCZOS).save(folder / "ic_launcher.png")
            fg = int(round(108 * scale))
            full_bleed(base, fg, crop_ratio=0.80).save(folder / "ic_launcher_fg.png")
    except Exception as exc:  # headless browser hiccup: keep the committed icons
        if all(p.exists() for p in outputs):
            print(f"make_logo: không kết xuất được ({exc}) — giữ nguyên bộ icon đã commit.")
            return 0
        raise

    print("logo rendered:", ", ".join(str(p.relative_to(ROOT)) for p in outputs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
