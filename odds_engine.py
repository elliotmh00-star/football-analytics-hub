import datetime
import itertools
import json
import os
import re
import subprocess
import unicodedata
import urllib.request
from bs4 import BeautifulSoup
import pandas as pd
import streamlit as st
from database import get_db_connection, normalize_team_name

ABC_BASE = "https://andysbetclub.co.uk"

ABC_SHORT_NAMES = {
    "arsenal": "Arsenal",
    "aston villa": "Aston Villa", "villa": "Aston Villa",
    "bournemouth": "Bournemouth", "afc bournemouth": "Bournemouth",
    "brentford": "Brentford",
    "brighton": "Brighton", "brighton & hove albion": "Brighton",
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
    "man utd": "Manchester Utd", "man united": "Manchester Utd", "manchester united": "Manchester Utd",
    "newcastle": "Newcastle Utd", "newcastle united": "Newcastle Utd", "newcastle utd": "Newcastle Utd",
    "nottm forest": "Nottingham Forest", "nottingham forest": "Nottingham Forest", "forest": "Nottingham Forest",
    "sheffield utd": "Sheffield Utd", "sheffield united": "Sheffield Utd",
    "southampton": "Southampton",
    "sunderland": "Sunderland",
    "spurs": "Tottenham", "tottenham": "Tottenham", "tottenham hotspur": "Tottenham",
    "west ham": "West Ham", "west ham united": "West Ham",
    "wolves": "Wolves", "wolverhampton": "Wolves", "wolverhampton wanderers": "Wolves",
    "real madrid": "Real Madrid",
    "barcelona": "Barcelona", "fc barcelona": "Barcelona",
    "atletico madrid": "Atletico Madrid", "atlético madrid": "Atletico Madrid", "atletico": "Atletico Madrid",
    "athletic bilbao": "Athletic Club", "athletic club": "Athletic Club",
    "villarreal": "Villarreal", "villarreal cf": "Villarreal",
    "girona": "Girona", "real sociedad": "Real Sociedad", "real betis": "Real Betis",
    "bayern": "Bayern Munich", "bayern munich": "Bayern Munich", "bayern munchen": "Bayern Munich",
    "dortmund": "Dortmund", "borussia dortmund": "Dortmund",
    "leverkusen": "Leverkusen", "bayer leverkusen": "Leverkusen",
    "rb leipzig": "RB Leipzig", "leipzig": "RB Leipzig",
    "stuttgart": "Stuttgart", "vfb stuttgart": "Stuttgart",
    "frankfurt": "Eintracht Frankfurt", "eintracht frankfurt": "Eintracht Frankfurt",
    "inter": "Inter", "inter milan": "Inter", "internazionale": "Inter",
    "ac milan": "Milan", "milan": "Milan",
    "juventus": "Juventus", "juve": "Juventus",
    "napoli": "Napoli", "ssc napoli": "Napoli",
    "atalanta": "Atalanta",
    "roma": "Roma", "as roma": "Roma",
    "lazio": "Lazio", "bologna": "Bologna", "fiorentina": "Fiorentina",
    "psg": "Paris S-G", "paris saint-germain": "Paris S-G", "paris sg": "Paris S-G", "paris s-g": "Paris S-G",
    "monaco": "Monaco", "as monaco": "Monaco",
    "lille": "Lille", "losc lille": "Lille",
    "brest": "Brest", "lyon": "Lyon", "marseille": "Marseille", "nice": "Nice", "lens": "Lens",
    "benfica": "Benfica", "sl benfica": "Benfica",
    "sporting": "Sporting CP", "sporting cp": "Sporting CP", "sporting lisbon": "Sporting CP",
    "porto": "Porto", "fc porto": "Porto",
    "psv": "PSV Eindhoven", "psv eindhoven": "PSV Eindhoven",
    "feyenoord": "Feyenoord", "ajax": "Ajax", "az alkmaar": "AZ Alkmaar", "twente": "Twente",
    "brugge": "Club Brugge", "club brugge": "Club Brugge",
    "anderlecht": "Anderlecht", "union sg": "Union SG", "genk": "Genk",
    "celtic": "Celtic", "rangers": "Rangers",
    "salzburg": "RB Salzburg", "rb salzburg": "RB Salzburg", "sturm graz": "Sturm Graz",
    "slavia": "Slavia Prague", "slavia prague": "Slavia Prague", "slavia praha": "Slavia Prague",
    "sparta prague": "Sparta Prague", "sparta praha": "Sparta Prague", "plzen": "Viktoria Plzen",
    "shakhtar": "Shakhtar", "shakhtar donetsk": "Shakhtar", "dynamo kyiv": "Dynamo Kyiv",
    "dinamo zagreb": "Dinamo Zagreb", "red star": "Red Star", "crvena zvezda": "Red Star",
    "young boys": "Young Boys", "basel": "Basel",
    "copenhagen": "FC Copenhagen", "fc copenhagen": "FC Copenhagen", "midtjylland": "Midtjylland",
    "viking": "Viking", "viking fk": "Viking", "bodo/glimt": "Bodø/Glimt", "bodo glimt": "Bodø/Glimt",
    "malmo": "Malmö FF", "malmo ff": "Malmö FF",
    "galatasaray": "Galatasaray", "fenerbahce": "Fenerbahçe", "besiktas": "Beşiktaş",
    "olympiacos": "Olympiacos", "paok": "PAOK", "aek athens": "AEK Athens", "panathinaikos": "Panathinaikos",
    "sabah masazir": "Sabah FK", "sabah fk": "Sabah FK", "qarabag": "Qarabağ", "ferencvaros": "Ferencváros",
}

