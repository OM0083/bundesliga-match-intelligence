-- Test outcomes and calibration
SELECT league_shortcut,avg(brier) model,avg(baseline) naive,avg(k_factor) k FROM prediction JOIN played USING(match_id) JOIN elo_rating USING(match_id) WHERE season_start_year>=2019 GROUP BY 1;
SELECT league_shortcut,event,floor(probability*10) decile,count(*) matches,avg(probability) forecast,avg(observed::int) observed
FROM prediction JOIN played USING(match_id)
CROSS JOIN LATERAL (VALUES ('H',p_home,outcome=1),('D',p_draw,outcome=0),('A',p_away,outcome=-1)) v(event,probability,observed)
WHERE season_start_year>=2019 GROUP BY 1,2,3 ORDER BY 1,2,3;
-- Expected vs realised points
SELECT league_shortcut, season_start_year,team_id,sum(pts) actual,
sum(3*(case side when 'Home' then p_home else p_away end)+p_draw) expected
FROM fact_team_match JOIN prediction using(match_id)
WHERE season_start_year>=2019 GROUP BY 1,2,3;
