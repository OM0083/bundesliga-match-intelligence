"""Matchday football research dashboard. Reads PostgreSQL or an offline SQL mirror."""

import sqlite3, os, sys
from html import escape
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
from scipy.stats import poisson

st.set_page_config(page_title="Matchday | Bundesliga", layout="wide")


@st.cache_data(ttl=300)
def query(sql):
    if os.getenv("LIVE_DB"):
        from sqlalchemy import create_engine
        from dotenv import load_dotenv

        load_dotenv()
        with create_engine(os.environ["DATABASE_URL"]).connect() as con:
            return pd.read_sql(sql, con)
    with sqlite3.connect(Path(__file__).with_name("matchday.db")) as con:
        return pd.read_sql(sql, con)


if str(Path(__file__).parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).parent))
from arena import theme, hero, plot, board, bars, replay, PALETTE, GOLD

theme()
page = st.sidebar.radio(
    "Workspace",
    [
        "Table",
        "Team profile",
        "Match predictor",
        "Season race",
        "Home advantage",
        "Backtest",
        "Data health",
    ],
)
l = st.sidebar.selectbox(
    "Competition",
    ["bl1", "bl2"],
    format_func=lambda s: "Bundesliga" if s == "bl1" else "2. Bundesliga",
)
y = st.sidebar.selectbox("Season starts", list(range(2025, 2009, -1)), index=1)
day = st.sidebar.slider("Through round", 1, 34, 24)
st.sidebar.caption(
    "Source: OpenLigaDB • 2010/11 to 2025/26 | Standings by round. Simulations use kickoff cutoffs."
)
hero(page, l, y, day)
flt = f"league_shortcut='{l}' and season_start_year={y}"
names = (
    query("select team_id,team_name from dim_team")
    .set_index("team_id")
    .team_name.to_dict()
)


def show(df):
    st.dataframe(df, hide_index=True, width="stretch")


def season(sql):
    return query(sql + " where " + flt)


t = season("select * from mart_form")
t["Team"] = t.team_id.map(names)
t = t.sort_values("kickoff_utc")
teams = sorted(t.team_id.unique(), key=names.get)
v = t[t.matchday <= day].copy()
s = season("select * from sim_results")
s["Team"] = s.team_id.map(names)
if page == "Table":
    counts = v.groupby("Team").agg(
        Played=("pts", "size"),
        GF=("gf", "sum"),
        GA=("ga", "sum"),
        Points=("pts", "sum"),
    )
    counts["GD"] = counts.GF - counts.GA
    table = counts.sort_values(["Points", "GD", "GF"], ascending=False).reset_index()
    board(table, v)
    st.caption("Three points per win, one per draw. No administrative adjustments.")
elif page == "Team profile":
    team = st.selectbox("Club", teams, format_func=names.get)
    curve = query(
        f"select kickoff_utc,rating_after from elo_rating join played using(match_id) where team_id={team} and league_shortcut='{l}' order by kickoff_utc"
    )
    st.subheader("Elo across all seasons in this division")
    plot(
        px.line(
            curve,
            x="kickoff_utc",
            y="rating_after",
            color_discrete_sequence=[GOLD],
            labels={"kickoff_utc": "Kickoff", "rating_after": "Elo"},
        )
    )
    last = v[v.team_id == team].copy()
    last["Opponent"] = last.opponent.map(names)
    plot(
        px.bar(
            last.groupby("side", as_index=False).pts.sum(),
            x="pts",
            y="side",
            orientation="h",
            color_discrete_sequence=[GOLD],
            text_auto=True,
            labels={"pts": "Points", "side": ""},
        ),
        210,
    )
    show(last[["matchday", "side", "Opponent", "gf", "ga", "pts"]].tail(10).iloc[::-1])
