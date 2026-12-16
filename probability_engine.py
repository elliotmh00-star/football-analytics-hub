import numpy as np
import pandas as pd
from scipy.stats import poisson

def _html_form_dots(hits_list, pad_to=5, size=10):
    n = len(hits_list)
    parts = [f"<span style='display:inline-flex;align-items:center;gap:2.5px;vertical-align:middle;'>"]
    for idx, h in enumerate(hits_list):
        col = "#16a34a" if h else "#dc2626"
        bar = f"<span style='display:block;width:{size}px;height:2px;border-radius:2px;background:{col};margin-top:2px;'></span>" if idx == n - 1 else "<span style='display:block;height:2px;margin-top:2px;'></span>"
        parts.append(f"<span style='display:inline-flex;flex-direction:column;align-items:center;'><span style='display:inline-block;width:{size}px;height:{size}px;border-radius:50%;background:{col};'></span>{bar}</span>")
    for _ in range(max(0, pad_to - n)):
        parts.append(f"<span style='display:inline-flex;flex-direction:column;align-items:center;'><span style='display:inline-block;width:{size}px;height:{size}px;border-radius:50%;border:1px solid #9ca3af;'></span><span style='display:block;height:2px;margin-top:2px;'></span></span>")
    parts.append("</span>")
    return "".join(parts)

def last5_rate_str(series, thresh, is_exact=False):
    s = series.tail(5)
    if s.empty:
        return _html_form_dots([], 5), 0.0
    hits_list = [(v == 1) if is_exact else (v >= thresh) for v in s]
    pct = (sum(hits_list) / len(hits_list)) * 100
    return _html_form_dots(hits_list, 5), pct



def get_team_for_against_series(df, team, for_col_h, for_col_a, ag_col_h, ag_col_a):
    f_vals, a_vals = [], []
    for _, r in df.iterrows():
        if r["home_team"] == team:
            f_vals.append(r[for_col_h])
            a_vals.append(r[ag_col_h])
        elif r["away_team"] == team:
            f_vals.append(r[for_col_a])
            a_vals.append(r[ag_col_a])
    return pd.Series(f_vals), pd.Series(a_vals)

