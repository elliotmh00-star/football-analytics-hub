import numpy as np
import pandas as pd
from scipy.stats import poisson

FORMATION_SLOTS = {
    "4-2-3-1": ["GK", "LB", "LCB", "RCB", "RB", "LDM", "RDM", "LW", "CAM", "RW", "ST"],
    "4-3-3":   ["GK", "LB", "LCB", "RCB", "RB", "LCM", "CDM", "RCM", "LW", "ST", "RW"],
    "4-1-4-1": ["GK", "LB", "LCB", "RCB", "RB", "CDM", "LM", "LCM", "RCM", "RM", "ST"],
    "4-4-2":   ["GK", "LB", "LCB", "RCB", "RB", "LM", "LCM", "RCM", "RM", "LS", "RS"],
    "3-5-2":   ["GK", "LCB", "CB", "RCB", "LWB", "LCM", "CDM", "RCM", "RWB", "LS", "RS"],
    "3-4-2-1": ["GK", "LCB", "CB", "RCB", "LWB", "LCM", "RCM", "RWB", "LAM", "RAM", "ST"],
    "3-4-3":   ["GK", "LCB", "CB", "RCB", "LWB", "LCM", "RCM", "RWB", "LW", "ST", "RW"],
    "5-3-2":   ["GK", "LWB", "LCB", "CB", "RCB", "RWB", "LCM", "CM", "RCM", "LS", "RS"],
    "5-4-1":   ["GK", "LWB", "LCB", "CB", "RCB", "RWB", "LM", "LCM", "RCM", "RM", "ST"],
}
FORMATIONS = list(FORMATION_SLOTS.keys())

TEAM_COLORS = {
    "Arsenal": "#DC2626", "Aston Villa": "#7C2D12", "Bournemouth": "#B91C1C",
    "Brentford": "#DC2626", "Brighton": "#0284C7", "Burnley": "#7C2D12",
    "Chelsea": "#1D4ED8", "Coventry": "#0284C7", "Crystal Palace": "#1D4ED8",
    "Everton": "#1E40AF", "Fulham": "#1E293B", "Ipswich": "#1D4ED8",
    "Leeds": "#1E293B", "Leicester": "#1D4ED8", "Liverpool": "#B91C1C",
    "Luton": "#EA580C", "Manchester City": "#0EA5E9", "Manchester Utd": "#B91C1C",
    "Newcastle Utd": "#111827", "Nottingham Forest": "#DC2626",
    "Sheffield Utd": "#DC2626", "Southampton": "#DC2626", "Sunderland": "#DC2626",
    "Tottenham": "#1E293B", "West Ham": "#7C2D12", "Wolves": "#D97706",
    "Real Madrid": "#1E293B", "Barcelona": "#1D4ED8", "Atletico Madrid": "#DC2626",
    "Bayern Munich": "#DC2626", "Dortmund": "#D97706", "Leverkusen": "#B91C1C",
    "Paris S-G": "#1E3A8A", "Inter": "#1D4ED8", "Milan": "#B91C1C", "Juventus": "#111827"
}

def get_team_color(team_name, fallback="#1e293b"):
    return TEAM_COLORS.get(team_name, fallback)

def make_dots(bool_list, size=11, gap=3, pad_to=0):
    out = f"<span style='display:inline-flex;align-items:center;justify-content:center;gap:{gap}px;'>"
    n = len(bool_list)
    for idx, b in enumerate(bool_list):
        color = "#16a34a" if b else "#dc2626"
        is_latest = (idx == n - 1)
        bar = f"<span style='display:block;width:{size}px;height:2.5px;border-radius:2px;background:{color};margin-top:2px;'></span>" if is_latest else "<span style='display:block;height:2.5px;margin-top:2px;'></span>"
        out += f"<span style='display:inline-flex;flex-direction:column;align-items:center;'><span style='display:inline-block;width:{size}px;height:{size}px;border-radius:50%;background:{color};'></span>{bar}</span>"
    for _ in range(max(0, pad_to - n)):
        out += f"<span style='display:inline-flex;flex-direction:column;align-items:center;'><span style='display:inline-block;width:{size}px;height:{size}px;border-radius:50%;border:1px solid #9ca3af;'></span><span style='display:block;height:2.5px;margin-top:2px;'></span></span>"
    out += "</span>"
    return out

def get_most_used_formation(df, team):
    forms = []
    if "home_formation" in df.columns:
        forms.extend(df[df["home_team"] == team]["home_formation"].dropna().tolist())
    if "away_formation" in df.columns:
        forms.extend(df[df["away_team"] == team]["away_formation"].dropna().tolist())
    forms = [f for f in forms if f in FORMATIONS]
    return pd.Series(forms).mode().iloc[0] if forms else "4-2-3-1"

