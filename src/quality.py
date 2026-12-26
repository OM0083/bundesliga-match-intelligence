from .db import execute, quote

rules = [
    (
        "coverage",
        "All seasons loaded",
        "select 1 where (select count(*) from coverage)<>32",
    ),
    ("coverage", "306 finished", "select * from coverage where not complete"),
    ("standings", "34 games", "select * from standings where games<>34"),
    (
        "standings",
        "18 teams",
        "select league_shortcut,season_start_year from standings group by 1,2 having count(*)<>18",
    ),
    (
        "fact_match",
        "Distinct clubs",
        "select * from fact_match where home_team_id=away_team_id",
    ),
    (
        "fact_match",
        "Scores present",
        "select * from fact_match where home_goals_ft is null or away_goals_ft is null",
    ),
    (
        "fact_match",
        "Nonnegative",
        "select * from fact_match where least(home_goals_ft,away_goals_ft,home_goals_ht,away_goals_ht)<0",
    ),
    (
        "fact_match",
        "Season dates",
        "select * from fact_match where kickoff_utc::date not between make_date(season_start_year,7,1) and make_date(season_start_year+1,7,31)",
    ),
    (
        "fact_goal",
        "Goal parents",
        "select * from fact_goal left join fact_match using(match_id) where matchday is null",
    ),
    (
        "official",
        "Reference coverage",
        "select * from standings full join official using(league_shortcut,season_start_year,team_id) where official_points is null or games is null",
    ),
    (
        "elo_rating",
        "Elo range",
        "select * from elo_rating where rating_after not between 1000 and 2200",
    ),
    (
        "elo_rating",
        "Two ratings",
        "select match_id from played left join elo_rating using(match_id) group by 1 having count(team_id)<>2",
    ),
    (
        "prediction",
        "Probability mass",
        "select * from played left join prediction using(match_id) where p_home is null or abs(p_home+p_draw+p_away-1)>0.00001",
    ),
    (
        "sim_results",
        "Simulation totals",
        "select league_shortcut,season_start_year,as_of_matchday from sim_results group by 1,2,3 having abs(sum(p_title)-1)>0.001 or abs(sum(p_top4)-4)>0.001 or abs(sum(p_relegation)-3)>0.001 or min(n_sims)<10000",
    ),
    (
        "sim_results",
        "All snapshots",
        "select 1 where (select count(*) from sim_results)<>32*34*18",
    ),
    (
        "table_validation",
        "Points variance",
        "select * from table_validation where points_diff<>0",
    ),
    ("goal_audit", "Goal gaps", "select * from goal_audit where expected<>recorded"),
    (
        "fact_match",
        "Missing attendance",
        "select * from fact_match where attendance is null",
    ),
]


def check(run):
    groups = []
    for tab, label, q in rules:
        level = (
            "WARN"
            if label
            in ("Points variance", "Goal gaps", "Missing attendance", "Season dates")
            else "ERROR"
        )
        groups.append(
            f"select {run},'{label}','{tab}','{level}',count(*)=0,count(*) from ({q}) t"
        )
    execute(
        "insert into dq_results(run_id,rule_name,table_name,severity,passed,failed_rows) "
        + " union all ".join(groups)
    )
    errors = execute(
        f"select rule_name,failed_rows from dq_results where run_id={run} and not passed and severity='ERROR'",
        True,
    )
    if errors:
        raise ValueError(errors)
    return len(groups)
