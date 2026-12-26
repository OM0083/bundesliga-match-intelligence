CREATE INDEX IF NOT EXISTS goal_match ON fact_goal(match_id);
CREATE INDEX IF NOT EXISTS schedule ON fact_match(league_shortcut,season_start_year,matchday);
CREATE INDEX IF NOT EXISTS elo_match ON elo_rating(match_id);
CREATE INDEX IF NOT EXISTS away_fixture ON fact_match(away_team_id,kickoff_utc);
