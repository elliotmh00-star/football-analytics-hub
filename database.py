import json
import os
import sqlite3
import pandas as pd
import streamlit as st

try:
    import libsql_client
except ImportError:
    libsql_client = None

DB_NAME = "football_stats.db"

COMPETITIONS = [
    "Premier League", "Championship", "League One", "League Two",
    "National League", "FA Cup", "EFL Cup", "Champions League",
    "Europa League", "Conference League", "La Liga", "Serie A",
    "Bundesliga", "Ligue 1", "Scottish Premiership", "International / Other"
]

TEAM_ALIASES = {
    "Arsenal": "Arsenal", "Aston Villa": "Aston Villa", "Bournemouth": "Bournemouth",
    "AFC Bournemouth": "Bournemouth", "Brentford": "Brentford", "Brighton": "Brighton",
    "Brighton & Hove Albion": "Brighton", "Brighton and Hove Albion": "Brighton",
    "Burnley": "Burnley", "Chelsea": "Chelsea", "Coventry": "Coventry",
    "Coventry City": "Coventry", "Crystal Palace": "Crystal Palace", "Everton": "Everton",
    "Fulham": "Fulham", "Ipswich": "Ipswich", "Ipswich Town": "Ipswich",
    "Leeds": "Leeds", "Leeds United": "Leeds", "Leicester": "Leicester",
    "Leicester City": "Leicester", "Liverpool": "Liverpool", "Luton": "Luton",
    "Luton Town": "Luton", "Man City": "Manchester City", "Manchester City": "Manchester City",
    "Man Utd": "Manchester Utd", "Man United": "Manchester Utd",
    "Manchester Utd": "Manchester Utd", "Manchester United": "Manchester Utd",
    "Newcastle": "Newcastle Utd", "Newcastle Utd": "Newcastle Utd",
    "Newcastle United": "Newcastle Utd", "Nottingham": "Nottingham Forest",
    "Nott'ham Forest": "Nottingham Forest", "Nottingham Forest": "Nottingham Forest",
    "Sheffield Utd": "Sheffield Utd", "Sheffield United": "Sheffield Utd",
    "Southampton": "Southampton", "Sunderland": "Sunderland", "Spurs": "Tottenham",
    "Tottenham": "Tottenham", "Tottenham Hotspur": "Tottenham",
    "West Ham": "West Ham", "West Ham United": "West Ham",
    "Wolves": "Wolves", "Wolverhampton Wanderers": "Wolves",
    "Paris S-G": "Paris S-G", "Paris Saint-Germain": "Paris S-G",
    "Atlético Madrid": "Atletico Madrid", "Inter Milan": "Inter",
    "AC Milan": "Milan", "Bayer Leverkusen": "Leverkusen", "Borussia Dortmund": "Dortmund",
    "bayern münchen": "Bayern Munich", "fc bayern münchen": "Bayern Munich", "fc bayern munich": "Bayern Munich",
    "sk slavia praha": "Slavia Prague", "slavia praha": "Slavia Prague",
    "fc barcelona": "Barcelona",
    "manchester city": "Manchester City", "man city": "Manchester City",
    "manchester united": "Manchester Utd", "man utd": "Manchester Utd",
    "rasenballsport leipzig": "RB Leipzig", "rb leipzig": "RB Leipzig",
    "club brugge kv": "Club Brugge",
    "ssc napoli": "Napoli",
    "villarreal cf": "Villarreal",
    "sabah fk": "Sabah FK", "sabah baku": "Sabah FK",
    "viking fk": "Viking",
    "feyenoord rotterdam": "Feyenoord",
    "aek athens fc": "AEK Athens", "aek athens": "AEK Athens",
    "galatasaray sk": "Galatasaray", "galatasaray a.s.": "Galatasaray",
    "sporting cp": "Sporting CP", "sporting lisbon": "Sporting CP",
    "as roma": "Roma",
    "paris saint germain": "Paris S-G", "paris saint-germain": "Paris S-G",
    "internazionale": "Inter", "inter milan": "Inter",
    "ac milan": "Milan",
    "atletico madrid": "Atletico Madrid", "atlético madrid": "Atletico Madrid",
    "borussia dortmund": "Dortmund",
    "bayer leverkusen": "Leverkusen", "bayer 04 leverkusen": "Leverkusen",
    "tottenham hotspur": "Tottenham", "spurs": "Tottenham",
    "newcastle united": "Newcastle Utd",
    "wolverhampton wanderers": "Wolves",
    "west ham united": "West Ham",
    "brighton and hove albion": "Brighton", "brighton & hove albion": "Brighton",
    "nottingham forest": "Nottingham Forest",
    "ipswich town": "Ipswich",
    "leicester city": "Leicester",
    "leeds united": "Leeds",
    "Shakhtar": "Shakhtar Donetsk", "Shakhtar D.": "Shakhtar Donetsk",
    "Shakhtar D": "Shakhtar Donetsk", "Shakhtar Donetsk": "Shakhtar Donetsk",
    "shakhtar": "Shakhtar Donetsk", "shakhtar d.": "Shakhtar Donetsk",
    "shakhtar d": "Shakhtar Donetsk", "shakhtar donetsk": "Shakhtar Donetsk",
}

def normalize_team_name(name):
    if not name:
        return name
    clean = str(name).strip()
    if clean in TEAM_ALIASES:
        return TEAM_ALIASES[clean]
    low = clean.lower().rstrip(".").strip()
    if low in TEAM_ALIASES:
        return TEAM_ALIASES[low]
    return clean

