"""Run:  uv run python -m unittest discover tests"""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from power_mlops.prices import best_hours, day_index, get_grid_forecast, get_prices


def day(values, start="2026-06-10"):
    idx = pd.date_range(start, periods=len(values), freq="h", tz="Europe/Berlin")
    return pd.Series(values, index=idx, dtype="float64")


def clock(result):
    return [t.hour for t in result["hours"]]


class BestHours(unittest.TestCase):
    def test_cheapest_block(self):
        r = best_hours(day([50, 40, 10, 20, 30, 60]), 3)
        self.assertEqual(clock(r), [2, 3, 4])
        self.assertEqual(r["average"], 20)
        self.assertEqual(r["day_average"], 35)

    def test_dearest_block(self):
        self.assertEqual(clock(best_hours(day([50, 40, 10, 90, 80, 60]), 2, dearest=True)), [3, 4])

    def test_separate_hours_are_returned_in_time_order(self):
        p = day([5, 90, 80, 1, 70, 3])
        self.assertEqual(clock(best_hours(p, 3, consecutive=False)), [0, 3, 5])
        self.assertEqual(clock(best_hours(p, 2, consecutive=False, dearest=True)), [1, 2])

    def test_negative_is_cheaper_than_zero(self):
        self.assertEqual(clock(best_hours(day([0, 10, -20, 5]), 1)), [2])

    def test_ties_take_the_earliest(self):
        p = day([10, 10, 10, 10])
        self.assertEqual(clock(best_hours(p, 2)), [0, 1])
        self.assertEqual(clock(best_hours(p, 2, consecutive=False)), [0, 1])
        self.assertEqual(clock(best_hours(p, 2, dearest=True)), [0, 1])

    def test_block_never_spans_a_missing_price(self):
        # the two cheapest hours sit on either side of the gap
        gap = day([60, 1, np.nan, 1, 50, 40])
        for p in (gap, gap.dropna()):                    # empty value, and no row at all
            r = best_hours(p, 2)
            self.assertEqual(clock(r), [3, 4])
            self.assertEqual(r["missing_hours"], 1)

    def test_unsorted_input(self):
        self.assertEqual(clock(best_hours(day([50, 40, 10, 20]).iloc[::-1], 2)), [2, 3])

    def test_bad_input(self):
        p = day([1, 2, 3])
        for hours in (0, -1, 4, 1.5, True):
            with self.subTest(hours=hours), self.assertRaises(ValueError):
                best_hours(p, hours)
        with self.assertRaises(ValueError):
            best_hours(day([1, np.nan, 3]), 2)
        with self.assertRaises(ValueError):
            best_hours(day([np.nan, np.nan]), 1, consecutive=False)
        with self.assertRaises(ValueError):
            best_hours(p.tz_localize(None), 1)
        with self.assertRaises(ValueError):
            best_hours(p.iloc[:0], 1)


class Days(unittest.TestCase):
    def test_length_of_day(self):
        for d, n in (("2026-06-10", 24), ("2026-03-29", 23), ("2026-10-25", 25)):
            with self.subTest(day=d):
                idx = day_index(d)
                self.assertEqual(len(idx), n)
                self.assertEqual({t.date().isoformat() for t in idx}, {d})

    def test_block_across_the_clock_change(self):
        idx = day_index("2026-10-25")
        p = pd.Series(50.0, index=idx)
        p.iloc[2:4] = 1                                  # 02:00 happens twice
        r = best_hours(p, 2)
        self.assertEqual(clock(r), [2, 2])
        self.assertEqual(r["hours"][1] - r["hours"][0], pd.Timedelta(hours=1))

    def test_rejects_a_time(self):
        with self.assertRaises(ValueError):
            day_index("2026-06-10 12:00")


class ReadSilver(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.silver = Path(tmp.name)
        idx = pd.date_range("2026-06-09", "2026-06-11 20:00", freq="h", tz="UTC", name="time_utc")
        n = np.arange(len(idx), dtype="float64")
        price = pd.DataFrame({"price_eur_mwh": n}, index=idx)
        fc = pd.DataFrame({"load_fc": n + 100, "wind_onshore_fc": n, "wind_offshore_fc": 1.0,
                           "solar_fc": 2.0, "residual_load_fc": 97.0}, index=idx)
        for name, df in (("day_ahead_prices", price), ("forecasts", fc)):
            folder = self.silver / name / "year=2026"
            folder.mkdir(parents=True)
            df.to_parquet(folder / "part-0.parquet")

    def test_prices_follow_the_german_day(self):
        p = get_prices("2026-06-10", self.silver)
        self.assertEqual(len(p), 24)
        self.assertEqual(p.iloc[0], 22)                  # 00:00 in Berlin is 22:00 UTC the day before

    def test_missing_hours_are_nan(self):
        self.assertEqual(int(get_prices("2026-06-11", self.silver).isna().sum()), 1)
        self.assertTrue(get_prices("2027-01-01", self.silver).isna().all())

    def test_grid_forecast_adds_up_wind(self):
        f = get_grid_forecast("2026-06-10", self.silver)
        self.assertEqual(f["wind"].iloc[0], 23)
        self.assertEqual(list(f.columns), ["load", "wind", "solar", "residual_load"])


if __name__ == "__main__":
    unittest.main()
