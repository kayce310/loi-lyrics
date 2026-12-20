#!/usr/bin/env python3
"""Offline unit tests for the YouTube -> (artist, song) parsing and scoring.

Run:  python -m unittest discover -s tests -p "test_*.py"
"""

import sys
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


if __name__ == "__main__":
    unittest.main()
