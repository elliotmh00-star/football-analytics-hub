import datetime
import os
import re
import sqlite3
import unicodedata
from bs4 import BeautifulSoup
import pandas as pd
import streamlit as st

LOCAL_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "football_stats.db")

TEAM_ALIASES = {
    # Premier League
    "arsenal": "Arsenal",
    "aston villa": "Aston Villa", "villa": "Aston Villa",
    "bournemouth": "Bournemouth", "afc bournemouth": "Bournemouth",
    "brentford": "Brentford",
    "brighton": "Brighton", "brighton & hove albion": "Brighton", "brighton and hove albion": "Brighton",
    "burnley": "Burnley",
    "chelsea": "Chelsea",
    "crystal palace": "Crystal Palace", "palace": "Crystal Palace",
    "everton": "Everton",
    "fulham": "Fulham",
    "ipswich": "Ipswich", "ipswich town": "Ipswich",
    "leeds": "Leeds", "leeds united": "Leeds", "leeds utd": "Leeds",
    "leicester": "Leicester", "leicester city": "Leicester",
    "liverpool": "Liverpool",
    "man city": "Manchester City", "manchester city": "Manchester City",
    "man utd": "Manchester Utd", "man united": "Manchester Utd", "manchester united": "Manchester Utd", "manchester utd": "Manchester Utd",
    "newcastle": "Newcastle Utd", "newcastle united": "Newcastle Utd", "newcastle utd": "Newcastle Utd",
    "nottm forest": "Nottingham Forest", "nott'ham forest": "Nottingham Forest", "nottingham forest": "Nottingham Forest",
    "sheffield utd": "Sheffield Utd", "sheffield united": "Sheffield Utd",
    "southampton": "Southampton",
    "sunderland": "Sunderland",
    "spurs": "Tottenham", "tottenham": "Tottenham", "tottenham hotspur": "Tottenham",
    "west ham": "West Ham", "west ham united": "West Ham",
    "wolves": "Wolves", "wolverhampton": "Wolves", "wolverhampton wanderers": "Wolves",

    # UEFA Champions League & Europa League
    "real madrid": "Real Madrid",
    "barcelona": "Barcelona", "fc barcelona": "Barcelona",
    "atletico madrid": "Atletico Madrid", "atlético madrid": "Atletico Madrid", "atletico": "Atletico Madrid",
    "athletic bilbao": "Athletic Club", "athletic club": "Athletic Club",
    "villarreal": "Villarreal", "villarreal cf": "Villarreal",
    "girona": "Girona", "real sociedad": "Real Sociedad", "real betis": "Real Betis",
    "bayern": "Bayern Munich", "bayern munich": "Bayern Munich", "bayern munchen": "Bayern Munich", "fc bayern munich": "Bayern Munich",
    "dortmund": "Dortmund", "borussia dortmund": "Dortmund",
    "leverkusen": "Leverkusen", "bayer leverkusen": "Leverkusen", "bayer 04 leverkusen": "Leverkusen",
    "rb leipzig": "RB Leipzig", "leipzig": "RB Leipzig", "rasenballsport leipzig": "RB Leipzig",
    "stuttgart": "Stuttgart", "vfb stuttgart": "Stuttgart",
    "frankfurt": "Eintracht Frankfurt", "eintracht frankfurt": "Eintracht Frankfurt", "eint frankfurt": "Eintracht Frankfurt",
    "inter": "Inter", "inter milan": "Inter", "internazionale": "Inter",
    "ac milan": "Milan", "milan": "Milan",
    "juventus": "Juventus", "juve": "Juventus",
    "napoli": "Napoli", "ssc napoli": "Napoli",
    "atalanta": "Atalanta",
    "roma": "Roma", "as roma": "Roma",
    "lazio": "Lazio", "bologna": "Bologna", "fiorentina": "Fiorentina", "como": "Como",
    "psg": "Paris S-G", "paris saint-germain": "Paris S-G", "paris saint germain": "Paris S-G", "paris sg": "Paris S-G", "paris s-g": "Paris S-G",
    "monaco": "Monaco", "as monaco": "Monaco",
    "lille": "Lille", "losc lille": "Lille",
    "brest": "Brest", "lyon": "Lyon", "marseille": "Marseille", "nice": "Nice", "lens": "Lens",
    "benfica": "Benfica", "sl benfica": "Benfica",
    "sporting": "Sporting CP", "sporting cp": "Sporting CP", "sporting lisbon": "Sporting CP",
    "porto": "Porto", "fc porto": "Porto",
    "psv": "PSV Eindhoven", "psv eindhoven": "PSV Eindhoven",
    "feyenoord": "Feyenoord", "ajax": "Ajax", "az alkmaar": "AZ Alkmaar", "twente": "Twente",
    "brugge": "Club Brugge", "club brugge": "Club Brugge", "club brugge kv": "Club Brugge",
    "anderlecht": "Anderlecht", "union sg": "Union SG", "genk": "Genk",
    "celtic": "Celtic", "rangers": "Rangers",
    "salzburg": "RB Salzburg", "rb salzburg": "RB Salzburg", "sturm graz": "Sturm Graz", "lask": "LASK",
    "slavia": "Slavia Prague", "slavia prague": "Slavia Prague", "slavia praha": "Slavia Prague", "sk slavia praha": "Slavia Prague",
    "sparta prague": "Sparta Prague", "sparta praha": "Sparta Prague", "plzen": "Viktoria Plzen",
    "slovan bratislava": "Slovan Bratislava",
    "shakhtar": "Shakhtar Donetsk", "shakhtar d": "Shakhtar Donetsk", "shakhtar d.": "Shakhtar Donetsk", "shakhtar donetsk": "Shakhtar Donetsk",
    "dynamo kyiv": "Dynamo Kyiv", "dinamo zagreb": "Dinamo Zagreb",
    "red star": "Red Star", "crvena zvezda": "Red Star",
    "young boys": "Young Boys", "basel": "Basel",
    "copenhagen": "FC Copenhagen", "fc copenhagen": "FC Copenhagen", "midtjylland": "Midtjylland",
    "viking": "Viking", "viking fk": "Viking",
    "bodo/glimt": "Bodø/Glimt", "bodo glimt": "Bodø/Glimt",
    "malmo": "Malmö FF", "malmo ff": "Malmö FF",
    "galatasaray": "Galatasaray", "fenerbahce": "Fenerbahçe", "besiktas": "Beşiktaş",
    "olympiacos": "Olympiacos", "paok": "PAOK", "aek athens": "AEK Athens", "panathinaikos": "Panathinaikos",
    "sabah masazir": "Sabah FK", "sabah fk": "Sabah FK", "qarabag": "Qarabağ", "ferencvaros": "Ferencváros",
}

