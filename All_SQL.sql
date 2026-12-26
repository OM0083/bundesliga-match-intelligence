-- 01_schema.sql
CREATE TABLE IF NOT EXISTS etl_run_log(run_id bigint GENERATED always AS IDENTITY PRIMARY KEY,
                                                                                  pipeline_step varchar(100) NOT NULL,
                                                                                                             started_at timestamptz DEFAULT now() NOT NULL,
                                                                                                                                                  finished_at timestamptz,
                                                                                                                                                  status text check(status IN ('RUNNING', 'SUCCESS', 'FAILED')) NOT NULL,
                                                                                                                                                                                                                rows_extracted int,rows_loaded int,watermark text,error_message text);

CREATE TABLE IF NOT EXISTS dq_results(check_id bigint GENERATED always AS IDENTITY PRIMARY KEY,
                                                                                   run_id bigint REFERENCES etl_run_log,
                                                                                                            rule_name text NOT NULL,
                                                                                                                           TABLE_NAME text NOT NULL,
                                                                                                                                           severity text check(severity IN ('ERROR', 'WARN')),
                                                                                                                                                         passed boolean NOT NULL,
                                                                                                                                                                        failed_rows int DEFAULT 0 NOT NULL,
                                                                                                                                                                                                  checked_at timestamptz DEFAULT now());

CREATE TABLE IF NOT EXISTS dim_league(league_shortcut varchar(10) PRIMARY KEY,
                                                                  league_name text NOT NULL,
                                                                                   tier smallint check(tier IN (1, 2)) NOT NULL);

CREATE TABLE IF NOT EXISTS dim_team(team_id int PRIMARY KEY,
                                                team_name text NOT NULL,
                                                               short_name text,icon_url text);

CREATE TABLE IF NOT EXISTS dim_venue(venue_id int PRIMARY KEY,
                                                  city text,stadium text);

CREATE TABLE IF NOT EXISTS fact_match(match_id int PRIMARY KEY,
                                                   league_shortcut varchar(10) NOT NULL REFERENCES dim_league,
                                                                                                   season_start_year smallint NOT NULL,
                                                                                                                              matchday smallint NOT NULL check(matchday BETWEEN 1 AND 34),
                                                                                                                                                         kickoff_utc timestamptz NOT NULL,
                                                                                                                                                                                 home_team_id int NOT NULL REFERENCES dim_team,
                                                                                                                                                                                                                      away_team_id int NOT NULL REFERENCES dim_team,
                                                                                                                                                                                                                                                           home_goals_ht smallint,away_goals_ht smallint,home_goals_ft smallint check(home_goals_ft>=0),
                                                                                                                                                                                                                                                                                                                                away_goals_ft smallint check(away_goals_ft>=0),
                                                                                                                                                                                                                                                                                                                                                       is_finished boolean NOT NULL,
                                                                                                                                                                                                                                                                                                                                                                           attendance int,venue_id int REFERENCES dim_venue,
                                                                                                                                                                                                                                                                                                                                                                                                                  last_update_utc timestamptz,
                                                                                                                                                                                                                                                                                                                                                                                                                  check(home_team_id<>away_team_id),
                                                                                                                                                                                                                                                                                                                                                                                                                  unique(league_shortcut, season_start_year, home_team_id, away_team_id));

CREATE TABLE IF NOT EXISTS fact_goal
  (goal_id int PRIMARY KEY,
               match_id int NOT NULL REFERENCES fact_match ON DELETE CASCADE,
                                                                     MINUTE smallint,scorer_id int,scorer_name text,score_home_after smallint NOT NULL,
                                                                                                                                              score_away_after smallint NOT NULL,
                                                                                                                                                                        is_penalty boolean NOT NULL,
                                                                                                                                                                                           is_own_goal boolean NOT NULL,
                                                                                                                                                                                                               is_overtime boolean NOT NULL);

CREATE TABLE IF NOT EXISTS official(league_shortcut text,season_start_year int,team_id int,official_points int NOT NULL,
                                                                                                               PRIMARY KEY(league_shortcut,
                                                                                                                           season_start_year,
                                                                                                                           team_id));

CREATE TABLE IF NOT EXISTS table_validation(LIKE official INCLUDING ALL,
                                                                    computed_points int NOT NULL,
                                                                                        points_diff int NOT NULL);

CREATE TABLE IF NOT EXISTS elo_rating
  (team_id int REFERENCES dim_team,
                          match_id int REFERENCES fact_match ON DELETE CASCADE,
                                                                       rating_before float NOT NULL,
                                                                                           rating_after float NOT NULL,
                                                                                                              k_factor float NOT NULL,
                                                                                                                             PRIMARY KEY(team_id,
                                                                                                                                         match_id));