def _slot_tags(slot):
    if slot == "GK":
        return ["GK"], "GK"
    if slot in ["LB", "LWB"]:
        return ["LB", "WB", "DF"], "DEF"
    if slot in ["RB", "RWB"]:
        return ["RB", "WB", "DF"], "DEF"
    if slot in ["LCB", "CB", "RCB"]:
        return ["CB", "DF"], "DEF"
    if slot in ["LDM", "CDM", "RDM"]:
        return ["DM", "CM", "MF"], "MID"
    if slot in ["LCM", "CM", "RCM"]:
        return ["CM", "DM", "AM", "MF"], "MID"
    if slot in ["LAM", "CAM", "RAM"]:
        return ["AM", "CM", "FW", "MF"], "MID"
    if slot in ["LM", "LW"]:
        return ["LW", "LM", "AM", "FW", "MF"], "FWD"
    if slot in ["RM", "RW"]:
        return ["RW", "RM", "AM", "FW", "MF"], "FWD"
    return ["FW", "ST", "CF", "AM"], "FWD"

def _broad_role(pos_str):
    p = str(pos_str).upper()
    if "GK" in p:
        return "GK"
    if any(x in p for x in ["DF", "CB", "LB", "RB", "WB"]):
        return "DEF"
    if any(x in p for x in ["FW", "ST", "LW", "RW", "CF"]):
        return "FWD"
    return "MID"

def get_default_xi_slots(p_df, squad, formation="4-2-3-1"):
    slots = FORMATION_SLOTS.get(formation, FORMATION_SLOTS["4-2-3-1"])
    sub = p_df[p_df["squad"] == squad].copy()
    if sub.empty:
        return []
    if "position" not in sub.columns:
        sub["position"] = "MF"
    agg = sub.groupby("player").agg(
        tot_mins=("minutes", "sum"),
        pos=("position", lambda s: s.mode().iloc[0].upper() if not s.mode().empty else "MF")
    ).reset_index().sort_values("tot_mins", ascending=False)
    agg["role"] = agg["pos"].apply(_broad_role)

    chosen = [None] * len(slots)
    used = set()
    for i, sl in enumerate(slots):
        tags, _ = _slot_tags(sl)
        for tag in tags:
            cand = agg[(~agg["player"].isin(used)) & (agg["pos"].str.contains(tag, na=False))]
            if not cand.empty:
                p = cand.iloc[0]["player"]
                chosen[i] = p
                used.add(p)
                break
    for i, sl in enumerate(slots):
        if chosen[i] is None:
            _, brole = _slot_tags(sl)
            cand = agg[(~agg["player"].isin(used)) & (agg["role"] == brole)]
            if not cand.empty:
                p = cand.iloc[0]["player"]
                chosen[i] = p
                used.add(p)
    for i in range(len(slots)):
        if chosen[i] is None:
            cand = agg[~agg["player"].isin(used)]
            if not cand.empty:
                p = cand.iloc[0]["player"]
                chosen[i] = p
                used.add(p)
    return [p for p in chosen if p is not None]