def _strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")

def _norm_abc_team(raw_name, slate_pairs=None):
    cleaned = _strip_accents(raw_name.strip())
    low = cleaned.lower()
    res = ABC_SHORT_NAMES.get(low, normalize_team_name(raw_name.strip()))
    if slate_pairs:
        r_low = _strip_accents(res).lower()
        for sh, sa in slate_pairs:
            sh_l, sa_l = _strip_accents(sh).lower(), _strip_accents(sa).lower()
            if r_low == sh_l or (len(r_low) >= 4 and (r_low in sh_l or sh_l in r_low)):
                return sh
            if r_low == sa_l or (len(r_low) >= 4 and (r_low in sa_l or sa_l in r_low)):
                return sa
    return res

def _get_cached_json(cache_key, max_age_hours=48):
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cached_odds (
            cache_key TEXT PRIMARY KEY,
            updated_at TEXT,
            odds_json TEXT
        )
    """)
    row = conn.execute("SELECT updated_at, odds_json FROM cached_odds WHERE cache_key = ?", (cache_key,)).fetchone()
    conn.close()
    if not row:
        return None
    try:
        ts = datetime.datetime.fromisoformat(row[0])
        if (datetime.datetime.utcnow() - ts).total_seconds() <= max_age_hours * 3600:
            return json.loads(row[1])
    except Exception:
        pass
    return None

def _set_cached_json(cache_key, payload):
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cached_odds (
            cache_key TEXT PRIMARY KEY,
            updated_at TEXT,
            odds_json TEXT
        )
    """)
    conn.execute(
        "INSERT OR REPLACE INTO cached_odds VALUES (?, ?, ?)",
        (cache_key, datetime.datetime.utcnow().isoformat(), json.dumps(payload))
    )
    conn.commit()
    conn.close()

def _slugify(team_name):
    s = re.sub(r"[^a-z0-9\s-]", "", _strip_accents(team_name).lower().strip())
    return re.sub(r"\s+", "-", s)