elif page == "Match predictor":
    a, b = st.columns(2)
    h = a.selectbox("Home", teams, format_func=names.get)
    away = b.selectbox("Away", [i for i in teams if i != h], format_func=names.get)
    e = season(
        "select * from elo_rating join played using(match_id) join prediction using(match_id)"
    ).sort_values("kickoff_utc")
    e["kickoff_utc"] = pd.to_datetime(e.kickoff_utc, utc=True)
    first = e.groupby("team_id").rating_before.first()
    limit = (
        e.loc[e.matchday > day, "kickoff_utc"].min()
        if day < 34
        else pd.Timestamp("2100-01-01", tz="UTC")
    )
    known = e[(e.matchday <= day) & (e.kickoff_utc < limit)]
    rating = known.groupby("team_id").rating_after.last().combine_first(first)
    scale = np.exp(
        np.clip((rating[h] - rating[away] + e.home_bonus.iloc[0]) * 0.0017, -1.15, 1.15)
    )
    mu = e.goal_rate.iloc[0]
    grid = np.outer(
        poisson.pmf(np.arange(32), mu * scale), poisson.pmf(np.arange(32), mu / scale)
    )
    st.markdown(
        f'<div class="fixture"><span>{escape(names[h])}</span><b>VS</b><span>{escape(names[away])}</span></div>',
        unsafe_allow_html=True,
    )
    for col, label, p in zip(
        st.columns(3),
        ["Home", "Draw", "Away"],
        [np.tril(grid, -1).sum(), np.trace(grid), np.triu(grid, 1).sum()],
    ):
        col.metric(label, f"{p:.1%}")
        with col:
            bars(p)
    i, j = np.unravel_index(grid.argmax(), grid.shape)
    st.subheader(f"Most likely score   {i} : {j}  ·  {grid[i,j]:.1%}")
    plot(
        px.imshow(
            grid[:7, :7] * 100,
            labels={"x": "Away goals", "y": "Home goals", "color": "Chance %"},
            text_auto=".1f",
            color_continuous_scale=["#16171a", "#6e5711", "#ffdc19"],
        )
    )
    st.caption(
        "Hypothetical match after the selected round. Heatmap shows percentages for 0 to 6 goals."
    )
elif page == "Season race":
    st.caption(
        "10,000 simulations per snapshot. Relegation here means bottom three, including the play-off place."
    )
    field = st.selectbox(
        "Race",
        ["p_title", "p_top4", "p_relegation"],
        format_func={
            "p_title": "Title",
            "p_top4": "Top four",
            "p_relegation": "Bottom three",
        }.get,
    )
    order = s[s.as_of_matchday == day].sort_values(field, ascending=False)
    clubs = st.multiselect(
        "Plot teams", sorted(s.Team.unique()), default=order.Team.head(3).tolist()
    )
    if clubs:
        st.subheader("Round-by-round replay")
        st.caption(
            "Press Play below the bars to replay all 34 rounds. The sidebar sets the snapshot table separately."
        )
        replay(s, field, clubs)
        plot(
            px.line(
                s[s.Team.isin(clubs)]
                .sort_values("as_of_matchday")
                .assign(Chance=lambda df: 100 * df[field]),
                x="as_of_matchday",
                y="Chance",
                color="Team",
                color_discrete_sequence=PALETTE,
                labels={"as_of_matchday": "Round", "Chance": "Chance (%)"},
            )
        )
    st.subheader(f"Round {day} snapshot")
    show(order[["Team", "expected_points", "p_title", "p_top4", "p_relegation"]])
    st.caption(
        "Chart in percent. Table probabilities range from 0 to 1. Pre-2019 results are in-sample."
    )
elif page == "Home advantage":
    a = query(
        f"select season_start_year,100.0*avg(case when outcome=1 then 1 else 0 end) home_pct,count(attendance) known_attendance from played where league_shortcut='{l}' group by 1 order by 1"
    )
    plot(
        px.bar(
            a,
            x="season_start_year",
            y="home_pct",
            color=a.season_start_year.eq(2020).map({True: "2020/21", False: "Other"}),
            color_discrete_map={"2020/21": GOLD, "Other": "#86898e"},
        )
    )
    show(a)
    st.caption(
        "Missing attendance cannot establish empty stands. This comparison is descriptive."
    )
elif page == "Backtest":
    a = query(
        f"select * from played join prediction using(match_id) where league_shortcut='{l}' and season_start_year>=2019"
    )
    st.caption("Test seasons 2019/20 to 2025/26 • Brier score, lower is better")
    for col, k in zip(st.columns(2), ["brier", "baseline"]):
        col.metric(k, f"{a[k].mean():.4f}")
    event = st.selectbox("Calibration", ["p_home", "p_draw", "p_away"])
    g = (
        a.assign(
            actual=(
                a.outcome == {"p_home": 1, "p_draw": 0, "p_away": -1}[event]
            ).astype(int),
            bin=(a[event] * 10).astype(int),
        )
        .groupby("bin")
        .agg(
            predicted=(event, "mean"),
            observed=("actual", "mean"),
            matches=("actual", "size"),
        )
    )
    plot(
        px.line(
            g,
            y=["predicted", "observed"],
            markers=True,
            color_discrete_sequence=PALETTE,
            labels={"bin": "Probability decile", "value": "Frequency"},
        )
    )
    show(g.reset_index())
else:
    for name, sql in [
        ("Coverage", "select * from coverage"),
        (
            "Points exceptions",
            "select * from table_validation join dim_team using(team_id) where points_diff<>0",
        ),
        ("Checks", "select * from dq_results order by check_id desc limit 36"),
        ("Runs", "select * from etl_run_log order by run_id desc limit 24"),
    ]:
        st.subheader(name)
        show(query(sql))
