import pandas as pd
from database import read_sql_df

def load_team_data(competition="All Competitions"):
    if competition == "All Competitions":
        return read_sql_df("SELECT * FROM team_matches ORDER BY date ASC")
    return read_sql_df("SELECT * FROM team_matches WHERE competition = ? ORDER BY date ASC", (competition,))

def load_player_data(competition="All Competitions", active_squad_only=True):
    all_p = read_sql_df("SELECT player, squad, date FROM player_matches ORDER BY date ASC")
    if competition == "All Competitions":
        df = read_sql_df("SELECT * FROM player_matches ORDER BY date ASC")
    else:
        df = read_sql_df("SELECT * FROM player_matches WHERE competition = ? ORDER BY date ASC", (competition,))

    if df.empty or all_p.empty or not active_squad_only:
        return df

    latest_club = all_p.groupby("player").last()["squad"].to_dict()
    return df[df.apply(lambda r: latest_club.get(r["player"]) == r["squad"], axis=1)].reset_index(drop=True)

def get_team_match_logs(df, team, venue="All Games"):
    rows = []
    for _, r in df.iterrows():
        if r["home_team"] == team and venue in ["All Games", "Home Only"]:
            rows.append({
                "Date": r["date"], "Comp": r["competition"], "Opponent": r["away_team"], "Venue": "H",
                "Result": f"{r['home_goals']}-{r['away_goals']}",
                "Team Goals": r["home_goals"], "Opp Goals": r["away_goals"],
                "Match Goals": r["home_goals"] + r["away_goals"],
                "BTTS": 1 if (r["home_goals"] > 0 and r["away_goals"] > 0) else 0,
                "Team Shots": r["home_shots"], "Match Shots": r["home_shots"] + r["away_shots"],
                "Team SoT": r["home_sot"], "Match SoT": r["home_sot"] + r["away_sot"],
                "Team Corners": r["home_corners"], "Match Corners": r["home_corners"] + r["away_corners"],
                "Team Fouls": r["home_fouls"], "Match Fouls": r["home_fouls"] + r["away_fouls"],
                "Team Cards": r["home_total_cards"], "Match Cards": r["home_total_cards"] + r["away_total_cards"],
                "Team Offsides": r["home_offsides"], "Match Offsides": r["home_offsides"] + r["away_offsides"]
            })
        elif r["away_team"] == team and venue in ["All Games", "Away Only"]:
            rows.append({
                "Date": r["date"], "Comp": r["competition"], "Opponent": r["home_team"], "Venue": "A",
                "Result": f"{r['away_goals']}-{r['home_goals']}",
                "Team Goals": r["away_goals"], "Opp Goals": r["home_goals"],
                "Match Goals": r["home_goals"] + r["away_goals"],
                "BTTS": 1 if (r["home_goals"] > 0 and r["away_goals"] > 0) else 0,
                "Team Shots": r["away_shots"], "Match Shots": r["home_shots"] + r["away_shots"],
                "Team SoT": r["away_sot"], "Match SoT": r["home_sot"] + r["away_sot"],
                "Team Corners": r["away_corners"], "Match Corners": r["home_corners"] + r["away_corners"],
                "Team Fouls": r["away_fouls"], "Match Fouls": r["home_fouls"] + r["away_fouls"],
                "Team Cards": r["away_total_cards"], "Match Cards": r["home_total_cards"] + r["away_total_cards"],
                "Team Offsides": r["away_offsides"], "Match Offsides": r["home_offsides"] + r["away_offsides"]
            })
    return pd.DataFrame(rows)

def format_form_dots(series, threshold, is_exact_bool=False):
    last_5 = series.tail(5).tolist()
    dots = []
    for val in last_5:
        hit = (val == 1) if is_exact_bool else (val >= threshold)
        dots.append("🟢" if hit else "🔴")
    return "".join(dots), ", ".join(map(str, last_5))
