"""One request at a time, raw cache first, then incremental change checks."""

import time, json, requests, logging, os
from pathlib import Path
from datetime import date
from .transform import utc


def download(api, path):
    for attempt in range(4):
        try:
            time.sleep(1 + attempt)
            r = requests.get("https://api.openligadb.de/" + api, timeout=35)
            r.raise_for_status()
            value = r.json()
            if not value:
                raise ValueError(api)
            path.with_suffix(".tmp").write_bytes(r.content)
            path.with_suffix(".tmp").replace(path)
            return value
        except Exception:
            logging.exception("Attempt %d: %s", attempt + 1, api)
            if attempt == 3:
                raise


def fetch(mode="full"):
    folder = Path("data/raw")
    folder.mkdir(parents=True, exist_ok=True)
    cache = folder / "updates"
    cache.mkdir(exist_ok=True)
    for league in ["bl1", "bl2"]:
        for year in range(2010, 2026):
            path = folder / f"{league}_{year}.json"
            table = folder / f"table_{league}_{year}.json"
            endpoint = f"{league}/{year}"
            changed = False
            if not path.exists():
                download("getmatchdata/" + endpoint, path)
                changed = True
            elif mode == "incremental":
                games = json.loads(path.read_bytes())
                done = len(games) == 306 and all(g["matchIsFinished"] for g in games)
                if (
                    not done
                    or date.today() < date(year + 1, 7, 1)
                    or os.getenv("CHECK_HISTORY")
                ):
                    for day in range(1, 35):
                        block = [g for g in games if g["group"]["groupOrderID"] == day]
                        tag = cache / f"{league}_{year}_{day}"
                        if len(block) == 9 and all(g["matchIsFinished"] for g in block):
                            stamp = download(
                                f"getlastchangedate/{endpoint}/{day}",
                                tag.with_suffix(".stamp"),
                            )
                            if utc(stamp) <= max(
                                utc(g["lastUpdateDateTime"]) or "" for g in block
                            ):
                                continue
                        new = download(
                            f"getmatchdata/{endpoint}/{day}", tag.with_suffix(".json")
                        )
                        games = [g for g in games if g not in block] + new
                        changed = True
                    if changed:
                        path.with_suffix(".tmp").write_text(json.dumps(games))
                        path.with_suffix(".tmp").replace(path)
            if changed or not table.exists():
                download("getbltable/" + endpoint, table)
