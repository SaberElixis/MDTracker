"""Regression cases for short prompts, faded results and stale detections."""
import sqlite3
import unittest
from unittest.mock import Mock

import numpy as np

from engine import Scan
from ledger import Ledger
from result import kernels
from vision import Round, parse


class RecoveryTests(unittest.TestCase):
    def test_split_prompt_in_reading_order(self):
        parts = [(603, 429, 155, 30, "正在选择先攻"),
                 (558, 430, 40, 30, "手"), (520, 428, 36, 30, "对")]
        self.assertEqual(parse(parts), ("输", "", ""))
        self.assertEqual(parse([(450, 432, 500, 25, "Opponent is choosing second")]),
                         ("输", "", ""))

    def test_late_coin_updates_original_row(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        ledger = Ledger(db)
        r = Round()
        k = r.serial
        r.feed(("", "后手", "", ""), 20)
        ledger.update(k, r.coin, r.order)
        r.feed(("输", "", "", ""), 21)
        ledger.update(r.serial, r.coin, r.order)
        ledger.update(k, *r.feed(("", "", "胜", ""), 30))
        self.assertEqual(db.execute("select coin,turn,outcome from matches").fetchall(),
                         [("输", "后手", "胜")])

    def test_strong_prompt_beats_animation_and_stale_frames_do_not_vote(self):
        r = Round()
        r.feed(("", "", "", "赢"), 1)
        r.feed(("", "", "", "赢"), 6)
        self.assertFalse(r.coin)
        r.feed(("", "先手", "", "赢"), 6.3)
        self.assertEqual(r.coin, "赢")
        r.feed(("输", "", "", ""), 6.5)
        self.assertEqual(r.coin, "输")
        r.feed(("", "", "", "赢"), 7)
        r.feed(("", "", "", "赢"), 7.3)
        self.assertEqual(r.coin, "输")

    def test_dim_offset_and_small_titles(self):
        for label, width in (("胜", 125), ("负", 54)):
            with self.subTest(label=label):
                glyph = next(t for name, t in kernels() if name == label and t.shape[1] == width)
                frame = np.zeros((180, 320, 3), np.uint8)
                x = (320 - width) // 2
                frame[51:51+len(glyph), x:x+width] = (glyph // 3)[:, :, None]
                r, s = Round(), Scan()
                r.feed(("赢", "后手", "", ""), 0)
                self.assertEqual(s.step(None, frame, r, 15), ("赢", "后手", label))
                self.assertIsNone(s.step(None, frame, r, 16))

    def test_retry_on_same_frame_during_cooldown(self):
        frame = np.zeros((180, 320, 3), np.uint8)
        frame[74:97, 103:217] = 222
        r, s, v = Round(), Scan(banner_on=True, last_banner=10, last_read=10), Mock()
        v.detect.return_value = (("", "", "", ""), [])
        v.retry_title.return_value = "负"
        r.feed(("输", "先手", "", ""), 1)
        self.assertEqual(s.step(v, frame, r, 10.3), ("输", "先手", "负"))
        v.retry_title.assert_called_once_with(frame)
        v.capture.assert_not_called()

    def test_prompt_crop_reuses_frame(self):
        frame = np.zeros((180, 320, 3), np.uint8)
        frame[116:121, 112:166] = 135
        r, s, v = Round(), Scan(), Mock()
        v.detect.return_value = (("", "", "", ""), [])
        v.retry_prompt.return_value = ("输", "")
        s.step(v, frame, r, 10)
        self.assertEqual(r.coin, "输")
        v.retry_prompt.assert_called_once_with(frame)
        v.capture.assert_not_called()

    def test_no_guess_from_order_or_spurious_result_from_history(self):
        r = Round()
        r.feed(("", "后手", "", ""), 1)
        r.feed(("赢", "", "", ""), 8)
        self.assertFalse(r.coin)
        self.assertFalse(parse([(385, 270, 110, 23, "LOSE"), (410, 350, 95, 26, "WIN")])[2])