def generate_all_market_probabilities(df, home_team, away_team, pois):
    if not pois:
        return pd.DataFrame()

    def exp_pair(hc, ac):
        sub_df = df[(df[hc] + df[ac]) > 0]
        if sub_df.empty:
            sub_df = df
        ah, aa = max(sub_df[hc].mean(), 0.1), max(sub_df[ac].mean(), 0.1)
        hh, aw = sub_df[sub_df["home_team"] == home_team], sub_df[sub_df["away_team"] == away_team]
        hatt = (hh[hc].mean() / ah) if (not hh.empty and not pd.isna(hh[hc].mean())) else 1.0
        hdef = (hh[ac].mean() / aa) if (not hh.empty and not pd.isna(hh[ac].mean())) else 1.0
        aatt = (aw[ac].mean() / aa) if (not aw.empty and not pd.isna(aw[ac].mean())) else 1.0
        adef = (aw[hc].mean() / ah) if (not aw.empty and not pd.isna(aw[hc].mean())) else 1.0
        return max(hatt * adef * ah, 0.05), max(aatt * hdef * aa, 0.05)


    hg, ag = pois["hg_exp"], pois["ag_exp"]
    hs, as_ = exp_pair("home_shots", "away_shots")
    hsot, asot = exp_pair("home_sot", "away_sot")
    hc, ac = exp_pair("home_corners", "away_corners")
    hf, af = exp_pair("home_fouls", "away_fouls")
    hcrd, acrd = exp_pair("home_total_cards", "away_total_cards")
    hoff, aoff = exp_pair("home_offsides", "away_offsides")

    stat_specs = [
        ("Goals", "home_goals", "away_goals", hg, ag, [1, 2, 3], [1, 2, 3, 4]),
        ("Shots", "home_shots", "away_shots", hs, as_, [8, 10, 12, 14, 16], [18, 20, 22, 24, 26]),
        ("SonT", "home_sot", "away_sot", hsot, asot, [2, 3, 4, 5, 6], [6, 7, 8, 9, 10]),
        ("Corners", "home_corners", "away_corners", hc, ac, [2, 3, 4, 5, 6, 7], [7, 8, 9, 10, 11]),
        ("Fouls", "home_fouls", "away_fouls", hf, af, [7, 8, 9, 10, 11, 12, 13], [18, 20, 22, 24, 26]),
        ("Cards", "home_total_cards", "away_total_cards", hcrd, acrd, [1, 2, 3], [2, 3, 4, 5]),
        ("Offsides", "home_offsides", "away_offsides", hoff, aoff, [1, 2, 3], [2, 3, 4, 5]),
    ]

    rows = []
    h_gf, h_ga = get_team_for_against_series(df, home_team, "home_goals", "away_goals", "away_goals", "home_goals")
    a_gf, a_ga = get_team_for_against_series(df, away_team, "home_goals", "away_goals", "away_goals", "home_goals")
    h_btts_s, h_btts_p = last5_rate_str(((h_gf > 0) & (h_ga > 0)).astype(int), 1, True)
    a_btts_s, a_btts_p = last5_rate_str(((a_gf > 0) & (a_ga > 0)).astype(int), 1, True)
    rows.append({
        "Market": "Both Teams To Score (Yes)", "Side": "Match Totals", "Stat": "Goals",
        "Poisson %": round(pois["btts"] * 100, 1),
        "Home L5 Hit Rate": f"BTTS: {h_btts_s}", "Away L5 Hit Rate": f"BTTS: {a_btts_s}",
        "Both_100": (h_btts_p == 100 and a_btts_p == 100),
        "Comb_HR": (h_btts_p + a_btts_p) / 2.0
    })

    for stat_name, hcol, acol, hexp, aexp, team_lines, match_lines in stat_specs:
        hf_s, ha_s = get_team_for_against_series(df, home_team, hcol, acol, acol, hcol)
        af_s, aa_s = get_team_for_against_series(df, away_team, hcol, acol, acol, hcol)
        hm_s, am_s = hf_s + ha_s, af_s + aa_s

        for ln in team_lines:
            prob = float(1 - poisson.cdf(ln - 1, hexp)) * 100
            h_str, h_pct = last5_rate_str(hf_s, ln)
            a_str, a_pct = last5_rate_str(aa_s, ln)
            rows.append({"Market": f"Home {ln}+ {stat_name} ({home_team})", "Side": "Home Team Stats", "Stat": stat_name, "Poisson %": round(prob, 1), "Home L5 Hit Rate": f"For: {h_str}", "Away L5 Hit Rate": f"Agst: {a_str}", "Both_100": (h_pct == 100 and a_pct == 100), "Comb_HR": (h_pct + a_pct) / 2.0})

        for ln in team_lines:
            prob = float(1 - poisson.cdf(ln - 1, aexp)) * 100
            a_str, a_pct = last5_rate_str(af_s, ln)
            h_str, h_pct = last5_rate_str(ha_s, ln)
            rows.append({"Market": f"Away {ln}+ {stat_name} ({away_team})", "Side": "Away Team Stats", "Stat": stat_name, "Poisson %": round(prob, 1), "Home L5 Hit Rate": f"Agst: {h_str}", "Away L5 Hit Rate": f"For: {a_str}", "Both_100": (h_pct == 100 and a_pct == 100), "Comb_HR": (h_pct + a_pct) / 2.0})

        for ln in match_lines:
            prob = float(1 - poisson.cdf(ln - 1, hexp + aexp)) * 100
            h_str, h_pct = last5_rate_str(hm_s, ln)
            a_str, a_pct = last5_rate_str(am_s, ln)
            rows.append({"Market": f"Match Over {ln - 0.5} {stat_name} ({ln}+)", "Side": "Match Totals", "Stat": stat_name, "Poisson %": round(prob, 1), "Home L5 Hit Rate": f"Match: {h_str}", "Away L5 Hit Rate": f"Match: {a_str}", "Both_100": (h_pct == 100 and a_pct == 100), "Comb_HR": (h_pct + a_pct) / 2.0})

    return pd.DataFrame(rows).sort_values("Poisson %", ascending=False).reset_index(drop=True)
