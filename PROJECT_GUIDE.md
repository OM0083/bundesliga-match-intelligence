# Matchday | Bundesliga Match Intelligence
Om Panchal • Data Analytics • 2010/11 to 2025/26

## Start the included SQL dashboard on Windows
Open https://om-bundesliga-analytics.streamlit.app/ or clone the repository and double-click run.bat with Python 3.12 installed. Streamlit uses app.py, requirements.txt and matchday.db in the root. The snapshot works without an API key. In Season race, use Play and Pause to replay the title probabilities.
 
## PostgreSQL workflow
Use Python 3.12 and a dedicated empty database. In PowerShell at the project root:
```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-pipeline.txt
Copy-Item .env.example .env
docker compose up -d
python -m src.pipeline --mode full
python -m src.pipeline --mode incremental
python -m src.benchmark
python -m pytest -q
$env:LIVE_DB="1"
python -m streamlit run app.py
```
Wait for PostgreSQL before running the pipeline. Use matching private credentials in .env and Docker. The example password is for an isolated development instance only. A local PostgreSQL 16 instance works instead of Docker. The lightweight launcher does not install the full pipeline stack. Models use up to four processes (WORKERS). The plain Python runner retries transient failures three times. Prefect is optional under the general runner rule.

The first full run downloads 64 JSON files. Afterwards use --offline for a cached rebuild. Run the notebook and data tests after the initial download. Online runs fetch missing files at least a second apart. Incremental refresh skips closed years and checks unfinished or changed rounds in open seasons. Set CHECK_HISTORY=1 to poll completed historical rounds too. A changed league-season replaces its goal set transactionally, then its league history is recalculated. Use full after changing model code. Clear data/cache to force fresh simulations. Ignore raw data, caches and .env in Git. Check OpenLigaDB terms before republishing data. Source https://api.openligadb.de/ • getmatchdata and getbltable • bl1 and bl2 • start years 2010 through 2025.

## SQL evidence

PostgreSQL is authoritative. matchday.db contains read-only dashboard tables. src/export.py regenerates this mirror. docs/results contains CSV results for 01 to 17 and extra analyses. Query 18 plans are in docs/before.txt and docs/after.txt. All_SQL.sql is the combined reference document, not a migration. Schema constraints and types appear in sql/01_schema.sql.

## Ten-minute demo
0–1 Show Explore.ipynb and the 2010 result labels. 1–2 Show raw JSON, keys and ER diagram. 2–3 Compare matchday 24 and 34 in 2024/25. 3–4 Inspect Bayern's rating and last ten. 4–5 Change both clubs and read heatmap row as home goals. 5–6 Compare the title and bottom-three forecasts. 6–7 Explain why unknown attendance is not zero. 7–8 Compare Brier and calibration by league. 8–9 Inspect exceptions and rerun logs. 9–10 Show the two query plans, data limits and the business recommendation. AI assistance was used for programming and documentation.

The two SVG screenshots in docs open in a browser. Run python -m src.audit_screen to capture current PostgreSQL results. Initial trial log failures document the null-score event subsequently quarantined. rows_loaded and rows_extracted report step-specific processed units, including cached files for extraction. The simulation engine models only fully scored historical seasons. For these archived years the latest supported matchday is 34. If training or fixtures change, prefer a full rebuild.