def _get_turso_creds():
    url = os.environ.get("TURSO_URL")
    token = os.environ.get("TURSO_TOKEN")
    if not url:
        try:
            url = st.secrets.get("TURSO_URL")
            token = st.secrets.get("TURSO_TOKEN")
        except Exception:
            pass
    return url, token

class _TursoCursorWrapper:
    def __init__(self, client):
        self.client = client
        self._rows = []
        self.description = []

    def execute(self, sql, params=()):
        res = self.client.execute(sql, list(params) if params else [])
        self._rows = [tuple(r) for r in res.rows]
        self.description = [(c,) for c in res.columns]
        return self

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

class _TursoConnWrapper:
    def __init__(self, url, token):
        http_url = url.replace("libsql://", "https://")
        self.client = libsql_client.create_client_sync(url=http_url, auth_token=token)

    def cursor(self):
        return _TursoCursorWrapper(self.client)

    def execute(self, sql, params=()):
        cur = self.cursor()
        return cur.execute(sql, params)

    def commit(self):
        st.cache_data.clear()

    def close(self):
        self.client.close()

def get_db_connection():
    url, token = _get_turso_creds()
    if url and token and libsql_client is not None:
        return _TursoConnWrapper(url, token)
    return sqlite3.connect(DB_NAME)

@st.cache_data(ttl=300, show_spinner=False)
def read_sql_df(query, params=()):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, params)
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = cur.fetchall()
    conn.close()
    return pd.DataFrame(rows, columns=cols)
def standardize_existing_team_names():
    conn = get_db_connection()
    c = conn.cursor()
    changed = False
    for fk, ht, at in c.execute("SELECT fixture_key, home_team, away_team FROM fixtures").fetchall():
        n_ht, n_at = normalize_team_name(ht), normalize_team_name(at)
        if (n_ht, n_at) != (ht, at):
            c.execute("UPDATE fixtures SET home_team = ?, away_team = ? WHERE fixture_key = ?", (n_ht, n_at, fk))
            changed = True
    for mid, ht, at in c.execute("SELECT match_id, home_team, away_team FROM team_matches").fetchall():
        n_ht, n_at = normalize_team_name(ht), normalize_team_name(at)
        if (n_ht, n_at) != (ht, at):
            c.execute("UPDATE team_matches SET home_team = ?, away_team = ? WHERE match_id = ?", (n_ht, n_at, mid))
            changed = True
    for pid, sq, opp in c.execute("SELECT id, squad, opponent FROM player_matches").fetchall():
        n_sq, n_opp = normalize_team_name(sq), normalize_team_name(opp)
        if (n_sq, n_opp) != (sq, opp):
            c.execute("UPDATE player_matches SET squad = ?, opponent = ? WHERE id = ?", (n_sq, n_opp, pid))
            changed = True
    if changed:
        conn.commit()
    conn.close()

@st.cache_resource(show_spinner=False)
def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS team_matches (
            match_id TEXT PRIMARY KEY, date TEXT, competition TEXT, referee TEXT,
            home_team TEXT, away_team TEXT, home_goals INTEGER, away_goals INTEGER,
            home_shots INTEGER, away_shots INTEGER, home_sot INTEGER, away_sot INTEGER,
            home_fouls INTEGER, away_fouls INTEGER, home_corners INTEGER, away_corners INTEGER,
            home_yellow INTEGER, away_yellow INTEGER, home_red INTEGER, away_red INTEGER,
            home_offsides INTEGER, away_offsides INTEGER,
            home_formation TEXT DEFAULT '4-3-3', away_formation TEXT DEFAULT '4-3-3'
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS player_matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id TEXT, date TEXT, competition TEXT, referee TEXT,
            player TEXT, squad TEXT, opponent TEXT, venue TEXT,
            position TEXT, shirt_num TEXT,
            minutes INTEGER, goals INTEGER DEFAULT 0, assists INTEGER DEFAULT 0,
            shots INTEGER, sot INTEGER, fouls_committed INTEGER, fouls_won INTEGER,
            cards INTEGER DEFAULT 0,
            UNIQUE(match_id, player, squad)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS fixtures (
            fixture_key TEXT PRIMARY KEY, date TEXT, time TEXT,
            competition TEXT, home_team TEXT, away_team TEXT, referee TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS saved_lineups (
            team TEXT PRIMARY KEY,
            formation TEXT,
            players_json TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS cached_odds (
            cache_key TEXT PRIMARY KEY,
            updated_at TEXT,
            odds_json TEXT
        )
    """)
    conn.close()
    standardize_existing_team_names()
    return True

def save_team_default_lineup(team, formation, players_list):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO saved_lineups VALUES (?, ?, ?)", (team, formation, json.dumps(players_list)))
    conn.commit()
    conn.close()
    st.cache_data.clear()

@st.cache_data(ttl=300, show_spinner=False)
def get_team_default_lineup(team):
    conn = get_db_connection()
    c = conn.cursor()
    row = c.execute("SELECT formation, players_json FROM saved_lineups WHERE team = ?", (team,)).fetchone()
    conn.close()
    if row:
        return row[0], json.loads(row[1])
    return None, None

def delete_team_default_lineup(team):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("DELETE FROM saved_lineups WHERE team = ?", (team,))
    conn.commit()
    conn.close()
    st.cache_data.clear()
