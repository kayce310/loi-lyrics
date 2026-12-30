#!/usr/bin/env python3
"""Offline checks for the in-app self-update flow (Windows backend + UI wiring).

Run:  python -m unittest discover -s tests -p "test_*.py"

Network access is mocked (GitHub API payloads) or served from a loopback HTTP
server; nothing here replaces a running executable.
"""

import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402


def reset_update_state():
    with server._update_lock:
        server._update_cache["at"] = 0.0
        server._update_cache["release"] = None
        server._update_job.update({
            "state": "idle", "percent": 0, "version": "", "message": "",
            "error": "", "file": None,
        })


class FakeHttpResponse:
    def __init__(self, body, headers=None):
        self._body = body if isinstance(body, bytes) else body.encode("utf-8")
        self.headers = headers or {}

    def read(self, n=-1):
        if n is None or n < 0:
            out, self._body = self._body, b""
            return out
        out, self._body = self._body[:n], self._body[n:]
        return out

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class AssetServer:
    """Loopback HTTP server that serves one payload for update download tests."""

    def __init__(self, payload):
        self.payload = payload
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path != "/LoiBaiHat.exe":
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(parent.payload)))
                self.end_headers()
                try:
                    self.wfile.write(parent.payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/LoiBaiHat.exe"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def make_exe_payload(size=1_100_000):
    body = bytes((i * 31 + 7) % 251 for i in range(4096))
    data = b"MZ" + body
    reps = (size - len(data)) // len(body) + 1
    return (data + body * reps)[:size]


def make_release_payload(**overrides):
    base = {
        "tag_name": "v9.9.9",
        "name": "Lời bài hát v9.9.9",
        "body": "Ghi chú phát hành " * 120,
        "html_url": "https://github.com/kayce310/loi-lyrics/releases/tag/v9.9.9",
        "published_at": "2026-12-20T10:00:00Z",
        "assets": [{
            "name": "LoiBaiHat.exe",
            "size": 1_100_000,
            "browser_download_url": "https://github.com/kayce310/loi-lyrics/releases/download/v9.9.9/LoiBaiHat.exe",
            "digest": "sha256:" + "ab" * 32,
        }],
    }
    base.update(overrides)
    return base


class VersionParsingTests(unittest.TestCase):
    def test_parse_app_version(self):
        self.assertEqual(server.parse_app_version("v1.8.0"), (1, 8, 0))
        self.assertEqual(server.parse_app_version("1.7"), (1, 7, 0))
        self.assertEqual(server.parse_app_version("LoiBaiHat-2.0.1"), (2, 0, 1))
        self.assertEqual(server.parse_app_version("10.0.2"), (10, 0, 2))
        self.assertIsNone(server.parse_app_version(""))
        self.assertIsNone(server.parse_app_version("không rõ"))

    def test_status_reports_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(server, "APP_HOME", Path(tmp)):
                status = server.sources_status(4783)
        self.assertEqual(status["version"], server.APP_VERSION)
        self.assertRegex(status["version"], r"^\d+\.\d+\.\d+$")


class ReleaseLookupTests(unittest.TestCase):
    def setUp(self):
        reset_update_state()

    def tearDown(self):
        reset_update_state()

    def test_latest_release_parses_asset_and_digest(self):
        captured = {}

        def fake_urlopen(req, timeout=0):
            captured["url"] = req.full_url
            captured["ua"] = req.get_header("User-agent")
            return FakeHttpResponse(json.dumps(make_release_payload()))

        with mock.patch.object(server.urllib.request, "urlopen", fake_urlopen):
            rel = server.latest_release(force=True)
        self.assertEqual(captured["url"], server.REPO_RELEASES_API)
        self.assertIn("LoiBaiHat", captured["ua"])
        self.assertEqual(rel["tag"], "v9.9.9")
        self.assertEqual(rel["version"], "9.9.9")
        self.assertEqual(rel["asset"]["name"], "LoiBaiHat.exe")
        self.assertEqual(rel["asset"]["size"], 1_100_000)
        self.assertEqual(rel["asset"]["sha256"], "ab" * 32)
        self.assertTrue(rel["asset"]["url"].startswith(server.UPDATE_DOWNLOAD_PREFIX))
        self.assertLessEqual(len(rel["notes"]), 800)
        # Cached on the second call (no extra network hit).
        with mock.patch.object(server.urllib.request, "urlopen", side_effect=AssertionError("should use cache")):
            again = server.latest_release(force=False)
        self.assertEqual(again["version"], "9.9.9")

    def test_latest_release_rejects_foreign_download_url(self):
        bad = make_release_payload()
        bad["assets"][0]["browser_download_url"] = "https://evil.example/LoiBaiHat.exe"
        with mock.patch.object(server.urllib.request, "urlopen", return_value=FakeHttpResponse(json.dumps(bad))):
            with self.assertRaises(RuntimeError):
                server.latest_release(force=True)

    def test_latest_release_requires_windows_asset(self):
        bad = make_release_payload(assets=[{"name": "LoiBaiHat-android.apk", "size": 1}])
        with mock.patch.object(server.urllib.request, "urlopen", return_value=FakeHttpResponse(json.dumps(bad))):
            with self.assertRaises(RuntimeError):
                server.latest_release(force=True)

    def test_latest_release_network_failure_is_graceful(self):
        def boom(*a, **k):
            raise OSError("offline")

        with mock.patch.object(server.urllib.request, "urlopen", boom):
            with self.assertRaises(RuntimeError):
                server.latest_release(force=True)

    def test_check_reports_available_for_newer_tag_only(self):
        newer = {"tag": "v9.9.9", "version": "9.9.9", "name": "x", "notes": "", "pageUrl": "https://example", "publishedAt": "", "asset": {"name": "LoiBaiHat.exe", "size": 1, "url": "https://example", "sha256": ""}}
        with mock.patch.object(server, "latest_release", return_value=dict(newer)):
            res = server.handle_update_check({})
        self.assertTrue(res["ok"])
        self.assertTrue(res["available"])
        self.assertEqual(res["current"], server.APP_VERSION)
        self.assertEqual(res["latest"], "9.9.9")
        with mock.patch.object(server, "latest_release", return_value=dict(newer, tag="v0.0.1", version="0.0.1")):
            res2 = server.handle_update_check({"force": "1"})
        self.assertTrue(res2["ok"])
        self.assertFalse(res2["available"])
        with mock.patch.object(server, "latest_release", side_effect=RuntimeError("Không kiểm tra được bản cập nhật mới.")):
            res3 = server.handle_update_check({})
        self.assertFalse(res3["ok"])
        self.assertEqual(res3["current"], server.APP_VERSION)
        self.assertIn("Không kiểm tra được", res3["error"])


class UpdateDownloadTests(unittest.TestCase):
    def setUp(self):
        reset_update_state()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patcher = mock.patch.object(server, "APP_HOME", Path(self.tmp.name))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.payload = make_exe_payload()
        self.asset = AssetServer(self.payload)
        self.addCleanup(self.asset.close)

    def tearDown(self):
        reset_update_state()

    def release(self, **asset_overrides):
        asset = {
            "name": "LoiBaiHat.exe",
            "size": len(self.payload),
            "url": self.asset.url,
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        }
        asset.update(asset_overrides)
        return {"tag": "v9.9.9", "version": "9.9.9", "name": "x", "notes": "", "pageUrl": "https://example", "publishedAt": "", "asset": asset}

    def test_download_verifies_and_stores_asset(self):
        server._download_update_asset(self.release())
        prog = server.handle_update_progress()
        self.assertEqual(prog["state"], "ready")
        self.assertEqual(prog["percent"], 100)
        target = Path(self.tmp.name) / "update" / "LoiBaiHat.exe"
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), self.payload)
        self.assertNotIn("file", prog)

    def test_download_rejects_bad_sha256(self):
        server._download_update_asset(self.release(sha256="00" * 32))
        prog = server.handle_update_progress()
        self.assertEqual(prog["state"], "error")
        self.assertIn("SHA-256", prog["error"])
        self.assertFalse((Path(self.tmp.name) / "update" / "LoiBaiHat.exe").exists())

    def test_download_rejects_wrong_size(self):
        server._download_update_asset(self.release(size=len(self.payload) + 10))
        self.assertEqual(server.handle_update_progress()["state"], "error")
        self.assertFalse((Path(self.tmp.name) / "update" / "LoiBaiHat.exe").exists())

    def test_download_rejects_non_pe_file(self):
        junk = b"PK" + b"\x00" * (len(self.payload) - 2)
        junk_server = AssetServer(junk)
        self.addCleanup(junk_server.close)
        server._download_update_asset(self.release(
            url=junk_server.url, size=len(junk), sha256=hashlib.sha256(junk).hexdigest(),
        ))
        prog = server.handle_update_progress()
        self.assertEqual(prog["state"], "error")
        self.assertIn("Windows", prog["error"])

    def test_download_missing_asset_reports_error(self):
        server._download_update_asset(self.release(url=self.asset.url.replace("LoiBaiHat.exe", "missing.exe")))
        self.assertEqual(server.handle_update_progress()["state"], "error")