def _strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", str(text)) if unicodedata.category(c) != "Mn")

def normalize_team_name(name):
    if not name:
        return name
    clean = str(name).strip()
    key_raw = clean.lower()
    if key_raw in TEAM_ALIASES:
        return TEAM_ALIASES[key_raw]
    key_clean = _strip_accents(clean).lower().rstrip(".").strip()
    if key_clean in TEAM_ALIASES:
        return TEAM_ALIASES[key_clean]
    return clean

def _get_secret(key):
    val = os.environ.get(key, "")
    if not val:
        try:
            val = st.secrets.get(key, "")
        except Exception:
            val = ""
    return str(val).strip().strip('"').strip("'")

def get_db_connection():
    turso_url = _get_secret("TURSO_URL")
    turso_token = _get_secret("TURSO_TOKEN")
    if turso_url and turso_token:
        try:
            import libsql_experimental as libsql
            return libsql.connect(database=turso_url, auth_token=turso_token)
        except Exception:
            pass
    return sqlite3.connect(LOCAL_DB_PATH, check_same_thread=False)

def read_sql_df(query, params=None):
    conn = get_db_connection()
    try:
        cur = conn.execute(query, params or ())
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchall()
        return pd.DataFrame(rows, columns=cols)
    finally:
        try:
            conn.close()
        except Exception:
            pass

