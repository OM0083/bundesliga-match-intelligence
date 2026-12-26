-- 01 Rebuilt tables and champions
SELECT s.*,team_name,pos=1 champion FROM standings s JOIN dim_team USING(team_id) ORDER BY 1,2,pos;
-- 02 Lowest home win share first within each league
SELECT league_shortcut,season_start_year,100*avg((outcome=1)::int) home_pct,100*avg((outcome=0)::int) draw_pct,100*avg((outcome=-1)::int) away_pct FROM played GROUP BY 1,2 ORDER BY 1,3;
-- 03 Pandemic proxy, known zeros and missing are distinct
SELECT league_shortcut,season_start_year,count(*) matches,count(*) filter(where attendance is null) missing,count(*) filter(where attendance=0) zeros,avg((outcome=1)::int) home_rate,avg((outcome=1)::int) filter(where attendance=0) zero_rate,avg((outcome=1)::int) filter(where attendance is null) missing_rate FROM played WHERE season_start_year between 2019 and 2021 and (season_start_year<>2020 or coalesce(attendance,0)=0) GROUP BY 1,2 ORDER BY 1,2;
-- 04 Goals per match and event counts
WITH rates AS (select league_shortcut,season_start_year,avg(home_goals_ft+away_goals_ft) gpm from played group by 1,2)
SELECT league_shortcut,season_start_year,gpm,case when minute is null then 'Unknown' when minute<=15 then '01-15' when minute<=30 then '16-30' when minute<=45 then '31-45' when minute<=60 then '46-60' when minute<=75 then '61-75' else '76+' end period,count(*) goals FROM played JOIN fact_goal using(match_id) JOIN rates using(league_shortcut,season_start_year) GROUP BY 1,2,3,4 ORDER BY 1,2,4;
-- 05 Halftime leaders and reversals
WITH leads AS (select *,sign(home_goals_ht-away_goals_ht) leader from played where home_goals_ht<>away_goals_ht)
SELECT match_id,league_shortcut,season_start_year,leader=-outcome comeback,avg((leader=outcome)::int) over(partition by league_shortcut) hold_probability FROM leads;
-- 06 Largest recorded deficits overcome
SELECT match_id,league_shortcut,season_start_year,max(outcome*(score_away_after-score_home_after)) deficit FROM played JOIN fact_goal using(match_id) WHERE outcome<>0 GROUP BY 1,2,3 HAVING max(outcome*(score_away_after-score_home_after))>=2 ORDER BY 4 DESC;
-- 07 Late changes of lead or draw with a verified prior state
WITH events AS (select *,score_home_after-score_away_after margin,score_home_after+score_away_after seq from fact_goal),
changes AS (select *,lag(margin,1,0) over w prior,lag(seq,1,0) over w prev_seq from events window w as(partition by match_id order by seq,goal_id))
SELECT match_id,minute,scorer_name,prior,margin FROM changes WHERE minute>85 and seq=prev_seq+1 and sign(prior)<>sign(margin);
-- 08 Top ten excluding own goals
WITH totals AS (select league_shortcut,season_start_year,coalesce(nullif(scorer_id,0)::text,scorer_name) player,max(scorer_name) player_name,count(*) goals,avg(is_penalty::int) penalty_share from played join fact_goal using(match_id) where not is_own_goal and scorer_name is not null group by 1,2,3),
ranked AS (select *,row_number() over(partition by league_shortcut,season_start_year order by goals desc,player) pos from totals)
SELECT * FROM ranked WHERE pos<=10 ORDER BY 1,2,pos;
-- 09 Attendance coverage and correlation
SELECT venue_id,stadium,count(attendance) observations,avg(attendance) avg_attendance,corr(attendance,case outcome when 1 then 3 when 0 then 1 else 0 end) correlation FROM played join dim_venue using(venue_id) GROUP BY 1,2;
-- 10 All tied highest scoring rounds
SELECT league_shortcut,season_start_year,matchday,sum(home_goals_ft+away_goals_ft) goals FROM played GROUP BY 1,2,3 ORDER BY 4 DESC FETCH FIRST 1 ROW WITH TIES;
-- 11 Exceptions
SELECT v.*,team_name,games FROM table_validation v JOIN dim_team using(team_id) JOIN standings using(league_shortcut,season_start_year,team_id) WHERE points_diff<>0;
-- 12 Event mismatch rate
SELECT league_shortcut,count(*) games,count(*) filter(where recorded<>expected) gaps,100*avg((recorded<>expected)::int) mismatch_pct,count(*) filter(where expected>recorded) shortfalls FROM goal_audit GROUP BY 1;
-- 13 Unbeaten runs across seasons and tiers
WITH blocks AS (select *,sum((pts=0)::int) over(partition by team_id order by kickoff_utc,match_id) island from fact_team_match),
runs AS (select team_id,island,count(*) streak from blocks where pts>0 group by 1,2)
SELECT team_id,max(streak) longest FROM runs GROUP BY 1 ORDER BY 2 DESC;
-- 14 Rolling five inclusive
SELECT team_id,match_id,kickoff_utc,sum(pts) over(partition by team_id order by kickoff_utc,match_id rows between 4 preceding and current row) form FROM fact_team_match;
-- 15 Last second-tier Elo and first season after promotion
WITH last_bl2 AS (select distinct on (t.team_id,t.season_start_year) t.team_id,t.season_start_year,rating_after from fact_team_match t join elo_rating using(team_id,match_id) where league_shortcut='bl2' order by 1,2,kickoff_utc desc)
SELECT team_name,s.season_start_year,rating_after,points FROM last_bl2 b JOIN standings s ON s.team_id=b.team_id and s.season_start_year=b.season_start_year+1 JOIN dim_team d on d.team_id=s.team_id WHERE s.league_shortcut='bl1';
-- 16 Highest recorded ratings
SELECT team_name,kickoff_utc,league_shortcut,rating_after FROM elo_rating JOIN fact_match using(match_id) JOIN dim_team using(team_id) ORDER BY rating_after DESC LIMIT 10;
-- 17 Favourite defined by greater outright win probability
SELECT league_shortcut,avg((sign(p_home-p_away)=outcome)::int) hit_rate FROM prediction JOIN played using(match_id) WHERE season_start_year>=2019 and p_home<>p_away GROUP BY 1;
-- 18 See benchmark.py for before/after measurements
EXPLAIN ANALYZE SELECT team_id,match_id,kickoff_utc,sum(pts) over(partition by team_id order by kickoff_utc,match_id rows between 4 preceding and current row) form FROM fact_team_match;
