"""DPI, recovery and game-relative HUD placement. No interaction with the game."""
import tkinter as tk
from ctypes import byref, wintypes
import unittest
from unittest.mock import patch

from display import Surface, fit_scale, user
from overlay import Overlay, position, TOPMOST, NO_ACTIVATE


class LayoutTests(unittest.TestCase):
    def test_dpi(self):
        for factor in (1.0, 1.25, 1.5, 2.0):
            self.assertEqual(fit_scale(factor, 2560, 1440), factor)
        self.assertLessEqual(fit_scale(1.5, 1366, 768)*620, 680)

    def test_position(self):
        self.assertEqual(position((0, 0, 2560, 1440), (315, 262)), (2213, 259))
        self.assertEqual(position((-1920, 0, 0, 1080), (252, 210)), (-277, 194))
        self.assertEqual(position((80, 100, 980, 600), (252, 210), (760, 400)), (728, 390))
        self.assertEqual(position((100, 60, 220, 190), (252, 210)), (100, 60))


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.game = tk.Toplevel(self.root)
        self.game.overrideredirect(True)
        self.game.geometry("900x600+70+85")
        self.root.update()
        self.hud = Overlay(self.root, lambda: None, lambda: None, 1.25, compact=False)
        stub = patch("overlay.foreground_game", return_value=user.GetAncestor(self.game.winfo_id(), 2))
        self.addCleanup(stub.stop)
        self.foreground = stub.start()

    def sync(self):
        self.hud.sync()
        self.root.update()
        r = wintypes.RECT()
        self.assertTrue(user.GetWindowRect(self.hud.hwnd, byref(r)))
        return r.left, r.top

    def test_foreground_resume_and_lost_position(self):
        game = self.foreground.return_value
        target = self.sync()
        self.assertEqual(target, position((70, 85, 970, 685), self.hud.size))
        self.foreground.return_value = None
        self.sync()
        self.assertFalse(user.IsWindowVisible(self.hud.hwnd))
        self.foreground.return_value = game
        self.assertEqual(self.sync(), target)
        user.SetWindowPos(self.hud.hwnd, -2, 0, 0, 0, 0, 0x11)
        self.assertEqual(self.sync(), target)
        style = user.GetWindowLongW(self.hud.hwnd, -20)
        self.assertTrue(style & TOPMOST and style & NO_ACTIVATE)
        with patch.object(self.hud, "move") as move:
            for _ in range(30):
                self.sync()
            move.assert_not_called()

    def test_drag_follows_game_without_reset(self):
        self.sync()
        self.hud.offset = (55, 70)
        self.assertEqual(self.sync(), (125, 155))
        self.game.geometry("740x510+150+100")
        self.root.update()
        self.assertEqual(self.sync(), (205, 170))

    def test_surface_releases_old_click_handlers(self):
        cv = Surface(self.root, 1.25)
        for _ in range(10):
            cv.delete("all")
            i = cv.create_rectangle(0, 0, 40, 40)
            cv.action(i, "<Button-1>", lambda e: None)
        self.assertEqual(len(cv.bindings), 1)
        self.assertEqual(cv.coords(i), [0.0, 0.0, 50.0, 50.0])
