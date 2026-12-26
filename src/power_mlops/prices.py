"""Price tools for the assistant: read silver data and find the best hours. No model involved.

A "day" is always a German calendar day, so it has 23 or 25 hours when the clocks change.
"""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

SILVER = Path.home() / "data/lake/silver/energy/smard"
LOCAL_TZ = "Europe/Berlin"


def day_index(day: str | date) -> pd.DatetimeIndex:
    """Every hour of a German calendar day, in German time."""
    start = pd.Timestamp(day)
    if start.tz is not None or start != start.normalize():
        raise ValueError(f"expected a date such as 2026-12-24, got {day!r}")
    end = (start + pd.Timedelta(days=1)).tz_localize(LOCAL_TZ)
    return pd.date_range(start.tz_localize(LOCAL_TZ), end, freq="h", inclusive="left")


def get_prices(day: str | date, silver: Path = SILVER) -> pd.Series:
    """Published day-ahead prices for one day in EUR/MWh. Missing hours are NaN."""
    prices = pd.read_parquet(silver / "day_ahead_prices")["price_eur_mwh"]
    return prices.reindex(day_index(day))


def get_grid_forecast(day: str | date, silver: Path = SILVER) -> pd.DataFrame:
    """Forecast load, wind and solar for one day in MWh per hour. Missing hours are NaN.

    Wind and solar for tomorrow can be published as late as 18:00, so use this to explain
    a price, not to predict one at 11:00.
    """
    fc = pd.read_parquet(silver / "forecasts").reindex(day_index(day))
    return pd.DataFrame({
        "load": fc["load_fc"],
        "wind": fc["wind_onshore_fc"] + fc["wind_offshore_fc"],
        "solar": fc["solar_fc"],
        "residual_load": fc["residual_load_fc"],
    })


def best_hours(prices: pd.Series, hours: int, *, dearest: bool = False, consecutive: bool = True) -> dict:
    """Find the cheapest hours to use power, or the dearest hours to sell it.

    prices: hourly, with a timezone-aware index. Hours with no price are never chosen.
    Ties go to the earliest option.
    """
    if isinstance(hours, bool) or not isinstance(hours, int) or hours < 1:
        raise ValueError(f"hours must be a whole number of at least 1, got {hours!r}")
    if prices.empty:
        raise ValueError("no prices given")
    if prices.index.tz is None:
        raise ValueError("prices need a timezone-aware index")

    # a complete hourly grid, so that hours on either side of a gap never look consecutive
    s = prices.sort_index()
    s = s.reindex(pd.date_range(s.index[0], s.index[-1], freq="h"))
    if hours > len(s):
        raise ValueError(f"asked for {hours} hours, but there are only {len(s)}")

    sign = -1 if dearest else 1
    if consecutive:
        # rolling().mean() is NaN when any hour in the block is missing
        means = (sign * s).rolling(hours).mean().round(6)
        if means.isna().all():
            raise ValueError(f"no {hours} consecutive hours with prices")
        end = int(np.nanargmin(means.to_numpy()))
        chosen = s.iloc[end - hours + 1:end + 1]
    else:
        known = s.dropna()
        if len(known) < hours:
            raise ValueError(f"asked for {hours} hours, but only {len(known)} have prices")
        chosen = known.iloc[np.argsort((sign * known).to_numpy(), kind="stable")[:hours]].sort_index()

    return {
        "hours": list(chosen.index),                    # start of each chosen hour
        "average": round(float(chosen.mean()), 2),
        "day_average": round(float(s.mean()), 2),
        "missing_hours": int(s.isna().sum()),
    }
