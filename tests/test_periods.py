import sqlite3
import unittest
from datetime import date

from ledger import Ledger
from periods import Period, month_shift


class PeriodTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.ledger = Ledger(self.db)
        self.today = date(2026, 1, 4)
        for stamp in [
            "2025-12-28 23:59:59", "2025-12-29 00:00:00", "2025-12-31 23:59:59",
            "2026-01-01 00:00:00", "2026-01-03 10:00:00", "2026-01-04 23:59:59",
            "2026-01-05 00:00:00",
        ]:
            self.db.execute(
                "insert into matches(stamp,coin,turn,outcome) values(?, '赢','后手','胜')",
                (stamp,),
            )

    def check_period(self, period, expected):
        clause, params = period.sql(self.today)
        ids = self.db.execute("select id from matches " + clause + " order by id", params)
        self.assertEqual([row[0] for row in ids], expected)
        summary = self.ledger.summary(clause, params)
        self.assertEqual(summary[0], len(expected))
        self.assertEqual(summary[9], len(expected))

    def test_default_week_and_rollover(self):
        self.check_period(Period(), [2, 3, 4, 5, 6])
        self.today = date(2026, 1, 5)
        self.check_period(Period(), [3, 4, 5, 6, 7])

    def test_presets(self):
        self.check_period(Period("今天"), [6])
        self.check_period(Period("昨天"), [5])
        self.check_period(Period("本月"), [4, 5, 6])
        self.check_period(Period("全部"), list(range(1, 8)))

    def test_inclusive_range_and_empty_day(self):
        jan1 = date(2026, 1, 1)
        jan2 = date(2026, 1, 2)
        self.check_period(Period("选日期", jan1, jan1), [4])
        self.check_period(Period("选日期", jan2, jan2), [])
        self.check_period(Period("选日期", date(2025, 12, 31), jan1), [3, 4])
        with self.assertRaises(ValueError):
            Period("选日期", jan2, jan1).sql(self.today)

    def test_calendar_boundaries(self):
        self.assertEqual(month_shift(date(2026, 1, 1), -1), date(2025, 12, 1))
        self.assertEqual(month_shift(date(2025, 12, 1), 1), date(2026, 1, 1))
        self.assertEqual(Period("今天").sql(date(2024, 2, 29))[1],
                         ("2024-02-29", "2024-03-01"))

    def test_session_rates_ignore_pending_and_history(self):
        first = self.ledger.update(1, "输", "先手")
        self.assertEqual(self.ledger.session().first_rate, "—")
        self.ledger.update(2, "赢", "先手", "胜")
        self.ledger.update(3, "输", "后手", "负")
        self.ledger.update(4, "赢", "先手", "平")
        self.ledger.update(5, "", "", "胜")
        stats = self.ledger.session()
        self.assertEqual((stats.first, stats.first_settled, stats.first_rate), (3, 2, "50.0%"))
        self.assertEqual((stats.second, stats.second_rate), (1, "0.0%"))
        self.ledger.change(first, ("赢", "后手", "胜"))
        self.assertEqual(self.ledger.session().second_rate, "50.0%")
        self.ledger.change(first)
        self.assertEqual(self.ledger.session().second_rate, "0.0%")