CREATE TABLE IF NOT EXISTS prediction
  (match_id int PRIMARY KEY REFERENCES fact_match ON DELETE CASCADE,
                                                            p_home float,p_draw float,p_away float,brier float,baseline float,home_bonus float,goal_rate float);

CREATE TABLE IF NOT EXISTS sim_results(league_shortcut text REFERENCES dim_league,
                                                                       season_start_year smallint,as_of_matchday smallint,team_id int REFERENCES dim_team,
                                                                                                                                                 expected_points numeric(5, 1),
                                                                                                                                                                 p_title numeric(5, 4),
                                                                                                                                                                         p_top4 numeric(5, 4),
                                                                                                                                                                                p_relegation numeric(5, 4),
                                                                                                                                                                                             n_sims int NOT NULL,
                                                                                                                                                                                                        run_at timestamptz DEFAULT now() NOT NULL,
                                                                                                                                                                                                                                         PRIMARY KEY(league_shortcut,
                                                                                                                                                                                                                                                     season_start_year,
                                                                                                                                                                                                                                                     as_of_matchday,
                                                                                                                                                                                                                                                     team_id));

CREATE OR REPLACE VIEW played AS
SELECT *,
       sign(home_goals_ft-away_goals_ft)::int outcome
FROM fact_match
WHERE is_finished
  AND home_goals_ft IS NOT NULL
  AND away_goals_ft IS NOT NULL;

CREATE OR REPLACE VIEW fact_team_match AS
SELECT league_shortcut,
       season_start_year,
       matchday,
       kickoff_utc,
       match_id,
       team_id,
       opponent,
       side,
       gf,
       ga,
       CASE
           WHEN gf>ga THEN 3
           WHEN gf=ga THEN 1
           ELSE 0
       END pts
FROM played
CROSS JOIN LATERAL (
                    VALUES(home_team_id,
                           away_team_id,
                           'Home',
                           home_goals_ft,
                           away_goals_ft),(away_team_id,
                                           home_team_id,
                                           'Away',
                                           away_goals_ft,
                                           home_goals_ft)) v(team_id, opponent, side, gf, ga);

CREATE OR REPLACE VIEW standings AS
SELECT *,
       rank() over(PARTITION BY league_shortcut, season_start_year
                   ORDER BY points DESC, gd DESC, gf DESC) pos
FROM
  (SELECT league_shortcut,
          season_start_year,
          team_id,
          count(*) games,
          sum(pts) points,
          sum(gf-ga) gd,
          sum(gf) gf
   FROM fact_team_match
   GROUP BY 1,
            2,
            3) a;

CREATE OR REPLACE VIEW coverage AS
SELECT league_shortcut,
       season_start_year,
       count(*) fixtures,
       count(*) filter(
                       WHERE is_finished) finished,
                count(*)=306
AND bool_and(is_finished) complete
FROM fact_match
GROUP BY 1,
         2;

CREATE OR REPLACE VIEW goal_audit AS
SELECT p.match_id,
       p.league_shortcut,
       p.season_start_year,
       home_goals_ft+away_goals_ft expected,
       count(goal_id) recorded
FROM played p
LEFT JOIN fact_goal USING(match_id)
GROUP BY 1,
         2,
         3,
         4;

CREATE TABLE IF NOT EXISTS source_cache(league_shortcut text,season_start_year int,digest text,PRIMARY KEY(league_shortcut,
                                                                                                           season_start_year));

-- 02_indexes.sql
CREATE INDEX IF NOT EXISTS goal_match ON fact_goal(match_id);

CREATE INDEX IF NOT EXISTS schedule ON fact_match(league_shortcut, season_start_year, matchday);

CREATE INDEX IF NOT EXISTS elo_match ON elo_rating(match_id);

CREATE INDEX IF NOT EXISTS away_fixture ON fact_match(away_team_id, kickoff_utc);

-- 03_analysis_queries.sql
CREATE MATERIALIZED VIEW IF NOT EXISTS mart_form AS SELECT * FROM fact_team_match;
CREATE INDEX IF NOT EXISTS form_idx ON mart_form(team_id,kickoff_utc,match_id) INCLUDE (pts);
-- 01 Rebuilt tables and champions

SELECT s.*,
       team_name,
       pos=1 champion
FROM standings s
JOIN dim_team USING(team_id)
ORDER BY 1,
         2,
         pos;

-- 02 Lowest home win share first within each league

SELECT league_shortcut,
       season_start_year,
       100*avg((outcome=1)::int) home_pct,
       100*avg((outcome=0)::int) draw_pct,
       100*avg((outcome=-1)::int) away_pct
FROM played
GROUP BY 1,
         2
ORDER BY 1,
         3;

