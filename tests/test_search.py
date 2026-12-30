#!/usr/bin/env python3
"""Offline tests for the search box: songs, artists and lyric phrases.

Run:  python -m unittest discover -s tests -p "test_*.py"
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402


def reset_search_caches():
    with server._SEARCH_CACHE_LOCK:
        server._SEARCH_CACHE.clear()
        server._LYRIC_HIT_CACHE.clear()
    server._cached_lyrics_norm.clear()


class SnippetTests(unittest.TestCase):
    def test_phrase_match_ignores_diacritics_case_and_punctuation(self):
        text = "Mở đầu\nUh, áo da, kính đen khiến em mê tít\nVít ga, lắc vai"
        score, snippet = server.lyric_match_snippet(text, "ao da kinh den khien em me tit")
        self.assertEqual(score, 3)
        self.assertEqual(snippet, "Uh, áo da, kính đen khiến em mê tít")

    def test_lrc_timestamps_are_stripped_from_snippet(self):
        text = "[00:11.51]Uh, áo da, kính đen khiến em mê tít\n[00:15.01]Vít ga"
        score, snippet = server.lyric_match_snippet(text, "áo da kính đen")
        self.assertEqual(score, 3)
        self.assertEqual(snippet, "Uh, áo da, kính đen khiến em mê tít")

    def test_partial_line_needs_most_query_words(self):
        text = "đôi mi còn vương\nhôn nhau ở trên xe"
        score, snippet = server.lyric_match_snippet(text, "đôi mi nặng vương")
        self.assertEqual(score, 2)
        self.assertEqual(snippet, "đôi mi còn vương")
        # scattered words from unrelated lines are not a match
        self.assertEqual(server.lyric_match_snippet("không có gì ở đây cả", "không có bài nào như thế này đâu xyz"), (0, ""))

    def test_single_word_and_long_line_truncation(self):
        score, snippet = server.lyric_match_snippet("Move it like a superstar\nRide a supercar", "supercar")
        self.assertEqual(score, 3)
        self.assertEqual(snippet, "Ride a supercar")
        long_line = "a" * 200
        score, snippet = server.lyric_match_snippet(long_line, "aaa")
        self.assertEqual(score, 3)
        self.assertLessEqual(len(snippet), 140)
        self.assertTrue(snippet.endswith("…"))


class CustomLyricsSearchTests(unittest.TestCase):
    def setUp(self):
        reset_search_caches()
        self.old_custom = server._custom_cache
        server._custom_cache = {
            "tlinh|nếu lúc đó": {
                "key": "tlinh|nếu lúc đó", "title": "Nếu Lúc Đó", "artist": "tlinh", "updatedAt": 10,
                "text": "Nếu lúc đó em không buông tay\nNếu lúc đó anh không lung lay",
            },
            "binz|em": {
                "key": "binz|em", "title": "Em", "artist": "Binz", "updatedAt": 11,
                "text": "Một hai ba bốn\nAnh chỉ muốn ôm em thôi",
            },
        }

    def tearDown(self):
        server._custom_cache = self.old_custom

    def test_searches_title_artist_and_lyric_text(self):
        res = server.search_custom_lyrics("nếu lúc đó", limit=5)
        self.assertEqual(res[0]["track"], "Nếu Lúc Đó")
        self.assertTrue(res[0]["custom"])
        self.assertEqual(res[0]["id"], None)
        self.assertEqual(res[0]["source"], "custom")
        self.assertIn("Nếu lúc đó em không buông tay", res[0]["snippet"])
        # artist match
        artist_hits = server.search_custom_lyrics("binz", limit=5)
        self.assertEqual([r["track"] for r in artist_hits], ["Em"])
        # lyric-only phrase
        lyric_hits = server.search_custom_lyrics("chỉ muốn ôm em", limit=5)
        self.assertEqual(lyric_hits[0]["track"], "Em")
        self.assertEqual(lyric_hits[0]["snippet"], "Anh chỉ muốn ôm em thôi")
        # unknown query
        self.assertEqual(server.search_custom_lyrics("không khớp gì đâu xyz", limit=5), [])


class CachedLyricsSearchTests(unittest.TestCase):
    def setUp(self):
        reset_search_caches()
        self.old_mem, self.old_disk = server._lyrics_mem, server._disk_cache
        server._lyrics_mem = {}
        server._disk_cache = {
            "lr15|0|0|-|son tung m tp|supercar||154|p": {
                "at": 100, "value": {"found": True, "id": 42310466, "track": "SUPERCAR", "artist": "Sơn Tùng M-TP",
                                     "album": "SUPERCAR", "duration": 154.0, "synced": "[00:11.51]Uh, áo da, kính đen khiến em mê tít",
                                     "plain": "Uh, áo da, kính đen khiến em mê tít\nVít ga, lắc vai", "instrumental": False},
            },
            "lr15|0|1|-|a|b||10|p": {"at": 200, "value": {"found": False}},
            "lr15|0|0|-|c|d||10|p": {"at": 300, "value": {"found": True, "id": 9, "custom": True, "plain": "áo da kính đen"}},
        }

    def tearDown(self):
        server._lyrics_mem, server._disk_cache = self.old_mem, self.old_disk

    def test_finds_song_by_lyric_text_from_local_cache(self):
        res = server.search_cached_lyrics("áo da kính đen", limit=5)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["id"], 42310466)
        self.assertEqual(res[0]["track"], "SUPERCAR")
        self.assertEqual(res[0]["snippet"], "Uh, áo da, kính đen khiến em mê tít")
        self.assertTrue(res[0]["lyricMatch"])
        self.assertEqual(server.search_cached_lyrics("không có ở đây", limit=5), [])
        # duplicate entries in mem + disk collapse to one result
        server._lyrics_mem["lr15|0|0|-|x|supercar||154|p"] = {
            "at": 400, "value": dict(server._disk_cache["lr15|0|0|-|son tung m tp|supercar||154|p"]["value"]),
        }
        self.assertEqual(len(server.search_cached_lyrics("áo da kính đen", limit=5)), 1)


class NeteaseLyricSearchTests(unittest.TestCase):
    def setUp(self):
        reset_search_caches()

    def test_cloudsearch_highlights_become_snippets_and_loose_hits_are_rejected(self):
        payload = {"code": 200, "result": {"songs": [
            {"id": 1, "name": "SUPERCAR", "ar": [{"name": "Sơn Tùng M-TP"}], "al": {"name": "SUPERCAR"}, "dt": 154893,
             "lyrics": ["<b>áo da kính đen khiến em mê tít</b>", "vít ga lắc vai"]},
            {"id": 2, "name": "Unrelated", "ar": [{"name": "X"}], "al": {"name": "Y"}, "dt": 100000,
             "lyrics": ["<b>không có</b> gì <b>đâu</b>"]},
        ]}}

        def fake_json(url, method="GET", headers=None, body=None, timeout=15):
            self.assertEqual(method, "POST")
            self.assertIn("music.163.com/api/cloudsearch/pc", url)
            self.assertIn("type=1006", (body or b"").decode())
            return 200, payload

        with mock.patch.object(server, "http_json", fake_json):
            hits = server.netease_lyric_search("áo da kính đen khiến em mê tít", limit=8)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "1")
        self.assertEqual(hits[0]["track"], "SUPERCAR")
        self.assertEqual(hits[0]["artist"], "Sơn Tùng M-TP")
        self.assertEqual(hits[0]["snippet"], "áo da kính đen khiến em mê tít")
        self.assertAlmostEqual(hits[0]["duration"], 154.893)

    def test_falls_back_to_legacy_endpoint_with_lyrics_txt(self):
        calls = []

        def fake_json(url, method="GET", headers=None, body=None, timeout=15):
            calls.append(url)
            if "cloudsearch" in url:
                return 500, None
            return 200, {"code": 200, "result": {"songs": [
                {"id": 7, "name": "Nơi Này Có Anh", "artists": [{"name": "Sơn Tùng M-TP"}],
                 "album": {"name": "Nơi Này Có Anh"}, "duration": 260000,
                 "lyrics": {"txt": "em là ai từ đâu bước đến nơi đây dịu dàng chân phương"}},
            ]}}

        with mock.patch.object(server, "http_json", fake_json):
            hits = server.netease_lyric_search("em là ai từ đâu bước đến nơi đây", limit=8)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "7")
        self.assertIn("em là ai từ đâu bước", hits[0]["snippet"])
        self.assertTrue(any("api/search/get" in u for u in calls))

    def test_resolution_prefers_verified_lrclib_entry_else_keeps_netease_id(self):
        hit_ok = {"id": "101", "track": "SUPERCAR", "artist": "Sơn Tùng M-TP", "album": "SUPERCAR",
                  "duration": 154.0, "snippet": "áo da kính đen khiến em mê tít", "score": 3}
        hit_ne = {"id": "202", "track": "Rare Song", "artist": "Nobody Known", "album": "",
                  "duration": 200.0, "snippet": "một câu lời hiếm", "score": 3}
        lr_item = {"id": 42310466, "trackName": "SUPERCAR", "artistName": "Sơn Tùng M-TP",
                   "albumName": "SUPERCAR", "duration": 154.0, "syncedLyrics": "[00:11.51]x", "plainLyrics": "x"}

        def fake_params(params):
            if params.get("track_name") == "SUPERCAR":
                return [lr_item]
            return []

        with mock.patch.object(server, "netease_lyric_search", return_value=[hit_ok, hit_ne]), \
             mock.patch.object(server, "lrclib_search_params", fake_params):
            res = server.search_lyrics_online("áo da", limit=8)
        self.assertEqual(len(res), 2)
        self.assertEqual(res[0]["id"], 42310466)
        self.assertEqual(res[0]["source"], "lyrics")
        self.assertEqual(res[0]["snippet"], "áo da kính đen khiến em mê tít")
        self.assertIsNone(res[1]["id"])
        self.assertEqual(res[1]["neId"], "202")
        self.assertEqual(res[1]["source"], "netease")

    def test_duplicate_hits_are_resolved_once(self):
        dup = {"id": "1", "track": "Shape of You", "artist": "Ed Sheeran", "album": "÷", "duration": 233.7,
               "snippet": "shape of you", "score": 3}
        dup2 = dict(dup, id="2")
        calls = []

        def fake_params(params):
            calls.append(params)
            return [{"id": 999, "trackName": "Shape of You", "artistName": "Ed Sheeran", "albumName": "÷",
                     "duration": 233.0, "syncedLyrics": "[00:01.00]x", "plainLyrics": "x"}]

        with mock.patch.object(server, "netease_lyric_search", return_value=[dup, dup2]), \
             mock.patch.object(server, "lrclib_search_params", fake_params):
            res = server.search_lyrics_online("shape of you", limit=8)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["id"], 999)
        self.assertEqual(len(calls), 1)


class HandleSearchMergeTests(unittest.TestCase):
    def setUp(self):
        reset_search_caches()
        self.old_custom = server._custom_cache
        self.old_mem, self.old_disk = server._lyrics_mem, server._disk_cache
        server._custom_cache = {
            "mine|my song": {"key": "mine|my song", "title": "My Song", "artist": "Mine", "updatedAt": 5,
                             "text": "A unique line about the summer rain"},
        }
        server._lyrics_mem = {}
        server._disk_cache = {}

    def tearDown(self):
        server._custom_cache = self.old_custom
        server._lyrics_mem, server._disk_cache = self.old_mem, self.old_disk
        reset_search_caches()

    def test_merge_order_dedupe_snippets_and_netease_only(self):
        lr_items = [
            {"id": 10, "trackName": "Nơi Này Có Anh", "artistName": "Sơn Tùng M-TP", "albumName": "A",
             "duration": 260.0, "syncedLyrics": "x"},
            {"id": 11, "trackName": "Nơi Này Có Anh - Remix", "artistName": "Sơn Tùng M-TP", "albumName": "",
             "duration": 214.0, "syncedLyrics": "x"},
            {"id": 12, "trackName": "Other", "artistName": "Different", "albumName": "", "duration": 100.0},
        ]
        online = [
            {"id": 10, "track": "Nơi Này Có Anh", "artist": "Sơn Tùng M-TP", "album": "A", "duration": 260.0,
             "synced": True, "instrumental": False, "snippet": "em là ai từ đâu bước đến nơi đây", "matched": True,
             "lyricMatch": True, "source": "lyrics"},
            {"id": None, "neId": "777", "track": "Nơi Này Có Anh (Cover)", "artist": "Fan Singer", "album": "",
             "duration": 250.0, "synced": True, "instrumental": False, "snippet": "em là ai từ đâu",
             "matched": True, "lyricMatch": True, "source": "netease"},
        ]
        with mock.patch.object(server, "lrclib_search", return_value=lr_items), \
             mock.patch.object(server, "search_lyrics_online", return_value=online):
            out = server.handle_search({"q": "em là ai từ đâu bước đến nơi đây"})
        res = out["results"]
        self.assertEqual([r["id"] for r in res], [10, 11, 12, None])
        self.assertEqual(res[0]["snippet"], "em là ai từ đâu bước đến nơi đây")  # attached, not duplicated
        self.assertEqual(res[0]["source"], "lrclib")
        self.assertEqual(res[3]["neId"], "777")
        self.assertEqual(res[3]["source"], "netease")

    def test_custom_lyrics_first_and_same_song_from_lrclib_is_deduped(self):
        lr_items = [
            {"id": 50, "trackName": "My Song", "artistName": "Mine", "albumName": "Album",
             "duration": 200.0, "syncedLyrics": "x"},
            {"id": 51, "trackName": "Other Song", "artistName": "Someone", "albumName": "",
             "duration": 180.0, "syncedLyrics": None},
        ]
        with mock.patch.object(server, "lrclib_search", return_value=lr_items), \
             mock.patch.object(server, "search_lyrics_online", return_value=[]):
            res = server.handle_search({"q": "My Song"})["results"]
        self.assertTrue(res[0].get("custom"))
        self.assertEqual(res[0]["track"], "My Song")
        self.assertEqual(res[0]["customKey"], "mine|my song")
        # the LRCLIB copy of the same song collapses into the own-lyrics result
        self.assertEqual([r["id"] for r in res], [None, 51])
        self.assertEqual(res[0]["synced"], False)

    def test_search_results_are_cached_until_own_lyrics_change(self):
        calls = {"lr": 0, "ly": 0}

        def fake_lr(q):
            calls["lr"] += 1
            return []

        def fake_ly(q, limit=8):
            calls["ly"] += 1
            return []

        with mock.patch.object(server, "lrclib_search", fake_lr), \
             mock.patch.object(server, "search_lyrics_online", fake_ly):
            server.handle_search({"q": "some phrase"})
            server.handle_search({"q": "some phrase"})
            self.assertEqual(calls, {"lr": 1, "ly": 1})
            # editing own lyrics changes custom_version -> search cache bypassed
            server._custom_cache["x|y"] = {"key": "x|y", "title": "Y", "artist": "X", "text": "some phrase", "updatedAt": 99}
            res = server.handle_search({"q": "some phrase"})["results"]
            self.assertEqual(calls, {"lr": 2, "ly": 2})
            self.assertEqual(res[0]["customKey"], "x|y")

    def test_result_cap_and_empty_query(self):
        self.assertEqual(server.handle_search({"q": "   "}), {"results": []})
        many = [{"id": i, "trackName": f"Song {i}", "artistName": f"Artist {i}", "duration": 100 + i,
                 "syncedLyrics": "x"} for i in range(1, 30)]
        online = [{"id": None, "neId": str(900 + i), "track": f"Lyric Hit {i}", "artist": f"Singer {i}",
                   "album": "", "duration": 200.0, "synced": True, "instrumental": False,
                   "snippet": "matched line", "matched": True, "lyricMatch": True, "source": "netease"}
                  for i in range(1, 9)]
        with mock.patch.object(server, "lrclib_search", return_value=many), \
             mock.patch.object(server, "search_lyrics_online", return_value=online):
            res = server.handle_search({"q": "song"})["results"]
        self.assertEqual(len(res), 18)


class HandleLyricsNeteaseIdTests(unittest.TestCase):
    def setUp(self):
        reset_search_caches()
        self.old_mem, self.old_disk = server._lyrics_mem, server._disk_cache
        self.old_save = server.save_disk_cache
        self.old_custom = server._custom_cache
        server._lyrics_mem, server._disk_cache = {}, {}
        server._custom_cache = {}
        server.save_disk_cache = lambda: None

    def tearDown(self):
        server._lyrics_mem, server._disk_cache = self.old_mem, self.old_disk
        server.save_disk_cache = self.old_save
        server._custom_cache = self.old_custom

    def test_ne_id_loads_netease_lyrics_but_own_lyrics_win(self):
        lrc = "[00:10.00]First line\n[00:20.00]Second line\n[00:30.00]Third line"
        with mock.patch.object(server, "netease_lyric", return_value=lrc) as nl:
            res = server.handle_lyrics({"ne": "123456", "artist": "Rare Singer", "title": "Rare Song", "duration": "180"})
            self.assertTrue(res["found"])
            self.assertEqual(res["provider"], "NetEase")
            self.assertIsNone(res["id"])
            self.assertEqual(res["neId"], "123456")
            self.assertEqual(len(str(res["synced"] or "").splitlines()), 3)
            self.assertIn("First line", str(res["synced"] or ""))
            self.assertIn("First line", res["plain"])
            self.assertEqual(nl.call_count, 1)
            # cached on second call
            res2 = server.handle_lyrics({"ne": "123456", "artist": "Rare Singer", "title": "Rare Song", "duration": "180"})
            self.assertTrue(res2["found"])
            self.assertEqual(nl.call_count, 1)
            # own lyrics library wins for the same track
            server._custom_cache["rare singer|rare song"] = {
                "key": "rare singer|rare song", "title": "Rare Song", "artist": "Rare Singer",
                "text": "My own words", "updatedAt": 1,
            }
            res3 = server.handle_lyrics({"ne": "123456", "artist": "Rare Singer", "title": "Rare Song", "duration": "180", "fresh": "1"})
            self.assertTrue(res3.get("custom"))
            self.assertEqual(res3["plain"], "My own words")
            self.assertEqual(nl.call_count, 1)


class SearchUiWiringTests(unittest.TestCase):
    def test_shared_ui_renders_lyric_snippets_and_passes_ne_id(self):
        html = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        app = (ROOT / "public" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "public" / "style.css").read_text(encoding="utf-8")
        self.assertIn("Tên bài, ca sĩ hoặc lời bài hát", html)
        self.assertIn("result-lyric", css)
        for needle in (
            "r.snippet", "result-lyric", "khớp lời", "kho của bạn", "neId: r.neId",
            "params.set('ne'", "neId: track.neId || null",
        ):
            self.assertIn(needle, app, f"app.js missing {needle}")

    def test_android_search_has_lyric_sources(self):
        ajs = (ROOT / "android" / "web" / "android.js").read_text(encoding="utf-8")
        for needle in (
            "LYRICS_INDEX_KEY", "lyricMatchSnippet", "searchCustomLyrics", "indexLyricsResult",
            "searchCachedLyrics", "neteaseLyricSearchJS", "type=1006", "cloudsearch/pc",
            "cleanNeteaseLrc", "resolveLyricHitJS", "searchLyricsOnlineJS",
            "searchLyricsOnlineJS(q, 8)", "customResults.forEach(add)", "cachedLyrics.forEach(add)", "online.forEach(add)",
            "if (/^\\d+$/.test(neRaw))", "music.163.com/api/song/lyric?id=",
        ):
            self.assertIn(needle, ajs, f"android.js missing {needle}")


if __name__ == "__main__":
    unittest.main()
