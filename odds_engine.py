import datetime
import itertools
import json
import os
from zoneinfo import ZoneInfo
import pandas as pd
import requests
import streamlit as st
from database import get_db_connection, normalize_team_name

ODDS_API_BASE = "https://the-odds-api.com"

REQ_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

SPORT_KEYS = {
    "Premier League": "soccer_epl",
    "Champions League": "soccer_uefa_champs_league",
    "Europa League": "soccer_uefa_europa_league",
}

UK_BOOKMAKERS = {
    "Best UK Price (PP / Sky / Virgin)": ["paddypower", "skybet", "virginbet", "bet365", "williamhill", "coral", "ladbrokes"],
    "Paddy Power": ["paddypower"],
    "Sky Bet": ["skybet"],
    "Virgin Bet": ["virginbet"],
}

def _get_api_key():
    key = os.environ.get("ODDS_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("ODDS_API_KEY", "")
        except Exception:
            key = ""
    return str(key).strip().strip('"').strip("'")

def _get_cached_json(cache_key, max_age_hours=6):
    conn = get_db_connection()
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
    conn.execute(
        "INSERT OR REPLACE INTO cached_odds VALUES (?, ?, ?)",
        (cache_key, datetime.datetime.utcnow().isoformat(), json.dumps(payload))
    )
    conn.commit()
    conn.close()

def _resolve_active_sport_keys(api_key):
    cached = _get_cached_json("oddsapi_active_sports", max_age_hours=24)
    if cached is None:
        resp = requests.get(f"{ODDS_API_BASE}/sports", headers=REQ_HEADERS, params={"apiKey": api_key}, timeout=15)
        if resp.status_code == 200 and "json" in resp.headers.get("Content-Type", "").lower():
            cached = resp.json()
            _set_cached_json("oddsapi_active_sports", cached)
        else:
            return SPORT_KEYS
    resolved = dict(SPORT_KEYS)
    for sp in cached:
        title = sp.get("title", "").lower()
        key = sp.get("key", "")
        if "epl" in key or ("premier league" in title and "england" in sp.get("group", "").lower()):
            resolved["Premier League"] = key
        elif "champions league" in title and "uefa" in title:
            resolved["Champions League"] = key
        elif "europa league" in title and "uefa" in title:
            resolved["Europa League"] = key
    return resolved

def _pick_bookmaker_price(bookmakers_list, pref_keys, outcome_matcher):
    best_odd, best_bm = None, None
    for bm in bookmakers_list:
        bkey = bm.get("key", "")
        if bkey not in pref_keys:
            continue
        for mkt in bm.get("markets", []):
            for out in mkt.get("outcomes", []):
                if outcome_matcher(mkt["key"], out):
                    price = float(out["price"])
                    if best_odd is None or price > best_odd:
                        best_odd = price
                        best_bm = bm.get("title", bkey)
    if best_odd is None:
        for bm in bookmakers_list:
            for mkt in bm.get("markets", []):
                for out in mkt.get("outcomes", []):
                    if outcome_matcher(mkt["key"], out):
                        price = float(out["price"])
                        if best_odd is None or price > best_odd:
                            best_odd = price
                            best_bm = bm.get("title", bm.get("key", "UK"))
    return best_odd, best_bm
def fetch_slate_odds(slate_df, bookie_choice="Best UK Price (PP / Sky / Virgin)", force_refresh=False):
    api_key = _get_api_key()
    if not api_key:
        return {}, "Missing ODDS_API_KEY in Streamlit Secrets."

    pref_keys = UK_BOOKMAKERS.get(bookie_choice, UK_BOOKMAKERS["Best UK Price (PP / Sky / Virgin)"])
    active_keys = _resolve_active_sport_keys(api_key)
    comps_present = [c for c in slate_df["competition"].unique() if c in active_keys]
    if not comps_present:
        return {}, "No Premier League, Champions League, or Europa League fixtures in this slate."

    merged_events = {}
    credits_used = 0
    rem_credits = None

    for comp in comps_present:
        skey = active_keys[comp]
        ckey = f"oddsapi_bulk_{skey}"
        events = None if force_refresh else _get_cached_json(ckey, max_age_hours=6)

        if events is None:
            try:
                resp = requests.get(
                    f"{ODDS_API_BASE}/sports/{skey}/odds",
                    headers=REQ_HEADERS,
                    params={"apiKey": api_key, "regions": "uk", "markets": "h2h,totals", "oddsFormat": "decimal"},
                    timeout=20
                )
            except Exception as e:
                return {}, f"Network error contacting Odds API: {e}"

            ct = resp.headers.get("Content-Type", "")
            if resp.status_code != 200 or "json" not in ct.lower():
                return {}, f"URL: {resp.url.split('?')[0]} | Status: {resp.status_code} | Body: {resp.text[:100]}"

            events = resp.json()
            credits_used += 2
            rem_credits = resp.headers.get("x-requests-remaining")
            _set_cached_json(ckey, events)

            conn = get_db_connection()
            for ev in events:
                ht = normalize_team_name(ev.get("home_team", ""))
                at = normalize_team_name(ev.get("away_team", ""))
                utc_dt = datetime.datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00"))
                uk_dt = utc_dt.astimezone(ZoneInfo("Europe/London"))
                conn.execute(
                    "UPDATE fixtures SET date = ?, time = ? WHERE competition = ? AND home_team = ? AND away_team = ?",
                    (uk_dt.strftime("%Y-%m-%d"), uk_dt.strftime("%H:%M"), comp, ht, at)
                )
            conn.commit()
            conn.close()

        for ev in events:
            ht = normalize_team_name(ev.get("home_team", ""))
            at = normalize_team_name(ev.get("away_team", ""))
            bms = ev.get("bookmakers", [])
            parsed = {"_event_id": ev["id"], "_sport_key": skey}

            for team_lbl, raw_team in [(f"{ht} Win", ev.get("home_team")), (f"{at} Win", ev.get("away_team"))]:
                odd, bm_name = _pick_bookmaker_price(bms, pref_keys, lambda mk, o, rt=raw_team: mk == "h2h" and o.get("name") == rt)
                if odd:
                    parsed[team_lbl] = (odd, bm_name)

            for pt in [1.5, 2.5, 3.5]:
                odd, bm_name = _pick_bookmaker_price(bms, pref_keys, lambda mk, o, p=pt: mk == "totals" and o.get("name") == "Over" and float(o.get("point", 0)) == p)
                if odd:
                    parsed[f"Over {pt} Goals"] = (odd, bm_name)
                    parsed[f"Match Over {pt} Goals ({int(pt + 0.5)}+)"] = (odd, bm_name)

            merged_events[f"{ht} v {at}"] = parsed

    rem_txt = f" | {rem_credits} credits left" if rem_credits else ""
    msg = f"Fetched live UK odds (~{credits_used} credits used; cached 6h){rem_txt}." if credits_used > 0 else "Loaded cached UK odds (0 credits used)."
    return merged_events, msg

def fetch_single_match_props(comp, home_team, away_team, event_id, bookie_choice="Best UK Price (PP / Sky / Virgin)", force_refresh=False):
    api_key = _get_api_key()
    if not api_key or not event_id or comp not in SPORT_KEYS:
        return {}, "No event ID found for this match."

    active_keys = _resolve_active_sport_keys(api_key)
    skey = active_keys.get(comp, SPORT_KEYS[comp])
    pref_keys = UK_BOOKMAKERS.get(bookie_choice, UK_BOOKMAKERS["Best UK Price (PP / Sky / Virgin)"])
    ckey = f"oddsapi_ev_{event_id}"
    ev_data = None if force_refresh else _get_cached_json(ckey, max_age_hours=6)
    credits_used = 0

    if ev_data is None:
        resp = requests.get(
            f"{ODDS_API_BASE}/sports/{skey}/events/{event_id}/odds",
            headers=REQ_HEADERS,
            params={"apiKey": api_key, "regions": "uk", "markets": "btts,team_totals", "oddsFormat": "decimal"},
            timeout=20
        )
        ct = resp.headers.get("Content-Type", "")
        if resp.status_code != 200 or "json" not in ct.lower():
            return {}, f"Event props unavailable ({resp.status_code})."
        ev_data = resp.json()
        credits_used = 2
        _set_cached_json(ckey, ev_data)

    bms = ev_data.get("bookmakers", [])
    raw_h, raw_a = ev_data.get("home_team", home_team), ev_data.get("away_team", away_team)
    props = {}

    odd_btts, bm_btts = _pick_bookmaker_price(bms, pref_keys, lambda mk, o: mk == "btts" and o.get("name") == "Yes")
    if odd_btts:
        props["Both Teams To Score (Yes)"] = (odd_btts, bm_btts)

    for side_prefix, raw_t, clean_t in [("Home", raw_h, home_team), ("Away", raw_a, away_team)]:
        for pt in [0.5, 1.5, 2.5]:
            odd_t, bm_t = _pick_bookmaker_price(
                bms, pref_keys,
                lambda mk, o, rt=raw_t, p=pt: mk == "team_totals" and o.get("description") == rt and o.get("name") == "Over" and float(o.get("point", 0)) == p
            )
            if odd_t:
                props[f"{side_prefix} {int(pt + 0.5)}+ Goals ({clean_t})"] = (odd_t, bm_t)

    msg = f"Loaded match props (~{credits_used} credits used)." if credits_used > 0 else "Loaded cached props (0 credits)."
    return props, msg
def _est_fair_odds(poisson_pct):
    p = max(min(float(poisson_pct) / 100.0, 0.88), 0.12)
    return round(max((1.0 / p) * 0.94, 1.12), 2)

def attach_odds_to_feed(feed_df, odds_map):
    df = feed_df.copy()
    odds_list, bm_list, is_live = [], [], []
    for _, r in df.iterrows():
        m_odds = odds_map.get(r["fixture"], {})
        live_pair = m_odds.get(r["title"])
        if live_pair:
            odds_list.append(live_pair[0])
            bm_list.append(live_pair[1])
            is_live.append(True)
        else:
            odds_list.append(_est_fair_odds(r["poisson"]))
            bm_list.append("Est. Fair")
            is_live.append(False)
    df["odds"] = odds_list
    df["bookmaker"] = bm_list
    df["is_live"] = is_live
    df["value_score"] = (df["poisson"] / 100.0) * df["odds"]
    return df

def build_multi_match_builders(priced_df, market_mode="All"):
    df = priced_df.copy()
    if market_mode == "Results Only":
        df = df[df["category"] == "Result"]
    elif market_mode == "Goals Only":
        df = df[df["category"] == "Goals"]

    df = df.sort_values(["is_live", "hit_rate", "poisson"], ascending=[False, False, False])
    safe_pool = df[df["odds"] <= 1.75].groupby("fixture").head(1)
    bold_pool = df[(df["odds"] > 1.75) & (df["odds"] <= 3.40)].groupby("fixture").head(1)
    candidates = pd.concat([safe_pool, bold_pool]).drop_duplicates(subset=["fixture", "title"]).to_dict("records")

    targets = [
        ("🛡️ Safe Builder (~2.00)", 2.0, 1.70, 2.55, 2, 4),
        ("⚖️ Balanced Builder (~4.00)", 4.0, 3.20, 5.20, 2, 5),
        ("🚀 High-Value Builder (~10.00)", 10.0, 7.80, 13.50, 3, 6),
    ]
    results = []
    for label, target, lo, hi, min_l, max_l in targets:
        best_combo, best_score = None, -1e9
        pool = candidates[:18]
        for k in range(min_l, min(max_l, len(pool)) + 1):
            for combo in itertools.combinations(pool, k):
                if len(set(c["fixture"] for c in combo)) < k:
                    continue
                tot_odds, comb_prob, avg_hr = 1.0, 1.0, 0.0
                for c in combo:
                    tot_odds *= c["odds"]
                    comb_prob *= (c["poisson"] / 100.0)
                    avg_hr += c["hit_rate"]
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

def build_single_match_builder(probs_df, home_team, away_team, match_odds_dict, target_odds=3.5):
    rows = []
    for _, r in probs_df.iterrows():
        if r["Comb_HR"] < 50 and r["Poisson %"] < 45:
            continue
        live_pair = match_odds_dict.get(r["Market"])
        odd = live_pair[0] if live_pair else _est_fair_odds(r["Poisson %"])
        bm = live_pair[1] if live_pair else "Est. Fair"
        if 1.15 <= odd <= 4.50:
            rows.append({
                "market": r["Market"], "stat": r["Stat"], "side": r["Side"],
                "poisson": float(r["Poisson %"]), "comb_hr": float(r["Comb_HR"]),
                "odds": odd, "bookmaker": bm, "is_live": bool(live_pair)
            })
    rows = sorted(rows, key=lambda x: (x["is_live"], x["comb_hr"], x["poisson"]), reverse=True)[:14]

    best_pick, best_score = None, -1e9
    for k in range(2, min(5, len(rows)) + 1):
        for combo in itertools.combinations(rows, k):
            if len(set((c["stat"], c["side"]) for c in combo)) < k:
                continue
            raw_odds, prob = 1.0, 1.0
            for c in combo:
                raw_odds *= c["odds"]
                prob *= (c["poisson"] / 100.0)
            adj_odds = round(raw_odds * (0.94 ** (k - 1)), 2)
            if abs(adj_odds - target_odds) > target_odds * 0.35:
                continue
            dist_pen = abs(adj_odds - target_odds) / target_odds
            score = (prob * 100) - (dist_pen * 20.0)
            if score > best_score:
                best_score = score
                best_pick = (combo, adj_odds, round(prob * 100, 1))
    return best_pick