def standardize_existing_team_names():
    conn = get_db_connection()
    try:
        for table, cols in [
            ("fixtures", ["home_team", "away_team"]),
            ("team_matches", ["home_team", "away_team"]),
            ("player_matches", ["squad", "opponent"]),
        ]:
            rows = conn.execute(f"SELECT rowid, {', '.join(cols)} FROM {table}").fetchall()
            for r in rows:
                rowid = r[0]
                updated = [normalize_team_name(val) if val else val for val in r[1:]]
                if updated != list(r[1:]):
                    set_clause = ", ".join([f"{c} = ?" for c in cols])
                    conn.execute(f"UPDATE {table} SET {set_clause} WHERE rowid = ?", (*updated, rowid))
        conn.commit()
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass
def init_db():
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fixtures (
            fixture_key TEXT PRIMARY KEY,
            date TEXT,
            time TEXT,
            competition TEXT,
            home_team TEXT,
            away_team TEXT,
            score TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS team_matches (
            match_id TEXT PRIMARY KEY,
            date TEXT,
            competition TEXT,
            referee TEXT,
            home_team TEXT,
            away_team TEXT,
            home_goals INTEGER,
            away_goals INTEGER,
            home_shots INTEGER,
            away_shots INTEGER,
            home_sot INTEGER,
            away_sot INTEGER,
            home_fouls INTEGER,
            away_fouls INTEGER,
            home_corners INTEGER,
            away_corners INTEGER,
            home_yellow INTEGER,
            away_yellow INTEGER,
            home_red INTEGER,
            away_red INTEGER,
            home_offsides INTEGER,
            away_offsides INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS player_matches (
            id TEXT PRIMARY KEY,
            match_id TEXT,
            date TEXT,
            competition TEXT,
            squad TEXT,
            opponent TEXT,
            venue TEXT,
            player TEXT,
            minutes INTEGER,
            goals INTEGER,
            shots INTEGER,
            sot INTEGER,
            fouls_committed INTEGER,
            fouls_won INTEGER,
            yellow_cards INTEGER,
            red_cards INTEGER
        )
    """)
    conn.commit()
    try:
        conn.close()
    except Exception:
        pass
    standardize_existing_team_names()

def _safe_int(val):
    try:
        m = re.search(r"-?\d+", str(val))
        return int(m.group(0)) if m else 0
    except Exception:
        return 0

def parse_fbref_fixtures_html(html_text, competition):
    soup = BeautifulSoup(html_text, "html.parser")
    conn = get_db_connection()
    count = 0
    for tr in soup.select("table.stats_table tbody tr"):
        if "thead" in tr.get("class", []) or "spacer" in tr.get("class", []):
            continue
        dt_cell = tr.find(["td", "th"], {"data-stat": "date"})
        tm_cell = tr.find("td", {"data-stat": "start_time"})
        hm_cell = tr.find("td", {"data-stat": "home_team"})
        aw_cell = tr.find("td", {"data-stat": "away_team"})
        sc_cell = tr.find("td", {"data-stat": "score"})
        if not dt_cell or not hm_cell or not aw_cell:
            continue
        d_str = dt_cell.get_text(strip=True)
        ht = normalize_team_name(hm_cell.get_text(strip=True))
        at = normalize_team_name(aw_cell.get_text(strip=True))
        if not d_str or not ht or not at:
            continue
        t_str = tm_cell.get_text(strip=True)[:5] if tm_cell and tm_cell.get_text(strip=True) else "15:00"
        s_str = sc_cell.get_text(strip=True) if sc_cell and sc_cell.get_text(strip=True) else "TBA"
        fkey = f"{d_str}_{competition}_{ht}_{at}"
        conn.execute(
            "INSERT OR REPLACE INTO fixtures VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fkey, d_str, t_str, competition, ht, at, s_str)
        )
        count += 1
    conn.commit()
    try:
        conn.close()
    except Exception:
        pass
    return f"Imported {count} fixtures for {competition}."

def parse_fbref_html(html_text, competition):
    soup = BeautifulSoup(html_text, "html.parser")
    scorebox = soup.select_one("div.scorebox")
    if not scorebox:
        raise ValueError("Could not find FBref scorebox in pasted HTML.")

    team_links = scorebox.select("strong a")
    if len(team_links) < 2:
        raise ValueError("Could not extract Home and Away team names.")
    home_team = normalize_team_name(team_links[0].get_text(strip=True))
    away_team = normalize_team_name(team_links[1].get_text(strip=True))

    scores = [s.get_text(strip=True) for s in scorebox.select("div.score")]
    home_goals = _safe_int(scores[0]) if len(scores) >= 1 else 0
    away_goals = _safe_int(scores[1]) if len(scores) >= 2 else 0

    meta_text = scorebox.get_text(" ", strip=True)
    m_date = re.search(r"(\d{4}-\d{2}-\d{2})", html_text)
    match_date = m_date.group(1) if m_date else datetime.date.today().isoformat()
    m_ref = re.search(r"Officials:\s*([^(]+?)\s*\(Referee\)", meta_text)
    referee = m_ref.group(1).strip() if m_ref else "Unknown"

    match_id = f"{match_date}_{home_team}_{away_team}"
def init_db():
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fixtures (
            fixture_key TEXT PRIMARY KEY,
            date TEXT,
            time TEXT,
            competition TEXT,
            home_team TEXT,
            away_team TEXT,
            score TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS team_matches (
            match_id TEXT PRIMARY KEY,
            date TEXT,
            competition TEXT,
            referee TEXT,
            home_team TEXT,
            away_team TEXT,
            home_goals INTEGER,
            away_goals INTEGER,
            home_shots INTEGER,
            away_shots INTEGER,
            home_sot INTEGER,
            away_sot INTEGER,
            home_fouls INTEGER,
            away_fouls INTEGER,
            home_corners INTEGER,
            away_corners INTEGER,
            home_yellow INTEGER,
            away_yellow INTEGER,
            home_red INTEGER,
            away_red INTEGER,
            home_offsides INTEGER,
            away_offsides INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS player_matches (
            id TEXT PRIMARY KEY,
            match_id TEXT,
            date TEXT,
            competition TEXT,
            squad TEXT,
            opponent TEXT,
            venue TEXT,
            player TEXT,
            minutes INTEGER,
            goals INTEGER,
            shots INTEGER,
            sot INTEGER,
            fouls_committed INTEGER,
            fouls_won INTEGER,
            yellow_cards INTEGER,
            red_cards INTEGER
        )
    """)
    conn.commit()
    try:
        conn.close()
    except Exception:
        pass
    standardize_existing_team_names()

def _safe_int(val):
    try:
        m = re.search(r"-?\d+", str(val))
        return int(m.group(0)) if m else 0
    except Exception:
        return 0

def parse_fbref_fixtures_html(html_text, competition):
    soup = BeautifulSoup(html_text, "html.parser")
    conn = get_db_connection()
    count = 0
    for tr in soup.select("table.stats_table tbody tr"):
        if "thead" in tr.get("class", []) or "spacer" in tr.get("class", []):
            continue
        dt_cell = tr.find(["td", "th"], {"data-stat": "date"})
        tm_cell = tr.find("td", {"data-stat": "start_time"})
        hm_cell = tr.find("td", {"data-stat": "home_team"})
        aw_cell = tr.find("td", {"data-stat": "away_team"})
        sc_cell = tr.find("td", {"data-stat": "score"})
        if not dt_cell or not hm_cell or not aw_cell:
            continue
        d_str = dt_cell.get_text(strip=True)
        ht = normalize_team_name(hm_cell.get_text(strip=True))
        at = normalize_team_name(aw_cell.get_text(strip=True))
        if not d_str or not ht or not at:
            continue
        t_str = tm_cell.get_text(strip=True)[:5] if tm_cell and tm_cell.get_text(strip=True) else "15:00"
        s_str = sc_cell.get_text(strip=True) if sc_cell and sc_cell.get_text(strip=True) else "TBA"
        fkey = f"{d_str}_{competition}_{ht}_{at}"
        conn.execute(
            "INSERT OR REPLACE INTO fixtures VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fkey, d_str, t_str, competition, ht, at, s_str)
        )
        count += 1
    conn.commit()
    try:
        conn.close()
    except Exception:
        pass
    return f"Imported {count} fixtures for {competition}."

def parse_fbref_html(html_text, competition):
    soup = BeautifulSoup(html_text, "html.parser")
    scorebox = soup.select_one("div.scorebox")
    if not scorebox:
        raise ValueError("Could not find FBref scorebox in pasted HTML.")

    team_links = scorebox.select("strong a")
    if len(team_links) < 2:
        raise ValueError("Could not extract Home and Away team names.")
    home_team = normalize_team_name(team_links[0].get_text(strip=True))
    away_team = normalize_team_name(team_links[1].get_text(strip=True))

    scores = [s.get_text(strip=True) for s in scorebox.select("div.score")]
    home_goals = _safe_int(scores[0]) if len(scores) >= 1 else 0
    away_goals = _safe_int(scores[1]) if len(scores) >= 2 else 0

    meta_text = scorebox.get_text(" ", strip=True)
    m_date = re.search(r"(\d{4}-\d{2}-\d{2})", html_text)
    match_date = m_date.group(1) if m_date else datetime.date.today().isoformat()
    m_ref = re.search(r"Officials:\s*([^(]+?)\s*\(Referee\)", meta_text)
    referee = m_ref.group(1).strip() if m_ref else "Unknown"

    match_id = f"{match_date}_{home_team}_{away_team}"

    def _extract_team_stat(label_kw):
        for row in soup.select("#team_stats tr, #team_stats_extra div"):
            txt = row.get_text(" ", strip=True)
            if label_kw.lower() in txt.lower():
                nums = re.findall(r"\b(\d+)\b", txt)
                if len(nums) >= 2:
                    return int(nums[0]), int(nums[-1])
        return 0, 0

    h_sh, a_sh = _extract_team_stat("Shots on Target")
    # Fallback scan for Total Shots, Corners, Fouls, Offsides, Cards
    h_tot_sh, a_tot_sh = 0, 0
    h_sot, a_sot = h_sh, a_sh
    h_cor, a_cor = _extract_team_stat("Corners")
    h_fl, a_fl = _extract_team_stat("Fouls")
    h_off, a_off = _extract_team_stat("Offsides")
    h_yel, a_yel = _extract_team_stat("Yellow Cards")
    h_red, a_red = _extract_team_stat("Red Cards")

    for row in soup.select("#team_stats tr"):
        txt = row.get_text(" ", strip=True)
        if "shots on target" in txt.lower():
            m_pair = re.findall(r"(\d+)\s+of\s+(\d+)", txt)
            if len(m_pair) >= 2:
                h_sot, h_tot_sh = int(m_pair[0][0]), int(m_pair[0][1])
                a_sot, a_tot_sh = int(m_pair[1][0]), int(m_pair[1][1])

    conn = get_db_connection()
    conn.execute(
        "INSERT OR REPLACE INTO team_matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            match_id, match_date, competition, referee, home_team, away_team,
            home_goals, away_goals, h_tot_sh, a_tot_sh, h_sot, a_sot,
            h_fl, a_fl, h_cor, a_cor, h_yel, a_yel, h_red, a_red, h_off, a_off
        )
    )

    player_tables = soup.select("table[id^='stats_'][id$='_summary']")
    p_count = 0
    for idx, tbl in enumerate(player_tables[:2]):
        squad = home_team if idx == 0 else away_team
        opp = away_team if idx == 0 else home_team
        venue = "Home" if idx == 0 else "Away"
        for tr in tbl.select("tbody tr"):
            if "thead" in tr.get("class", []):
                continue
            p_cell = tr.find(["th", "td"], {"data-stat": "player"})
            if not p_cell:
                continue
            pname = p_cell.get_text(strip=True)
            if not pname or pname.lower().startswith("squad total"):
                continue
            def _td(stat_name):
                c = tr.find("td", {"data-stat": stat_name})
                return _safe_int(c.get_text(strip=True)) if c else 0
            mins = _td("minutes")
            pid = f"{match_id}_{squad}_{pname}"
            conn.execute(
                "INSERT OR REPLACE INTO player_matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    pid, match_id, match_date, competition, squad, opp, venue, pname,
                    mins, _td("goals"), _td("shots"), _td("shots_on_target"),
                    _td("fouls"), _td("fouled"), _td("cards_yellow"), _td("cards_red")
                )
            )
            p_count += 1

    conn.commit()
    try:
        conn.close()
    except Exception:
        pass
    return f"Imported {home_team} {home_goals}-{away_goals} {away_team} ({p_count} players)."