def get_pitch_players_data(p_df, squad, ordered_xi):
    sub = p_df[p_df["squad"] == squad].copy()
    if "shirt_num" not in sub.columns:
        sub["shirt_num"] = ""
    out = []
    for name in ordered_xi[:11]:
        psub = sub[sub["player"] == name]
        num = psub["shirt_num"].dropna().iloc[-1] if (not psub.empty and not psub["shirt_num"].dropna().empty) else ""
        out.append({"name": name, "last": name.split()[-1] if name else "", "num": num})
    return outdef get_team_summary_stats(df, team):
    games = []
    for _, r in df.iterrows():
        if r["home_team"] == team:
            games.append({"gf": r["home_goals"], "ga": r["away_goals"], "shf": r["home_shots"], "sha": r["away_shots"], "cf": r["home_corners"], "ca": r["away_corners"], "ff": r["home_fouls"], "fa": r["away_fouls"], "sotf": r["home_sot"], "sota": r["away_sot"], "crdf": r["home_total_cards"], "crda": r["away_total_cards"], "offf": r["home_offsides"], "offa": r["away_offsides"], "res": "W" if r["home_goals"] > r["away_goals"] else ("D" if r["home_goals"] == r["away_goals"] else "L")})
        elif r["away_team"] == team:
            games.append({"gf": r["away_goals"], "ga": r["home_goals"], "shf": r["away_shots"], "sha": r["home_shots"], "cf": r["away_corners"], "ca": r["home_corners"], "ff": r["away_fouls"], "fa": r["home_fouls"], "sotf": r["away_sot"], "sota": r["home_sot"], "crdf": r["away_total_cards"], "crda": r["home_total_cards"], "offf": r["away_offsides"], "offa": r["home_offsides"], "res": "W" if r["away_goals"] > r["home_goals"] else ("D" if r["away_goals"] == r["home_goals"] else "L")})
    gdf = pd.DataFrame(games)
    if gdf.empty:
        return None
    l5 = gdf.tail(5)
    res_list = l5["res"].tolist()
    fdots_inner = ""
    for idx, x in enumerate(res_list):
        c_res = "#16a34a" if x == "W" else ("#9ca3af" if x == "D" else "#dc2626")
        bar = f"<span style='display:block;width:11px;height:2.5px;border-radius:2px;background:{c_res};margin-top:2px;'></span>" if idx == len(res_list) - 1 else "<span style='display:block;height:2.5px;margin-top:2px;'></span>"
        fdots_inner += f"<span style='display:inline-flex;flex-direction:column;align-items:center;'><span style='display:inline-block;width:11px;height:11px;border-radius:50%;background:{c_res};'></span>{bar}</span>"
    fdots = f"<span style='display:inline-flex;align-items:center;justify-content:center;gap:3px;'>{fdots_inner}</span>"
    return {
        "n": len(gdf), "form_dots": fdots,
        "btts_dots": make_dots(((l5["gf"] > 0) & (l5["ga"] > 0)).tolist(), 11, 3),
        "o25_dots": make_dots(((l5["gf"] + l5["ga"]) >= 3).tolist(), 11, 3),
        "o15_dots": make_dots(((l5["gf"] + l5["ga"]) >= 2).tolist(), 11, 3),
        "gf": gdf["gf"].mean(), "ga": gdf["ga"].mean(), "gm": (gdf["gf"] + gdf["ga"]).mean(),
        "shf": gdf["shf"].mean(), "sha": gdf["sha"].mean(), "shm": (gdf["shf"] + gdf["sha"]).mean(),
        "cf": gdf["cf"].mean(), "ca": gdf["ca"].mean(), "cm": (gdf["cf"] + gdf["ca"]).mean(),
        "ff": gdf["ff"].mean(), "fa": gdf["fa"].mean(), "fm": (gdf["ff"] + gdf["fa"]).mean(),
        "sotf": gdf["sotf"].mean(), "sota": gdf["sota"].mean(), "sotm": (gdf["sotf"] + gdf["sota"]).mean(),
        "crdf": gdf["crdf"].mean(), "crda": gdf["crda"].mean(), "crdm": (gdf["crdf"] + gdf["crda"]).mean(),
        "offf": gdf["offf"].mean(), "offa": gdf["offa"].mean(), "offm": (gdf["offf"] + gdf["offa"]).mean(),
    }

def get_referee_card_data(df, ref_name):
    ref_df = df[df["referee"].str.lower() == ref_name.lower()].copy()
    if ref_df.empty:
        return {"games": 0, "yellow": 0.0, "red": 0.0, "fouls": 0.0, "dots": "No prior games"}
    tot_c = ref_df["home_total_cards"] + ref_df["away_total_cards"]
    return {"games": len(ref_df), "yellow": (ref_df["home_yellow"] + ref_df["away_yellow"]).mean(), "red": (ref_df["home_red"] + ref_df["away_red"]).mean(), "fouls": (ref_df["home_fouls"] + ref_df["away_fouls"]).mean(), "dots": make_dots((tot_c.tail(5) >= 4).tolist(), 11, 3)}

