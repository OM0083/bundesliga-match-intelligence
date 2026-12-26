"""Export the exact analytical results and query plans."""

from .db import execute
from pathlib import Path
import re, pandas as pd, os


def run():
    folder = Path("docs/results")
    folder.mkdir(exist_ok=True, parents=True)
    queries = re.split(
        r"-- [0-9]{2} .*?\n", Path("sql/03_analysis_queries.sql").read_text()
    )[1:]
    for i, q in enumerate(queries[:17], 1):
        a = pd.DataFrame(execute(q, True))
        a.to_csv(folder / f"{i:02}.csv", index=False)
    for label, table in [("before", "fact_team_match"), ("after", "mart_form")]:
        result = execute(queries[-1].replace("fact_team_match", table))
        Path("docs/" + label + ".txt").write_text(
            result if isinstance(result, str) else str(result)
        )


if __name__ == "__main__":
    run()
