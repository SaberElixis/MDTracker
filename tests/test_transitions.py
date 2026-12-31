import sqlite3
import unittest
from unittest.mock import Mock, patch

import numpy as np

from engine import GameClick, Scan
from ledger import Ledger
from transitions import Transition, surrender_result
from vision import Round


def box(text, x=510, y=410, w=240):
    return (x, y, w, 30, text)


LOBBY = [box("排名决斗", 60, 50), box("开始决斗", 810, 610)]
GAME = [box("8000", 140, 640), box("7800", 1020, 35)]
ERROR = [box("网络连接异常，返回主界面")]
DIALOG = [box("确定要投降吗？", y=290), box("取消", 415, 430, 80), box("确定", 785, 430, 80)]


class TransitionTest(unittest.TestCase):
    def test_confirm_is_not_a_result(self):
        for boxes in (DIALOG, [box("You can surrender")], [box("投降")], [box("SURRENDER")]):
            self.assertEqual(surrender_result(boxes), "")
        self.assertEqual(surrender_result([box("You surrendered.")]), "负")
        self.assertEqual(surrender_result([box("你已投降")]), "负")
        self.assertEqual(surrender_result([box("Your opponent surrendered.")]), "胜")
        self.assertEqual(surrender_result([box("对手认输了")]), "胜")

    def test_click_confirmation_then_return(self):
        for x, expected in [(825, "surrender"), (452, "lobby")]:
            flow = Transition()
            self.assertEqual(flow.observe(DIALOG, 1, 8), "menu")
            self.assertTrue(flow.click(x, 442, 1.15))
            self.assertEqual(flow.observe(LOBBY, 2, 9), "lobby")
            self.assertEqual(flow.observe(LOBBY, 2.65, 9.65), expected)

    def test_ignore_unrelated_clicks(self):
        flow = Transition()
        self.assertFalse(flow.click(812, 422, 5))
        self.assertTrue(flow.click(1232, 44, 6))
        self.assertLess(Scan(quick_until=flow.quick_until).interval(6.1), 0.2)
        self.assertEqual(Scan(quick_until=flow.quick_until, phase="对局中").interval(9), 0.64)
        self.assertLess(flow.confirmed_at, 0)

    def test_click_while_ocr_busy_cannot_cross_rounds(self):
        clicks = GameClick()
        flow = Transition()
        clicks.pending.append((flow, 820, 445, 1.1))
        flow.observe(DIALOG, 1, 20)
        clicks.consume(flow, 1.4)
        self.assertEqual(flow.confirmed_at, 1.1)
        other = Transition()
        other.observe(DIALOG, 1, 1)
        clicks.pending.append((flow, 820, 445, 1.2))
        clicks.consume(other, 1.5)
        self.assertLess(other.confirmed_at, 0)

    def test_background_does_not_read_mouse(self):
        clicks = GameClick()
        clicks.target = (10, Transition())
        with patch("engine.user") as user:
            user.GetForegroundWindow.return_value = 20
            self.assertFalse(clicks.check(20))
            user.GetAsyncKeyState.assert_not_called()
            user.GetCursorPos.assert_not_called()

    def test_network_recovery_and_midgame_disconnect(self):
        for before in ([], GAME):
            flow = Transition()
            flow.observe(before, 1, 1)
            self.assertEqual(flow.observe(ERROR, 3, 3), "error")
            self.assertEqual(flow.observe(GAME, 5, 5), "board")
            self.assertFalse(flow.error)
            self.assertTrue(flow.played)
            self.assertEqual(flow.observe(ERROR, 6, 6), "error")
            for t in (8, 9):
                self.assertNotEqual(flow.observe(LOBBY, t, t), "cancel")

    def test_repeat_lobby_required(self):
        for clues in ([], ERROR):
            flow = Transition()
            flow.observe(clues, 2, 2)
            self.assertEqual(flow.observe(LOBBY, 4, 4), "lobby")
            self.assertEqual(flow.observe(LOBBY, 4.1, 4.1), "lobby")
            flow.observe([box("请稍候")], 5, 5)
            self.assertEqual(flow.observe(LOBBY, 6, 6), "lobby")
            self.assertEqual(flow.observe(LOBBY, 6.6, 6.6), "cancel")

    def test_timeout_does_not_cancel(self):
        flow = Transition()
        for t in (1, 11, 33, 65, 130):
            self.assertNotEqual(flow.observe([], t, t), "cancel")
        for t in (135, 136):
            self.assertNotEqual(flow.observe(LOBBY, t, t), "cancel")

    def test_return_without_changing_pixels(self):
        state, scan, v = Round(), Scan(), Mock()
        state.feed(("赢", "先手", "", ""), 0)
        key = state.serial
        frame = np.zeros((180, 320, 3), np.uint8)
        for now, items in ((5, ERROR), (7, LOBBY), (7.65, LOBBY)):
            v.detect.return_value = (("", "", "", ""), items)
            self.assertIsNone(scan.step(v, frame, state, now))
        self.assertEqual(scan.cancelled, "加载失败后返回")
        self.assertEqual(state.serial, key + 1)
        self.assertIsNone(state.started)
        state.feed(("输", "后手", "", ""), 9)
        self.assertEqual(state.feed(("", "", "胜", ""), 12), ("输", "后手", "胜"))

    def test_result_overrides_return_and_click(self):
        state, scan, v = Round(), Scan(), Mock()
        state.feed(("赢", "先手", "", ""), 0)
        state.flow.observe(DIALOG, 5, 5)
        state.flow.click(821, 442, 5.1)
        v.detect.return_value = (("", "", "胜", ""), LOBBY)
        frame = np.zeros((180, 320, 3), np.uint8)
        self.assertEqual(scan.step(v, frame, state, 5.3), ("赢", "先手", "胜"))
        self.assertFalse(scan.cancelled)


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.book = Ledger(self.db)

    def test_cancel_removes_only_the_provisional_row(self):
        self.book.update(1, "输", "先手")
        self.book.update(2, "赢", "后手")
        self.assertTrue(self.book.cancel_opening(2, "开局退回"))
        self.assertFalse(self.book.cancel_opening(2, "开局退回"))
        self.book.update(2, "赢", "后手", "负")
        self.assertEqual(self.book.session().pending, 1)
        self.assertEqual(self.book.session().coin_wins, 0)
        self.assertEqual(self.book.summary()[0], 1)
        self.assertEqual(self.db.execute("select coin,turn,reason from cancelled_openings").fetchall(),
                         [("赢", "后手", "开局退回")])
        self.book.update(3, "输", "后手", "胜")
        self.assertEqual(self.book.session().wins, 1)

    def test_never_archive_settled_or_edited(self):
        k = self.book.update(1, "输", "先手")
        self.book.change(k, ("赢", "先手", "胜"))
        self.book.update(2, "输", "后手", "负")
        for serial in (1, 2, 99):
            self.assertFalse(self.book.cancel_opening(serial, "开局退回"))
        self.assertEqual(self.book.summary()[:3], (2, 1, 1))