def get_player_props_by_hit_rate(p_df, home_team, away_team, min_rate=80, min_apps=1):
    rows = []
    checks = [
        ("1+ Shots", "shots", 1), ("2+ Shots", "shots", 2),
        ("1+ SonT", "sot", 1), ("2+ SonT", "sot", 2),
        ("1+ Fouls Committed", "fouls_committed", 1), ("2+ Fouls Committed", "fouls_committed", 2),
        ("1+ Fouls Won", "fouls_won", 1), ("2+ Fouls Won", "fouls_won", 2),
    ]
    for squad in [home_team, away_team]:
        sub = p_df[p_df["squad"] == squad]
        for pname, grp in sub.groupby("player"):
            l5 = grp.sort_values("date").tail(5)
            n = len(l5)
            if n < min_apps:
                continue
            for label, col, thresh in checks:
                hits_list = [v >= thresh for v in l5[col]]
                rate = (sum(hits_list) / n) * 100
                if rate >= min_rate:
                    avg_val = max(grp[col].mean(), 0.05)
                    pois_pct = float(1 - poisson.cdf(thresh - 1, avg_val)) * 100
                    dots = _html_form_dots(hits_list, 5)
                    rows.append({
                        "Squad": squad, "Player": pname, "Market": label,
                        "Last 5": dots, "Hit_Rate": round(rate, 1), "Apps_Sort": n,
                        "Season Avg": round(grp[col].mean(), 2),
                        "Poisson %": round(pois_pct, 1)
                    })
    if not rows:
        return pd.DataFrame(columns=["Squad", "Player", "Market", "Last 5", "Hit_Rate", "Season Avg", "Poisson %"])
    out_df = pd.DataFrame(rows).sort_values(["Apps_Sort", "Poisson %"], ascending=[False, False]).drop(columns=["Apps_Sort"])
    return out_df.reset_index(drop=True)