-- 03 Pandemic proxy, known zeros and missing are distinct

SELECT league_shortcut,
       season_start_year,
       count(*) matches,
       count(*) filter(
                       WHERE attendance IS NULL) missing,
                count(*) filter(
                                WHERE attendance=0) zeros,
                         avg((outcome=1)::int) home_rate,
                         avg((outcome=1)::int) filter(
                                                      WHERE attendance=0) zero_rate,
                                               avg((outcome=1)::int) filter(
                                                                            WHERE attendance IS NULL) missing_rate
FROM played
WHERE season_start_year BETWEEN 2019 AND 2021
  AND (season_start_year<>2020
       OR coalesce(attendance, 0)=0)
GROUP BY 1,
         2
ORDER BY 1,
         2;

-- 04 Goals per match and event counts
WITH rates AS
  (SELECT league_shortcut,
          season_start_year,
          avg(home_goals_ft+away_goals_ft) gpm
   FROM played
   GROUP BY 1,
            2)
SELECT league_shortcut,
       season_start_year,
       gpm,
       CASE
           WHEN MINUTE IS NULL THEN 'Unknown'
           WHEN MINUTE<=15 THEN '01-15'
           WHEN MINUTE<=30 THEN '16-30'
           WHEN MINUTE<=45 THEN '31-45'
           WHEN MINUTE<=60 THEN '46-60'
           WHEN MINUTE<=75 THEN '61-75'
           ELSE '76+'
       END period,
       count(*) goals
FROM played
JOIN fact_goal USING(match_id)
JOIN rates USING(league_shortcut,
                 season_start_year)
GROUP BY 1,
         2,
         3,
         4
ORDER BY 1,
         2,
         4;

-- 05 Halftime leaders and reversals
WITH leads AS
  (SELECT *,
          sign(home_goals_ht-away_goals_ht) leader
   FROM played
   WHERE home_goals_ht<>away_goals_ht)
SELECT match_id,
       league_shortcut,
       season_start_year,
       leader=-outcome comeback,
               avg((leader=outcome)::int) over(PARTITION BY league_shortcut) hold_probability
FROM leads;

-- 06 Largest recorded deficits overcome

SELECT match_id,
       league_shortcut,
       season_start_year,
       max(outcome*(score_away_after-score_home_after)) deficit
FROM played
JOIN fact_goal USING(match_id)
WHERE outcome<>0
GROUP BY 1,
         2,
         3
HAVING max(outcome*(score_away_after-score_home_after))>=2
ORDER BY 4 DESC;

-- 07 Late changes of lead or draw with a verified prior state
WITH EVENTS AS
  (SELECT *,
          score_home_after-score_away_after margin,
          score_home_after+score_away_after seq
   FROM fact_goal), changes AS
  (SELECT *,
          lag(margin, 1, 0) OVER w
   PRIOR,
                                   lag(seq, 1, 0) OVER w prev_seq
   FROM EVENTS WINDOW w AS(PARTITION BY match_id
                           ORDER BY seq,
                                    goal_id))
SELECT match_id,
       MINUTE,
       scorer_name,
PRIOR,
       margin
FROM changes
WHERE MINUTE>85
  AND seq=prev_seq+1
  AND sign(
           PRIOR)<>sign(margin);

-- 08 Top ten excluding own goals
WITH totals AS
  (SELECT league_shortcut,
          season_start_year,
          coalesce(nullif(scorer_id, 0)::text, scorer_name) player,
          max(scorer_name) player_name,
          count(*) goals,
          avg(is_penalty::int) penalty_share
   FROM played
   JOIN fact_goal USING(match_id)
   WHERE NOT is_own_goal
     AND scorer_name IS NOT NULL
   GROUP BY 1,
            2,
            3),
     ranked AS
  (SELECT *,
          row_number() over(PARTITION BY league_shortcut, season_start_year
                            ORDER BY goals DESC, player) pos
   FROM totals)
SELECT *
FROM ranked
WHERE pos<=10
ORDER BY 1,
         2,
         pos;

-- 09 Attendance coverage and correlation

SELECT venue_id,
       stadium,
       count(attendance) observations,
       avg(attendance) avg_attendance,
       corr(attendance, CASE outcome
                            WHEN 1 THEN 3
                            WHEN 0 THEN 1
                            ELSE 0
                        END) correlation
FROM played
JOIN dim_venue USING(venue_id)
GROUP BY 1,
         2;

-- 10 All tied highest scoring rounds

SELECT league_shortcut,
       season_start_year,
       matchday,
       sum(home_goals_ft+away_goals_ft) goals
FROM played
GROUP BY 1,
         2,
         3
ORDER BY 4 DESC FETCH FIRST 1 ROW WITH TIES;

