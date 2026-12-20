#!/usr/bin/env python3
"""Offline unit tests for the YouTube -> (artist, song) parsing and scoring.

Run:  python -m unittest discover -s tests -p "test_*.py"
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402


class ParsingTests(unittest.TestCase):
    def test_strips_decorations(self):
        self.assertEqual(server.clean_query_title("Nơi Này Có Anh (Official Music Video)"), "Nơi Này Có Anh")
        self.assertEqual(server.clean_query_title("See Tình (Cukak Remix) | Official Lyric Video"), "See Tình Cukak Remix")
        self.assertEqual(server.clean_query_title("Indila - Dernière danse (Clip Officiel)"), "Indila - Dernière danse")
        self.assertEqual(server.clean_query_title("Hãy Trao Cho Anh ft. Snoop Dogg (Official MV)"), "Hãy Trao Cho Anh")
        self.assertEqual(server.clean_query_title("'Chất Gây Hại'"), "Chất Gây Hại")

    def test_quote_title_pattern(self):
        parts = server.split_title_parts("BTS (방탄소년단) '봄날 (Spring Day)' Official MV")
        self.assertEqual(parts, ["BTS (방탄소년단)", "봄날 (Spring Day)"])
        parts = server.split_title_parts("周杰倫 Jay Chou【晴天 Sunny Day】Official MV")
        self.assertEqual(parts, ["周杰倫 Jay Chou", "晴天 Sunny Day"])
        parts = server.split_title_parts("YOASOBI「アイドル」 Official Music Video")
        self.assertEqual(parts, ["YOASOBI", "アイドル"])

    def test_separators(self):
        self.assertEqual(server.split_title_parts("Ex's Hate Me - B Ray x Masew (Ft AMEE) | Official MV"),
                         ["Ex's Hate Me", "B Ray x Masew (Ft AMEE)"])
        self.assertEqual(server.split_title_parts("IU(아이유) _ 좋은 날 (Good Day)"), ["IU(아이유)", "좋은 날 (Good Day)"])
        self.assertEqual(server.split_title_parts("Chúng Ta Của Hiện Tại | Sơn Tùng M-TP | Official MV 4K"),
                         ["Chúng Ta Của Hiện Tại", "Sơn Tùng M-TP"])

    def test_clean_artist(self):
        self.assertEqual(server.clean_artist("Sơn Tùng M-TP - Topic"), "Sơn Tùng M-TP")
        self.assertEqual(server.clean_artist("AdeleVEVO"), "Adele")
        self.assertEqual(server.clean_artist("Vũ Official"), "Vũ")
        self.assertTrue(server.is_generic_artist("HYBE LABELS"))
        self.assertTrue(server.is_generic_artist("Sony Music India"))
        self.assertFalse(server.is_generic_artist("Sơn Tùng M-TP"))

    def test_candidates_use_channel_when_it_matches(self):
        cands = server.lyrics_candidates("Sơn Tùng M-TP", "Sơn Tùng M-TP - Nơi Này Có Anh (Official Music Video)")
        self.assertEqual(cands[0], ("Sơn Tùng M-TP", "Nơi Này Có Anh"))

    def test_candidates_swap_song_artist(self):
        cands = server.lyrics_candidates("EvB Records", "Ex's Hate Me - B Ray x Masew (Ft AMEE) | Official MV")
        self.assertIn(("B Ray x Masew (Ft AMEE)", "Ex's Hate Me"), cands)

    def test_primary_artist(self):
        self.assertEqual(server.primary_artist("B Ray x Masew (Ft AMEE)"), "B Ray")
        self.assertEqual(server.primary_artist("IU(아이유)"), "IU")
        self.assertEqual(server.primary_artist("Hngle, Bảo Anh"), "Hngle")


class ScoringTests(unittest.TestCase):
    def test_rejects_different_song_by_same_artist(self):
        wrong = {"trackName": "Cao Ốc 20", "artistName": "B Ray", "duration": 255, "syncedLyrics": "[00:01.00] x"}
        score = server.score_item(wrong, "B Ray", "Ex's Hate Me", 267)
        self.assertIsNone(score)
        self.assertIsNone(server.verify_match(wrong, "B Ray", "Ex's Hate Me", 267))

    def test_accepts_same_song_with_feat(self):
        right = {"trackName": "Tìm Em (feat. Bảo Anh)", "artistName": "Hngle", "duration": 273,
                 "syncedLyrics": "[00:01.00] x"}
        verdict = server.verify_match(right, "Hngle", "Tìm em ft. Bảo Anh", 272)
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "high")
        self.assertIsNotNone(server.score_item(right, "Hngle", "Tìm em ft. Bảo Anh", 272))

    def test_artist_mismatch_needs_near_exact_duration_and_synced(self):
        other = {"id": 1, "trackName": "Waiting for You", "artistName": "Someone Else", "duration": 232,
                 "syncedLyrics": "[00:01.00] x"}
        # 8 seconds off: rejected when the artist is a different one
        self.assertIsNone(server.verify_match(other, "MONSTAR", "Waiting For You", 240))
        # 1 second off + synced -> accepted, but only as medium confidence
        verdict = server.verify_match(other, "MONSTAR", "Waiting For You", 233)
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "medium")
        # plain lyrics (no timestamps) from a different artist are never trusted
        plain_other = dict(other, syncedLyrics=None, plainLyrics="some words")
        self.assertIsNone(server.verify_match(plain_other, "MONSTAR", "Waiting For You", 233))
        # unknown artist: 8s off is too far even with synced lyrics; 2s off is fine
        self.assertIsNone(server.verify_match(other, "", "Waiting For You", 240))
        self.assertIsNotNone(server.verify_match(other, "", "Waiting For You", 234))

    def test_same_artist_needs_no_tight_duration(self):
        same = {"trackName": "Waiting for You", "artistName": "MONSTAR", "duration": 250,
                "syncedLyrics": "[00:01.00] x"}
        verdict = server.verify_match(same, "MONSTAR", "Waiting For You", 240)
        self.assertIsNotNone(verdict)
        self.assertEqual(verdict[0], "high")

    def test_confidence_travels_with_item(self):
        good = {"id": 7, "trackName": "Em", "artistName": "Binz", "duration": 297,
                "syncedLyrics": "[00:10.00] a\n[00:20.00] b"}
        bad = {"id": 8, "trackName": "Em", "artistName": "Somebody Else", "duration": 297,
               "syncedLyrics": "[00:10.00] a\n[00:20.00] b"}
        best, _ = server.pick_best([bad, good], "Binz", "Em", 297)
        self.assertEqual(best["id"], 7)
        self.assertEqual(best["_confidence"], "high")
        shaped = server.shape_lyrics(best)
        self.assertEqual(shaped["confidence"], "high")
        self.assertTrue(shaped["synced"])

    def test_broken_lrc_timestamps_are_not_trusted(self):
        item = {"id": 9, "trackName": "Short", "artistName": "X", "duration": 60,
                "syncedLyrics": "[02:30.00] only line", "plainLyrics": None}
        shaped = server.shape_lyrics(item)
        self.assertIsNone(shaped["synced"])
        self.assertEqual(shaped["plain"], "only line")
        ok = {"id": 10, "trackName": "Short", "artistName": "X", "duration": 60,
              "syncedLyrics": "[00:05.00] a\n[00:50.00] b"}
        self.assertTrue(server.shape_lyrics(ok)["synced"])

    def test_pkce_pair(self):
        verifier, challenge = server.pkce_pair()
        self.assertGreaterEqual(len(verifier), 43)
        self.assertNotIn("=", challenge)


class LiveTests(unittest.TestCase):
    def test_live_detection(self):
        self.assertTrue(server.is_live_track(
            "Em - Binz ft SOOBIN | KOSMIK LIVE CONCERT 2026: HOMECOMING LIVE STAGE", "SpaceSpeakers Label"))
        self.assertTrue(server.is_live_track("Coldplay - Yellow (Live in Madrid 2011)", "Coldplay"))
        self.assertTrue(server.is_live_track("Adele - Hello (Live at the Royal Albert Hall)", "Adele"))
        self.assertFalse(server.is_live_track("Oasis - Live Forever (Official Video)", "Oasis"))
        self.assertFalse(server.is_live_track("Adele - Hello (Official Music Video)", "AdeleVEVO"))

    def test_live_metadata_flags_unreliable_sync(self):
        # live video 314s matched to the 297s studio recording -> do not trust timestamps
        meta = server.live_metadata(True, False, 297, 314)
        self.assertFalse(meta["syncReliable"])
        self.assertEqual(meta["live"], True)
        self.assertEqual(meta["liveVersion"], False)
        # matched live recording with the same length -> timestamps are fine
        self.assertTrue(server.live_metadata(True, True, 272, 272)["syncReliable"])
        # normal studio video is never downgraded by this rule
        self.assertTrue(server.live_metadata(False, False, 277, 271)["syncReliable"])

    def test_title_fits_live(self):
        base = server.live_core("Yellow", "Coldplay")
        self.assertTrue(server.title_fits_live(base, "Yellow (Live in Madrid 2011)", "Coldplay"))
        self.assertTrue(server.title_fits_live(base, "Yellow (Live)", "Coldplay"))
        self.assertFalse(server.title_fits_live(base, "Fix You (Live)", "Coldplay"))
        self.assertFalse(server.title_fits_live(base, "Fix You", "Someone Else"))
        self.assertTrue(server.title_fits_live(base, "Yellow", "Someone Else"))  # artist is checked separately


class MultiSourceTests(unittest.TestCase):
    def cand(self, key, kinds, label, playing, current=False, order=0, title="Song"):
        track = {"title": title, "artist": "A", "isPlaying": playing, "current": current, "order": order}
        return server.make_candidate(track, key, kinds, label, order)

    def test_auto_prefers_current_playing_local(self):
        edge = self.cand("local:edge", ["local"], "Máy này · Edge", True, current=True, order=0, title="YouTube song")
        other = self.cand("local:vlc", ["local"], "Máy này · VLC", True, order=1, title="Local file")
        spot = self.cand("spotify", ["spotify"], "Spotify · iPhone", True, title="Spotify song")
        chosen, reason = server.choose_candidate([spot, other, edge], "auto")
        self.assertEqual(chosen["key"], "local:edge")
        self.assertEqual(reason, "auto")

    def test_preferred_source_wins_while_playing(self):
        edge = self.cand("local:edge", ["local"], "Máy này · Edge", True, current=True)
        spot = self.cand("spotify", ["spotify"], "Spotify · iPhone", True)
        chosen, reason = server.choose_candidate([edge, spot], "spotify")
        self.assertEqual(chosen["key"], "spotify")
        self.assertEqual(reason, "preferred")
        chosen, reason = server.choose_candidate([edge, spot], "local:edge")
        self.assertEqual(chosen["key"], "local:edge")
        self.assertEqual(reason, "preferred")

    def test_falls_back_to_playing_source_when_preferred_stops(self):
        edge = self.cand("local:edge", ["local"], "Máy này · Edge", True, current=True)
        spot_paused = self.cand("spotify", ["spotify"], "Spotify · iPhone", False)
        # user prefers Spotify, but Spotify is paused and YouTube is playing -> show YouTube
        chosen, reason = server.choose_candidate([edge, spot_paused], "spotify")
        self.assertEqual(chosen["key"], "local:edge")
        self.assertEqual(reason, "fallback")
        # user prefers Edge, but Edge stopped and Spotify is playing -> show Spotify
        edge_paused = self.cand("local:edge", ["local"], "Máy này · Edge", False, current=True)
        spot_playing = self.cand("spotify", ["spotify"], "Spotify · iPhone", True)
        chosen, reason = server.choose_candidate([edge_paused, spot_playing], "local:edge")
        self.assertEqual(chosen["key"], "spotify")
        self.assertEqual(reason, "fallback")

    def test_nothing_playing_shows_preferred_then_any(self):
        edge = self.cand("local:edge", ["local"], "Máy này · Edge", False, current=True)
        spot = self.cand("spotify", ["spotify"], "Spotify · iPhone", False)
        chosen, reason = server.choose_candidate([edge, spot], "spotify")
        self.assertEqual(chosen["key"], "spotify")
        self.assertEqual(reason, "paused")
        chosen, reason = server.choose_candidate([], "auto")
        self.assertIsNone(chosen)
        self.assertEqual(reason, "none")

    def test_merged_spotify_desktop_session_matches_spotify_preference(self):
        local_spot = self.cand("local:spotify", ["local", "spotify"], "Máy này · Spotify", True, current=True)
        edge = self.cand("local:edge", ["local"], "Máy này · Edge", True)
        chosen, reason = server.choose_candidate([edge, local_spot], "spotify")
        self.assertEqual(chosen["key"], "local:spotify")
        self.assertEqual(reason, "preferred")

    def test_same_song_helper(self):
        self.assertTrue(server.same_song({"title": "Em", "artist": "Binz"}, {"title": "em", "artist": "Binz, SOOBIN"}))
        self.assertFalse(server.same_song({"title": "Em", "artist": "Binz"}, {"title": "See Tình", "artist": "Binz"}))

    def test_unidentified_player_is_last_resort(self):
        # a browser tab that only exposes the site's homepage title (NhacCuaTui)
        nhac = server.make_candidate(
            {"title": "NhacCuaTui - Nghe nhạc mới HOT nhất", "artist": "", "isPlaying": True, "current": True,
             "unidentified": True, "site": "NhacCuaTui", "order": 0},
            "local:edge", ["local"], "Máy này · Edge (1)", 0)
        spot = self.cand("spotify", ["spotify"], "Spotify · iPhone", True)
        chosen, reason = server.choose_candidate([nhac, spot], "auto")
        self.assertEqual(chosen["key"], "spotify")
        # nothing else playing -> show it (so the UI can offer microphone recognition)
        chosen, reason = server.choose_candidate([nhac], "auto")
        self.assertEqual(chosen["key"], "local:edge")
        self.assertEqual(reason, "auto")
        # explicitly preferred while playing -> it wins
        chosen, reason = server.choose_candidate([nhac, spot], "local:edge")
        self.assertEqual(chosen["key"], "local:edge")
        self.assertEqual(reason, "preferred")


class DetectionTests(unittest.TestCase):
    def test_placeholder_site_detection(self):
        self.assertEqual(server.placeholder_site("NhacCuaTui - Nghe nhạc mới HOT nhất, tải nhạc MP3 chất lượng cao"), "NhacCuaTui")
        self.assertEqual(server.placeholder_site("Spotify – Web Player"), "Spotify")
        self.assertEqual(server.placeholder_site("Microsoft Edge"), "Trình duyệt")
        # social / short-video feeds that play music inside videos
        self.assertEqual(server.placeholder_site("TikTok - Make Your Day"), "TikTok")
        self.assertEqual(server.placeholder_site("TikTok"), "TikTok")
        self.assertEqual(server.placeholder_site("(3) TikTok - Make Your Day"), "TikTok")
        # TikTok search / feed tabs (seen in the wild when a song plays on tiktok.com)
        self.assertEqual(server.placeholder_site("Find 'supercar remix' on TikTok | TikTok"), "TikTok")
        self.assertEqual(server.placeholder_site("TikTok | Watch, follow and discover"), "TikTok")
        self.assertEqual(server.placeholder_site("Reels | Facebook"), "Facebook")
        self.assertEqual(server.placeholder_site("Facebook"), "Facebook")
        self.assertEqual(server.placeholder_site("(2) Facebook"), "Facebook")
        self.assertEqual(server.placeholder_site("Instagram"), "Instagram")
        self.assertEqual(server.placeholder_site("X. It's what's happening / X"), "X")
        self.assertEqual(server.placeholder_site("Twitch"), "Twitch")
        self.assertEqual(server.placeholder_site("Netflix"), "Netflix")
        # real songs / normal sessions must not be flagged
        self.assertIsNone(server.placeholder_site("one life", "charlieonnafriday"))
        self.assertIsNone(server.placeholder_site("one life"))
        self.assertIsNone(server.placeholder_site("Radio"))
        self.assertIsNone(server.placeholder_site("See Tình - Hoàng Thùy Linh | Zing MP3"))
        self.assertIsNone(server.placeholder_site("Mùa Hè Của Tôi", "Hoàng Dũng"))
        # a real song literally named after a site still carries an artist
        self.assertIsNone(server.placeholder_site("TikTok", "Kesha"))
        self.assertIsNone(server.placeholder_site("TikTok - Make Your Day", "Some Artist"))
        self.assertIsNone(server.placeholder_site("Threads of Time - Piano Cover"))


class CustomLyricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loi-test-")
        self._old_file = server.CUSTOM_FILE
        self._old_cache = server._custom_cache
        server.CUSTOM_FILE = Path(self.tmp) / "custom-lyrics.json"
        server._custom_cache = None

    def tearDown(self):
        server.CUSTOM_FILE = self._old_file
        server._custom_cache = self._old_cache
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_parts_detect_lrc(self):
        synced, plain = server.custom_lyrics_parts("[00:01.00] Một\n[00:03.50] Hai")
        self.assertTrue(synced)
        self.assertEqual(plain, "Một\nHai")
        synced, plain = server.custom_lyrics_parts("Chỉ là văn bản\nDòng hai")
        self.assertIsNone(synced)
        self.assertEqual(plain, "Chỉ là văn bản\nDòng hai")

    def test_save_lookup_priority_edit_delete(self):
        artist, title = "NhacCuaTui", "Nhạc từ NhacCuaTui"
        res, status = server.custom_handle_save({"artist": artist, "title": title, "text": "[00:05.00] Xin chào\n[00:09.00] Lời của tôi"})
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"])
        key = res["entry"]["key"]
        self.assertTrue(res["entry"]["synced"])
        # /api/lyrics now returns the listener's own lyrics first
        out = server.handle_lyrics({"artist": artist, "title": title, "duration": "313"})
        self.assertTrue(out["found"])
        self.assertTrue(out["custom"])
        self.assertEqual(out["provider"], "Kho của bạn")
        self.assertEqual(out["customKey"], key)
        self.assertIn("Lời của tôi", out["synced"])
        # editing keeps the same key; deleting falls back to the normal search path
        res, status = server.custom_handle_save({"key": key, "text": "Văn bản thuần\nKhông timestamp"})
        self.assertEqual(status, 200)
        self.assertFalse(res["entry"]["synced"])
        found = server.custom_handle_get({"artist": artist, "title": title})["entry"]
        self.assertEqual(found["text"], "Văn bản thuần\nKhông timestamp")
        deleted = server.custom_handle_delete({"key": key})
        self.assertTrue(deleted["deleted"])
        self.assertIsNone(server.custom_handle_get({"artist": artist, "title": title})["entry"])
        # empty text is rejected
        _, status = server.custom_handle_save({"artist": "a", "title": "b", "text": "   "})
        self.assertEqual(status, 400)

    def test_own_lyrics_apply_to_song_opened_from_search_results(self):
        # Songs opened from manual search carry an LRCLIB id ("lyricsId"); the
        # listener's own lyrics must still override the id lookup, and edits /
        # deletions must show up on the very next (even cached) request.
        fake_item = {"id": 999001, "trackName": "Bài Từ Kết Quả Tìm Kiếm", "artistName": "Ca Sĩ Thử",
                     "albumName": "Album", "duration": 200, "syncedLyrics": "[00:01.00] Lời gốc\n[00:04.00] Câu hai",
                     "plainLyrics": "Lời gốc\nCâu hai", "instrumental": False}
        old_get = server.lrclib_get_by_id
        server.lrclib_get_by_id = lambda tid: fake_item if str(tid) == "999001" else None
        try:
            q = {"id": "999001"}
            before = server.handle_lyrics(q)
            self.assertTrue(before["found"])
            self.assertEqual(before["provider"], "LRCLIB")
            self.assertFalse(before.get("custom"))
            # add own lyrics via the same endpoints the dialog uses
            res, status = server.custom_handle_save({"artist": fake_item["artistName"], "title": fake_item["trackName"],
                                                     "text": "[00:02.00] Lời của tôi\n[00:05.00] Câu riêng"})
            self.assertEqual(status, 200)
            key = res["entry"]["key"]
            mine = server.handle_lyrics({"id": "999001", "fresh": "1"})
            self.assertTrue(mine["found"])
            self.assertTrue(mine["custom"])
            self.assertEqual(mine["provider"], "Kho của bạn")
            self.assertEqual(mine["customKey"], key)
            self.assertIn("Lời của tôi", mine["synced"])
            # cached lookup (no fresh flag) must already see the own lyrics
            cached = server.handle_lyrics({"id": "999001"})
            self.assertTrue(cached.get("custom"))
            # deleting restores the LRCLIB lyrics
            server.custom_handle_delete({"key": key})
            again = server.handle_lyrics({"id": "999001", "fresh": "1"})
            self.assertFalse(again.get("custom"))
            self.assertEqual(again["provider"], "LRCLIB")
            self.assertIn("Lời gốc", again["synced"])
        finally:
            server.lrclib_get_by_id = old_get


class NoisyTitleTests(unittest.TestCase):
    def test_strip_leading_fluff_and_candidates(self):
        self.assertEqual(
            server.strip_leading_fluff("Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu"),
            "Anh Chưa Thương Em Đến Vậy Đâu",
        )
        self.assertEqual(server.strip_leading_fluff("See Tình"), "See Tình")
        self.assertTrue(server.looks_like_video_title("Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em..."))
        self.assertFalse(server.looks_like_video_title("See Tình"))
        cands = server.title_candidates("Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em...")
        self.assertIn("Anh Chưa Thương Em Đến Vậy Đâu", cands)
        self.assertIn("Rồi Em", cands)  # trailing truncation marker is dropped
        self.assertFalse(any(c.endswith("...") or "…" in c for c in cands))

    def test_noisy_title_finds_synced_song_inside_video_title(self):
        title = "Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em..."
        entries = {
            "Anh Chưa Thương Em Đến Vậy Đâu": [
                {"id": 2, "trackName": "Anh Chưa Thương Em Đến Vậy Đâu (Remix)", "artistName": "DJ", "albumName": "B",
                 "duration": 300.0, "syncedLyrics": None, "plainLyrics": "no sync"},
                {"id": 3, "trackName": "Anh Chưa Thương Em Đến Vậy Đâu", "artistName": "Long Version", "albumName": "C",
                 "duration": 900.0, "syncedLyrics": "[00:01.00] too long", "plainLyrics": None},
                {"id": 1, "trackName": "Anh Chưa Thương Em Đến Vậy Đâu", "artistName": "Myra Trần", "albumName": "A",
                 "duration": 273.0, "syncedLyrics": "[00:01.00] hello\n[00:04.00] world", "plainLyrics": None},
            ],
        }
        calls = []
        old = server.lrclib_search_params

        def fake(params):
            calls.append(params)
            return entries.get(params.get("track_name"), []) if "track_name" in params else []

        server.lrclib_search_params = fake
        try:
            item = server.find_from_noisy_title("Vie Channel - MUSIC", title, 596)
            self.assertIsNotNone(item)
            self.assertEqual(item["id"], 1)  # synced, title fully inside the phrase, not longer than the 9:56 video
            self.assertEqual(item["_confidence"], "medium")
            self.assertTrue(any(c.get("track_name") == "Anh Chưa Thương Em Đến Vậy Đâu" for c in calls))
            # a short normal title without any LRCLIB hits stays unmatched (and no containment hacks)
            self.assertIsNone(server.find_from_noisy_title("Ca Sĩ", "Bài Hát Ngắn", 200))
        finally:
            server.lrclib_search_params = old


class PlaylistTests(unittest.TestCase):
    SAMPLE = """Crying Over You - Những Ca Khúc Hay Nhất