def _canonical_market_label(raw_bet, home_team="", away_team="", slate_pairs=None):
    b = raw_bet.strip()
    m_team_g = re.match(r"^(.+?)\s+Over\s+(\d+\.5)\s+Goals$", b, re.IGNORECASE)
    if m_team_g:
        t_norm = _norm_abc_team(m_team_g.group(1), slate_pairs)
        pt = float(m_team_g.group(2))
        labels = [f"{t_norm} Over {pt} Goals"]
        if home_team and t_norm == home_team:
            labels.append(f"Home {int(pt + 0.5)}+ Goals ({home_team})")
        elif away_team and t_norm == away_team:
            labels.append(f"Away {int(pt + 0.5)}+ Goals ({away_team})")
        return labels

    m_mg = re.match(r"^Over\s+(\d+\.5)\s+Goals$", b, re.IGNORECASE)
    if m_mg:
        pt = float(m_mg.group(1))
        return [f"Over {pt} Goals", f"Match Over {pt} Goals ({int(pt + 0.5)}+)"]

    m_mc = re.match(r"^Over\s+(\d+\.5)\s+(Corners|Cards)$", b, re.IGNORECASE)
    if m_mc:
        pt = float(m_mc.group(1))
        cat = m_mc.group(2).capitalize()
        return [f"Over {pt} Match {cat}", f"Match Over {pt} {cat} ({int(pt + 0.5)}+)"]

    m_tc = re.match(r"^(.+?)\s+Over\s+(\d+\.5)\s+(Corners|Cards)$", b, re.IGNORECASE)
    if m_tc:
        t_norm = _norm_abc_team(m_tc.group(1), slate_pairs)
        pt = float(m_tc.group(2))
        cat = m_tc.group(3).capitalize()
        return [f"{t_norm} Over {pt} {cat}"]

    if "both teams to score" in b.lower() and "no" not in b.lower():
        return ["Both Teams To Score (Yes)"]

    m_win = re.match(r"^(.+?)\s+(?:to\s+)?Win$", b, re.IGNORECASE)
    if m_win:
        t_norm = _norm_abc_team(m_win.group(1), slate_pairs)
        return [f"{t_norm} Win"]

    m_dc = re.match(r"^(.+?)\s+(?:Win\s+or\s+Draw|or\s+Draw)$", b, re.IGNORECASE)
    if m_dc:
        t_norm = _norm_abc_team(m_dc.group(1), slate_pairs)
        return [f"{t_norm} Win or Draw"]

    m_pl = re.match(r"^(.+?)\s+(\d+)\+\s+(Shots on Target|Shots|Fouls Committed|Fouls Won|Fouls)$", b, re.IGNORECASE)
    if m_pl:
        pname = m_pl.group(1).strip()
        line_n = m_pl.group(2)
        st_raw = m_pl.group(3).lower()
        st_clean = "SonT" if "target" in st_raw else ("Fouls" if "foul" in st_raw else "Shots")
        return [f"{pname} {line_n}+ {st_clean}"]

    return [b]

def _parse_plain_text_odds(text_blob, home_team="", away_team="", slate_pairs=None):
    lines = [ln.strip() for ln in text_blob.split("\n") if ln.strip()]
    mkts = {}
    fix_map = {}

    for i, ln in enumerate(lines):
        if not re.match(r"^\d+\.\d{2}$", ln):
            continue
        odd = float(ln)
        if not (1.02 <= odd <= 45.0):
            continue
        prev_lines = lines[max(0, i - 6):i]
        fix_idx = next((idx for idx, p in enumerate(prev_lines) if " v " in p and len(p) < 60), None)
        fix_line = prev_lines[fix_idx] if fix_idx is not None else None
        bet_cands = [
            p for p in prev_lines
            if p != fix_line and p.lower() not in {"add", "show stats", "back to top"}
            and not re.match(r"^\d+%$", p) and not re.match(r"^\d{1,2}:\d{2}$", p)
            and not re.match(r"^\d+/\d+$", p)
            and not p.lower().startswith("last ") and len(p) >= 4
        ]
        if not bet_cands:
            continue
        raw_bet = bet_cands[-1]
        if fix_line:
            parts = fix_line.split(" v ", 1)
            ht = _norm_abc_team(parts[0], slate_pairs)
            at = _norm_abc_team(parts[1], slate_pairs)
            for lbl in _canonical_market_label(raw_bet, ht, at, slate_pairs):
                fix_map.setdefault(f"{ht} v {at}", {})[lbl] = odd
        else:
            for lbl in _canonical_market_label(raw_bet, home_team, away_team, slate_pairs):
                mkts[lbl] = odd

    return fix_map, mkts