def get_player_prop_rows(p_df, squad, selected_players):
    sub = p_df[p_df["squad"] == squad].copy()
    if selected_players:
        sub = sub[sub["player"].isin(selected_players)]
    for col in ["goals", "assists", "cards"]:
        if col not in sub.columns:
            sub[col] = 0
    rows = []
    for pname, grp in sub.groupby("player"):
        l5 = grp.sort_values("date").tail(5)
        tot_mins = max(grp["minutes"].sum(), 1)
        ga_90 = ((grp["goals"].sum() + grp["assists"].sum()) / tot_mins) * 90.0
        rows.append({
            "player": pname, "mins": int(grp["minutes"].mean()),
            "fls_avg": grp["fouls_committed"].mean(),
            "fls_1_dots": make_dots([v >= 1 for v in l5["fouls_committed"]], 11, 3, 5),
            "fls_2_dots": make_dots([v >= 2 for v in l5["fouls_committed"]], 11, 3, 5),
            "fld_avg": grp["fouls_won"].mean(),
            "fld_1_dots": make_dots([v >= 1 for v in l5["fouls_won"]], 11, 3, 5),
            "fld_2_dots": make_dots([v >= 2 for v in l5["fouls_won"]], 11, 3, 5),
            "sot_avg": grp["sot"].mean(),
            "sot_1_dots": make_dots([v >= 1 for v in l5["sot"]], 11, 3, 5),
            "sh_avg": grp["shots"].mean(),
            "sh_1_dots": make_dots([v >= 1 for v in l5["shots"]], 11, 3, 5),
            "sh_2_dots": make_dots([v >= 2 for v in l5["shots"]], 11, 3, 5),
            "gls_tot": int(grp["goals"].sum()), "ast_tot": int(grp["assists"].sum()),
            "ga_90": ga_90,
            "ga_1_dots": make_dots([(g + a) >= 1 for g, a in zip(l5["goals"], l5["assists"])], 11, 3, 5),
        })
    return rows

def calculate_match_poisson(df, home_team, away_team, ref_name=None):
    if len(df) < 2:
        return None

    def w_mean(series):
        if series.empty:
            return np.nan
        n = len(series)
        weights = np.array([2.0 if i >= n - 5 else 1.0 for i in range(n)])
        return float(np.average(series.values, weights=weights))

    def proj(hc, ac):
        ah, aa = max(df[hc].mean(), 0.1), max(df[ac].mean(), 0.1)
        avg_g = (ah + aa) / 2.0

        h_all = df[(df["home_team"] == home_team) | (df["away_team"] == home_team)]
        h_for_all = w_mean(pd.Series([r[hc] if r["home_team"] == home_team else r[ac] for _, r in h_all.iterrows()]))
        h_ag_all = w_mean(pd.Series([r[ac] if r["home_team"] == home_team else r[hc] for _, r in h_all.iterrows()]))
        hh = df[df["home_team"] == home_team]
        hatt_v = (w_mean(hh[hc]) / ah) if not hh.empty else 1.0
        hdef_v = (w_mean(hh[ac]) / aa) if not hh.empty else 1.0
        hatt = 0.7 * (h_for_all / avg_g if not pd.isna(h_for_all) else 1.0) + 0.3 * (1.0 if pd.isna(hatt_v) else hatt_v)
        hdef = 0.7 * (h_ag_all / avg_g if not pd.isna(h_ag_all) else 1.0) + 0.3 * (1.0 if pd.isna(hdef_v) else hdef_v)

        a_all = df[(df["home_team"] == away_team) | (df["away_team"] == away_team)]
        a_for_all = w_mean(pd.Series([r[hc] if r["home_team"] == away_team else r[ac] for _, r in a_all.iterrows()]))
        a_ag_all = w_mean(pd.Series([r[ac] if r["home_team"] == away_team else r[hc] for _, r in a_all.iterrows()]))
        aw = df[df["away_team"] == away_team]
        aatt_v = (w_mean(aw[ac]) / aa) if not aw.empty else 1.0
        adef_v = (w_mean(aw[hc]) / ah) if not aw.empty else 1.0
        aatt = 0.7 * (a_for_all / avg_g if not pd.isna(a_for_all) else 1.0) + 0.3 * (1.0 if pd.isna(aatt_v) else aatt_v)
        adef = 0.7 * (a_ag_all / avg_g if not pd.isna(a_ag_all) else 1.0) + 0.3 * (1.0 if pd.isna(adef_v) else adef_v)

        return max(hatt * adef * ah, 0.15), max(aatt * hdef * aa, 0.15)

    hg, ag = proj("home_goals", "away_goals")
    hs, as_ = proj("home_shots", "away_shots")
    hsot, asot = proj("home_sot", "away_sot")
    hc, ac = proj("home_corners", "away_corners")
    hf, af = proj("home_fouls", "away_fouls")
    hcrd, acrd = proj("home_total_cards", "away_total_cards")
    hoff, aoff = proj("home_offsides", "away_offsides")

    if ref_name and ref_name not in ["TBA", "Unknown"]:
        rg = df[df["referee"].str.lower() == ref_name.lower()]
        if not rg.empty:
            lg_avg = (df["home_total_cards"] + df["away_total_cards"]).mean()
            if lg_avg > 0:
                mult = (rg["home_total_cards"] + rg["away_total_cards"]).mean() / lg_avg
                hcrd *= mult
                acrd *= mult

    mat = np.outer([poisson.pmf(i, hg) for i in range(8)], [poisson.pmf(i, ag) for i in range(8)])
    hw, dr, awin = float(np.sum(np.tril(mat, -1))), float(np.sum(np.diag(mat))), float(np.sum(np.triu(mat, 1)))
    scores = sorted([(f"{i}-{j}", float(mat[i, j])) for i in range(8) for j in range(8)], key=lambda x: x[1], reverse=True)
    return {
        "hg_exp": hg, "ag_exp": ag, "hs_exp": hs, "as_exp": as_,
        "hsot_exp": hsot, "asot_exp": asot, "hc_exp": hc, "ac_exp": ac,
        "hf_exp": hf, "af_exp": af, "hcrd_exp": hcrd, "acrd_exp": acrd,
        "hoff_exp": hoff, "aoff_exp": aoff,
        "home_win": hw, "draw": dr, "away_win": awin,
        "most_likely_outcome": max([("Home Win", hw), ("Draw", dr), ("Away Win", awin)], key=lambda x: x[1]),
        "top_scores": scores[:3], "btts": float(np.sum(mat[1:, 1:])),
        "o15_g": float(1 - poisson.cdf(1, hg + ag)), "o25_g": float(1 - poisson.cdf(2, hg + ag)),
        "tot_corners": hc + ac, "o85_c": float(1 - poisson.cdf(8, hc + ac)),
        "tot_sot": hsot + asot, "tot_fouls": hf + af,
        "tot_cards": hcrd + acrd, "o35_crd": float(1 - poisson.cdf(3, hcrd + acrd)),
    }def _realistic_line_ys(n):
    if n == 1:
        return (50,)
    if n == 2:
        return (34, 66)
    if n == 3:
        return (22, 50, 78)
    if n == 4:
        return (13, 38, 62, 87)
    if n == 5:
        return (10, 30, 50, 70, 90)
    return np.linspace(12, 88, n)

