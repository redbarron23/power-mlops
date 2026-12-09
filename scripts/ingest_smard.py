"""Download SMARD day-ahead prices (DE/LU) into the bronze layer of the data lake."""
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://www.smard.de/app/chart_data"
FILTER = 4169          # Marktpreis: Deutschland/Luxemburg
REGION = "DE-LU"
RESOLUTION = "hour"
BRONZE = Path.home() / "data/lake/bronze/energy/smard/day_ahead_prices/api"
WEEK_MS = 7 * 24 * 3600 * 1000


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.load(resp)


def download(start: str) -> int:
    start_ms = int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp() * 1000)
    index = get_json(f"{BASE}/{FILTER}/{REGION}/index_{RESOLUTION}.json")["timestamps"]
    chunks = [ts for ts in index if ts >= start_ms - WEEK_MS]
    BRONZE.mkdir(parents=True, exist_ok=True)

    for ts in chunks:
        out = BRONZE / f"{FILTER}_{REGION}_{RESOLUTION}_{ts}.json"
        # skip chunks we already have, but always refresh the newest (still-growing) week
        if out.exists() and ts != chunks[-1]:
            continue
        data = get_json(f"{BASE}/{FILTER}/{REGION}/{FILTER}_{REGION}_{RESOLUTION}_{ts}.json")
        out.write_text(json.dumps(data))
        time.sleep(0.5)  # be polite to a public service
    return len(chunks)


if __name__ == "__main__":
    start = sys.argv[1] if len(sys.argv) > 1 else "2025-01-01"
    n = download(start)
    print(f"{n} weekly chunks in {BRONZE}")