def parse_abc_acca_html(html_text, slate_pairs=None):
    plain = BeautifulSoup(html_text, "html.parser").get_text("\n") if "<" in html_text else html_text
    fix_map, _ = _parse_plain_text_odds(plain, slate_pairs=slate_pairs)
    return fix_map

def parse_abc_match_html(html_text, home_team, away_team):
    plain = BeautifulSoup(html_text, "html.parser").get_text("\n") if "<" in html_text else html_text
    _, mkts = _parse_plain_text_odds(plain, home_team=home_team, away_team=away_team)
    return mkts
def _render_url_dom(url):
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    chrome_exe = next((p for p in chrome_paths if os.path.exists(p)), None)
    if chrome_exe:
        try:
            dom = subprocess.check_output(
                [chrome_exe, "--headless=new", "--disable-gpu", "--virtual-time-budget=4500", "--dump-dom", url],
                timeout=22, stderr=subprocess.DEVNULL
            ).decode("utf-8", errors="ignore")
            if len(dom) > 1500:
                return dom
        except Exception:
            pass
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def _load_all_cached_abc():
    """Merges every synced or pasted match page + Acca cache from Turso (48h retention)."""
    conn = get_db_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cached_odds (
            cache_key TEXT PRIMARY KEY,
            updated_at TEXT,
            odds_json TEXT
        )
    """)
    rows = conn.execute("SELECT cache_key, updated_at, odds_json FROM cached_odds WHERE cache_key = 'abc_acca_latest' OR cache_key LIKE 'abc_match_%'").fetchall()
    conn.close()
    combined = {}
    for ckey, upd, ojson in rows:
        try:
            ts = datetime.datetime.fromisoformat(upd)
            if (datetime.datetime.utcnow() - ts).total_seconds() > 48 * 3600:
                continue
            data = json.loads(ojson)
            if ckey == "abc_acca_latest" and isinstance(data, dict):
                for fk, mdict in data.items():
                    if isinstance(mdict, dict):
                        combined.setdefault(fk, {}).update(mdict)
            elif ckey.startswith("abc_match_") and isinstance(data, dict):
                fk = data.get("_fixture")
                if fk:
                    combined.setdefault(fk, {}).update({k: v for k, v in data.items() if k != "_fixture"})
        except Exception:
            pass
    return combined

def fetch_abc_match_odds(home_team, away_team, f_date, force_refresh=False, pasted_html=""):
    d_compact = f_date.replace("-", "")
    ckey = f"abc_match_{_slugify(home_team)}_{_slugify(away_team)}_{d_compact}"
    fix_label = f"{home_team} v {away_team}"

    if pasted_html.strip():
        parsed = parse_abc_match_html(pasted_html, home_team, away_team)
        if parsed:
            to_save = dict(parsed)
            to_save["_fixture"] = fix_label
            _set_cached_json(ckey, to_save)
        return parsed, f"Imported {len(parsed)} live Paddy Power prices!"

    cached = _get_cached_json(ckey, max_age_hours=48)
    if not force_refresh:
        if cached is not None:
            clean_c = {k: v for k, v in cached.items() if k != "_fixture"}
            return clean_c, f"Loaded {len(clean_c)} cached Paddy Power prices for {home_team} vs {away_team}."
        return {}, ""

    h_slug, a_slug = _slugify(home_team), _slugify(away_team)
    short_map = {
        "manchester-city": "man-city", "manchester-utd": "man-utd", "paris-s-g": "psg",
        "club-brugge": "brugge", "sabah-fk": "sabah-masazir", "sporting-cp": "sporting",
        "slavia-prague": "slavia", "rb-leipzig": "leipzig", "bayern-munich": "bayern",
    }
    h_short, a_short = short_map.get(h_slug, h_slug), short_map.get(a_slug, a_slug)
    for hs, as_ in dict.fromkeys([(h_slug, a_slug), (h_short, a_short)]):
        url = f"{ABC_BASE}/football-fixtures/{hs}-v-{as_}-{d_compact}/bet-builder/"
        try:
            dom = _render_url_dom(url)
            parsed = parse_abc_match_html(dom, home_team, away_team)
            if parsed:
                to_save = dict(parsed)
                to_save["_fixture"] = fix_label
                _set_cached_json(ckey, to_save)
                return parsed, f"Synced {len(parsed)} live Paddy Power prices for {home_team} vs {away_team}!"
        except Exception:
            continue

    return {}, f"Could not auto-render {h_slug}-v-{a_slug} — select all on the match webpage (Ctrl+A, Ctrl+C) and paste above!"

def fetch_abc_acca_odds(slate_df, force_refresh=False, pasted_html=""):
    slate_pairs = set(zip(slate_df["home_team"], slate_df["away_team"]))
    existing = _load_all_cached_abc()

    if pasted_html.strip():
        parsed = parse_abc_acca_html(pasted_html, slate_pairs)
        for fk, mdict in parsed.items():
            existing.setdefault(fk, {}).update(mdict)
        _set_cached_json("abc_acca_latest", existing)
        return existing, f"Imported {sum(len(v) for v in parsed.values())} live prices ({sum(len(v) for v in existing.values())} total cached)!"

    if not force_refresh:
        if existing:
            return existing, f"Loaded {sum(len(v) for v in existing.values())} cached Paddy Power prices."
        return {}, ""

    unique_fix = slate_df.drop_duplicates(subset=["home_team", "away_team", "date"]).reset_index(drop=True)
    total_f = max(len(unique_fix), 1)
    prog = st.progress(0, text="Syncing each match's Bet Builder page...")
    synced_matches = 0

    for idx, r in unique_fix.iterrows():
        ht, at, fd = r["home_team"], r["away_team"], r["date"]
        prog.progress(int(((idx + 1) / total_f) * 100), text=f"Syncing {idx + 1}/{total_f}: {ht} v {at}...")
        m_odds, _ = fetch_abc_match_odds(ht, at, fd, force_refresh=True)
        if m_odds:
            existing.setdefault(f"{ht} v {at}", {}).update(m_odds)
            synced_matches += 1
    prog.empty()

    _set_cached_json("abc_acca_latest", existing)
    total_prices = sum(len(v) for v in existing.values())
    if total_prices > 0:
        return existing, f"Synced {total_prices} live Paddy Power prices across {synced_matches}/{len(unique_fix)} slate matches!"
    return existing, "Could not auto-sync match pages (use Ctrl+A, Ctrl+C paste backup below)."
def _est_fair_odds(poisson_pct):
    p = max(min(float(poisson_pct) / 100.0, 0.88), 0.12)
    return round(max((1.0 / p) * 0.94, 1.12), 2)

def attach_odds_to_feed(feed_df, odds_map):
    df = feed_df.copy()
    odds_list, is_live = [], []
    for _, r in df.iterrows():
        m_odds = odds_map.get(r["fixture"], {})
        live_o = m_odds.get(r["title"])
        if isinstance(live_o, (int, float)):
            odds_list.append(float(live_o))
            is_live.append(True)
        else:
            odds_list.append(_est_fair_odds(r["poisson"]))
            is_live.append(False)
    df["odds"] = pd.to_numeric(pd.Series(odds_list), errors="coerce").fillna(1.50)
    df["is_live"] = is_live
    df["bookmaker"] = ["Paddy Power" if lv else "Est. Fair" for lv in is_live]
    return df

def build_multi_match_builders(priced_df, market_mode="All"):
    df = priced_df.copy()
    if df["is_live"].any():
        df = df[df["is_live"]]
    if market_mode == "Results Only":
        df = df[df["category"] == "Result"]
    elif market_mode == "Goals Only":
        df = df[df["category"] == "Goals"]

    df = df[df["odds"] >= 1.12].sort_values(["hit_rate", "poisson"], ascending=[False, False])
    low_p = df.sort_values(["hit_rate", "odds"], ascending=[False, True]).groupby("fixture").head(1)
    high_p = df.sort_values(["odds", "hit_rate"], ascending=[False, False]).groupby("fixture").head(1)
    cands = pd.concat([low_p, high_p]).drop_duplicates(subset=["fixture", "title"]).to_dict("records")[:22]

    targets = [
        ("🛡️ Safe Builder (~2.00)", 2.0, 1.45, 2.85, 2, 7),
        ("⚖️ Balanced Builder (~4.00)", 4.0, 2.86, 6.20, 2, 8),
        ("🚀 High-Value Builder (~10.00)", 10.0, 6.21, 18.00, 3, 9),
    ]
    results = []
    for label, target, lo, hi, min_l, max_l in targets:
        best_combo, best_score = None, -1e9
        for k in range(min_l, min(max_l, len(cands)) + 1):
            for combo in itertools.combinations(cands, k):
                if len(set(c["fixture"] for c in combo)) < k:
                    continue
                tot_odds, comb_prob, avg_hr = 1.0, 1.0, 0.0
                for c in combo:
                    tot_odds *= float(c["odds"])
                    comb_prob *= (float(c["poisson"]) / 100.0)
                    avg_hr += float(c["hit_rate"])
                if not (lo <= tot_odds <= hi):
                    continue
                avg_hr /= k
                dist_pen = abs(tot_odds - target) / target
                score = (comb_prob * 100) + (avg_hr * 0.25) - (dist_pen * 15.0)
                if score > best_score:
                    best_score = score
                    best_combo = (combo, round(tot_odds, 2), round(comb_prob * 100, 1))
        results.append((label, target, best_combo))
    return results

def build_single_match_builder(probs_df, home_team, away_team, match_odds_dict, target_odds=3.5, player_props_df=None):
    base_items = []
    for _, r in probs_df.iterrows():
        base_items.append({
            "market": r["Market"], "stat": r["Stat"], "side": r["Side"],
            "poisson": float(r["Poisson %"]), "comb_hr": float(r["Comb_HR"])
        })
    if player_props_df is not None and not player_props_df.empty:
        for _, pr in player_props_df.iterrows():
            lbl = f"{pr['Player']} {pr['Market']}"
            base_items.append({
                "market": lbl, "stat": f"Player_{pr['Player']}", "side": pr["Squad"],
                "poisson": float(pr["Poisson %"]), "comb_hr": float(pr["Hit_Rate"])
            })

    cands = []
    matched = set()
    for it in base_items:
        live_o = match_odds_dict.get(it["market"])
        if isinstance(live_o, (int, float)) and 1.08 <= float(live_o) <= 6.50:
            cands.append({**it, "odds": float(live_o), "is_live": True})
            matched.add(it["market"])

    for m_lbl, live_o in match_odds_dict.items():
        if m_lbl not in matched and isinstance(live_o, (int, float)) and 1.10 <= float(live_o) <= 6.50:
            cands.append({
                "market": m_lbl, "stat": m_lbl.split()[0], "side": m_lbl,
                "poisson": 55.0, "comb_hr": 70.0, "odds": float(live_o), "is_live": True
            })

    cands = sorted(cands, key=lambda x: (x["comb_hr"], x["poisson"]), reverse=True)[:18]
    best_pick, best_score = None, -1e9
    for k in range(2, min(6, len(cands)) + 1):
        for combo in itertools.combinations(cands, k):
            if len(set((c["stat"], c["side"]) for c in combo)) < k:
                continue
            raw_odds, prob = 1.0, 1.0
            for c in combo:
                raw_odds *= c["odds"]
                prob *= (c["poisson"] / 100.0)
            adj_odds = round(raw_odds * (0.94 ** (k - 1)), 2)
            if abs(adj_odds - target_odds) > max(target_odds * 0.40, 0.65):
                continue
            dist_pen = abs(adj_odds - target_odds) / target_odds
            score = (prob * 100) - (dist_pen * 20.0)
            if score > best_score:
                best_score = score
                best_pick = (combo, adj_odds, round(prob * 100, 1))
    return best_pick
