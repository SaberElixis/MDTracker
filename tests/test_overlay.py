"""Foreground detection and HUD transitions without touching the user's game."""

import tkinter as tk
import unittest
from unittest.mock import patch

import engine
from ledger import SessionStats
from overlay import Overlay


class ForegroundTests(unittest.TestCase):
    def test_empty_and_minimized(self):
        with patch("engine.user") as u:
            u.GetForegroundWindow.return_value = None
            self.assertIsNone(engine.foreground_game())
            u.GetForegroundWindow.return_value = 501
            with patch("engine.is_game_window", return_value=True):
                u.IsIconic.return_value = True
                self.assertIsNone(engine.foreground_game())
                u.IsIconic.return_value = False
                self.assertEqual(engine.foreground_game(), 501)
            u.EnumWindows.assert_not_called()

    def test_browser_with_game_title_is_ignored(self):
        with patch("engine.user") as u:
            u.GetForegroundWindow.return_value = 901
            u.GetClassNameW.side_effect = lambda h, buf, n: setattr(buf, "value", cls)
            u.GetWindowTextW.side_effect = lambda h, buf, n: setattr(buf, "value", title)
            u.IsIconic.return_value = False
            title = "Yu-Gi-Oh! MASTER DUEL"
            cls = "Chrome_WidgetWin_1"
            self.assertIsNone(engine.foreground_game())
            u.GetWindowTextW.assert_not_called()
            cls = "UnityWndClass"
            self.assertEqual(engine.foreground_game(), 901)
            title = "Another Unity game"
            self.assertIsNone(engine.foreground_game())
            title = "游戏王大师决斗"
            self.assertEqual(engine.foreground_game(), 901)
            u.IsWindowVisible.return_value = False
            self.assertIsNone(engine.foreground_game())


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.hud = Overlay(self.root, lambda: None, lambda: self.hud.show_or_hide(), compact=False)
        self.hud.draw(SessionStats(total=1, first=1, wins=1, coin_wins=1, coin_total=1),
                      True, "待机", "", "")
        self.root.update()
        self.target = engine.user.GetDesktopWindow()

    def sync(self, hwnd, expected):
        with patch("overlay.foreground_game", return_value=hwnd):
            self.hud.sync()
        self.root.update()
        self.assertEqual(self.hud.shown, expected)
        self.assertEqual(bool(self.hud.win.winfo_viewable()), expected)
        self.assertEqual(bool(engine.user.IsWindowVisible(self.hud.hwnd)), expected)

    def test_rates_show_wins_and_settled_counts(self):
        stats = SessionStats(total=6, first=3, second=3, wins=3, losses=1, draws=1,
                             pending=1, coin_wins=4, coin_total=6, first_wins=1,
                             first_settled=2, second_wins=2, second_settled=3)
        self.hud.draw(stats, False, "对局中", "赢", "先手")
        c = self.hud.cv
        rows = {}
        for item in c.find_all():
            if c.type(item) == "text":
                x, y = c.coords(item)
                if 42 < y < 115:
                    rows.setdefault(x, []).append(c.itemcget(item, "text"))
        self.assertEqual(list(rows.values()), [
            ["硬币胜率", "66.7%", "赢 4 / 共 6 次"],
            ["先手胜率", "50.0%", "赢 1 / 共 2 局"],
            ["后手胜率", "66.7%", "赢 2 / 共 3 局"],
        ])

    def test_count_labels_fit_their_columns(self):
        c = self.hud.cv
        for n in (0, 9, 99, 999, 9999, 99999):
            stats = SessionStats(coin_wins=n, coin_total=n, first_wins=n,
                                 first_settled=n, second_wins=n, second_settled=n)
            self.hud.draw(stats, True, "待机", "", "")
            labels = [i for i in c.find_all() if c.type(i) == "text" and c.coords(i)[1] == 101]
            self.assertEqual(len(labels), 3)
            for i in labels:
                left, _, right, _ = c.bbox(i)
                x = c.coords(i)[0]
                self.assertTrue(x - 39 < left < right < x + 39, c.itemcget(i, "text"))

    def test_switch_and_restore(self):
        self.sync(None, False)
        self.sync(self.target, True)
        self.assertTrue(engine.user.GetWindowLongW(self.hud.hwnd, -20) & 0x08000000)
        c = self.hud.cv
        c.event_generate("<ButtonPress-1>", x=25, y=18)
        c.event_generate("<B1-Motion>", x=-60, y=22)
        c.event_generate("<ButtonRelease-1>", x=-60, y=22)
        self.root.update()
        self.assertTrue(self.hud.manual)
        position = self.hud.win.geometry()
        for _ in range(3):
            self.sync(None, False)
            self.sync(self.target, True)
            self.assertEqual(self.hud.win.geometry(), position)
            self.assertIn("100.0%", [c.itemcget(i, "text") for i in c.find_all()
                                     if c.type(i) == "text"])

    def test_disable_survives_foreground_switch(self):
        self.sync(self.target, True)
        for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
            self.hud.cv.event_generate(event, x=233, y=17)
        self.assertFalse(self.hud.enabled)
        self.sync(None, False)
        self.sync(self.target, False)
        with patch("overlay.foreground_game", return_value=None):
            self.hud.show_or_hide()
        self.assertTrue(self.hud.enabled)
        self.sync(None, False)
        self.sync(self.target, True)