def build_100_pct_shortlist_html(home_team, away_team, comp, f_date, f_time, m_100, m_80, p_100, p_80, hc="#DC2626", ac="#1D4ED8"):
    def badge(pct):
        bg = "#16a34a" if pct >= 85 else ("#2563eb" if pct >= 70 else "#475569")
        return f"<span style='background:{bg};color:#fff;padding:2px 7px;border-radius:12px;font-weight:700;font-size:11px;'>{pct:.1f}%</span>"

    def render_m_rows(df_sub, empty_msg):
        if df_sub.empty:
            return f"<tr><td colspan='4' style='padding:10px;color:#64748b;'>{empty_msg}</td></tr>"
        return "".join([
            f"<tr style='border-bottom:1px solid #e2e8f0;'>"
            f"<td style='text-align:left;padding:5px 8px;font-weight:600;'>{r['Market']}</td>"
            f"<td style='padding:5px;font-size:11px;'>{r['Home L5 Hit Rate']}</td>"
            f"<td style='padding:5px;font-size:11px;'>{r['Away L5 Hit Rate']}</td>"
            f"<td style='padding:5px;'>{badge(r['Poisson %'])}</td></tr>"
            for _, r in df_sub.head(12).iterrows()
        ])

    def render_p_rows(df_sub, empty_msg):
        if df_sub.empty:
            return f"<tr><td colspan='5' style='padding:10px;color:#64748b;'>{empty_msg}</td></tr>"
        return "".join([
            f"<tr style='border-bottom:1px solid #e2e8f0;'>"
            f"<td style='text-align:left;padding:5px 8px;'><span style='display:inline-block;width:8px;height:8px;border-radius:50%;background:{hc if r['Squad']==home_team else ac};margin-right:6px;'></span><b>{r['Player']}</b></td>"
            f"<td style='padding:5px;font-weight:600;'>{r['Market']}</td>"
            f"<td style='padding:5px;'>{r['Last 5']}</td>"
            f"<td style='padding:5px;color:#475569;'>{r['Season Avg']:.2f}</td>"
            f"<td style='padding:5px;'>{badge(r['Poisson %'])}</td></tr>"
            for _, r in df_sub.head(12).iterrows()
        ])

    sl_css = (
        "<style>"
        ".sl-grid { display:grid; grid-template-columns:1.1fr 1fr; gap:14px; align-items:stretch; }"
        ".sl-hdr { background:linear-gradient(90deg," + hc + " 0%,#0f172a 50%," + ac + " 100%); color:#fff; border-radius:10px; padding:15px 20px; margin-bottom:14px; display:flex; justify-content:space-between; align-items:center; }"
        "@media (max-width: 900px) {"
        "  .sl-grid { grid-template-columns:1fr !important; }"
        "  .sl-hdr { flex-direction:column; gap:6px; text-align:center; padding:12px; }"
        "}"
        "</style>"
    )
    header = (
        f"<div class='sl-hdr'>"
        f"<div style='font-size:20px;font-weight:800;'>{home_team}</div>"
        f"<div style='text-align:center;'>"
        f"<div style='font-size:11px;text-transform:uppercase;letter-spacing:1.2px;color:#93c5fd;font-weight:700;'>100% & 80%+ Hit Rate Shortlist</div>"
        f"<div style='font-size:14px;font-weight:800;margin:2px 0;'>VS</div>"
        f"<div style='font-size:12px;color:#e2e8f0;'>{comp} &bull; {f_date} {f_time}</div></div>"
        f"<div style='font-size:20px;font-weight:800;'>{away_team}</div></div>"
    )
    card_style = "background:#fff;border-radius:10px;padding:10px;box-shadow:0 1px 3px rgba(0,0,0,0.08);height:100%;"
    box_m100 = f"<div style='{card_style}'><div style='background:#0f172a;color:#fff;padding:6px 10px;border-radius:6px;font-size:11.5px;font-weight:700;text-align:center;margin-bottom:6px;'>TEAM & MATCH MARKETS (100% LAST 5)</div><table style='width:100%;border-collapse:collapse;text-align:center;font-size:11.5px;'><tr style='background:#f1f5f9;color:#334155;'><th style='text-align:left;padding:5px 8px;'>Market</th><th>Home L5</th><th>Away L5</th><th>Poisson</th></tr>{render_m_rows(m_100, 'No 100% both-side team markets yet.')}</table></div>"
    box_p100 = f"<div style='{card_style}'><div style='background:#0f172a;color:#fff;padding:6px 10px;border-radius:6px;font-size:11.5px;font-weight:700;text-align:center;margin-bottom:6px;'>SQUAD PLAYER PROPS (100% LAST 5)</div><table style='width:100%;border-collapse:collapse;text-align:center;font-size:11.5px;'><tr style='background:#f1f5f9;color:#334155;'><th style='text-align:left;padding:5px 8px;'>Player</th><th>Prop</th><th>Last 5</th><th>Avg</th><th>Poisson</th></tr>{render_p_rows(p_100, 'No 100% squad player props yet.')}</table></div>"
    box_m80 = f"<div style='{card_style}'><div style='background:#1e3a8a;color:#fff;padding:6px 10px;border-radius:6px;font-size:11.5px;font-weight:700;text-align:center;margin-bottom:6px;'>TEAM & MATCH MARKETS (80%+ LAST 5)</div><table style='width:100%;border-collapse:collapse;text-align:center;font-size:11.5px;'><tr style='background:#f1f5f9;color:#334155;'><th style='text-align:left;padding:5px 8px;'>Market</th><th>Home L5</th><th>Away L5</th><th>Poisson</th></tr>{render_m_rows(m_80, 'No 80%+ team markets yet.')}</table></div>"
    box_p80 = f"<div style='{card_style}'><div style='background:#1e3a8a;color:#fff;padding:6px 10px;border-radius:6px;font-size:11.5px;font-weight:700;text-align:center;margin-bottom:6px;'>SQUAD PLAYER PROPS (80% LAST 5)</div><table style='width:100%;border-collapse:collapse;text-align:center;font-size:11.5px;'><tr style='background:#f1f5f9;color:#334155;'><th style='text-align:left;padding:5px 8px;'>Player</th><th>Prop</th><th>Last 5</th><th>Avg</th><th>Poisson</th></tr>{render_p_rows(p_80, 'No 80% squad player props yet.')}</table></div>"

    return (
        f"{sl_css}<div style='font-family:Segoe UI,Arial,sans-serif;background:#f1f5f9;color:#111827;padding:12px;border-radius:12px;border:1px solid #cbd5e1;'>"
        f"{header}<div class='sl-grid'>{box_m100}{box_p100}{box_m80}{box_p80}</div>"
        "<div style='margin-top:12px;font-size:11px;color:#64748b;display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;'>"
        "<span>Underlined dot = Most recent match (Oldest &rarr; Newest)</span>"
        "<span>Football Analytics & Poisson Hub</span></div></div>"
    )
