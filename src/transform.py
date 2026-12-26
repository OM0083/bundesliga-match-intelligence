"""Map OpenLigaDB records to typed database rows."""

import json
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def utc(value):
    if not value:
        return None
    ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not ts.tzinfo:
        ts = ts.replace(tzinfo=ZoneInfo("Europe/Berlin"))
    return ts.astimezone(timezone.utc).isoformat()


def scores(m):
    by_type = {r["resultTypeID"]: r for r in m["matchResults"]}
    for r in m["matchResults"]:
        name = r["resultName"].lower()
        if "end" in name:
            by_type[2] = r
        if "halb" in name:
            by_type[1] = r
    return tuple(
        by_type.get(kind, {}).get("pointsTeam" + side)
        for kind in (1, 2)
        for side in ("1", "2")
    )


def parse(league, year, matches, table):
    teams = {}
    venues = {}
    games = []
    goals = []
    for m in matches:
        mid = m["matchID"]
        h, a = m["team1"], m["team2"]
        for t in [h, a]:
            key = t["teamId"]
            teams[key] = (key, t["teamName"], t.get("shortName"), t.get("teamIconUrl"))
        loc = m.get("location") or {}
        venue = loc.get("locationID")
        if venue is not None:
            venues[venue] = (venue, loc.get("locationCity"), loc.get("locationStadium"))
        games.append(
            (
                mid,
                league,
                year,
                m["group"]["groupOrderID"],
                utc(m.get("matchDateTimeUTC") or m["matchDateTime"]),
                h["teamId"],
                a["teamId"],
                *scores(m),
                m["matchIsFinished"],
                m.get("numberOfViewers"),
                venue,
                utc(m.get("lastUpdateDateTime")),
            )
        )
        for g in m.get("goals") or []:
            if None in (g["scoreTeam1"], g["scoreTeam2"]):
                continue  # Quarantined in raw JSON
            goals.append(
                (
                    g["goalID"],
                    mid,
                    g.get("matchMinute"),
                    g.get("goalGetterID"),
                    g.get("goalGetterName"),
                    g["scoreTeam1"],
                    g["scoreTeam2"],
                    *(bool(g.get(k)) for k in ["isPenalty", "isOwnGoal", "isOvertime"]),
                )
            )
    return {
        "dim_league": [
            (league, matches[0]["leagueName"].split(" 20")[0], int(league[-1]))
        ],
        "dim_team": list(teams.values()),
        "dim_venue": list(venues.values()),
        "fact_match": games,
        "fact_goal": goals,
        "official": [
            (league, year, t.get("teamId") or t["teamInfoId"], t["points"])
            for t in table
        ],
    }


def read(league, year):
    def raw(pre):
        return json.loads(Path(f"data/raw/{pre}{league}_{year}.json").read_bytes())

    return parse(league, year, raw(""), raw("table_"))
