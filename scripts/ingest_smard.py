"""Download SMARD series (DE/LU) into the bronze layer of the data lake.

Prices plus the day-ahead forecasts that drive them: wind, solar, load, residual load.
Each series is stored as SMARD's weekly JSON chunks, unchanged.

Run:  uv run python scripts/ingest_smard.py [start-date] [series ...]
      uv run python scripts/ingest_smard.py 2025-01-01                 # all series
      uv run python scripts/ingest_smard.py 2025-01-01 price solar_fc  # some series
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://www.smard.de/app/chart_data"
REGION = "DE-LU"
RESOLUTION = "hour"
LAKE_BRONZE = Path.home() / "data/lake/bronze/energy/smard"
WEEK_MS = 7 * 24 * 3600 * 1000

# name -> (SMARD filter id, bronze folder). Values are MWh per hour, prices EUR/MWh.
SERIES = {
    "price":            (4169, "day_ahead_prices/api"),      # day-ahead price
    "wind_onshore_fc":  (123,  "forecast_wind_onshore/api"),
    "wind_offshore_fc": (3791, "forecast_wind_offshore/api"),
    "solar_fc":         (125,  "forecast_solar/api"),
    "load_fc":          (411,  "forecast_load/api"),
    "residual_load_fc": (4362, "forecast_residual_load/api"),  # load minus wind and solar
}


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.load(resp)


def download(name: str, start: str) -> int:
    filter_id, folder = SERIES[name]
    bronze = LAKE_BRONZE / folder
    start_ms = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp() * 1000)
    index = get_json(f"{BASE}/{filter_id}/{REGION}/index_{RESOLUTION}.json")["timestamps"]
    chunks = [ts for ts in index if ts >= start_ms - WEEK_MS]
    bronze.mkdir(parents=True, exist_ok=True)

    fetched = 0
    for ts in chunks:
        out = bronze / f"{filter_id}_{REGION}_{RESOLUTION}_{ts}.json"
        # skip chunks we already have, but always refresh the newest (still-growing) week
        if out.exists() and ts != chunks[-1]:
            continue
        data = get_json(f"{BASE}/{filter_id}/{REGION}/{filter_id}_{REGION}_{RESOLUTION}_{ts}.json")
        out.write_text(json.dumps(data))
        fetched += 1
        time.sleep(0.5)  # be polite to a public service
    print(f"{name:<17} {len(chunks):>3} weekly chunks ({fetched} downloaded) in {bronze}")
    return len(chunks)


if __name__ == "__main__":
    start = sys.argv[1] if len(sys.argv) > 1 else "2025-01-01"
    names = sys.argv[2:] or list(SERIES)
    unknown = set(names) - set(SERIES)
    if unknown:
        raise SystemExit(f"unknown series {sorted(unknown)}; choose from {list(SERIES)}")
    for name in names:
        download(name, start)
