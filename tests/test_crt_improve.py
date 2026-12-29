import tempfile
import unittest
import zipfile
from datetime import date, datetime
from pathlib import Path

from bot.sessions import NEW_YORK, UTC
from data_tools import crt_improve as i
from data_tools import crt_test as crt
from data_tools.minute_prices import read_minutes
from tests.test_crt import C, DAY, chart

# 60-minute candles: 7:30 to 8:30, 8:30 to 9:30 is candle 1 here (begin = 60 is not used), so candle 2 ends at 10:00
PATH = [(-90, 1050), (-70, 1000), (-50, 1100), (-30, 1080), (-10, 1110), (20, 1060), (30, 1070), (60, 990), (120, 1000)]
SAME = {"r", "in", "out", "level", "stop", "target", "risk", "sign"}


def go(path, version, flip=False, bias=None):
    return i.run([(DAY, 390, chart(path, flip))], {DAY: {30: 0.5}}, bias or {}, version, C, keep := []) and keep


class ImproveTests(unittest.TestCase):
    def test_the_start_is_the_quiet_day_version(self):
        checked = 0
        for seed in range(40):
            path = [(-180 + 9 * k, 1000 + (37 * k * k + seed * k * 11) % 97) for k in range(63)]
            m = chart(path)
            first, second = crt.candle(m, -90, 60), crt.candle(m, -30, 60)
            way = crt.setup(first, second)
            if way:
                a = crt.trade(m, 30, 60, way, first, second, 360, 385, "swing", True, C)
                b = i.trade(m, 30, way, first, second, 390, i.START, C)
                self.assertEqual(a, b and {k: b[k] for k in SAME})
                checked += a is not None
        self.assertGreater(checked, 2)

    def test_entries_exits_and_filters(self):
        t, = go(PATH, ("break", "day", "none", 0))
        self.assertEqual((t["sign"], t["level"], t["stop"], t["target"]), (-1, 1060, 1111, 1000))
        t, = go(PATH, ("close", "day", "none", 0))
        self.assertEqual((t["in"], t["level"], t["stop"]), (30, 1070, 1111))
        slow = PATH[:7] + [(40, 1050), (200, 1040)]
        t, = go(slow, ("break", "candle 3", "none", 0))
        self.assertEqual(t["out"], 90)
        self.assertEqual(go(slow, ("break", "day", "none", 0))[0]["out"], 385)
        self.assertTrue(go(PATH, ("break", "day", "none", 0.5)))
        self.assertFalse(go([(-90, 1050), (-70, 1040)] + PATH[2:], ("break", "day", "none", 0.5)))       # 20 to win, 51 to lose
        self.assertTrue(go(PATH, ("break", "day", "bias", 0), bias={DAY: -1}))
        self.assertFalse(go(PATH, ("break", "day", "bias", 0), bias={DAY: 1}))
        self.assertTrue(go(PATH, ("break", "day", "sweep", 0)))
        self.assertFalse(go([(-150, 1050), (-120, 1130), (-91, 1050)] + PATH, ("break", "day", "sweep", 0)))

    def test_mirror_and_no_later_prices(self):
        for v in i.VERSIONS:
            one, two = go(PATH, v, bias={DAY: -1}), go(PATH, v, True, bias={DAY: 1})
            self.assertEqual([round(t["r"], 6) for t in one or []], [round(t["r"], 6) for t in two or []])
            for t in one or []:
                full = chart(PATH)
                cut = {k: b for k, b in full.items() if k <= t["out"]}
                first, second = crt.candle(cut, -90, 60), crt.candle(cut, -30, 60)
                self.assertEqual(i.trade(cut, 30, t["sign"], first, second, 390, v, C)["r"], t["r"])
        self.assertEqual(len(set(i.VERSIONS)), 24)

    def test_bias_uses_only_earlier_days(self):
        class B:
            def __init__(self, close): self.close = close
        s = [(k, [B(100 + k)]) for k in range(21)] + [(21, [B(1)]), (22, [B(1)])]
        self.assertEqual(i.biases(s), {20: 1, 21: 1, 22: -1})

    def test_multiplying_changes_nothing_when_costs_are_multiplied_too(self):
        day = [(DAY, 390, chart(PATH))]
        f = i.LEVEL / day[0][2][0].open
        up, = i.levelled(day)
        self.assertAlmostEqual(up[2][0].open, i.LEVEL)
        self.assertAlmostEqual(up[2][25].low, day[0][2][25].low * f)

    def test_new_york_clock(self):
        with tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(Path(folder) / "a.zip", "w") as z:
                z.writestr("a.csv", "20140318 093000;1;1;1;1;0\n20140702 093000;1;1;1;1;0\n")
            got = [b.time for b in read_minutes(folder, NEW_YORK, 0)]
        self.assertEqual(got, [datetime(2014, 3, 18, 13, 30, tzinfo=UTC), datetime(2014, 7, 2, 13, 30, tzinfo=UTC)])
        self.assertEqual([i.clocks_apart(date(2014, 3, d)) for d in (7, 18, 31)], [False, True, False])
        self.assertTrue(all(date.fromisoformat(d).weekday() < 5 for d in i.HOLIDAYS + i.EARLY))


if __name__ == "__main__":
    unittest.main()
