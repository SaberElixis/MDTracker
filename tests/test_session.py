import sqlite3
import unittest
from engine import Scan
from ledger import Ledger, PENDING
from vision import Round, parse
from result import kernels
import numpy as np


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.log = Ledger(self.db)
        self.db.execute("insert into matches values(1,'2025-04-01','输','后手','负')")

    def test_pending_and_finish(self):
        k = self.log.update(1, "赢", "")
        self.assertEqual(self.log.session(), (1, 0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0, 0))
        self.assertEqual(self.log.update(1, "赢", "先手"), k)
        self.assertEqual(self.log.session(), (1, 1, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0, 0))
        self.assertEqual(self.log.summary()[10], 0)
        self.log.update(1, "", "", "胜")
        self.log.update(1, "", "", "负")
        self.assertEqual(self.log.session(), (1, 1, 0, 1, 0, 0, 0, 1, 1, 1, 1, 0, 0))
        self.assertEqual(
            self.db.execute(
                "select coin,turn,outcome from matches where id=?", (k,)
            ).fetchone(),
            ("赢", "先手", "胜"),
        )

    def test_manual_override_and_delete(self):
        k = self.log.update(1, "输", "后手")
        self.log.change(k, ("赢", "先手", "胜"))
        self.log.update(1, "输", "后手", "负")
        self.assertEqual(self.log.session(), (1, 1, 0, 1, 0, 0, 0, 1, 1, 1, 1, 0, 0))
        self.log.change(k)
        self.log.update(1, "赢", "后手", "胜")
        self.assertEqual(self.log.session(), (0,) * 13)

    def test_new_opening_after_missed_result(self):
        r = Round()
        r.feed(("赢", "先手", "", ""), 10)
        k = self.log.update(r.serial, r.coin, r.order)
        r.feed(("输", "", "", ""), 100)
        r.feed(("", "后手", "", ""), 101)
        self.log.update(r.serial, r.coin, r.order)
        serial = r.serial
        self.log.update(serial, *r.feed(("", "", "负", ""), 150))
        self.assertEqual(self.log.session(), (2, 1, 1, 0, 1, 0, 1, 1, 2, 0, 0, 0, 1))
        self.assertEqual(
            self.db.execute("select outcome from matches where id=?", (k,)).fetchone()[
                0
            ],
            PENDING,
        )

    def test_unknown_coin_is_excluded(self):
        self.assertEqual(self.log.session().coin_rate, "—")
        self.log.update(1, "", "后手", "胜")
        self.assertEqual(self.log.session().coin_total, 0)
        self.assertEqual(self.log.session().coin_rate, "—")
        self.log.update(2, "输", "先手")
        self.assertEqual(self.log.session().coin_rate, "0.0%")
        self.assertEqual(self.log.session().wins, 1)

    def test_coin_rate_pending_and_corrections(self):
        k = self.log.update(1, "", "先手")
        self.log.update(1, "赢", "")
        self.log.update(2, "输", "先手", "胜")
        self.log.update(None, "赢", "后手", "负")
        self.assertEqual(self.log.session().coin_rate, "66.7%")
        self.log.update(1, "", "", "平")
        self.assertEqual(self.log.session().coin_total, 3)
        self.log.change(k, ("未知", "先手", "平"))
        self.assertEqual(self.log.session().coin_rate, "50.0%")
        self.log.change(k)
        self.assertEqual(self.log.session().coin_total, 2)

    def test_split_text(self):
        self.assertEqual(
            parse([(320, 210, 320, 114, "VIC"), (655, 211, 310, 114, "T0RY")])[2], "胜"
        )
        self.assertEqual(parse([(300, 310, 620, 90, "LOSE")])[2], "负")
        self.assertEqual(parse([(300, 310, 620, 15, "WIN")])[2], "")

    def test_shape_without_ocr_and_hold(self):
        for label in ["胜", "负"]:
            img = np.zeros((180, 320, 3), np.uint8)
            template = next(
                t for key, t in kernels() if key == label and t.shape[1] in [231, 96]
            )
            h, w = template.shape
            img[90 - h // 2 : 90 - h // 2 + h, 160 - w // 2 : 160 - w // 2 + w] = (
                template[:, :, None]
            )
            r = Round()
            r.feed(("赢", "后手", "", ""), 0)
            scan = Scan()
            self.assertEqual(scan.step(None, img, r, 100), ("赢", "后手", label))
            self.assertIsNone(scan.step(None, img, r, 200))
