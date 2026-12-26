import unittest
from vision import parse, Round
from engine import Scan


def read(text):
    return parse([(280, 440, 720, 35, text)])


class TextTest(unittest.TestCase):
    def test_choice(self):
        self.assertEqual(read("对手正在选择先攻或者后攻"), ("输", "", ""))
        self.assertEqual(read("请选择先攻或者后攻"), ("赢", "", ""))

    def test_order(self):
        self.assertEqual(read("你是先攻")[1], "先手")
        self.assertEqual(read("You are Going Second.")[1], "后手")
        self.assertEqual(read("Your opponent is going first")[1], "后手")

    def test_title_geometry(self):
        self.assertEqual(read("VICTORY")[2], "")
        self.assertEqual(parse([(320, 240, 640, 105, "VICTORY")])[2], "胜")
        self.assertEqual(parse([(320, 240, 640, 105, "LOSE")])[2], "负")


class MatchTest(unittest.TestCase):
    def test_coin_is_independent(self):
        r = Round()
        r.feed(("赢", "", "", ""), 0)
        r.feed(("", "后手", "", ""), 1)
        self.assertEqual(r.feed(("", "", "胜", ""), 24), ("赢", "后手", "胜"))

    def test_hold_and_rearm(self):
        r = Round()
        self.assertEqual(r.feed(("", "", "负", ""), 0), ("未知", "未知", "负"))
        self.assertIsNone(r.feed(("", "", "负", ""), 72))
        r.feed(("输", "", "", ""), 74)
        r.feed(("", "先手", "", ""), 75)
        self.assertEqual(r.feed(("", "", "负", ""), 78), ("输", "先手", "负"))

    def test_coin_requires_consistency(self):
        r = Round()
        r.feed(("", "", "", "赢"), 0)
        self.assertFalse(r.coin)
        r.feed(("", "", "", "赢"), 0.3)
        self.assertEqual(r.coin, "赢")
        r.feed(("输", "", "", ""), 1)
        self.assertEqual(r.coin, "输")

    def test_timing(self):
        scan = Scan()
        slow = scan.interval(0)
        scan.fast_until = 10
        self.assertLess(scan.interval(3), slow)
        scan.phase = "对局中"
        self.assertGreater(scan.interval(11), slow)


if __name__ == "__main__":
    unittest.main()
