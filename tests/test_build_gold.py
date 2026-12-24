"""Forecast features must only use values published by 11:00 on the day before delivery.

Run:  uv run python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_gold import FORECAST_FEATURES, LOCAL_TZ, add_forecast_features, previous_local_day  # noqa: E402

LATE = ["wind_onshore_fc", "wind_offshore_fc", "solar_fc", "residual_load_fc"]


def local_day(day: str) -> pd.DatetimeIndex:
    start = pd.Timestamp(day, tz=LOCAL_TZ)
    end = start + pd.DateOffset(days=1)
    return pd.date_range(start, end, freq="h", inclusive="left").tz_convert("UTC")


def forecasts(start: str, end: str) -> pd.DataFrame:
    idx = pd.date_range(start, end, freq="h", tz="UTC")
    rng = np.random.default_rng(0)
    return pd.DataFrame({c: rng.uniform(1e3, 5e4, len(idx)) for c in ["load_fc", *LATE]}, index=idx)


class PreviousLocalDay(unittest.TestCase):
    def test_always_the_calendar_day_before(self):
        # ordinary day, 25-hour autumn day, 23-hour spring day, and the days after both
        for day, hours in [("2026-06-10", 24), ("2026-10-25", 25), ("2026-10-26", 24),
                           ("2026-03-29", 23), ("2026-03-30", 24)]:
            with self.subTest(day=day):
                idx = local_day(day)
                self.assertEqual(len(idx), hours)
                got = set(previous_local_day(idx).tz_convert(LOCAL_TZ).date)
                self.assertEqual(got, {(pd.Timestamp(day) - pd.Timedelta(days=1)).date()})

    def test_same_clock_hour(self):
        idx = local_day("2026-10-25")
        prev = previous_local_day(idx).tz_convert(LOCAL_TZ)
        self.assertEqual(list(prev.hour), list(idx.tz_convert(LOCAL_TZ).hour))


class ForecastFeatures(unittest.TestCase):
    def test_late_forecasts_for_delivery_day_are_never_used(self):
        for day in ["2026-06-10", "2026-10-25", "2026-03-29"]:
            with self.subTest(day=day):
                start = pd.Timestamp(day) - pd.Timedelta(days=5)
                fc = forecasts(str(start), str(start + pd.Timedelta(days=10)))
                target = pd.DataFrame(index=local_day(day))
                before = add_forecast_features(target, fc)
                fc.loc[fc.index >= target.index[0], LATE] = -1.0   # overwrite day D and later
                pd.testing.assert_frame_equal(before, add_forecast_features(target, fc))

    def test_load_is_for_delivery_day(self):
        fc = forecasts("2026-06-05", "2026-06-15")
        idx = local_day("2026-06-10")
        out = add_forecast_features(pd.DataFrame(index=idx), fc)
        np.testing.assert_allclose(out["load_fc"], fc.loc[idx, "load_fc"])
        self.assertEqual(list(out.columns), FORECAST_FEATURES)

    def test_gap_stays_empty(self):
        fc = forecasts("2026-06-05", "2026-06-15")
        idx = local_day("2026-06-10")
        out = add_forecast_features(pd.DataFrame(index=idx), fc.drop(idx[5]))
        self.assertEqual(int(out["load_fc"].isna().sum()), 1)
        self.assertTrue(np.isnan(out["load_fc"].iloc[5]))


if __name__ == "__main__":
    unittest.main()
