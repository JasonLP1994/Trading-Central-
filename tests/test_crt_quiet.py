import unittest
from datetime import date

from data_tools import crt_quiet_test as q
from data_tools import crt_test as crt
from data_tools import noise_area_test as noise
from data_tools.minute_prices import whole_days
from tests.test_crt import C, DAY, VIDEO, chart
from tests.test_demo import prices


class QuietTests(unittest.TestCase):
    def test_same_trade_as_crt_when_quiet(self):
        minutes, keep = chart(VIDEO), []
        version = (30, "swing", 1, 1.0)
        q.run([(DAY, 390, minutes)], {DAY: {30: 0.9}}, version, C, keep)
        self.assertEqual(keep, [{**crt.day_trades(minutes, 390, (30, 1, "swing", True), C)[0], "day": DAY}])
        self.assertEqual(q.run([(DAY, 390, minutes)], {DAY: {30: 1.1}}, version, C), [])
        self.assertEqual(q.run([(DAY, 390, minutes)], {DAY: {30: 0.9}}, (30, "swing", 1, 0.5), C), [])
        self.assertEqual(q.run([(DAY, 390, minutes)], {}, version, C), [])            # not known, so no trade

    def test_quiet_uses_setup_c_s_area_and_no_later_prices(self):
        bars = prices(45)
        sessions = noise.sessions_of(bars, whole_days(bars))
        quiet, kept = q.quiet_times(sessions), []
        noise.run(sessions, noise.MAIN, 0.7, kept)
        self.assertGreater(len(kept), 0)
        for t in kept:                                                                 # Setup C only enters outside it
            self.assertGreater(quiet[t["day"]][5 * t["entry"]], 1)
        day, candles = sessions[-1]
        again = q.quiet_times(sessions[:-1] + [(day, candles[:12])])
        self.assertEqual(again[day], {k: v for k, v in quiet[day].items() if k <= 60})
        self.assertNotIn(sessions[0][0], quiet)

    def test_versions(self):
        self.assertEqual((len(set(q.VERSIONS)), q.MAIN), (16, (60, "swing", 1, 1.0)))
        self.assertIsInstance(DAY, date)


if __name__ == "__main__":
    unittest.main()
