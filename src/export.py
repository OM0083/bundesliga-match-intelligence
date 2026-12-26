"""Refresh a portable, read-only SQL copy after PostgreSQL passes the quality gate."""

from .db import execute
import sqlite3, pandas as pd
from pathlib import Path


def export():
    path = Path("matchday.db")
    temp = path.with_suffix(".tmp")
    with sqlite3.connect(temp) as db:
        for (
            name
        ) in "dim_team played elo_rating prediction sim_results mart_form coverage table_validation etl_run_log dq_results".split():
            df = pd.DataFrame(execute("select * from " + name, True))
            for col in df:
                if col in [
                    "league_shortcut",
                    "team_name",
                    "short_name",
                    "icon_url",
                    "kickoff_utc",
                    "side",
                    "last_update_utc",
                    "started_at",
                    "finished_at",
                    "run_at",
                    "checked_at",
                    "rule_name",
                    "table_name",
                    "status",
                    "pipeline_step",
                    "severity",
                    "error_message",
                    "watermark",
                ]:
                    continue
                if col in ["complete", "passed", "is_finished"]:
                    df[col] = df[col].astype(str).str.lower().isin(["true", "t"])
                else:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
            df.to_sql(name, db, if_exists="replace", index=False)
    db.close()
    temp.replace(path)
    return 10


if __name__ == "__main__":
    export()
