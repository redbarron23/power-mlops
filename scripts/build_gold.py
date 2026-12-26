"""Build the gold layer: model-ready features for day-ahead price forecasting.

Silver: hourly UTC prices and forecasts, Parquet by year (scripts/build_silver.py)
Gold:   one row per hour with the target and features, one Parquet file

Run:  uv run python scripts/build_gold.py

No look-ahead: prices for day D are set in the auction at noon on D-1, when prices
are known only up to the end of D-1. Every price feature is therefore at least
24 hours old (lag 24h = same hour yesterday, which was set in the D-2 auction).
Lags are taken on a complete hourly grid, so a missing hour in silver
(e.g. SMARD has no prices for 2026-11-21) cannot shift a lag onto the wrong hour.

Forecasts: our price forecast is due at 11:00 on D-1, so what counts is when SMARD's
sources must publish (SMARD user manual, April 2026):
  load            two hours before day-ahead gate closure (10:00)  -> day D is usable
  wind, solar     by 18:00 on D-1, after our cutoff               -> only day D-1
  residual load   load minus wind and solar, so as late as those  -> only day D-1
"Day D-1" means the same local clock hour one calendar day earlier, not 24 elapsed
hours: on the 25-hour autumn day those differ, and 24 hours back can still be day D.
"""
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

LAKE = Path.home() / "data/lake"
SILVER = LAKE / "silver/energy/smard/day_ahead_prices"
SILVER_FORECASTS = LAKE / "silver/energy/smard/forecasts"
GOLD = LAKE / "gold/energy/features/price_features.parquet"
LOCAL_TZ = "Europe/Berlin"
MIN_LAG_H = 24

# Columns added by add_forecast_features. They may be NaN: missing forecast hours are
# reported and left empty (HistGradientBoosting handles NaN), never filled.
FORECAST_FEATURES = [
    "load_fc", "load_fc_change_1d",
    "wind_fc_prev_day", "solar_fc_prev_day", "residual_load_fc_prev_day", "renewables_share_prev_day",
]


def load_silver(folder: Path = SILVER) -> pd.Series:
    df = pd.read_parquet(folder)                 # reads all year=... partitions
    s = df["price_eur_mwh"].sort_index()
    full = pd.date_range(s.index.min(), s.index.max(), freq="h", tz="UTC")
    return s.reindex(full).rename_axis("time_utc")   # gaps become NaN, rows stay aligned


def build_features(price: pd.Series) -> pd.DataFrame:
    df = pd.DataFrame({"price_eur_mwh": price})

    # price history, all at least MIN_LAG_H old
    for lag in (24, 48, 168):
        df[f"price_lag_{lag}h"] = price.shift(lag)
    known = price.shift(MIN_LAG_H)
    df["price_mean_24h"] = known.rolling(24, min_periods=20).mean()
    df["price_std_24h"] = known.rolling(24, min_periods=20).std()
    df["price_mean_168h"] = known.rolling(168, min_periods=120).mean()

    # calendar, in local time (demand follows the German clock, not UTC)
    local = df.index.tz_convert(LOCAL_TZ)
    df["hour"] = local.hour
    df["weekday"] = local.day_of_week             # Monday = 0
    df["month"] = local.month
    df["is_weekend"] = (local.day_of_week >= 5).astype("int8")
    de_holidays = holidays.Germany(years=range(local.year.min(), local.year.max() + 1))
    df["is_holiday"] = pd.Index(local.date).isin(list(de_holidays)).astype("int8")
    return df


def load_forecasts(folder: Path = SILVER_FORECASTS) -> pd.DataFrame:
    if not folder.exists():
        raise SystemExit(f"No forecasts in {folder}; run ingest_smard.py and build_silver.py first")
    return pd.read_parquet(folder).sort_index()


def previous_local_day(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """UTC time of the same German clock hour one calendar day earlier, for each hour."""
    clock = index.tz_convert(LOCAL_TZ).tz_localize(None) - pd.Timedelta(days=1)
    # a clock hour that occurs twice (autumn) takes the first one, one that is skipped (spring) the next
    first = np.ones(len(clock), dtype=bool)
    return clock.tz_localize(LOCAL_TZ, ambiguous=first, nonexistent="shift_forward").tz_convert("UTC")


def add_forecast_features(df: pd.DataFrame, fc: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    today = fc.reindex(df.index)                              # day D: load only, see docstring
    prev = fc.reindex(previous_local_day(df.index)).set_axis(df.index)
    wind = prev["wind_onshore_fc"] + prev["wind_offshore_fc"]

    df["load_fc"] = today["load_fc"]
    df["load_fc_change_1d"] = today["load_fc"] - prev["load_fc"]
    df["wind_fc_prev_day"] = wind
    df["solar_fc_prev_day"] = prev["solar_fc"]
    df["residual_load_fc_prev_day"] = prev["residual_load_fc"]
    df["renewables_share_prev_day"] = (wind + prev["solar_fc"]) / prev["load_fc"]
    return df


def report(df: pd.DataFrame, gold: pd.DataFrame) -> None:
    no_target = df["price_eur_mwh"].isna().sum()
    print(f"hours on grid:     {len(df):,}")
    print(f"no target (gaps):  {no_target}")
    print(f"dropped, no lags:  {len(df) - no_target - len(gold)} (start-up week, and hours whose lags fall in a gap)")
    print(f"gold rows:         {len(gold):,}  {gold.index.min()} -> {gold.index.max()}")
    print(f"holiday hours:     {gold['is_holiday'].sum()}")
    print(f"columns:           {', '.join(gold.columns)}")
    print("missing forecast hours in gold (left empty, not filled):")
    for col in FORECAST_FEATURES:
        print(f"  {col:<26} {gold[col].isna().sum():>5}")


if __name__ == "__main__":
    prices = build_features(load_silver())
    features = add_forecast_features(prices, load_forecasts())
    gold = features.dropna(subset=list(prices.columns))   # a forecast gap does not drop the hour
    report(features, gold)
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    gold.to_parquet(GOLD)
    print(f"wrote {GOLD}")
