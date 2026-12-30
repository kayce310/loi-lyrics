#!/usr/bin/env python3
"""Builds the Lời bài hát Android app (dist/LoiBaiHat-android.apk) without Gradle.

The APK is a single WebView activity: the web UI from public/ is bundled as
assets, android/web/android.js is injected into index.html and talks to the
small Java bridge (LoiBridge + MediaSessionService + floating overlay).

Needs: JDK 17+ (javac, keytool) and the Android SDK with the platform and
build-tools listed in android/version.properties (aapt2, d8, zipalign,
apksigner). Pass --sdk / --jdk, or set ANDROID_SDK_ROOT / JAVA_HOME.

Usage:
    python android/build_apk.py [--sdk PATH] [--jdk PATH]
                                [--version-name X.Y.Z] [--version-code N]
"""

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANDROID = ROOT / "android"
PUBLIC = ROOT / "public"
BUILD = ANDROID / ".build"
DIST = ROOT / "dist"
KEYSTORE = ANDROID / "loi-release.keystore"
KS_PASS = "loi-lyrics"  # public sideload key, committed so app updates keep installing over old ones
KS_ALIAS = "loi"


def log(msg=""):
    print(msg, flush=True)


def run(cmd, cwd=None, quiet=False):
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        tail_o = (r.stdout or "")[-3000:]
        tail_e = (r.stderr or "")[-3000:]
        sys.stderr.write(tail_o + "\n" + tail_e + "\n")
        raise SystemExit(f"command failed ({r.returncode}): {cmd[0]}")
    if not quiet:
        out = (r.stdout or "").strip()
        if out:
            log(out[-700:])
    return r


def load_props():
    props = {}
    for line in (ANDROID / "version.properties").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            props[k.strip()] = v.strip()
    return props


def find_sdk(explicit):
    candidates = [explicit, os.environ.get("ANDROID_SDK_ROOT"), os.environ.get("ANDROID_HOME"),
                  os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"),
                  os.path.expanduser("~/Android/Sdk")]
    for c in candidates:
        if c and Path(c).is_dir():
            return Path(c).resolve()
    raise SystemExit("Android SDK not found — pass --sdk or set ANDROID_SDK_ROOT")


def find_jdk(explicit):
    candidates = [explicit, os.environ.get("JAVA_HOME")]
    javac = shutil.which("javac")
    if javac:
        candidates.append(str(Path(javac).resolve().parent.parent))
    for c in candidates:
        if c and (Path(c) / "bin" / ("javac.exe" if os.name == "nt" else "javac")).exists():
            return Path(c).resolve()
    raise SystemExit("JDK not found — pass --jdk or set JAVA_HOME")


def tool(jdk, name):
    exe = jdk / "bin" / (name + (".exe" if os.name == "nt" and name in ("java", "javac", "keytool") else ""))
    if not exe.exists():
        alt = jdk / "bin" / (name + ".exe")
        exe = alt if alt.exists() else exe
    if not exe.exists():
        raise SystemExit(f"missing JDK tool: {exe}")
    return exe


def pick_build_tools(sdk, wanted):
    base = sdk / "build-tools"
    if (base / wanted).is_dir():
        return base / wanted
    dirs = sorted([p for p in base.iterdir() if p.is_dir()], key=lambda p: [int(x) if x.isdigit() else 0 for x in p.name.split(".")])
    if not dirs:
        raise SystemExit("no build-tools installed in the Android SDK")
    return dirs[-1]


def pick_platform(sdk, wanted):
    base = sdk / "platforms"
    if (base / wanted / "android.jar").is_file():
        return base / wanted / "android.jar"
    dirs = sorted([p for p in base.iterdir() if (p / "android.jar").is_file()])
    if not dirs:
        raise SystemExit("no Android platform installed in the SDK (platforms;android-35)")
    return dirs[-1] / "android.jar"


def build_tool(bt, name):
    """Returns the command prefix for a build-tools binary (.bat via cmd.exe)."""
    exe = bt / (name + ".exe")
    if exe.exists():
        return [str(exe)]
    bat = bt / (name + ".bat")
    if bat.exists():
        return ["cmd", "/c", name + ".bat"]
    raise SystemExit(f"missing build-tools tool: {name}")


