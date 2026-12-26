"""PostgreSQL runner: standard network connection, or optional PG16 single-user lab."""

import os, subprocess, tempfile, csv
from pathlib import Path
import psycopg2
from dotenv import load_dotenv

load_dotenv()


def execute(sql, read=False):
    if os.getenv("LAB_PG"):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out.csv"
            if read:
                sql = f"COPY ({sql.strip().rstrip(';')}) TO '{out}' CSV HEADER;"
            p = subprocess.run(
                [
                    os.environ["LAB_PG"],
                    "--single",
                    "-D",
                    os.environ["LAB_CLUSTER"],
                    "postgres",
                ],
                input=sql.replace("\n", " ") + "\n",
                capture_output=True,
                text=True,
            )
            if p.returncode or "ERROR:" in p.stderr or "FATAL:" in p.stderr:
                raise RuntimeError(p.stderr[:500])
            if read:
                with out.open(encoding="utf8") as f:
                    return list(csv.DictReader(f))
            return p.stdout
    if sql.startswith("BEGIN;") and sql.endswith("COMMIT;"):
        sql = sql[6:-7]
    db = psycopg2.connect(os.environ["DATABASE_URL"].replace("+psycopg2", ""))
    try:
        with db, db.cursor() as cur:
            cur.execute(sql)
            if sql.strip().upper().startswith("EXPLAIN"):
                return "\n".join(r[0] for r in cur.fetchall())
            if read:
                return [
                    dict(zip([x.name for x in cur.description], r))
                    for r in cur.fetchall()
                ]
    finally:
        db.close()


def quote(x):
    if x is None:
        return "NULL"
    if isinstance(x, str):
        return "'" + x.replace("'", "''") + "'"
    return str(x)


def upsert(name, rows):
    """Stage records as VALUES. Names and keys are fixed by the schema."""
    if not rows:
        return ""
    fields = columns[name].split()
    count = {"sim_results": 4, "elo_rating": 2, "official": 3}.get(name, 1)
    key = ",".join(fields[:count])
    changes = ",".join(f"{f}=excluded.{f}" for f in fields[count:])
    if name == "sim_results":
        changes += ",run_at=now()"
    values = ",".join("(" + ",".join(map(quote, row)) + ")" for row in rows)
    return f"INSERT INTO {name} ({','.join(fields)}) VALUES {values} ON CONFLICT ({key}) DO UPDATE SET {changes};"


columns = dict(
    dim_team="team_id team_name short_name icon_url",
    dim_league="league_shortcut league_name tier",
    dim_venue="venue_id city stadium",
    fact_match="match_id league_shortcut season_start_year matchday kickoff_utc home_team_id away_team_id home_goals_ht away_goals_ht home_goals_ft away_goals_ft is_finished attendance venue_id last_update_utc",
    fact_goal="goal_id match_id minute scorer_id scorer_name score_home_after score_away_after is_penalty is_own_goal is_overtime",
    official="league_shortcut season_start_year team_id official_points",
    elo_rating="team_id match_id rating_before rating_after k_factor",
    prediction="match_id p_home p_draw p_away brier baseline home_bonus goal_rate",
    sim_results="league_shortcut season_start_year as_of_matchday team_id expected_points p_title p_top4 p_relegation n_sims",
)
