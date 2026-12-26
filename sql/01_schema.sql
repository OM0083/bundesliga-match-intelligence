CREATE TABLE IF NOT EXISTS etl_run_log(run_id bigint generated always as identity primary key,pipeline_step varchar(100) not null,started_at timestamptz default now() not null,finished_at timestamptz,status text check(status in ('RUNNING','SUCCESS','FAILED')) not null,rows_extracted int,rows_loaded int,watermark text,error_message text);
CREATE TABLE IF NOT EXISTS dq_results(check_id bigint generated always as identity primary key,run_id bigint references etl_run_log,rule_name text not null,table_name text not null,severity text check(severity in ('ERROR','WARN')),passed boolean not null,failed_rows int default 0 not null,checked_at timestamptz default now());
CREATE TABLE IF NOT EXISTS dim_league(league_shortcut varchar(10) primary key,league_name text not null,tier smallint check(tier in (1,2)) not null);
CREATE TABLE IF NOT EXISTS dim_team(team_id int primary key,team_name text not null,short_name text,icon_url text);
CREATE TABLE IF NOT EXISTS dim_venue(venue_id int primary key,city text,stadium text);
CREATE TABLE IF NOT EXISTS fact_match(
 match_id int primary key,league_shortcut varchar(10) not null references dim_league,season_start_year smallint not null,
 matchday smallint not null check(matchday between 1 and 34),kickoff_utc timestamptz not null,
 home_team_id int not null references dim_team, away_team_id int not null references dim_team,
 home_goals_ht smallint,away_goals_ht smallint,home_goals_ft smallint check(home_goals_ft>=0),away_goals_ft smallint check(away_goals_ft>=0),
 is_finished boolean not null, attendance int,venue_id int references dim_venue,last_update_utc timestamptz,
 check(home_team_id<>away_team_id),unique(league_shortcut,season_start_year,home_team_id,away_team_id));
CREATE TABLE IF NOT EXISTS fact_goal(goal_id int primary key,match_id int not null references fact_match on delete cascade,minute smallint,scorer_id int,scorer_name text,score_home_after smallint not null,score_away_after smallint not null,is_penalty boolean not null,is_own_goal boolean not null,is_overtime boolean not null);
CREATE TABLE IF NOT EXISTS official(league_shortcut text,season_start_year int,team_id int,official_points int not null,primary key(league_shortcut,season_start_year,team_id));
CREATE TABLE IF NOT EXISTS table_validation(LIKE official including all,computed_points int not null,points_diff int not null);
CREATE TABLE IF NOT EXISTS elo_rating(team_id int references dim_team,match_id int references fact_match on delete cascade,rating_before float not null,rating_after float not null,k_factor float not null,primary key(team_id,match_id));
CREATE TABLE IF NOT EXISTS prediction(match_id int primary key references fact_match on delete cascade,p_home float,p_draw float,p_away float,brier float,baseline float,home_bonus float,goal_rate float);
CREATE TABLE IF NOT EXISTS sim_results(league_shortcut text references dim_league,season_start_year smallint,as_of_matchday smallint,team_id int references dim_team,expected_points numeric(5,1),p_title numeric(5,4),p_top4 numeric(5,4),p_relegation numeric(5,4),n_sims int not null,run_at timestamptz default now() not null,primary key(league_shortcut,season_start_year,as_of_matchday,team_id));
CREATE OR REPLACE VIEW played AS SELECT *,sign(home_goals_ft-away_goals_ft)::int outcome FROM fact_match WHERE is_finished AND home_goals_ft IS NOT NULL AND away_goals_ft IS NOT NULL;
CREATE OR REPLACE VIEW fact_team_match AS
SELECT league_shortcut,season_start_year,matchday,kickoff_utc,match_id,team_id,opponent,side,gf,ga,case when gf>ga then 3 when gf=ga then 1 else 0 end pts FROM played CROSS JOIN LATERAL (VALUES(home_team_id,away_team_id,'Home',home_goals_ft,away_goals_ft),(away_team_id,home_team_id,'Away',away_goals_ft,home_goals_ft)) v(team_id,opponent,side,gf,ga);
CREATE OR REPLACE VIEW standings AS SELECT *,rank() over(partition by league_shortcut,season_start_year order by points desc,gd desc,gf desc) pos FROM (select league_shortcut,season_start_year,team_id,count(*) games,sum(pts) points,sum(gf-ga) gd,sum(gf) gf from fact_team_match group by 1,2,3) a;
CREATE OR REPLACE VIEW coverage AS SELECT league_shortcut,season_start_year,count(*) fixtures,count(*) filter(where is_finished) finished,count(*)=306 and bool_and(is_finished) complete FROM fact_match group by 1,2;
CREATE OR REPLACE VIEW goal_audit AS SELECT p.match_id,p.league_shortcut,p.season_start_year,home_goals_ft+away_goals_ft expected,count(goal_id) recorded FROM played p left join fact_goal using(match_id) group by 1,2,3,4;
CREATE TABLE IF NOT EXISTS source_cache(league_shortcut text,season_start_year int,digest text,primary key(league_shortcut,season_start_year));