def call_bt(bt, name, args, quiet=False):
    if (bt / (name + ".exe")).exists():
        return run([str(bt / (name + ".exe"))] + args, quiet=quiet)
    if (bt / name).is_file():  # Linux / macOS SDK: plain executables
        return run([str(bt / name)] + args, quiet=quiet)
    return run(["cmd", "/c", name + ".bat"] + args, cwd=bt, quiet=quiet)


def prepare_assets(version_code):
    web = BUILD / "assets" / "web"
    if web.exists():
        shutil.rmtree(web)
    shutil.copytree(PUBLIC, web)
    native_js = ANDROID / "web" / "android.js"
    shutil.copyfile(native_js, web / "android.js")
    index = web / "index.html"
    html = index.read_text(encoding="utf-8")
    marker = '<script src="/app.js"></script>'
    if marker not in html:
        raise SystemExit("public/index.html no longer contains the app.js script tag")
    if '<script src="/android.js"></script>' not in html:
        html = html.replace(marker, '<script src="/android.js"></script>\n  ' + marker, 1)
    # Cache-bust the sub-resources with the versionCode: after an app update
    # WebView always fetches fresh JS/CSS instead of a cached copy.
    for asset in ("/style.css", "/app.js", "/android.js"):
        html = html.replace(f'"{asset}"', f'"{asset}?v={version_code}"')
    index.write_text(html, encoding="utf-8")


def ensure_arsc_uncompressed(apk):
    """Android 11+ refuses to install APKs whose resources.arsc is compressed."""
    with zipfile.ZipFile(apk) as zf:
        infos = zf.infolist()
        need = any(i.filename == "resources.arsc" and i.compress_type != zipfile.ZIP_STORED for i in infos)
        if not need:
            return
        data = {i.filename: zf.read(i.filename) for i in infos}
    tmp = apk.with_suffix(".tmp.apk")
    with zipfile.ZipFile(tmp, "w") as zf:
        for name, blob in data.items():
            comp = zipfile.ZIP_STORED if name == "resources.arsc" else zipfile.ZIP_DEFLATED
            zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = comp
            zf.writestr(zi, blob)
    tmp.replace(apk)


def add_dex(apk, dex_dir):
    dex = dex_dir / "classes.dex"
    if not dex.is_file():
        raise SystemExit("d8 did not produce classes.dex")
    with zipfile.ZipFile(apk, "a", zipfile.ZIP_DEFLATED) as zf:
        zf.write(dex, "classes.dex")


