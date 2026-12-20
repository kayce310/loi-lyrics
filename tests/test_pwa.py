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


if __name__ == "__main__":
    unittest.main()
