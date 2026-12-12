"""Build the silver layer from the SMARD JSON chunks in bronze.

Bronze: weekly JSON files from scripts/ingest_smard.py, {"series": [[epoch_ms, price], ...]}
Silver: one row per hour, UTC index, float prices, Parquet partitioned by year.

Run:  uv run python scripts/build_silver.py
Silver is rebuilt from bronze every time, so it is safe to re-run after fixing this script.
"""
import json
from pathlib import Path

import pandas as pd

LAKE = Path.home() / "data/lake"
BRONZE = LAKE / "bronze/energy/smard/day_ahead_prices/api"
SILVER = LAKE / "silver/energy/smard/day_ahead_prices"


def load_bronze(folder: Path = BRONZE) -> pd.DataFrame:
    files = sorted(folder.glob("*.json"))
    if not files:
        raise SystemExit(f"No JSON chunks in {folder}; run scripts/ingest_smard.py first")
    rows = [row for f in files for row in json.loads(f.read_text())["series"]]
    df = pd.DataFrame(rows, columns=["epoch_ms", "price_eur_mwh"])
    df["time_utc"] = pd.to_datetime(df["epoch_ms"], unit="ms", utc=True)
    return (
        df.dropna(subset=["price_eur_mwh"])          # the newest week has nulls for future hours
          .drop_duplicates("time_utc", keep="last")  # chunks can overlap at the edges
          .set_index("time_utc")
          .sort_index()[["price_eur_mwh"]]
          .astype("float64")
    )


def quality_report(df: pd.DataFrame) -> None:
    expected = pd.date_range(df.index.min(), df.index.max(), freq="h")
    missing = expected.difference(df.index)
    print(f"rows:            {len(df):,}")
    print(f"range (UTC):     {df.index.min()} -> {df.index.max()}")
    print(f"missing hours:   {len(missing)}" + (f" (first: {missing[0]})" if len(missing) else ""))
    print(f"negative hours:  {(df['price_eur_mwh'] < 0).sum()}")
    print(f"price min/max:   {df['price_eur_mwh'].min():.2f} / {df['price_eur_mwh'].max():.2f} EUR/MWh")


def write_silver(df: pd.DataFrame, folder: Path = SILVER) -> None:
    for year, part in df.groupby(df.index.year):
        out = folder / f"year={year}"
        out.mkdir(parents=True, exist_ok=True)
        part.to_parquet(out / "part-0.parquet")
        print(f"wrote {len(part):>6,} rows -> {out / 'part-0.parquet'}")


if __name__ == "__main__":
    prices = load_bronze()
    quality_report(prices)
    write_silver(prices)
