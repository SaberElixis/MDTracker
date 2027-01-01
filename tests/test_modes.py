import sqlite3
import unittest
from unittest.mock import Mock

import numpy as np

from engine import Scan
from ledger import Ledger, MODE_SQL, PENDING
from modes import RANKED, EVENT, CASUAL, ModeProbe, classify
from vision import Round


def lobby(title, *words):
    return [(70, 30, 230, 27, title), (900, 568, 100, 30, "DUEL"),
            *((820, 120 + i * 42, 180, 25, word) for i, word in enumerate(words))]


class ModeTests(unittest.TestCase):
    def test_queues(self):
        for name, expected in [
            ("标准排名决斗", RANKED), ("标准", RANKED), ("RANKED DUEL", RANKED),
            ("活動比賽", EVENT), ("休閒比賽", CASUAL), ("Casual Match", CASUAL), ("FREE MATCH", CASUAL),
            ("Event Duel DUELIST CUP", EVENT), ("Duel Trial", EVENT),
            ("XYZ Festival", EVENT), ("休闲决斗", CASUAL)
        ]:
            with self.subTest(name=name):
                self.assertEqual(classify(lobby(name)), expected)

    def test_season_and_event_context(self):
        self.assertEqual(classify(lobby("...", "Season 42", "DIAMOND Tier 3")), RANKED)
        self.assertEqual(classify(lobby("新名称", "活动详情", "比赛记录")), EVENT)
        self.assertEqual(classify(lobby("...", "DLv. UP奖励", "Match History")), EVENT)
        self.assertEqual(classify(lobby("...", "DUELIST CUP", "Znd STAGE")), EVENT)
        self.assertEqual(classify([(80, 24, 85, 22, "Casual"), (168, 24, 60, 22, "Match")]), CASUAL)

    def test_menu_and_opponent_names_are_not_modes(self):
        self.assertFalse(classify(lobby("Duel Menu", "Ranked Duel", "Casual Match")))
        self.assertFalse(classify(lobby("Duel Room", "Standard")))
        self.assertFalse(classify([(500, 534, 85, 22, "Ranked Duel")]))
        self.assertFalse(classify([(75, 35, 90, 24, "Standard")]))
        self.assertFalse(classify([(5, 15, 210, 25, "Casual Match Details")]))

    def test_expiry_and_switch(self):
        q = ModeProbe()
        q.observe(lobby("Ranked Duel"), 1)
        q.observe(lobby("Casual Match"), 5)
        self.assertEqual(q.current(7), CASUAL)
        q.observe(lobby("Duel Menu"), 10)
        self.assertFalse(q.current(11))
        q.observe(lobby("Duelist Cup"), 12)
        self.assertFalse(q.current(80))

    def test_reuse_frame_and_lock_at_opening(self):
        state = Round()
        scan = Scan()
        v = Mock()
        v.detect.return_value = (("", "", "", ""), lobby("Casual Match"))
        frame = np.zeros((180, 320, 3), np.uint8)
        frame[8:14, 22:71] = 245
        for t in (1, 1.6, 2.2, 3.4):
            scan.step(v, frame, state, t)
        self.assertEqual(v.detect.call_count, 1)
        v.capture.assert_not_called()
        state.feed(("赢", "先手", "", ""), 5)
        self.assertEqual(state.mode, CASUAL)
        state.queue.observe(lobby("Ranked Duel"), 20)
        state.feed(("", "", "负", ""), 200)
        self.assertEqual(state.last_mode, CASUAL)
        self.assertFalse(state.mode or state.queue.current(201))
        state.feed(("输", "后手", "", ""), 205)
        self.assertFalse(state.mode)


class ModeStorageTests(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table matches(id integer primary key,stamp text,coin text,turn text,outcome text)")
        db.execute("insert into matches values(1,'2026-01-01','赢','先手','胜')")
        self.journal = Ledger(db)

    def rows(self):
        return self.db.execute(f"select outcome,{MODE_SQL} from matches order by id").fetchall()

    def test_legacy_pending_settlement_and_filters(self):
        self.journal.update(23, "赢", "", PENDING, EVENT)
        self.journal.update(23, "赢", "后手", "负")
        self.assertEqual(self.rows(), [("胜", ""), ("负", EVENT)])
        self.assertEqual(self.journal.summary("where " + MODE_SQL + "=?", (EVENT,))[:3], (1, 0, 1))
        self.assertEqual(self.journal.session().total, 1)

    def test_manual_correction_and_cancellation(self):
        key = self.journal.update(3, "赢", "先手", PENDING, RANKED)
        self.journal.cancel_opening(3, "开局退回")
        self.assertEqual(self.db.execute("select count(*) from duel_modes").fetchone()[0], 0)
        new = self.journal.update(4, "输", "先手", "胜", CASUAL)
        self.assertEqual(key, new)
        self.journal.change(new, ["赢", "后手", "负", EVENT])
        self.assertEqual(self.rows()[-1], ("负", EVENT))
        self.journal.change(new, ["赢", "后手", "负", ""])
        self.assertEqual(self.rows()[-1], ("负", ""))
