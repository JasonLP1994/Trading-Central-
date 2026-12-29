import unittest
from datetime import datetime, timedelta, timezone

from bot.market_data import Bar
from data_tools import zone_sweep_test as z
from tests.test_demo import prices

START = datetime(2026, 6, 9, 2, 0, tzinfo=timezone.utc)


def chart(closes, step=15):
    """Candles that open at the last close, with small wicks."""
    out, last = [], closes[0]
    for k, x in enumerate(closes):
        out.append(Bar(START + k * timedelta(minutes=step), last, max(last, x) + 1, min(last, x) - 1, x, 0))
        last = x
    return out


# the video's picture: fall, zone, rise, pullback, break, new high, fall through the pullback low into the zone, close above
PICTURE = [150, 140, 130, 120, 110, 105, 125, 145, 165, 185, 175, 165, 155, 145, 155, 165, 175, 190, 200, 185, 165, 145, 130]


class ZoneSweepTests(unittest.TestCase):
    def picture(self):
        c = chart(PICTURE)
        b = Bar(c[-1].time + z.FIFTEEN, 130, 131, 108, 118, 0)          # dips into the zone and closes back above it
        return c + [b]

    def test_the_picture_in_the_video(self):
        c = self.picture()
        s, = z.signals(c, 1)
        self.assertEqual((s["swing"], s["origin"], s["broke"]), (9, 5, 17))
        self.assertEqual((s["zone"], s["pullback"]), ((104, 111), 144))
        self.assertEqual((s["stop"], s["target"], s["at"]), (103, 201, c[-1].time + z.FIFTEEN))
        flip = [Bar(b.time, -b.open, -b.low, -b.high, -b.close, 0) for b in c]
        t, = z.signals(flip, -1)
        self.assertEqual((t["stop"], t["target"], t["at"]), (-103, -201, s["at"]))

    def test_no_signal_without_every_step(self):
        c = self.picture()
        b = c[-1]
        self.assertEqual(z.signals(c[:-1], 1), [])                                              # no touch
        self.assertEqual(z.signals(c[:-1] + [Bar(b.time, 130, 131, 103.5, 118, 0)], 1), [])     # went below the zone
        self.assertEqual(z.signals(c[:-1] + [Bar(b.time, 130, 131, 108, 110, 0)], 1), [])       # no close above it
        flat = [min(x, 184) for x in PICTURE]
        self.assertEqual(z.signals(chart(flat) + [b], 1), [])                                   # no break of structure

    def test_trades_on_five_minute_bars(self):
        bars = prices(26)
        spreads = {b.time: 1.0 for b in bars}
        found = z.trades(bars, spreads)
        self.assertGreater(len(found), 5)
        for a, b in zip(found, found[1:]):
            self.assertGreaterEqual(b["entry_time"], a["exit_time"])
        for t in found:
            self.assertGreaterEqual(t["reward"], 1)
            self.assertLess(t["exit_time"], z.windows(t["day"])["new_york"][1])
            self.assertLess(t["entry_time"], z.windows(t["day"])["new_york"][1] - timedelta(hours=1))
            if t["exit_reason"] == "stop":
                self.assertLessEqual(t["r"], -0.99)
        t = found[len(found) // 2]                                      # later prices never change the plan
        cut = [b for b in bars if b.time <= t["entry_time"]]
        last = z.trades(cut, spreads)[-1]
        for k in ("entry_time", "stop", "target", "side"):
            self.assertEqual(last[k], t[k])


if __name__ == "__main__":
    unittest.main()
