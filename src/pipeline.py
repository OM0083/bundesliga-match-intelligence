"""Run at repository root with python -m src.pipeline."""

from pathlib import Path
import argparse, time, hashlib, logging
from .db import execute, upsert, quote
from .extract import fetch
from .transform import read
from .quality import check
from .compute import compute
from .export import export


def step(label, fn):
    for attempt in range(4):
        run = execute(
            "with r as (insert into etl_run_log(pipeline_step,status) values("
            + quote(label)
            + ",'RUNNING') returning run_id) select * from r",
            True,
        )[0]["run_id"]
        try:
            count = fn(run) or 0
            execute(
                f"update etl_run_log set status='SUCCESS',finished_at=now(),rows_loaded={count},rows_extracted={count} where run_id={run}"
            )
            print(label, count, flush=True)
            return
        except Exception as exc:
            logging.error("%s: %s", label, str(exc)[:250])
            execute(
                f"update etl_run_log set status='FAILED',finished_at=now(),error_message={quote(str(exc)[:350])} where run_id={run}"
            )
            if attempt == 3 or isinstance(exc, ValueError):
                raise
            time.sleep(2**attempt)


def load(batch):
    for (league, year), (tables, digest) in batch.items():
        key = f"league_shortcut='{league}' and season_start_year={year}"
        sql = f"delete from fact_goal where match_id in (select match_id from fact_match where {key});delete from official where {key};"
        ids = ",".join(str(r[0]) for r in tables["fact_match"])
        sql += f"delete from fact_match where {key} and match_id not in ({ids});"
        sql += "".join(upsert(name, rows) for name, rows in tables.items())
        sql += f"insert into source_cache values('{league}',{year},'{digest}') on conflict(league_shortcut,season_start_year) do update set digest=excluded.digest;"
        execute("BEGIN;" + sql + "COMMIT;")
    return sum(len(t) for b, _ in batch.values() for t in b.values())


def validate(run):
    execute(
        "delete from table_validation;insert into table_validation select league_shortcut,season_start_year,team_id,official_points,points,points-official_points from standings join official using(league_shortcut,season_start_year,team_id) on conflict do nothing;"
    )
    return int(execute("select count(*) n from table_validation", True)[0]["n"])


def run(mode, offline):
    for path in ["01_schema", "02_indexes"]:
        execute(Path("sql/" + path + ".sql").read_text())
    batch = {}
    data = {}

    def extract(_):
        if not offline:
            fetch(mode)
        if len(list(Path("data/raw").glob("*bl?_????.json"))) < 64:
            raise ValueError("Missing raw files")
        return 64

    def transform(_):
        existing = {
            (r["league_shortcut"], int(r["season_start_year"])): r["digest"]
            for r in execute("select * from source_cache", True)
        }
        for y in range(2010, 2026):
            for l in ["bl1", "bl2"]:
                fingerprint = hashlib.sha256(
                    b"".join(
                        Path(f"data/raw/{p}{l}_{y}.json").read_bytes()
                        for p in ("", "table_")
                    )
                ).hexdigest()
                t = read(l, y)
                data.setdefault(l, []).extend(t["fact_match"])
                if mode == "full" or existing.get((l, y)) != fingerprint:
                    batch[l, y] = t, fingerprint
        return sum(map(len, data.values()))

    def model(_):
        n = 0
        for league, matches in data.items():
            if mode == "incremental" and not any(k[0] == league for k in batch):
                complete = execute(
                    f"select count(*) n from sim_results where league_shortcut='{league}'",
                    True,
                )
                if int(complete[0]["n"]) == 9792 and not execute(
                    "select * from etl_run_log where pipeline_step='elo_and_simulations' and status='FAILED' and run_id>(select coalesce(max(run_id),0) from etl_run_log where pipeline_step='publish' and status='SUCCESS')",
                    True,
                ):
                    continue
            output = compute(matches)
            for name, rows in output.items():
                for i in range(0, len(rows), 1000):
                    execute(upsert(name, rows[i : i + 1000]))
                n += len(rows)
        return n

    def publish(_):
        execute(
            "create materialized view if not exists mart_form as select * from fact_team_match with no data;refresh materialized view mart_form;create index if not exists form_idx on mart_form(team_id,kickoff_utc,match_id) include(pts);"
        )
        return 2 * sum(map(len, data.values()))

    for label, fn in [
        ("extract", extract),
        ("transform", transform),
        ("load", lambda _: load(batch)),
        ("validate", validate),
        ("elo_and_simulations", model),
        ("quality", check),
        ("publish", publish),
        ("snapshot", lambda _: export()),
    ]:
        step(label, fn)
    export()  # Include final snapshot step status


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["full", "incremental"], default="full")
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    run(a.mode, a.offline)