def main():
    props = load_props()
    ap = argparse.ArgumentParser()
    ap.add_argument("--sdk", default=None)
    ap.add_argument("--jdk", default=None)
    ap.add_argument("--version-name", default=props.get("versionName", "1.9.0"))
    ap.add_argument("--version-code", default=props.get("versionCode", "10900"))
    args = ap.parse_args()

    sdk = find_sdk(args.sdk)
    jdk = find_jdk(args.jdk)
    # d8.bat / apksigner.bat are wrappers around java — give them our JDK.
    os.environ["JAVA_HOME"] = str(jdk)
    os.environ["PATH"] = str(jdk / "bin") + os.pathsep + os.environ.get("PATH", "")
    android_jar = pick_platform(sdk, props.get("platform", "android-35"))
    bt = pick_build_tools(sdk, props.get("buildTools", "35.0.0"))
    min_sdk = props.get("minSdk", "24")
    target_sdk = props.get("targetSdk", "35")
    log(f"JDK: {jdk}")
    log(f"SDK: {sdk}")
    log(f"platform: {android_jar.name and android_jar.parent.name}  build-tools: {bt.name}")

    if BUILD.exists():
        shutil.rmtree(BUILD)
    for sub in ("assets", "gen", "classes", "dex"):
        (BUILD / sub).mkdir(parents=True, exist_ok=True)

    # 1) web assets + android.js injection
    prepare_assets(args.version_code)
    log("web assets bundled from public/ + android/web/android.js")

    # 2) resources + manifest -> base APK (generates R.java)
    res_zip = BUILD / "res.zip"
    call_bt(bt, "aapt2", ["compile", "--dir", str(ANDROID / "res"), "-o", str(res_zip)], quiet=True)
    base_apk = BUILD / "base.apk"
    call_bt(bt, "aapt2", [
        "link", "-o", str(base_apk), "-I", str(android_jar),
        "--manifest", str(ANDROID / "AndroidManifest.xml"),
        "-A", str(BUILD / "assets"), "--java", str(BUILD / "gen"),
        "--min-sdk-version", str(min_sdk), "--target-sdk-version", str(target_sdk),
        "--version-code", str(args.version_code), "--version-name", str(args.version_name),
        "--auto-add-overlay", str(res_zip),
    ], quiet=True)
    log(f"resources linked (version {args.version_name} / {args.version_code}, sdk {min_sdk}..{target_sdk})")

    # 3) Java -> .class
    sources = sorted(str(p) for p in (ANDROID / "java").rglob("*.java"))
    sources += sorted(str(p) for p in (BUILD / "gen").rglob("*.java"))
    classes = BUILD / "classes"
    run([tool(jdk, "javac"), "-encoding", "UTF-8", "--release", "8", "-Xlint:-options",
         "-classpath", str(android_jar), "-d", str(classes)] + sources, quiet=True)
    class_files = sorted(str(p) for p in classes.rglob("*.class"))
    log(f"javac: {len(sources)} source files -> {len(class_files)} classes")

    # 4) .class -> classes.dex
    dex_dir = BUILD / "dex"
    call_bt(bt, "d8", ["--release", "--lib", str(android_jar), "--min-api", str(min_sdk), "--output", str(dex_dir)] + class_files, quiet=True)
    log(f"d8: classes.dex {((dex_dir / 'classes.dex').stat().st_size / 1024):.0f} KB")

    # 5) package + align
    apk_dex = BUILD / "app-dex.apk"
    shutil.copyfile(base_apk, apk_dex)
    add_dex(apk_dex, dex_dir)
    ensure_arsc_uncompressed(apk_dex)
    aligned = BUILD / "app-aligned.apk"
    call_bt(bt, "zipalign", ["-f", "-p", "4", str(apk_dex), str(aligned)], quiet=True)

    # 6) sign (keystore is generated once and committed so updates install in place)
    if not KEYSTORE.exists():
        keytool = tool(jdk, "keytool")
        log("creating release keystore android/loi-release.keystore")
        run([keytool, "-genkeypair", "-keystore", str(KEYSTORE), "-storepass", KS_PASS, "-keypass", KS_PASS,
             "-alias", KS_ALIAS, "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
             "-dname", "CN=Loi, OU=Loi, O=Loi, C=VN", "-storetype", "PKCS12"], quiet=True)

    DIST.mkdir(exist_ok=True)
    out_apk = DIST / "LoiBaiHat-android.apk"
    if out_apk.exists():
        out_apk.unlink()
    call_bt(bt, "apksigner", ["sign", "--ks", str(KEYSTORE), "--ks-pass", f"pass:{KS_PASS}",
                              "--ks-key-alias", KS_ALIAS, "--min-sdk-version", str(min_sdk),
                              "--v1-signing-enabled", "true", "--v2-signing-enabled", "true", "--v3-signing-enabled", "true",
                              "--out", str(out_apk), str(aligned)], quiet=True)
    verify = call_bt(bt, "apksigner", ["verify", "--print-certs", str(out_apk)], quiet=True)
    log("apksigner verify: OK")
    for line in (verify.stdout or "").splitlines()[:2]:
        log("  " + line.strip())
    badging = call_bt(bt, "aapt2", ["dump", "badging", str(out_apk)], quiet=True).stdout or ""
    for line in badging.splitlines():
        if line.startswith(("package:", "sdkVersion:", "targetSdkVersion:", "launchable-activity:", "application-label:", "uses-permission:")):
            log("  " + line.strip())
    with zipfile.ZipFile(out_apk) as zf:
        names = zf.namelist()
        arsc = zf.getinfo("resources.arsc")
        log(f"  apk entries: {len(names)} | resources.arsc stored={arsc.compress_type == zipfile.ZIP_STORED} | classes.dex={'classes.dex' in names} | web/index.html={'assets/web/index.html' in names} | web/android.js={'assets/web/android.js' in names}")
    log(f"\nBuilt {out_apk} ({out_apk.stat().st_size / 1024 / 1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
