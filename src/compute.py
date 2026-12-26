from concurrent.futures import ProcessPoolExecutor
import hashlib, json, os
from pathlib import Path
from .model import fit, simulate, jobs


def compute(games):
    rows = sorted(
        [r[:7] + r[9:11] for r in games if r[11] and None not in r[9:11]],
        key=lambda r: (r[4], r[0]),
    )
    key = hashlib.sha256(
        (str(rows) + Path("src/model.py").read_text()).encode()
    ).hexdigest()
    f = Path("data/cache") / (key + ".json")
    if f.exists():
        return json.loads(f.read_text())
    hist, preds = fit(rows)
    with ProcessPoolExecutor(max_workers=int(os.getenv("WORKERS", "4"))) as pool:
        sims = [
            r
            for group in pool.map(simulate, jobs(rows, hist, preds), chunksize=4)
            for r in group
        ]
    data = {"elo_rating": hist, "prediction": preds, "sim_results": sims}
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(data))
    return data