-- 11 Exceptions

SELECT v.*,
       team_name,
       games
FROM table_validation v
JOIN dim_team USING(team_id)
JOIN standings USING(league_shortcut,
                     season_start_year,
                     team_id)
WHERE points_diff<>0;

-- 12 Event mismatch rate

SELECT league_shortcut,
       count(*) games,
       count(*) filter(
                       WHERE recorded<>expected) gaps,
                100*avg((recorded<>expected)::int) mismatch_pct,
                count(*) filter(
                                WHERE expected>recorded) shortfalls
FROM goal_audit
GROUP BY 1;

-- 13 Unbeaten runs across seasons and tiers
WITH blocks AS
  (SELECT *,
          sum((pts=0)::int) over(PARTITION BY team_id
                                 ORDER BY kickoff_utc, match_id) island
   FROM fact_team_match),
     runs AS
  (SELECT team_id,
          island,
          count(*) streak
   FROM blocks
   WHERE pts>0
   GROUP BY 1,
            2)
SELECT team_id,
       max(streak) longest
FROM runs
GROUP BY 1
ORDER BY 2 DESC;

-- 14 Rolling five inclusive

SELECT team_id,
       match_id,
       kickoff_utc,
       sum(pts) over(PARTITION BY team_id
                     ORDER BY kickoff_utc, match_id ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) form
FROM fact_team_match;

-- 15 Last second-tier Elo and first season after promotion
WITH last_bl2 AS
  (SELECT DISTINCT ON (t.team_id,
                       t.season_start_year) t.team_id,
                      t.season_start_year,
                      rating_after
   FROM fact_team_match t
   JOIN elo_rating USING(team_id,
                         match_id)
   WHERE league_shortcut='bl2'
   ORDER BY 1,
            2,
            kickoff_utc DESC)
SELECT team_name,
       s.season_start_year,
       rating_after,
       points
FROM last_bl2 b
JOIN standings s ON s.team_id=b.team_id
AND s.season_start_year=b.season_start_year+1
JOIN dim_team d ON d.team_id=s.team_id
WHERE s.league_shortcut='bl1';

-- 16 Highest recorded ratings

SELECT team_name,
       kickoff_utc,
       league_shortcut,
       rating_after
FROM elo_rating
JOIN fact_match USING(match_id)
JOIN dim_team USING(team_id)
ORDER BY rating_after DESC
LIMIT 10;

-- 17 Favourite defined by greater outright win probability

SELECT league_shortcut,
       avg((sign(p_home-p_away)=outcome)::int) hit_rate
FROM prediction
JOIN played USING(match_id)
WHERE season_start_year>=2019
  AND p_home<>p_away
GROUP BY 1;

-- 18 See benchmark.py for before/after measurements
EXPLAIN ANALYZE
SELECT team_id,
       match_id,
       kickoff_utc,
       sum(pts) over(PARTITION BY team_id
                     ORDER BY kickoff_utc, match_id ROWS BETWEEN 4 PRECEDING AND CURRENT ROW) form
FROM fact_team_match;

-- 04_report.sql
-- Test outcomes and calibration

SELECT league_shortcut,
       avg(brier) model,
       avg(baseline) naive,
       avg(k_factor) k
FROM prediction
JOIN played USING(match_id)
JOIN elo_rating USING(match_id)
WHERE season_start_year>=2019
GROUP BY 1;

SELECT league_shortcut,
       event,
       floor(probability*10) decile,
       count(*) matches,
       avg(probability) forecast,
       avg(observed::int) observed
FROM prediction
JOIN played USING(match_id)
CROSS JOIN LATERAL (
                    VALUES ('H',
                            p_home,
                            outcome=1),('D',
                                        p_draw,
                                        outcome=0),('A',
                                                    p_away,
                                                    outcome=-1)) v(event, probability, observed)
WHERE season_start_year>=2019
GROUP BY 1,
         2,
         3
ORDER BY 1,
         2,
         3;

-- Expected vs realised points

SELECT league_shortcut,
       season_start_year,
       team_id,
       sum(pts) actual,
       sum(3*(CASE side
                  WHEN 'Home' THEN p_home
                  ELSE p_away
              END)+p_draw) expected
FROM fact_team_match
JOIN prediction USING(match_id)
WHERE season_start_year>=2019
GROUP BY 1,
         2,
         3;

-- Optimised query 14
EXPLAIN ANALYZE SELECT team_id,match_id,kickoff_utc,sum(pts) over(partition by team_id order by kickoff_utc,match_id rows between 4 preceding and current row) form FROM mart_form;

SELECT * FROM etl_run_log ORDER BY run_id DESC;
SELECT * FROM dq_results ORDER BY check_id DESC;
