#!/usr/bin/env python3
"""Offline checks for the installable web app (PWA) layer and the Android prep.

Run:  python -m unittest discover -s tests -p "test_*.py"
"""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
sys.path.insert(0, str(ROOT))
import server  # noqa: E402


class PwaTests(unittest.TestCase):
    def test_manifest_is_valid_and_icons_exist(self):
        manifest = json.loads((PUBLIC / "manifest.webmanifest").read_text(encoding="utf-8"))
        for key in ("name", "short_name", "start_url", "scope", "display", "theme_color", "background_color"):
            self.assertTrue(manifest.get(key), f"manifest missing {key}")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/")
        sizes = {(i.get("sizes"), i.get("purpose", "any")) for i in manifest["icons"]}
        self.assertIn(("192x192", "any"), sizes)
        self.assertIn(("512x512", "any"), sizes)
        self.assertIn(("512x512", "maskable"), sizes)
        for icon in manifest["icons"]:
            self.assertTrue((PUBLIC / icon["src"].lstrip("/")).is_file(), f"missing icon file {icon['src']}")
        self.assertTrue(manifest.get("shortcuts"))
        for sc in manifest["shortcuts"]:
            self.assertTrue(sc["url"].startswith("/?action="))

    def test_service_worker_shell_and_api_bypass(self):
        sw = (PUBLIC / "sw.js").read_text(encoding="utf-8")
        shell_block = re.search(r"const SHELL = \[(.*?)\];", sw, re.S)
        self.assertIsNotNone(shell_block, "SHELL list not found in sw.js")
        paths = re.findall(r"'([^']+)'", shell_block.group(1))
        self.assertIn("/", paths)
        self.assertIn("/app.js", paths)
        self.assertIn("/index.html", paths)
        for path in paths:
            if path == "/":
                path = "/index.html"
            self.assertTrue((PUBLIC / path.lstrip("/")).is_file(), f"sw.js caches missing file {path}")
        self.assertIn("/api/", sw)
        self.assertIn("network", sw.lower() + " " + sw)  # network-first documented
        self.assertRegex(sw, r"fetch\(req\)")

    def test_static_mime_types(self):
        self.assertTrue(server.STATIC_MIME[".js"].startswith("text/javascript"))
        self.assertTrue(server.STATIC_MIME[".webmanifest"].startswith("application/manifest+json"))
        self.assertTrue(server.STATIC_MIME[".css"].startswith("text/css"))
        self.assertEqual(server.STATIC_MIME[".svg"], "image/svg+xml")

    def test_index_wires_manifest_brand_and_mobile_meta(self):
        html = (PUBLIC / "index.html").read_text(encoding="utf-8")
        self.assertIn('rel="manifest" href="/manifest.webmanifest"', html)
        self.assertIn('viewport-fit=cover', html)
        self.assertIn('name="theme-color"', html)
        self.assertIn('rel="apple-touch-icon"', html)
        self.assertIn('rel="icon" type="image/svg+xml" href="/icons/logo.svg"', html)
        self.assertIn('/icons/icon-192.png', html)  # brand mark + cover placeholder use the real logo
        self.assertNotIn('♪', html.split('<script')[0])

    def test_app_registers_sw_and_uses_system_listen(self):
        js = (PUBLIC / "app.js").read_text(encoding="utf-8")
        self.assertIn("serviceWorker.register('/sw.js')", js)
        self.assertIn("window.isSecureContext", js)
        self.assertIn("/api/recognize/system", js)
        self.assertIn("handleAppShortcut", js)

    def test_lyrics_version_picker_ui_and_renamed_brand(self):
        html = (PUBLIC / "index.html").read_text(encoding="utf-8")
        js = (PUBLIC / "app.js").read_text(encoding="utf-8")
        css = (PUBLIC / "style.css").read_text(encoding="utf-8")
        manifest = json.loads((PUBLIC / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertIn("<title>Lời bài hát</title>", html)
        self.assertIn('class="brand-name">Lời bài hát</span>', html)
        self.assertEqual(manifest["short_name"], "Lời bài hát")
        self.assertIn('id="versionBtn"', html)
        self.assertIn('id="versionOverlay"', html)
        self.assertIn('id="versionList"', html)
        for needle in ("openVersionPicker", "renderVersionList", "pickVersion", "loi.versionPicks",
                       "params.set('prefer'", "data.lowQuality", "versionLabel"):
            self.assertIn(needle, js)
        self.assertIn(".version-item.selected", css)
        self.assertIn(".version-badge.warn", css)
        self.assertIn("/api/lyrics", js)  # existing contract untouched

    def test_mobile_breakpoint_keeps_lyrics_next_to_now_card(self):
        css = (PUBLIC / "style.css").read_text(encoding="utf-8")
        block = re.search(r"@media \(max-width: 980px\) \{(.*?)\n\}", css, re.S)
        self.assertIsNotNone(block)
        body = block.group(1)
        self.assertIn("minmax(0, 1fr)", body)   # no horizontal overflow on phones
        self.assertIn("display: contents", body)  # panels reorder below the lyrics
        self.assertRegex(body, r"\.now-card \{ order: 1")
        self.assertRegex(body, r"\.stage \{ order: 2")
        self.assertRegex(body, r"\.panel \{ order: 3")


class AndroidPackagingTests(unittest.TestCase):
    def test_android_project_files_present(self):
        manifest = (ROOT / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        for needle in ('package="app.loi.lyrics"', "android.service.notification.NotificationListenerService",
                       "RECORD_AUDIO", "SYSTEM_ALERT_WINDOW", "android.app.shortcuts", "@mipmap/ic_launcher",
                       "android:usesCleartextTraffic=\"false\""):
            self.assertIn(needle, manifest)
        for rel in ("android/build_apk.py", "android/web/android.js", "android/loi-release.keystore",
                    "android/version.properties", "android/java/app/loi/lyrics/MainActivity.java",
                    "android/java/app/loi/lyrics/LoiBridge.java", "android/java/app/loi/lyrics/MediaSessionService.java",
                    "android/res/mipmap-xxxhdpi/ic_launcher.png", "android/res/mipmap-xxxhdpi/ic_launcher_fg.png",
                    "android/res/mipmap-anydpi-v26/ic_launcher.xml", "android/res/xml/shortcuts.xml"):
            self.assertTrue((ROOT / rel).is_file(), f"missing {rel}")

    def test_android_backend_matches_web_contract(self):
        js = (ROOT / "android" / "web" / "android.js").read_text(encoding="utf-8")
        for needle in ("/api/status", "/api/config", "/api/now", "/api/lyrics", "/api/search", "/api/custom",
                       "/api/custom/delete", "/api/recognize", "https://lrclib.net/api/search", "https://api.audd.io/",
                       "overlayShow", "getNowPlaying", "window.__loiNative", "serviceWorker"):
            self.assertIn(needle, js)
        props = dict(line.split("=", 1) for line in (ROOT / "android" / "version.properties").read_text(encoding="utf-8").splitlines() if "=" in line)
        self.assertGreaterEqual(int(props["minSdk"]), 24)
        self.assertGreaterEqual(int(props["versionCode"]), 10000)
        self.assertEqual(int(props["versionCode"]) // 10000, int(props["versionName"].split(".")[0]))

    def test_android_styles_hide_desktop_only_settings(self):
        css = (PUBLIC / "style.css").read_text(encoding="utf-8")
        self.assertIn('body.platform-android .settings-section[data-platform="desktop"]', css)
        self.assertIn('body:not(.platform-android) .settings-section[data-platform="android"]', css)
        html = (PUBLIC / "index.html").read_text(encoding="utf-8")
        self.assertGreaterEqual(html.count('data-platform="desktop"'), 3)
        self.assertIn('data-platform="android"', html)
        self.assertIn('id="androidListenBtn"', html)
        self.assertIn('id="overlayBtn"', html)
        js = (PUBLIC / "app.js").read_text(encoding="utf-8")
        self.assertIn("/api/recognize/system", js)
        self.assertIn("overlayPayload", js)
        self.assertIn("maybeRefreshIdle", js)

    def test_android_permission_scope_is_music_and_browsers_only(self):
        svc = (ROOT / "android" / "java" / "app" / "loi" / "lyrics" / "MediaSessionService.java").read_text(encoding="utf-8")
        # notification content is never read...
        self.assertNotIn("onNotificationPosted", svc.replace("onNotificationPosted / onNotificationReminder", "").replace("onNotificationPosted / onRemoved", ""))
        self.assertNotIn("getActiveNotifications", svc.replace("getActiveNotifications()", ""))
        # ...only media sessions (never notification content), with messaging / social apps excluded
        for needle in ("isBlockedPackage", "KNOWN_MUSIC", "KNOWN_SOCIAL", "KNOWN_BROWSERS", "SOCIAL_PKG_RE",
                       "supportedAppsJson", "MediaMetadata", "addOnActiveSessionsChangedListener"):
            self.assertIn(needle, svc)
        for pkg in ("com.spotify.music", "com.google.android.apps.youtube.music", "com.google.android.youtube", "com.android.chrome"):
            self.assertIn(pkg, svc)
        for pkg in ("com.facebook.katana", "com.zing.zalo", "com.zhiliaoapp.musically", "org.telegram.messenger"):
            self.assertIn(pkg, svc)

    def test_android_updates_never_serve_stale_web_assets(self):
        activity = (ROOT / "android" / "java" / "app" / "loi" / "lyrics" / "MainActivity.java").read_text(encoding="utf-8")
        build = (ROOT / "android" / "build_apk.py").read_text(encoding="utf-8")
        self.assertIn("WebSettings.LOAD_NO_CACHE", activity)
        self.assertIn("no-store, no-cache", activity)
        self.assertIn("startUrl(", activity)
        self.assertIn('?v=', build)  # versioned style.css / app.js / android.js URLs
        self.assertIn("prepare_assets(args.version_code)", build)

    def test_android_media_sessions_use_blocklist_and_resync(self):
        # Reading every media session except messaging/social apps is what the
        # working 1.6.0 build did; an allow-list broke detection on Android 11+.
        manifest = (ROOT / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:name="com.spotify.music"', manifest)
        self.assertIn("android.intent.category.LAUNCHER", manifest)
        svc = (ROOT / "android" / "java" / "app" / "loi" / "lyrics" / "MediaSessionService.java").read_text(encoding="utf-8")
        self.assertIn("static boolean isBlockedPackage(Context ctx, String pkg)", svc)
        self.assertIn("SOCIAL_PKG_RE", svc)
        self.assertIn("KNOWN_SOCIAL", svc)
        self.assertIn("if (isBlockedPackage(this, c.getPackageName())) continue;", svc)  # attach
        self.assertIn("if (isBlockedPackage(ctx, pkg)) return null;", svc)  # snapFromController
        self.assertNotIn("isSupportedPackage(this, c.getPackageName())", svc)
        # Direct MediaSessionManager read does not depend on a bound listener
        # instance, so an over-the-top app update that leaves the permission
        # granted but the listener unbound still detects music immediately.
        self.assertIn("private static final Object LIVE_LOCK", svc)
        self.assertIn("getActiveSessions(new ComponentName(ctx, MediaSessionService.class))", svc)
        self.assertIn("NotificationListenerService.requestRebind(new ComponentName(ctx, MediaSessionService.class))", svc)
        self.assertIn("snapFromController", svc)
        self.assertIn("static String snapshotJson(Context ctx)", svc)
        # resync heartbeat + rebind recover from dropped callbacks
        self.assertIn("private final Runnable heartbeat", svc)
        self.assertIn("controllersChanged", svc)
        self.assertIn('root.put("enabled", access);', svc)
        self.assertIn('root.put("connected", (enabled && access) || liveOk);', svc)
        self.assertIn('root.put("live", liveOk);', svc)
        activity = (ROOT / "android" / "java" / "app" / "loi" / "lyrics" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn("NotificationListenerService.requestRebind", activity)
        self.assertIn("webView.clearCache(true)", activity)
        android_js = (ROOT / "android" / "web" / "android.js").read_text(encoding="utf-8")
        self.assertIn("mediaConnected", android_js)
        self.assertIn("getRegistrations", android_js)  # unregister any stale SW left by an older build
        self.assertIn("caches.delete", android_js)
        self.assertIn("n.live", android_js)
        app_js = (PUBLIC / "app.js").read_text(encoding="utf-8")
        self.assertIn("status.mediaConnected !== false", app_js)
        self.assertIn("Chưa kết nối", app_js)
        self.assertIn("Cấp lại quyền tự nhận nhạc", app_js)
        self.assertIn("chưa kết nối lại sau cập nhật", app_js)

    def test_android_native_microphone_pipeline(self):
        activity = (ROOT / "android" / "java" / "app" / "loi" / "lyrics" / "MainActivity.java").read_text(encoding="utf-8")
        bridge = (ROOT / "android" / "java" / "app" / "loi" / "lyrics" / "LoiBridge.java").read_text(encoding="utf-8")
        android_js = (ROOT / "android" / "web" / "android.js").read_text(encoding="utf-8")
        app_js = (PUBLIC / "app.js").read_text(encoding="utf-8")
        for needle in ("MediaRecorder", "MediaRecorder.AudioSource.MIC", "getMaxAmplitude", "requestNativeMic",
                       "notifyMicDone", "REQ_NATIVE_MIC", "takeNativeMic", "sendMicLevel", "mic-no-audio", "audio/mp4"):
            self.assertIn(needle, activity)
        self.assertNotIn("new AudioRecord(", activity)  # raw AudioRecord proved silent on some devices
        for needle in ("nativeMicWatchdog", "Micro không phản hồi", "mic-no-audio", "info.mime"):
            self.assertIn(needle, app_js)
        # noisy video-title fallback exists in both Android JS backend and Windows server
        self.assertIn("findFromNoisyTitle", android_js)
        self.assertIn("titleCandidates", android_js)
        self.assertIn("find_from_noisy_title", (ROOT / "server.py").read_text(encoding="utf-8"))
        for needle in ("recordMic", "stopMic", "takeMicRecording", "hasMicPermission", "supportedMusicApps"):
            self.assertIn(needle, bridge)
        for needle in ("micDone", "micLevel", "recordMic(seconds, token)", "supportedApps()"):
            self.assertIn(needle, android_js)
        for needle in ("nativeMicAvailable", "handleNativeMicDone", "startNativeRecording", "onMicDone", "updateAndroidSettings"):
            self.assertIn(needle, app_js)
        manifest = (ROOT / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:name="android.hardware.microphone" android:required="false"', manifest)
        self.assertIn("android.intent.category.BROWSABLE", manifest)


if __name__ == "__main__":
    unittest.main()