def generate_slate_accumulator_feeds(slate_df, df_pool, calc_poisson_fn, venue_split=False):
    items = []

    def team_series(team, for_h, for_a, ag_h, ag_a, side="all"):
        f_vals, a_vals = [], []
        for _, r in df_pool.iterrows():
            if r["home_team"] == team and side in ("all", "home"):
                f_vals.append(r[for_h])
                a_vals.append(r[ag_h])
            elif r["away_team"] == team and side in ("all", "away"):
                f_vals.append(r[for_a])
                a_vals.append(r[ag_a])
        return pd.Series(f_vals), pd.Series(a_vals)

    h_side = "home" if venue_split else "all"
    a_side = "away" if venue_split else "all"

    for _, r in slate_df.iterrows():
        ht, at, comp, tm = r["home_team"], r["away_team"], r["competition"], r["time"]
        pois = calc_poisson_fn(df_pool, ht, at, r["referee"])
        if not pois:
            continue

        def add_item(cat, title, h_lbl, h_dots, h_pct, a_lbl, a_dots, a_pct, pois_pct, exp_txt):
            if comp in {"Championship", "League One", "League Two", "National League"} and cat not in ("Result", "Goals"):
                return
            comb_hr = round((h_pct + a_pct) / 2.0, 0)

            items.append({
                "time": tm, "fixture": f"{ht} v {at}", "comp": comp,
                "category": cat, "title": title,
                "hit_rate": int(comb_hr), "poisson": round(pois_pct, 1),
                "exp_txt": exp_txt, "h_lbl": h_lbl, "h_dots": h_dots,
                "a_lbl": a_lbl, "a_dots": a_dots
            })

        h_gf, h_ga = team_series(ht, "home_goals", "away_goals", "away_goals", "home_goals", h_side)
        a_gf, a_ga = team_series(at, "home_goals", "away_goals", "away_goals", "home_goals", a_side)
        if not h_gf.empty and not a_gf.empty:
            hw_d, hw_p = last5_rate_str((h_gf > h_ga).astype(int), 1, True)
            al_d, al_p = last5_rate_str((a_gf < a_ga).astype(int), 1, True)
            add_item("Result", f"{ht} Win", f"{ht} Wins", hw_d, hw_p, f"{at} Losses", al_d, al_p, pois["home_win"]*100, f"Win Prob: {pois['home_win']*100:.1f}% (Exp {pois['hg_exp']:.2f} - {pois['ag_exp']:.2f})")

            aw_d, aw_p = last5_rate_str((a_gf > a_ga).astype(int), 1, True)
            hl_d, hl_p = last5_rate_str((h_gf < h_ga).astype(int), 1, True)
            add_item("Result", f"{at} Win", f"{ht} Losses", hl_d, hl_p, f"{at} Wins", aw_d, aw_p, pois["away_win"]*100, f"Win Prob: {pois['away_win']*100:.1f}% (Exp {pois['hg_exp']:.2f} - {pois['ag_exp']:.2f})")

            h1x_d, h1x_p = last5_rate_str((h_gf >= h_ga).astype(int), 1, True)
            a1x_d, a1x_p = last5_rate_str((a_gf <= a_ga).astype(int), 1, True)
            add_item("Result", f"{ht} Win or Draw", f"{ht} Unbeaten", h1x_d, h1x_p, f"{at} Winless", a1x_d, a1x_p, (pois["home_win"]+pois["draw"])*100, f"1X Prob: {(pois['home_win']+pois['draw'])*100:.1f}%")

            ax2_d, ax2_p = last5_rate_str((a_gf >= a_ga).astype(int), 1, True)
            hx2_d, hx2_p = last5_rate_str((h_gf <= h_ga).astype(int), 1, True)
            add_item("Result", f"{at} Win or Draw", f"{ht} Winless", hx2_d, hx2_p, f"{at} Unbeaten", ax2_d, ax2_p, (pois["away_win"]+pois["draw"])*100, f"X2 Prob: {(pois['away_win']+pois['draw'])*100:.1f}%")

        hm_g, am_g = h_gf + h_ga, a_gf + a_ga
        for ln in (2, 3):
            hd, hp = last5_rate_str(hm_g, ln)
            ad, ap = last5_rate_str(am_g, ln)
            prob = (pois["o15_g"] if ln == 2 else pois["o25_g"]) * 100
            add_item("Goals", f"Over {ln - 0.5} Goals", f"{ht} Match {ln}+", hd, hp, f"{at} Match {ln}+", ad, ap, prob, f"Exp Match Goals: {(pois['hg_exp']+pois['ag_exp']):.2f}")

        hb_d, hb_p = last5_rate_str(((h_gf > 0) & (h_ga > 0)).astype(int), 1, True)
        ab_d, ab_p = last5_rate_str(((a_gf > 0) & (a_ga > 0)).astype(int), 1, True)
        add_item("Goals", "Both Teams To Score (Yes)", f"{ht} BTTS", hb_d, hb_p, f"{at} BTTS", ab_d, ab_p, pois["btts"]*100, f"Exp Goals: {pois['hg_exp']:.2f} - {pois['ag_exp']:.2f}")

        h1_d, h1_p = last5_rate_str(h_gf, 1)
        a1_c_d, a1_c_p = last5_rate_str(a_ga, 1)
        add_item("Goals", f"{ht} Over 0.5 Goals", f"{ht} Scored", h1_d, h1_p, f"{at} Conceded", a1_c_d, a1_c_p, float(1 - poisson.cdf(0, pois["hg_exp"]))*100, f"{ht} Exp Goals: {pois['hg_exp']:.2f}")

        a1_d, a1_p = last5_rate_str(a_gf, 1)
        h1_c_d, h1_c_p = last5_rate_str(h_ga, 1)
        add_item("Goals", f"{at} Over 0.5 Goals", f"{ht} Conceded", h1_c_d, h1_c_p, f"{at} Scored", a1_d, a1_p, float(1 - poisson.cdf(0, pois["ag_exp"]))*100, f"{at} Exp Goals: {pois['ag_exp']:.2f}")

        h_cf, h_ca = team_series(ht, "home_corners", "away_corners", "away_corners", "home_corners", h_side)
        a_cf, a_ca = team_series(at, "home_corners", "away_corners", "away_corners", "home_corners", a_side)
        for ln in (8, 9, 10):
            hd, hp = last5_rate_str(h_cf + h_ca, ln)
            ad, ap = last5_rate_str(a_cf + a_ca, ln)
            add_item("Corners", f"Over {ln - 0.5} Match Corners", f"{ht} Match {ln}+", hd, hp, f"{at} Match {ln}+", ad, ap, float(1 - poisson.cdf(ln - 1, pois["tot_corners"]))*100, f"Exp Match Corners: {pois['tot_corners']:.1f}")

        for ln in (3, 4, 5):
            hd, hp = last5_rate_str(h_cf, ln)
            ad, ap = last5_rate_str(a_ca, ln)
            add_item("Corners", f"{ht} Over {ln - 0.5} Corners", f"{ht} Won {ln}+", hd, hp, f"{at} Conceded {ln}+", ad, ap, float(1 - poisson.cdf(ln - 1, pois["hc_exp"]))*100, f"{ht} Exp Corners: {pois['hc_exp']:.1f}")
            ad2, ap2 = last5_rate_str(a_cf, ln)
            hd2, hp2 = last5_rate_str(h_ca, ln)
            add_item("Corners", f"{at} Over {ln - 0.5} Corners", f"{ht} Conceded {ln}+", hd2, hp2, f"{at} Won {ln}+", ad2, ap2, float(1 - poisson.cdf(ln - 1, pois["ac_exp"]))*100, f"{at} Exp Corners: {pois['ac_exp']:.1f}")

        h_crf, h_cra = team_series(ht, "home_total_cards", "away_total_cards", "away_total_cards", "home_total_cards", h_side)
        a_crf, a_cra = team_series(at, "home_total_cards", "away_total_cards", "away_total_cards", "home_total_cards", a_side)
        for ln in (3, 4, 5):
            hd, hp = last5_rate_str(h_crf + h_cra, ln)
            ad, ap = last5_rate_str(a_crf + a_cra, ln)
            add_item("Cards", f"Over {ln - 0.5} Match Cards", f"{ht} Match {ln}+", hd, hp, f"{at} Match {ln}+", ad, ap, float(1 - poisson.cdf(ln - 1, pois["tot_cards"]))*100, f"Exp Match Cards: {pois['tot_cards']:.1f}")

        hd1, hp1 = last5_rate_str(h_crf, 1)
        ad1_ag, ap1_ag = last5_rate_str(a_cra, 1)
        add_item("Cards", f"{ht} Over 0.5 Cards", f"{ht} Booked", hd1, hp1, f"{at} Opp Booked", ad1_ag, ap1_ag, float(1 - poisson.cdf(0, pois["hcrd_exp"]))*100, f"{ht} Exp Cards: {pois['hcrd_exp']:.2f}")

        ad1, ap1 = last5_rate_str(a_crf, 1)
        hd1_ag, hp1_ag = last5_rate_str(h_cra, 1)
        add_item("Cards", f"{at} Over 0.5 Cards", f"{ht} Opp Booked", hd1_ag, hp1_ag, f"{at} Booked", ad1, ap1, float(1 - poisson.cdf(0, pois["acrd_exp"]))*100, f"{at} Exp Cards: {pois['acrd_exp']:.2f}")

    return pd.DataFrame(items)
