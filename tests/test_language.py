import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import i18n as ui
from overlay import rate_counts
from periods import Period


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.before = ui.english
        self.addCleanup(setattr, ui, "english", self.before)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        ui.load(self.home)

    def test_new_profile_and_restart(self):
        self.assertFalse(ui.english)
        for choice in (True, False):
            ui.select(self.home, choice)
            ui.english = not choice
            ui.load(self.home)
            self.assertEqual(ui.english, choice)

    def test_invalid_preference_falls_back(self):
        for data in (b"fr", b"\xff"):
            (self.home / ui.PREFERENCE).write_bytes(data)
            ui.english = True
            ui.load(self.home)
            self.assertFalse(ui.english)

    def test_failed_write_preserves_current_language(self):
        with self.assertRaises(OSError):
            ui.select(self.home / "missing", True)
        self.assertFalse(ui.english)

    def test_filters_only_translate_captions(self):
        day = date(2026, 12, 31)
        for mode in ("全部", "今天", "昨天", "本月", "近7天", "选日期"):
            period = Period(mode, day.replace(day=1), day)
            query = period.sql(day)
            ui.english = True
            self.assertNotRegex(ui.caption(period, day), "[一-龥]")
            self.assertEqual(period.sql(day), query)
            ui.english = False
            self.assertEqual(ui.caption(period, day), period.caption(day))

    def test_language_never_rewrites_values(self):
        row = ("2026-12-31", "赢", "先手", "待结算")
        ui.english = True
        self.assertEqual(tuple(map(ui.tr, row)), ("2026-12-31", "Won", "First", "Pending"))
        self.assertEqual(rate_counts(7, 12, "局"), "7 / 12")
        self.assertEqual(rate_counts(1000, 1200, "局", compact=True), "1000/1200")
        self.assertIn("Unknown", ui.image_summary("", "后手", "负"))
        self.assertIn("Second", ui.image_summary("", "后手", "负"))
        ui.english = False
        self.assertEqual(tuple(map(ui.tr, row)), row)
        self.assertEqual(rate_counts(7, 12, "局"), "赢 7 / 共 12 局")

    def test_real_file_names_are_preserved(self):
        ui.english = True
        message = ui.error(FileNotFoundError("找不到战绩库，请检查磁盘是否已连接。\nD:\\游戏\\战绩.db"))
        self.assertIn("Database not found", message)
        self.assertTrue(message.endswith(r"D:\游戏\战绩.db"))
