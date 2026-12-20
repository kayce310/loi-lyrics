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

    def test_accepts_same_song_with_feat(self):
        right = {"trackName": "Tìm Em (feat. Bảo Anh)", "artistName": "Hngle", "duration": 273,
                 "syncedLyrics": "[00:01.00] x"}
        score = server.score_item(right, "Hngle", "Tìm em ft. Bảo Anh", 272)
        self.assertIsNotNone(score)
        self.assertGreater(score, server.acceptance_threshold("Hngle", right))

    def test_artist_mismatch_needs_near_exact_duration(self):
        other = {"trackName": "Waiting for You", "artistName": "Someone Else", "duration": 232,
                 "syncedLyrics": "[00:01.00] x"}
        # 8 seconds off: not confident enough when the artist is a different one
        self.assertLess(server.score_item(other, "MONSTAR", "Waiting For You", 240), server.acceptance_threshold("MONSTAR", other))
        # same title, same artist -> accepted even with a larger gap (live versions etc.)
        same = {"trackName": "Waiting for You", "artistName": "MONSTAR", "duration": 250,
                "syncedLyrics": "[00:01.00] x"}
        self.assertGreater(server.score_item(same, "MONSTAR", "Waiting For You", 240), server.acceptance_threshold("MONSTAR", same))

    def test_pkce_pair(self):
        verifier, challenge = server.pkce_pair()
        self.assertGreaterEqual(len(verifier), 43)
        self.assertNotIn("=", challenge)


if __name__ == "__main__":
    unittest.main()
