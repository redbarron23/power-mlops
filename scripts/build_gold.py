"""Build the gold layer: model-ready features for day-ahead price forecasting.

Silver: hourly UTC prices, Parquet by year (scripts/build_silver.py)
Gold:   one row per hour with the target and features, one Parquet file

Run:  uv run python scripts/build_gold.py

No look-ahead: prices for day D are set in the auction at noon on D-1, when prices
are known only up to the end of D-1. Every price feature is therefore at least
24 hours old (lag 24h = same hour yesterday, which was set in the D-2 auction).
Lags are taken on a complete hourly grid, so a missing hour in silver
(e.g. SMARD has no prices for 2026-11-21) cannot shift a lag onto the wrong hour.
"""
from pathlib import Path

import holidays
import pandas as pd

LAKE = Path.home() / "data/lake"
SILVER = LAKE / "silver/energy/smard/day_ahead_prices"
GOLD = LAKE / "gold/energy/features/price_features.parquet"
LOCAL_TZ = "Europe/Berlin"
MIN_LAG_H = 24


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


def report(df: pd.DataFrame, gold: pd.DataFrame) -> None:
    no_target = df["price_eur_mwh"].isna().sum()
    print(f"hours on grid:     {len(df):,}")
    print(f"no target (gaps):  {no_target}")
    print(f"dropped, no lags:  {len(df) - no_target - len(gold)} (start-up week, and hours whose lags fall in a gap)")
    print(f"gold rows:         {len(gold):,}  {gold.index.min()} -> {gold.index.max()}")
    print(f"holiday hours:     {gold['is_holiday'].sum()}")
    print(f"columns:           {', '.join(gold.columns)}")


if __name__ == "__main__":
    features = build_features(load_silver())
    gold = features.dropna()
    report(features, gold)
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    gold.to_parquet(GOLD)
    print(f"wrote {GOLD}")
