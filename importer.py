import re
import sqlite3

from bs4 import BeautifulSoup, Comment
from database import get_db_connection, normalize_team_name, init_db


def extract_match_id(text):
    match = re.search(r"/matches/([a-zA-Z0-9]{8})/", text)
    return match.group(1) if match else None

def parse_fbref_html(html_content, competition, manual_id=None):
    match_id = manual_id or extract_match_id(html_content)
    if not match_id:
        raise ValueError("Could not find FBref Match ID. Copy full page source (Ctrl+U, Ctrl+A, Ctrl+C).")

    soup = BeautifulSoup(html_content, "lxml")
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if "<table" in comment:
            comment.replace_with(BeautifulSoup(comment, "lxml"))

    scorebox = soup.find("div", class_="scorebox")
    if not scorebox:
        raise ValueError("Could not find match scorebox.")

    team_links = scorebox.select("strong a")
    scores = scorebox.select("div.score")
    raw_home, raw_away = team_links[0].text.strip(), team_links[1].text.strip()
    home_team, away_team = normalize_team_name(raw_home), normalize_team_name(raw_away)
    home_goals, away_goals = int(scores[0].text.strip()), int(scores[1].text.strip())

    date_span = scorebox.find("span", class_="venuetime")
    match_date = date_span["data-venue-date"] if date_span and date_span.has_attr("data-venue-date") else "Unknown"

    referee = "Unknown"
    full_text = soup.get_text("\n", strip=True).replace("\xa0", " ")
    ref_match = re.search(r"(?:Officials:\s*)?([A-Za-zÀ-ÿ\s\-\.\']+?)\s*\(Referee\)", full_text)
    if ref_match:
        referee = ref_match.group(1).strip().split("\n")[-1].strip()

    h_form, a_form = "4-3-3", "4-3-3"
    hf_m = re.search(r"(?:" + re.escape(raw_home) + "|" + re.escape(home_team) + r")\s*\((\d-\d(?:-\d){1,2})\)", full_text)
    af_m = re.search(r"(?:" + re.escape(raw_away) + "|" + re.escape(away_team) + r")\s*\((\d-\d(?:-\d){1,2})\)", full_text)
    if hf_m:
        h_form = hf_m.group(1)
    if af_m:
        a_form = af_m.group(1)

    stats = {k: 0 for k in ["home_shots", "away_shots", "home_sot", "away_sot", "home_fouls", "away_fouls", "home_corners", "away_corners", "home_offsides", "away_offsides", "home_yellow", "away_yellow", "home_red", "away_red"]}

    team_stats_div = soup.find("div", id="team_stats")
    if team_stats_div:
        rows = team_stats_div.find_all("tr")
        for i, row in enumerate(rows):
            th = row.find("th")
            if th and "Shots on Target" in th.text and i + 1 < len(rows):
                tds = rows[i + 1].find_all("td")
                if len(tds) == 2:
                    hm = re.search(r"(\d+)\s+of\s+(\d+)", tds[0].get_text())
                    am = re.search(r"(\d+)\s+of\s+(\d+)", tds[1].get_text())
                    if hm:
                        stats["home_sot"], stats["home_shots"] = int(hm.group(1)), int(hm.group(2))
                    if am:
                        stats["away_sot"], stats["away_shots"] = int(am.group(1)), int(am.group(2))

    extra_div = soup.find("div", id="team_stats_extra")
    if extra_div:
        for block in extra_div.find_all("div", recursive=False):
            divs = [d.get_text(strip=True) for d in block.find_all("div") if not d.find("div")]
            for idx in range(0, len(divs) - 2, 3):
                v1, lbl, v2 = divs[idx], divs[idx + 1].lower(), divs[idx + 2]
                if v1.isdigit() and v2.isdigit():
                    if "fouls" in lbl:
                        stats["home_fouls"], stats["away_fouls"] = int(v1), int(v2)
                    elif "corners" in lbl:
                        stats["home_corners"], stats["away_corners"] = int(v1), int(v2)
                    elif "offsides" in lbl:
                        stats["home_offsides"], stats["away_offsides"] = int(v1), int(v2)
    def get_int(tr, names):
        for n in ([names] if isinstance(names, str) else names):
            c = tr.find(["td", "th"], {"data-stat": n})
            if c and c.get_text(strip=True).isdigit():
                return int(c.get_text(strip=True))
        return 0

    def get_str(tr, name, default=""):
        c = tr.find(["td", "th"], {"data-stat": name})
        return c.get_text(strip=True) if c else default

    player_records = {}
    sum_tables = soup.find_all("table", id=re.compile(r"^stats_.*_summary$"))
    for idx, sum_table in enumerate(sum_tables[:2]):
        is_home = (idx == 0)
        squad, opponent, venue = (home_team, away_team, "Home") if is_home else (away_team, home_team, "Away")
        if sum_table.find("tbody"):
            for tr in sum_table.find("tbody").find_all("tr"):
                if "thead" in tr.get("class", []) or "spacer" in tr.get("class", []):
                    continue
                p_cell = tr.find("th", {"data-stat": "player"})
                if not p_cell:
                    continue
                pname = p_cell.get_text(strip=True)
                mins = get_int(tr, "minutes")
                if not pname or mins == 0:
                    continue

                cy, cr = get_int(tr, "cards_yellow"), get_int(tr, "cards_red")
                if is_home:
                    stats["home_yellow"] += cy
                    stats["home_red"] += cr
                else:
                    stats["away_yellow"] += cy
                    stats["away_red"] += cr

                player_records[(pname, squad)] = {
                    "match_id": match_id, "date": match_date, "competition": competition,
                    "referee": referee, "player": pname, "squad": squad, "opponent": opponent,
                    "venue": venue, "position": get_str(tr, "position", "MF"),
                    "shirt_num": get_str(tr, "shirtnumber", ""),
                    "minutes": mins, "goals": get_int(tr, "goals"), "assists": get_int(tr, "assists"),
                    "shots": get_int(tr, "shots"), "sot": get_int(tr, "shots_on_target"),
                    "fouls_committed": get_int(tr, ["fouls", "fouls_committed"]),
                    "fouls_won": get_int(tr, ["fouled", "fouls_drawn"]),
                    "cards": cy + cr
                }

    if not player_records:
        for idx, lineup_div in enumerate(soup.find_all("div", class_="lineup")[:2]):
            squad = home_team if idx == 0 else away_team
            opponent = away_team if idx == 0 else home_team
            venue = "Home" if idx == 0 else "Away"
            for tr in lineup_div.find_all("tr")[:11]:
                tds = tr.find_all("td")
                if len(tds) >= 2:
                    num = tds[0].get_text(strip=True)
                    pname = tds[1].get_text(strip=True)
                    if pname:
                        player_records[(pname, squad)] = {
                            "match_id": match_id, "date": match_date, "competition": competition,
                            "referee": referee, "player": pname, "squad": squad, "opponent": opponent,
                            "venue": venue, "position": "MF", "shirt_num": num,
                            "minutes": 90, "goals": 0, "assists": 0, "shots": 0, "sot": 0,
                            "fouls_committed": 0, "fouls_won": 0, "cards": 0
                        }

    init_db()
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO team_matches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        match_id, match_date, competition, referee, home_team, away_team,
        home_goals, away_goals, stats["home_shots"], stats["away_shots"],
        stats["home_sot"], stats["away_sot"], stats["home_fouls"], stats["away_fouls"],
        stats["home_corners"], stats["away_corners"], stats["home_yellow"], stats["away_yellow"],
        stats["home_red"], stats["away_red"],
        stats["home_yellow"] + stats["home_red"], stats["away_yellow"] + stats["away_red"],
        stats["home_offsides"], stats["away_offsides"], h_form, a_form
    ))
    for p in player_records.values():
        c.execute("""
            INSERT OR REPLACE INTO player_matches (
                match_id, date, competition, referee, player, squad, opponent, venue,
                position, shirt_num, minutes, goals, assists, shots, sot, fouls_committed, fouls_won, cards
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            p["match_id"], p["date"], p["competition"], p["referee"], p["player"],
            p["squad"], p["opponent"], p["venue"], p["position"], p["shirt_num"],
            p["minutes"], p["goals"], p["assists"], p["shots"], p["sot"],
            p["fouls_committed"], p["fouls_won"], p["cards"]
        ))
    conn.commit()
    conn.close()
    return f"Imported: {home_team} {home_goals}-{away_goals} {away_team} ({competition}) | Ref: {referee}"

LOWER_GOAL_ONLY_LEAGUES = {"Championship", "League One", "League Two", "National League"}

def parse_fbref_fixtures_html(html_text, competition):
    soup = BeautifulSoup(html_text, "html.parser")
    conn = get_db_connection()
    c = conn.cursor()
    fix_count = 0
    res_count = 0

    for tr in soup.select("table.stats_table tbody tr"):
        if "thead" in tr.get("class", []) or "spacer" in tr.get("class", []):
            continue
        dt_cell = tr.find(["td", "th"], {"data-stat": "date"})
        tm_cell = tr.find("td", {"data-stat": "start_time"})
        hm_cell = tr.find("td", {"data-stat": "home_team"})
        aw_cell = tr.find("td", {"data-stat": "away_team"})
        sc_cell = tr.find("td", {"data-stat": "score"})
        ref_cell = tr.find("td", {"data-stat": "referee"})

        if not dt_cell or not hm_cell or not aw_cell:
            continue

        d_str = dt_cell.get_text(strip=True)
        ht = normalize_team_name(hm_cell.get_text(strip=True))
        at = normalize_team_name(aw_cell.get_text(strip=True))
        if not d_str or not ht or not at:
            continue

        t_str = tm_cell.get_text(strip=True)[:5] if tm_cell and tm_cell.get_text(strip=True) else "15:00"
        raw_score = sc_cell.get_text(strip=True) if sc_cell else ""
        ref_str = ref_cell.get_text(strip=True) if ref_cell and ref_cell.get_text(strip=True) else "Unknown"

        # Check if this row is a completed result (e.g. "2–1" or "0-0")
        m_sc = re.match(r"^(\d+)\s*[–-]\s*(\d+)$", raw_score)
        if m_sc:
            hg, ag = int(m_sc.group(1)), int(m_sc.group(2))
            mid = f"{d_str}_{ht}_{at}"
            c.execute("""
                INSERT OR REPLACE INTO team_matches (
                    match_id, date, competition, referee, home_team, away_team,
                    home_goals, away_goals, home_shots, away_shots, home_sot, away_sot,
                    home_fouls, away_fouls, home_corners, away_corners,
                    home_yellow, away_yellow, home_red, away_red, home_offsides, away_offsides
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
            """, (mid, d_str, competition, ref_str, ht, at, hg, ag))
            res_count += 1
        else:
            fkey = f"{d_str}_{competition}_{ht}_{at}"
            c.execute(
                "INSERT OR REPLACE INTO fixtures (fixture_key, date, time, competition, home_team, away_team, referee) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (fkey, d_str, t_str, competition, ht, at, ref_str)
            )
            fix_count += 1

    conn.commit()
    conn.close()
    return f"Imported {fix_count} upcoming fixtures and {res_count} completed match results/goals for {competition}!"

