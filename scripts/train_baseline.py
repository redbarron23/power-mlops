"""Train and evaluate baseline models for day-ahead price forecasting.

Gold: hourly features from scripts/build_gold.py
Split by time: train on 2025, test on 2026 (never shuffle time series: the model
must not learn from the future it is tested on).

Models:
  naive_24h    price = same hour yesterday            (no training, the bar to beat)
  naive_168h   price = same hour last week
  gbm_prices   gradient-boosted trees on price history and calendar only
  gbm          the same model on all gold features, so the gap shows what the forecasts add

Run:  uv run python scripts/train_baseline.py
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from build_gold import FORECAST_FEATURES

GOLD = Path.home() / "data/lake/gold/energy/features/price_features.parquet"
RESULTS = Path(__file__).resolve().parents[1] / "results"
TARGET = "price_eur_mwh"
TEST_START = "2026-01-01"          # UTC; everything before is training data
SEED = 42


def split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    train, test = df[df.index < TEST_START], df[df.index >= TEST_START]
    print(f"train: {len(train):>6,} hours  {train.index.min():%Y-%m-%d} -> {train.index.max():%Y-%m-%d}")
    print(f"test:  {len(test):>6,} hours  {test.index.min():%Y-%m-%d} -> {test.index.max():%Y-%m-%d}\n")
    return train, test


def scores(y: pd.Series, pred: np.ndarray) -> dict:
    return {
        "mae": round(mean_absolute_error(y, pred), 2),    # average miss in EUR/MWh
        "rmse": round(root_mean_squared_error(y, pred), 2),  # punishes big misses (price spikes) more
    }


def main() -> None:
    df = pd.read_parquet(GOLD)
    train, test = split(df)
    features = [c for c in df.columns if c != TARGET]

    preds = {
        "naive_24h": test["price_lag_24h"].to_numpy(),
        "naive_168h": test["price_lag_168h"].to_numpy(),
    }
    feature_sets = {
        "gbm_prices": [c for c in features if c not in FORECAST_FEATURES],
        "gbm": features,
    }
    for name, cols in feature_sets.items():
        model = HistGradientBoostingRegressor(max_iter=500, learning_rate=0.05, random_state=SEED)
        model.fit(train[cols], train[TARGET])
        preds[name] = model.predict(test[cols])

    results = {name: scores(test[TARGET], p) for name, p in preds.items()}
    base = results["naive_24h"]["mae"]
    print(f"{'model':<12} {'MAE':>8} {'RMSE':>8}  vs naive_24h")
    for name, r in results.items():
        print(f"{name:<12} {r['mae']:>8.2f} {r['rmse']:>8.2f}  {100 * (r['mae'] - base) / base:+6.1f}%")

    # where does the model miss? MAE by local hour of day
    err = pd.DataFrame({"gbm": np.abs(test[TARGET] - preds["gbm"]),
                        "naive_24h": np.abs(test[TARGET] - preds["naive_24h"])})
    by_hour = err.groupby(test["hour"]).mean().round(1)
    print("\nMAE by local hour (worst 5 for gbm):")
    print(by_hour.sort_values("gbm", ascending=False).head(5).to_string())

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"baseline_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps({
        "train_rows": len(train), "test_rows": len(test), "test_start": TEST_START,
        "features": feature_sets, "metrics": results,
        "mae_by_hour": by_hour.to_dict(),
    }, indent=2))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
