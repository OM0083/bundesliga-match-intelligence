"""Save a restorable SQL script and inspection notebook."""

from .db import execute
from pathlib import Path
import csv, json, io, gzip


def dump():
    with gzip.open("docs/restore.sql.gz", "wt", encoding="utf8") as f:
        f.write(Path("sql/01_schema.sql").read_text() + "\n")
        for (
            name
        ) in "dim_league dim_team dim_venue fact_match fact_goal official table_validation elo_rating prediction sim_results source_cache etl_run_log dq_results".split():
            rows = execute("select * from " + name, True)
            f.write(f"COPY {name} FROM STDIN WITH (FORMAT csv);\n")
            writer = csv.writer(f, lineterminator="\n")
            for r in rows:
                writer.writerow(r.values())
            f.write("\\.\n")
        f.write(Path("sql/02_indexes.sql").read_text())
        for table, key in [("etl_run_log", "run_id"), ("dq_results", "check_id")]:
            f.write(
                f"select setval(pg_get_serial_sequence('{table}','{key}'),max({key})) from {table};\n"
            )
        f.write(
            "create materialized view mart_form as select * from fact_team_match;create index form_idx on mart_form(team_id,kickoff_utc,match_id) include(pts);"
        )
    cells = []
    for i, code in enumerate(
        [
            "import json\nfrom pathlib import Path\nm=json.loads(Path('data/raw/bl1_2024.json').read_bytes())\nprint(json.dumps(m[0],indent=2))",
            "for match in m[:3]: print([(r['resultName'],r['resultTypeID']) for r in match['matchResults']])",
            "legacy=json.loads(Path('data/raw/bl2_2010.json').read_bytes())\nprint(legacy[0]['matchResults'])",
        ]
    ):
        import contextlib

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            exec(code, globals())
        cells.append(
            dict(
                cell_type="code",
                execution_count=i + 1,
                metadata={},
                source=code,
                outputs=[
                    dict(output_type="stream", name="stdout", text=out.getvalue())
                ],
            )
        )
    Path("Explore.ipynb").write_text(
        json.dumps(dict(nbformat=4, nbformat_minor=4, metadata={}, cells=cells))
    )


if __name__ == "__main__":
    dump()