Đăng ký sub để được đón xem các clip mới nhất!

Tracklist:
00:00:00 1. Crying Over You - JustaTee, Binz
00:05:43 2. Imma Heartbreaker - JustaTee, LK, Emily
00:14:50 4. Xin Đừng Lặng Im - Soobin
01:00:42 15. Lạ Lùng - Vũ
01:35:30 23. Phía Sau Một Cô Gái - Soobin - Lofi

#NhacBuon #NhacTamTrang
"""

    def test_parse_chapter_segments(self):
        segs = server.parse_chapter_segments(self.SAMPLE, 5765)
        self.assertEqual(len(segs), 5)
        self.assertEqual(segs[0]["start"], 0)
        self.assertEqual(segs[0]["end"], 343)
        self.assertEqual(segs[0]["title"], "Crying Over You")
        self.assertEqual(segs[0]["artist"], "JustaTee, Binz")
        self.assertEqual(segs[2]["start"], 890)
        self.assertEqual(segs[2]["title"], "Xin Đừng Lặng Im")
        self.assertEqual(segs[2]["artist"], "Soobin")
        self.assertEqual(segs[3]["title"], "Lạ Lùng")
        self.assertEqual(segs[4]["title"], "Phía Sau Một Cô Gái")
        self.assertEqual(segs[4]["artist"], "Soobin")
        self.assertEqual(segs[-1]["end"], 5765)

    def test_active_segment_index(self):
        segs = server.parse_chapter_segments(self.SAMPLE, 5765)
        self.assertEqual(server.active_segment_index(segs, 0), 0)
        self.assertEqual(server.active_segment_index(segs, 342), 0)
        self.assertEqual(server.active_segment_index(segs, 343), 1)
        self.assertEqual(server.active_segment_index(segs, 900), 2)
        self.assertEqual(server.active_segment_index(segs, 3641), 2)
        self.assertEqual(server.active_segment_index(segs, 3642), 3)  # 01:00:42 is segment 15 (index 3)
        self.assertEqual(server.active_segment_index(segs, 5764), 4)

    def test_non_timestamp_description_gives_no_segments(self):
        self.assertEqual(server.parse_chapter_segments("Just a normal description\nwith no timestamps", 300), [])
        self.assertEqual(server.parse_chapter_segments("00:00 Intro", 300), [])

    def test_other_timestamp_formats(self):
        desc = "(00:00) Bài Một - Ca Sĩ A\n3:20 | Bài Hai - Ca Sĩ B\n0:07:00 - Bài Ba\n"
        segs = server.parse_chapter_segments(desc, 600)
        self.assertEqual([(s["start"], s["title"], s["artist"]) for s in segs],
                         [(0, "Bài Một", "Ca Sĩ A"), (200, "Bài Hai", "Ca Sĩ B"), (420, "Bài Ba", "")])

    def test_verify_segment_match(self):
        item = {"trackName": "Xin Đừng Lặng Im", "artistName": "Soobin", "duration": 250, "syncedLyrics": "[00:01.00] x"}
        # artist agrees -> chapter length estimate may be longer than the recording
        self.assertEqual(server.verify_segment_match(item, "Soobin", "Xin Đừng Lặng Im", 300), "high")
        self.assertIsNone(server.verify_segment_match(item, "Soobin", "Một Bài Khác", 250))
        # no artist hint in the tracklist: exact title + synced + close length passes as medium
        other = {"trackName": "Xin Đừng Lặng Im", "artistName": "Somebody", "duration": 250, "syncedLyrics": "[00:01.00] x"}
        self.assertEqual(server.verify_segment_match(other, "", "Xin Đừng Lặng Im", 270), "medium")
        self.assertIsNone(server.verify_segment_match(other, "", "Xin Đừng Lặng Im", 500))  # way too far
        plain_other = {"trackName": "Xin Đừng Lặng Im", "artistName": "Somebody", "duration": 250, "plainLyrics": "abc"}
        self.assertIsNone(server.verify_segment_match(plain_other, "", "Xin Đừng Lặng Im", 250))


class NetEaseTests(unittest.TestCase):
    def test_clean_lrc_drops_credits_and_instrumentals(self):
        raw = ("[00:00.000] 作词 : Thinh Kainz\n[00:01.000] 作曲 : Someone\n[00:17.679]Dòng một\n"
               "[00:20.000]Dòng hai\n[00:25.000] SP : Label\n[00:26.000] Producer : X\n")
        cleaned = server.clean_netease_lrc(raw)
        self.assertIn("Dòng một", cleaned)
        self.assertIn("Dòng hai", cleaned)
        self.assertNotIn("作词", cleaned)
        self.assertNotIn("SP :", cleaned)
        self.assertEqual(server.clean_netease_lrc("[00:00.000] 纯音乐，请欣赏"), "")
        self.assertEqual(server.clean_netease_lrc("[ti:Bài hát]\n[ar:Ca sĩ]"), "")
        self.assertEqual(server.clean_netease_lrc(""), "")

    def test_song_to_item(self):
        item = server.netease_song_to_item({
            "id": 123, "name": "Em", "duration": 297000,
            "artists": [{"name": "Binz"}, {"name": "SOOBIN"}], "album": {"name": "Gặp Lại"},
        })
        self.assertEqual(item["trackName"], "Em")
        self.assertEqual(item["artistName"], "Binz, SOOBIN")
        self.assertEqual(item["duration"], 297.0)
        self.assertEqual(item["id"], "123")

    def test_netease_layer_requires_confirmation(self):
        # fake NetEase search answers; wrong artist / title must be rejected
        songs = [
            {"id": 1, "name": "One Life", "duration": 210000, "artists": [{"name": "Sean Paul"}], "album": {"name": "X"}},
            {"id": 2, "name": "one life", "duration": 182000, "artists": [{"name": "charlieonnafriday"}], "album": {"name": "Y"}},
        ]
        calls = {"lyric": []}
        old_search, old_lyric = server.netease_search, server.netease_lyric
        try:
            server.netease_search = lambda q, limit=8: songs if "one life" in q.lower() else []
            server.netease_lyric = lambda sid: (calls["lyric"].append(str(sid)), "[00:00.000] 作词 : A\n[00:05.000] hello\n[00:09.000] world")[1]
            item = server.netease_find("", "one life", 182)
            self.assertIsNotNone(item)
            self.assertEqual(item["artistName"], "charlieonnafriday")
            self.assertEqual(calls["lyric"], ["2"])  # only the confirmed song's lyrics were fetched
            self.assertEqual(item["_confidence"], "medium")  # unknown artist -> never "high"
            self.assertIsNone(server.netease_find("MONSTAR", "Waiting For You", 240))
        finally:
            server.netease_search, server.netease_lyric = old_search, old_lyric


if __name__ == "__main__":
    unittest.main()