class UpdateInstallApplyTests(unittest.TestCase):
    def setUp(self):
        reset_update_state()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patcher = mock.patch.object(server, "APP_HOME", Path(self.tmp.name))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.payload = make_exe_payload()
        self.asset = AssetServer(self.payload)
        self.addCleanup(self.asset.close)

    def tearDown(self):
        reset_update_state()

    def release(self, version="9.9.9", url=None, tag=None):
        return {
            "tag": tag or f"v{version}", "version": version, "name": "x", "notes": "",
            "pageUrl": "https://example/release", "publishedAt": "",
            "asset": {
                "name": "LoiBaiHat.exe", "size": len(self.payload),
                "url": url or self.asset.url, "sha256": hashlib.sha256(self.payload).hexdigest(),
            },
        }

    def test_dev_mode_does_not_self_replace(self):
        with mock.patch.object(server, "FROZEN", False), \
             mock.patch.object(server, "latest_release", return_value=self.release()):
            res = server.handle_update_install()
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "dev-mode")
        self.assertEqual(res["pageUrl"], "https://example/release")
        self.assertEqual(server.handle_update_progress()["state"], "idle")

    def test_install_rejects_when_up_to_date(self):
        with mock.patch.object(server, "FROZEN", True), \
             mock.patch.object(server, "latest_release", return_value=self.release(version="0.0.1")):
            res = server.handle_update_install()
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "up-to-date")

    def test_apply_requires_downloaded_file(self):
        with mock.patch.object(server, "FROZEN", True):
            res = server.handle_update_apply()
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "not-ready")

    def test_full_install_then_apply_spawns_helper(self):
        spawned = {}
        timer_calls = {}

        class FakeTimer:
            def __init__(self, interval, fn, *a, **k):
                timer_calls.update({"interval": interval, "fn": fn})

            def start(self):
                timer_calls["started"] = True

        def fake_popen(cmd, **kwargs):
            spawned["cmd"] = cmd
            spawned["kwargs"] = kwargs
            return mock.MagicMock()

        with mock.patch.object(server, "FROZEN", True), \
             mock.patch.object(server, "latest_release", return_value=self.release()):
            res = server.handle_update_install()
            self.assertTrue(res["ok"])
            for _ in range(200):
                prog = server.handle_update_progress()
                if prog["state"] in ("ready", "error"):
                    break
                threading.Event().wait(0.02)
            self.assertEqual(prog["state"], "ready", prog.get("error"))
            with mock.patch.object(server.subprocess, "Popen", fake_popen), \
                 mock.patch.object(server.threading, "Timer", FakeTimer):
                applied = server.handle_update_apply()
        self.assertTrue(applied["ok"])
        self.assertTrue(applied["restarting"])
        cmd = spawned["cmd"]
        self.assertEqual(cmd[0], "powershell.exe")
        self.assertIn("-File", cmd)
        script = Path(cmd[cmd.index("-File") + 1])
        self.assertEqual(script.name, "apply-update.ps1")
        self.assertTrue(script.is_file())
        body = script.read_text(encoding="utf-8-sig")
        self.assertIn("Wait-Process", body)
        self.assertIn("Copy-Item", body)
        self.assertIn("Start-Process", body)
        self.assertIn("LOI_NO_OPEN", body)
        self.assertEqual(cmd[cmd.index("-OldPid") + 1], str(os.getpid()))
        self.assertEqual(cmd[cmd.index("-NewFile") + 1], str(Path(self.tmp.name) / "update" / "LoiBaiHat.exe"))
        self.assertEqual(cmd[cmd.index("-Target") + 1], str(Path(sys.executable).resolve()))
        self.assertEqual(timer_calls.get("interval"), 1.0)
        self.assertTrue(timer_calls.get("started"))
        self.assertEqual(server.handle_update_progress()["state"], "applying")

    def test_apply_reports_missing_file(self):
        with server._update_lock:
            server._update_job.update({"state": "ready", "file": str(Path(self.tmp.name) / "nope.exe")})
        with mock.patch.object(server, "FROZEN", True):
            res = server.handle_update_apply()
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "missing-file")


