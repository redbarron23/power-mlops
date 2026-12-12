"""Build the silver layer from the SMARD JSON chunks in bronze.

Bronze: weekly JSON files from scripts/ingest_smard.py, {"series": [[epoch_ms, value], ...]}
Silver: one row per hour, UTC index, float values, Parquet partitioned by year
  day_ahead_prices/  price_eur_mwh
  forecasts/         one column per forecast series (MWh per hour)

Run:  uv run python scripts/build_silver.py
Silver is rebuilt from bronze every time, so it is safe to re-run after fixing this script.
"""
import json
from pathlib import Path

import pandas as pd

from ingest_smard import LAKE_BRONZE, SERIES

LAKE = Path.home() / "data/lake"
SILVER = LAKE / "silver/energy/smard"


def load_bronze(folder: Path, column: str) -> pd.Series:
    files = sorted(folder.glob("*.json"))
    if not files:
        raise SystemExit(f"No JSON chunks in {folder}; run scripts/ingest_smard.py first")
    rows = [row for f in files for row in json.loads(f.read_text())["series"]]
    df = pd.DataFrame(rows, columns=["epoch_ms", column])
    df["time_utc"] = pd.to_datetime(df["epoch_ms"], unit="ms", utc=True)
    return (
        df.dropna(subset=[column])                   # the newest week has nulls for future hours
          .drop_duplicates("time_utc", keep="last")  # chunks can overlap at the edges
          .set_index("time_utc")
          .sort_index()[column]
          .astype("float64")
    )


def quality_report(df: pd.DataFrame) -> None:
    expected = pd.date_range(df.index.min(), df.index.max(), freq="h")
    print(f"  range (UTC): {df.index.min()} -> {df.index.max()}  ({len(expected):,} hours)")
    for col in df.columns:
        s = df[col].reindex(expected)
        missing = s.index[s.isna()]
        first = f" (first: {missing[0]})" if len(missing) else ""
        print(f"  {col:<17} missing {len(missing):>4}{first}  min {s.min():>9.1f}  max {s.max():>9.1f}")


def write_silver(df: pd.DataFrame, folder: Path) -> None:
    for year, part in df.groupby(df.index.year):
        out = folder / f"year={year}"
        out.mkdir(parents=True, exist_ok=True)
        part.to_parquet(out / "part-0.parquet")
    print(f"  wrote {len(df):,} rows -> {folder}/year=*/part-0.parquet")


def bronze_series(name: str) -> pd.Series:
    return load_bronze(LAKE_BRONZE / SERIES[name][1], name)


if __name__ == "__main__":
    print("day_ahead_prices")
    prices = bronze_series("price").rename("price_eur_mwh").to_frame()
    quality_report(prices)
    write_silver(prices, SILVER / "day_ahead_prices")

    print("forecasts")
    forecasts = pd.concat([bronze_series(n) for n in SERIES if n != "price"], axis=1, sort=True)
    quality_report(forecasts)
    write_silver(forecasts, SILVER / "forecasts")
