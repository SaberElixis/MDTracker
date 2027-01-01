import tkinter as tk
import unittest
from unittest.mock import patch
from display import user
from ledger import SessionStats
from overlay import Overlay, TRANSPARENT, LAYERED, strip_position


class CompactTests(unittest.TestCase):
    def test_outside_and_inside(self):
        work = (0, 0, 1920, 1080)
        self.assertEqual(strip_position((100, 100, 1200, 900), (216, 27), work), (984, 68))
        self.assertEqual(strip_position(work, (216, 27), work), (852, 4))
        self.assertEqual(strip_position(work, (216, 27), work, (1900, 800)), (1704, 800))
        self.assertEqual(strip_position((-1280, 0, 0, 720), (216, 27), (-1280, 0, 0, 800)), (-216, 725))

    def test_alt_click_through_and_hide(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        hud = Overlay(root, lambda: None, lambda: None, 1.25)
        hud.draw(SessionStats(wins=3, losses=2), False, "对局中", "赢", "后手", "活动比赛")
        with patch("overlay.foreground_game", return_value=user.GetDesktopWindow()) as game, \
                patch.object(user, "GetAsyncKeyState", return_value=0) as key, \
                patch.object(user, "GetCursorPos", return_value=False):
            for expanded in (False, True, False):
                key.return_value = 0x8000 if expanded else 0
                hud.sync()
                root.update()
                style = user.GetWindowLongW(hud.hwnd, -20)
                self.assertEqual(bool(style & TRANSPARENT), not expanded)
                self.assertEqual(hud.win.winfo_height(), 262 if expanded else 34)
                if not expanded:
                    self.assertTrue(style & LAYERED)
                    self.assertLess(hud.win.attributes("-alpha"), 1)
                labels = {hud.cv.itemcget(i, "text") for i in hud.cv.find_all() if hud.cv.type(i) == "text"}
                self.assertIn("活动比赛", labels)
                self.assertIn("硬币胜率" if expanded else "Alt", labels)
            def near(pt):
                pt._obj.x, pt._obj.y = hud.anchor[1]
                return True
            with patch.object(user, "GetCursorPos", side_effect=near):
                hud.sync()
                self.assertEqual(hud.win.attributes("-alpha"), 0)
            hud.sync()
            self.assertGreater(hud.win.attributes("-alpha"), 0)
            game.return_value = None
            hud.sync()
            root.update()
            self.assertFalse(hud.win.winfo_viewable())