class UpdateUiWiringTests(unittest.TestCase):
    """Static checks that both clients are wired to the update endpoints/UI."""

    def test_shared_ui_has_update_controls_and_handlers(self):
        html = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        app = (ROOT / "public" / "app.js").read_text(encoding="utf-8")
        for element_id in (
            "updateBanner", "updateBannerText", "updateBannerInstall", "updateBannerDismiss",
            "updateSection", "appVersionNote", "updateStatusText", "updateProgressWrap",
            "updateProgressFill", "updateProgressLabel", "updateCheckBtn", "updateInstallBtn",
        ):
            self.assertIn(f'id="{element_id}"', html, f"missing #{element_id} in index.html")
        for needle in (
            "/api/update/check", "/api/update/install", "/api/update/progress", "/api/update/apply",
            "onUpdateStatus", "startUpdate", "checkForUpdates",
        ):
            self.assertIn(needle, app, f"app.js missing {needle}")
        self.assertIn("updateCheckBtn.addEventListener", app)
        self.assertIn("updateInstallBtn.addEventListener", app)
        self.assertIn("updateBannerInstall.addEventListener", app)
        self.assertIn("updateBannerDismiss.addEventListener", app)
        self.assertIn("setTimeout(() => checkForUpdates(false)", app)

    def test_android_backend_has_update_check_and_install_bridge(self):
        ajs = (ROOT / "android" / "web" / "android.js").read_text(encoding="utf-8")
        for needle in (
            "api.github.com/repos/kayce310/loi-lyrics/releases/latest",
            "LoiBaiHat-android.apk",
            "releases/download/",
            "'/api/update/check'",
            "version: appVersion()",
            "installUpdate",
            "N.installUpdate(url, sha)",
            "updateStatus(info)",
        ):
            self.assertIn(needle, ajs, f"android.js missing {needle}")
        java_dir = ROOT / "android" / "java" / "app" / "loi" / "lyrics"
        main_java = (java_dir / "MainActivity.java").read_text(encoding="utf-8")
        for needle in (
            "startUpdateInstall", "downloadUpdateApk", "SHA-256", "loi-update.apk",
            "ACTION_MANAGE_UNKNOWN_APP_SOURCES", "canRequestPackageInstalls",
            # Android app-store style self-update: PackageInstaller session, not an installer intent.
            "PackageInstaller", "setAppPackageName", "INSTALL_REASON_USER",
            "setRequireUserAction", "USER_ACTION_NOT_REQUIRED", "USER_ACTION_REQUIRED",
            "openWrite", "session.commit(pending.getIntentSender())",
            "STATUS_PENDING_USER_ACTION", "STATUS_FAILURE_ABORTED", "MY_PACKAGE_REPLACED",
            "getPackageArchiveInfo", "getApkContentsSigners", "sameSigners", "verifyUpdateApk",
            "conn.setRequestProperty(\"Range\"",
            # MIUI/HyperOS refuses silent sessions -> ask for the confirmation
            # screen there; other ROMs that refuse a quiet session get one retry
            # through the confirmation screen with the APK already verified.
            "isXiaomiRom", "ro.miui.ui.version.name", "updateForcePrompt",
            "updateSilentRequested", "updatePromptShown", "handleUpdateSessionFailure",
            "askUnknownSourcesPermission", "resumePendingUpdateInstall",
        ):
            self.assertIn(needle, main_java, f"MainActivity.java missing {needle}")
        for banned in ("application/vnd.android.package-archive", "UpdateFileProvider", "FLAG_GRANT_READ_URI_PERMISSION"):
            self.assertNotIn(banned, main_java, f"MainActivity.java should no longer use {banned}")
        manifest = (ROOT / "android" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("android.permission.REQUEST_INSTALL_PACKAGES", manifest)
        self.assertIn("android.permission.UPDATE_PACKAGES_WITHOUT_USER_ACTION", manifest)
        self.assertIn('android:name=".UpdateInstallReceiver"', manifest)
        self.assertIn("android.intent.action.MY_PACKAGE_REPLACED", manifest)
        self.assertNotIn("UpdateFileProvider", manifest)
        self.assertNotIn("app.loi.lyrics.updatefile", manifest)
        self.assertFalse((java_dir / "UpdateFileProvider.java").exists())
        receiver = (java_dir / "UpdateInstallReceiver.java").read_text(encoding="utf-8")
        for needle in (
            'ACTION_STATUS = "app.loi.lyrics.UPDATE_STATUS"',
            "Intent.ACTION_MY_PACKAGE_REPLACED", "PackageInstaller.EXTRA_STATUS",
            "STATUS_PENDING_USER_ACTION", "Intent.EXTRA_INTENT", "ctx.startActivity(confirm)",
        ):
            self.assertIn(needle, receiver, f"UpdateInstallReceiver.java missing {needle}")
        bridge = (java_dir / "LoiBridge.java").read_text(encoding="utf-8")
        self.assertIn("activity.startUpdateInstall(url, sha256Hex)", bridge)

    def test_android_update_confirmation_fallback_for_miui_and_oem_roms(self):
        java_dir = ROOT / "android" / "java" / "app" / "loi" / "lyrics"
        main_java = (java_dir / "MainActivity.java").read_text(encoding="utf-8")
        # Xiaomi ROMs reject USER_ACTION_NOT_REQUIRED; there the session must ask
        # for Android's normal confirmation screen instead of failing silently.
        self.assertIn("boolean usePrompt = Build.VERSION.SDK_INT < 31 || updateForcePrompt || isXiaomiRom();", main_java)
        self.assertIn("usePrompt\n                        ? PackageInstaller.SessionParams.USER_ACTION_REQUIRED\n                        : PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED", main_java)
        self.assertIn("updateSilentRequested = Build.VERSION.SDK_INT >= 31 && !usePrompt;", main_java)
        # While the confirmation screen is pending, the failure callback must know.
        self.assertIn("act.updatePromptShown = true;", main_java)
        # Quiet session refused before any dialog -> single retry with prompt, same APK.
        self.assertIn("boolean retryable = updateSilentRequested && !updatePromptShown && !updateForcePrompt", main_java)
        self.assertIn("updateForcePrompt = true;", main_java)
        self.assertIn("if (updateApkFile != null && updateApkFile.isFile()) commitUpdateSession();", main_java)
        # A retry for the same release reuses the already verified APK (no re-download).
        self.assertIn("target.equals(updateTargetVersion)", main_java)
        # The one-time Android permission step is explained in-app before opening Settings.
        self.assertIn("Bước 1/2", main_java)
        self.assertIn("\"Mở Cài đặt\"", main_java)
        # Updating in place keeps data/permissions (never an uninstall / fresh-install flow).
        for banned in ("deletePackage(", "ACTION_DELETE", "EXTRA_UNINSTALL_ALL_USERS", "clearApplicationUserData"):
            self.assertNotIn(banned, main_java, f"update flow must not use {banned}")

    def test_android_check_uses_cached_release_and_install_keeps_verification(self):
        ajs = (ROOT / "android" / "web" / "android.js").read_text(encoding="utf-8")
        self.assertIn("loi.android.updateCache", ajs)
        self.assertLess(ajs.index("function versionNewer"), ajs.index("async function handleUpdateCheck"))
        # Downloads must be pinned to this repository's release assets (both the
        # literal URL check in android.js and the pinned URL there).
        self.assertIn("https://github.com/kayce310/loi-lyrics/releases/download/", ajs)
        self.assertIn(r"https:\/\/github\.com\/kayce310\/loi-lyrics\/releases\/download\/", ajs)


if __name__ == "__main__":
    unittest.main()