def render_pitch_svg_html(h_players, h_form, a_players, a_form, hc, ac):
    def plot_side(plist, form_str, is_home, col):
        counts = [1] + [int(x) for x in form_str.split("-")]
        x_positions = np.linspace(5.5, 45.5, len(counts)) if is_home else np.linspace(94.5, 54.5, len(counts))
        idx, html = 0, ""
        for line_i, n_players in enumerate(counts):
            group = plist[idx: idx + n_players]
            idx += n_players
            if not group:
                continue
            x = x_positions[line_i]
            ys = _realistic_line_ys(len(group))
            for p, y in zip(group, ys):
                html += f"<div class='sp-pitch-player' style='position:absolute;left:{x}%;top:{y}%;transform:translate(-50%,-50%);text-align:center;width:66px;'><div class='sp-pitch-dot' style='width:24px;height:24px;border-radius:50%;background:{col};color:#fff;font-size:10px;font-weight:700;line-height:22px;margin:0 auto;border:1.5px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,0.45);'>{p['num']}</div><div class='sp-pitch-name' style='font-size:9.5px;font-weight:700;color:#fff;background:rgba(0,0,0,0.48);padding:1px 4px;border-radius:3px;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>{p['last']}</div></div>"
        return html
    return (
        "<div class='sp-pitch-box' style='position:relative;flex-grow:1;min-height:345px;width:100%;background:repeating-linear-gradient(90deg,#15803d,#15803d 10%,#166534 10%,#166534 20%);border-radius:10px;border:2px solid #bbf7d0;overflow:hidden;'>"
        "<div style='position:absolute;left:50%;top:0;bottom:0;width:1.5px;background:rgba(255,255,255,0.55);'></div>"
        "<div style='position:absolute;left:50%;top:50%;width:64px;height:64px;border-radius:50%;border:1.5px solid rgba(255,255,255,0.55);transform:translate(-50%,-50%);'></div>"
        "<div style='position:absolute;left:0;top:22%;width:10%;height:56%;border:1.5px solid rgba(255,255,255,0.55);border-left:none;'></div>"
        "<div style='position:absolute;right:0;top:22%;width:10%;height:56%;border:1.5px solid rgba(255,255,255,0.55);border-right:none;'></div>"
        f"<div style='position:absolute;left:8px;bottom:5px;font-size:10px;font-weight:700;color:#dcfce7;'>{h_form}</div>"
        f"<div style='position:absolute;right:8px;bottom:5px;font-size:10px;font-weight:700;color:#dcfce7;'>{a_form}</div>"
        + plot_side(h_players, h_form, True, hc) + plot_side(a_players, a_form, False, ac) + "</div>"
    )

def build_broadcast_statpack_html(home_team, away_team, comp, f_date, f_time, ref_name, h, a, ref_data, hp, ap, hp_pitch, h_form, ap_pitch, a_form, pois, hc="#DC2626", ac="#1D4ED8"):
    responsive_css = (
        "<style>"
        ".sp-top-grid { display:grid; grid-template-columns:1fr 1.45fr 1fr; gap:12px; margin-bottom:12px; align-items:stretch; }"
        ".sp-player-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; }"
        ".sp-scroll { width:100%; overflow-x:auto; -webkit-overflow-scrolling:touch; }"
        "@media (max-width: 900px) {"
        "  .sp-wrap { padding:8px !important; }"
        "  .sp-top-grid { grid-template-columns:1fr !important; gap:10px !important; }"
        "  .sp-player-grid { grid-template-columns:1fr !important; gap:10px !important; }"
        "  .sp-pitch-box { min-height:310px !important; }"
        "  .sp-pitch-player { width:52px !important; }"
        "  .sp-pitch-dot { width:20px !important; height:20px !important; font-size:9px !important; line-height:18px !important; }"
        "  .sp-pitch-name { font-size:8.5px !important; padding:1px 3px !important; }"
        "}"
        "</style>"
    )

    def tcard(name, s, col):
        return (
            f"<div style='background:#fff;border-radius:10px;padding:12px;border-top:5px solid {col};box-shadow:0 1px 3px rgba(0,0,0,0.08);display:flex;flex-direction:column;justify-content:space-between;'>"
            f"<div style='text-align:center;margin-bottom:8px;'>"
            f"<h2 style='margin:0;color:{col};font-size:21px;text-align:center;'>{name}</h2>"
            f"<div style='font-size:11px;color:#64748b;margin-bottom:6px;'>({s['n']} games)</div>"
            f"<div style='display:grid;grid-template-columns:1fr 1fr;font-size:11.5px;gap:5px;justify-items:center;align-items:center;'>"
            f"<div><b>Form:</b> {s['form_dots']}</div><div><b>Over 2.5 Goals:</b> {s['o25_dots']}</div>"
            f"<div><b>BTTS:</b> {s['btts_dots']}</div><div><b>Over 1.5 Goals:</b> {s['o15_dots']}</div></div></div>"
            f"<table style='width:100%;border-collapse:collapse;text-align:center;font-size:12px;'>"
            f"<tr style='background:{col};color:#fff;'><th style='text-align:center;padding:5px;'>For</th><th style='text-align:center;padding:5px;'>Against</th><th style='text-align:center;padding:5px;'>Match</th></tr>"
            f"<tr><td colspan='3' style='background:#e2e8f0;font-size:10px;font-weight:700;letter-spacing:0.6px;padding:3px;color:#334155;'>ATTACKING (GOALS / SHOTS / SoT)</td></tr>"
            f"<tr><td style='padding:4px;'><b>{s['gf']:.2f}</b><br><small>Goals</small></td><td><b>{s['ga']:.2f}</b><br><small>Conceded</small></td><td><b>{s['gm']:.2f}</b><br><small>Total</small></td></tr>"
            f"<tr style='background:#f8fafc;'><td style='padding:4px;'><b>{s['shf']:.2f}</b><br><small>Shots</small></td><td><b>{s['sha']:.2f}</b><br><small>Against</small></td><td><b>{s['shm']:.2f}</b><br><small>Total</small></td></tr>"
            f"<tr><td style='padding:4px;'><b>{s['sotf']:.2f}</b><br><small>SoT</small></td><td><b>{s['sota']:.2f}</b><br><small>Against</small></td><td><b>{s['sotm']:.2f}</b><br><small>Total</small></td></tr>"
            f"<tr><td colspan='3' style='background:#e2e8f0;font-size:10px;font-weight:700;letter-spacing:0.6px;padding:3px;color:#334155;'>SET PIECES & DISCIPLINE (CORNERS / FOULS / CARDS)</td></tr>"
            f"<tr><td style='padding:4px;'><b>{s['cf']:.2f}</b><br><small>Corners</small></td><td><b>{s['ca']:.2f}</b><br><small>Against</small></td><td><b>{s['cm']:.2f}</b><br><small>Total</small></td></tr>"
            f"<tr style='background:#f8fafc;'><td style='padding:4px;'><b>{s['ff']:.2f}</b><br><small>Fouls</small></td><td><b>{s['fa']:.2f}</b><br><small>Won</small></td><td><b>{s['fm']:.2f}</b><br><small>Total</small></td></tr>"
            f"<tr><td style='padding:4px;'><b>{s['crdf']:.2f}</b><br><small>Cards</small></td><td><b>{s['crda']:.2f}</b><br><small>Against</small></td><td><b>{s['crdm']:.2f}</b><br><small>Total</small></td></tr>"
            f"<tr style='background:#f8fafc;'><td style='padding:4px;'><b>{s['offf']:.2f}</b><br><small>Offsides</small></td><td><b>{s['offa']:.2f}</b><br><small>Against</small></td><td><b>{s['offm']:.2f}</b><br><small>Total</small></td></tr></table></div>"
        )def four_player_boxes(plist, col):
        top_fls = sorted(plist, key=lambda x: x["fls_avg"], reverse=True)[:8]
        top_fld = sorted(plist, key=lambda x: x["fld_avg"], reverse=True)[:8]
        top_sh = sorted(plist, key=lambda x: (x["sot_avg"], x["sh_avg"]), reverse=True)[:8]
        top_ga = sorted(plist, key=lambda x: (x["ga_90"], x["gls_tot"]), reverse=True)[:5]
        b1 = "".join([f"<tr style='border-bottom:1px solid #e2e8f0;'><td style='text-align:center;font-weight:600;padding:4px;'>{p['player']}</td><td>{p['mins']}</td><td>{p['fls_avg']:.2f}</td><td>{p['fls_1_dots']}</td><td>{p['fls_2_dots']}</td></tr>" for p in top_fls])
        b2 = "".join([f"<tr style='border-bottom:1px solid #e2e8f0;'><td style='text-align:center;font-weight:600;padding:4px;'>{p['player']}</td><td>{p['mins']}</td><td>{p['fld_avg']:.2f}</td><td>{p['fld_1_dots']}</td><td>{p['fld_2_dots']}</td></tr>" for p in top_fld])
        b3 = "".join([f"<tr style='border-bottom:1px solid #e2e8f0;'><td style='text-align:center;font-weight:600;padding:4px;'>{p['player']}</td><td>{p['mins']}</td><td>{p['sot_avg']:.2f}</td><td>{p['sot_1_dots']}</td><td>{p['sh_avg']:.2f}</td><td>{p['sh_1_dots']}</td><td>{p['sh_2_dots']}</td></tr>" for p in top_sh])
        b4 = "".join([f"<tr style='border-bottom:1px solid #e2e8f0;'><td style='text-align:center;font-weight:600;padding:4px;'>{p['player']}</td><td>{p['mins']}</td><td>{p['gls_tot']}</td><td>{p['ast_tot']}</td><td>{p['ga_90']:.2f}</td><td>{p['ga_1_dots']}</td></tr>" for p in top_ga])
        bs = "background:#fff;border-radius:8px;padding:6px;box-shadow:0 1px 2px rgba(0,0,0,0.06);margin-bottom:8px;"
        ts = "width:100%;min-width:440px;border-collapse:collapse;table-layout:fixed;text-align:center;font-size:10.5px;"
        th = "text-align:center;padding:4px 2px;"
        cg5 = "<colgroup><col style='width:28%;'><col style='width:12%;'><col style='width:16%;'><col style='width:22%;'><col style='width:22%;'></colgroup>"
        return (
            f"<div>"
            f"<div class='sp-scroll' style='{bs}'><table style='{ts}'>{cg5}<tr style='background:{col};color:#fff;'><th style='{th}'>Player</th><th style='{th}'>Mins</th><th style='{th}'>Fouls</th><th style='{th}'>1+ Fls</th><th style='{th}'>2+ Fls</th></tr>{b1}</table></div>"
            f"<div class='sp-scroll' style='{bs}'><table style='{ts}'>{cg5}<tr style='background:{col};color:#fff;'><th style='{th}'>Player</th><th style='{th}'>Mins</th><th style='{th}'>Fouls Won</th><th style='{th}'>1+ Fld</th><th style='{th}'>2+ Fld</th></tr>{b2}</table></div>"
            f"<div class='sp-scroll' style='{bs}'><table style='{ts}'><tr style='background:{col};color:#fff;'><th style='{th}'>Player</th><th style='{th}'>Mins</th><th style='{th}'>SoT</th><th style='{th}'>1+ SoT</th><th style='{th}'>Shots</th><th style='{th}'>1+ Sh</th><th style='{th}'>2+ Sh</th></tr>{b3}</table></div>"
            f"<div class='sp-scroll' style='{bs}'><table style='{ts}'><tr style='background:{col};color:#fff;'><th style='{th}'>Player</th><th style='{th}'>Mins</th><th style='{th}'>Goals</th><th style='{th}'>Assists</th><th style='{th}'>G/A 90</th><th style='{th}'>1+ G/A</th></tr>{b4}</table></div>"
            f"</div>"
        )

    result_bar, exp_table = "", ""
    if pois:
        hw_p, dr_p, aw_p = pois["home_win"] * 100, pois["draw"] * 100, pois["away_win"] * 100
        top_sc, top_sc_p = pois["top_scores"][0][0], pois["top_scores"][0][1] * 100
        result_bar = (
            "<div style='background:#fff;border-radius:10px;padding:10px 12px;box-shadow:0 1px 3px rgba(0,0,0,0.08);'>"
            "<div style='display:flex;justify-content:space-between;font-size:11px;font-weight:700;margin-bottom:5px;'>"
            f"<span style='color:{hc};'>Home {hw_p:.1f}%</span>"
            f"<span style='color:#475569;'>Draw {dr_p:.1f}%</span>"
            f"<span style='color:{ac};'>Away {aw_p:.1f}%</span></div>"
            "<div style='display:flex;height:14px;border-radius:7px;overflow:hidden;background:#e2e8f0;'>"
            f"<div style='width:{hw_p:.1f}%;background:{hc};'></div>"
            f"<div style='width:{dr_p:.1f}%;background:#94a3b8;'></div>"
            f"<div style='width:{aw_p:.1f}%;background:{ac};'></div></div>"
            f"<div style='text-align:center;font-size:11px;color:#334155;margin-top:6px;'>Most Likely: <b>{pois['most_likely_outcome'][0]}</b> &bull; Top Score: <b>{top_sc} ({top_sc_p:.1f}%)</b></div></div>"
        )
        exp_rows = [("Goals Scored", pois["hg_exp"], pois["ag_exp"]), ("Shots", pois["hs_exp"], pois["as_exp"]), ("SonT", pois["hsot_exp"], pois["asot_exp"]), ("Corners", pois["hc_exp"], pois["ac_exp"]), ("Fouls", pois["hf_exp"], pois["af_exp"]), ("Cards", pois["hcrd_exp"], pois["acrd_exp"]), ("Offsides", pois["hoff_exp"], pois["aoff_exp"])]
        tr_html = "".join([f"<tr style='border-bottom:1px solid #e2e8f0;'><td style='text-align:left;padding:5px 10px;font-weight:600;'>{lbl}</td><td><b>{hv:.2f}</b></td><td><b>{av:.2f}</b></td><td style='color:#475569;'>{(hv+av):.2f}</td></tr>" for lbl, hv, av in exp_rows])
        exp_table = f"<div class='sp-scroll' style='background:#fff;border-radius:10px;padding:10px;margin-top:8px;box-shadow:0 1px 3px rgba(0,0,0,0.08);'><div style='font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;color:#0f172a;margin-bottom:6px;text-align:center;'>Poisson Expected Stats</div><table style='width:100%;border-collapse:collapse;text-align:center;font-size:12px;'><tr style='background:#0f172a;color:#fff;'><th style='text-align:left;padding:5px 10px;'>STAT</th><th style='color:#fca5a5;'>{home_team.upper()}</th><th style='color:#93c5fd;'>{away_team.upper()}</th><th>MATCH TOTAL</th></tr>{tr_html}</table></div>"

    mid = (
        f"<div style='display:flex;flex-direction:column;justify-content:space-between;gap:8px;height:100%;'>"
        f"<div style='background:#fff;border-radius:10px;padding:10px;box-shadow:0 1px 3px rgba(0,0,0,0.08);text-align:center;'>"
        f"<div style='font-size:12px;font-weight:700;'>Referee: {ref_name} ({ref_data['games']} games) &bull; {comp} ({f_date} {f_time})</div>"
        f"<div style='display:grid;grid-template-columns:repeat(4,1fr);gap:4px;margin-top:6px;font-size:11px;'>"
        f"<div><small>Yellows</small><br><b>{ref_data['yellow']:.2f}</b></div><div><small>Reds</small><br><b>{ref_data['red']:.2f}</b></div><div><small>Fouls</small><br><b>{ref_data['fouls']:.2f}</b></div><div><small>4+ Cards</small><br>{ref_data['dots']}</div></div></div>"
        + render_pitch_svg_html(hp_pitch, h_form, ap_pitch, a_form, hc, ac) + result_bar + "</div>"
    )
    return f"{responsive_css}<div class='sp-wrap' style='font-family:Segoe UI,Arial,sans-serif;background:#f8fafc;color:#111827;padding:16px;border-radius:12px;border:1px solid #cbd5e1;'><div class='sp-top-grid'>{tcard(home_team, h, hc)}{mid}{tcard(away_team, a, ac)}</div><div class='sp-player-grid'>{four_player_boxes(hp, hc)}{four_player_boxes(ap, ac)}</div>{exp_table}</div>"