import datetime
import tempfile
import pandas as pd
import streamlit as st
from html2image import Html2Image
from streamlit_option_menu import option_menu
from database import (
    COMPETITIONS, init_db, read_sql_df, get_db_connection,
    save_team_default_lineup, get_team_default_lineup, delete_team_default_lineup
)
from importer import parse_fbref_html, parse_fbref_fixtures_html
from analytics import load_team_data, load_player_data, get_team_match_logs, format_form_dots
from statpack_builder import (
    FORMATIONS, FORMATION_SLOTS, get_team_color, get_most_used_formation,
    get_default_xi_slots, get_team_summary_stats, get_referee_card_data,
    get_player_prop_rows, calculate_match_poisson, build_broadcast_statpack_html,
    get_pitch_players_data
)
from probability_engine import (
    generate_all_market_probabilities, get_player_props_by_hit_rate,
    build_100_pct_shortlist_html, generate_slate_accumulator_feeds
)
from odds_engine import (
    fetch_abc_acca_odds, fetch_abc_match_odds,
    attach_odds_to_feed, build_multi_match_builders, build_single_match_builder
)

st.set_page_config(page_title="Football Analytics & Poisson Hub", layout="wide")
init_db()

st.markdown("""
<style>
    header[data-testid="stHeader"] { display: none !important; }
    .block-container { padding-top: 0.75rem !important; }
    div[data-testid="stVerticalBlock"] > div:has(iframe[title="streamlit_option_menu.option_menu"]) {
        position: sticky; top: 0px; z-index: 9999; background-color: #ffffff;
        padding-top: 6px; padding-bottom: 6px;
    }
    @media (max-width: 768px) {
        div[data-testid="stVerticalBlock"] > div:has(iframe[title="streamlit_option_menu.option_menu"]) {
            position: relative !important;
        }
        .block-container { padding-left: 0.6rem !important; padding-right: 0.6rem !important; }
    }
</style>
""", unsafe_allow_html=True)

def html_to_png_bytes(html_str, width=1380, height=1720):
    hti = Html2Image(output_path=tempfile.gettempdir())
    full_html = f"<html><body style='margin:0;padding:12px;background:#e2e8f0;'>{html_str}</body></html>"
    paths = hti.screenshot(html_str=full_html, save_as="statpack_export.png", size=(width, height))
    with open(paths[0], "rb") as f:
        return f.read()

def render_week_date_bar(key_prefix="main"):
    today = datetime.date.today()
    s_date, s_week = f"{key_prefix}_sel_date", f"{key_prefix}_week_start"
    if s_date not in st.session_state:
        st.session_state[s_date] = today
    if s_week not in st.session_state:
        st.session_state[s_week] = today - datetime.timedelta(days=today.weekday())

    week_start = st.session_state[s_week]
    cols = st.columns([0.7, 1, 1, 1, 1, 1, 1, 1, 0.7])
    if cols[0].button("◀", key=f"{key_prefix}_prev", use_container_width=True):
        st.session_state[s_week] = week_start - datetime.timedelta(days=7)
        st.rerun()
    for i in range(7):
        d = week_start + datetime.timedelta(days=i)
        is_sel = (d == st.session_state[s_date])
        if cols[i + 1].button(f"{d.strftime('%a')}\n{d.strftime('%d %b')}", key=f"{key_prefix}_d_{i}", type="primary" if is_sel else "secondary", use_container_width=True):
            st.session_state[s_date] = d
            st.rerun()
    if cols[8].button("▶", key=f"{key_prefix}_next", use_container_width=True):
        st.session_state[s_week] = week_start + datetime.timedelta(days=7)
        st.rerun()
    return st.session_state[s_date].strftime("%Y-%m-%d")

def jump_to_date(key_prefix, date_str):
    d = datetime.date.fromisoformat(date_str)
    st.session_state[f"{key_prefix}_sel_date"] = d
    st.session_state[f"{key_prefix}_week_start"] = d - datetime.timedelta(days=d.weekday())
    st.rerun()

def get_unplayed_fixtures():
    fix_df = read_sql_df("SELECT * FROM fixtures ORDER BY date ASC, time ASC")
    played_df = read_sql_df("SELECT date, home_team, away_team FROM team_matches")
    if fix_df.empty or played_df.empty:
        return fix_df
    played_keys = set(zip(played_df["date"], played_df["home_team"], played_df["away_team"]))
    return fix_df[[((r["date"], r["home_team"], r["away_team"]) not in played_keys) for _, r in fix_df.iterrows()]].reset_index(drop=True)

def get_available_pools_for_teams(df_all, home_team, away_team):
    sub = df_all[(df_all["home_team"].isin([home_team, away_team])) | (df_all["away_team"].isin([home_team, away_team]))]
    comps = sorted(sub["competition"].dropna().unique().tolist())
    return ["All Competitions"] + comps

selected_page = option_menu(
    menu_title=None,
    options=["Stat Pack", "Probabilities", "Accumulator", "Results", "Team Stats", "Player Stats", "Import", "Database"],
    icons=["file-earmark-bar-graph", "percent", "layers", "trophy", "shield-shaded", "person-lines-fill", "cloud-upload", "database"],
    default_index=0, orientation="horizontal",
    styles={
        "container": {"padding": "4px 6px", "background-color": "#0f172a", "border-radius": "10px", "max-width": "100%"},
        "icon": {"color": "#38bdf8", "font-size": "13px"},
        "nav-link": {"font-size": "12px", "padding": "8px 8px", "white-space": "nowrap", "text-align": "center", "margin": "0px 2px", "color": "#e2e8f0", "border-radius": "8px"},
        "nav-link-selected": {"background-color": "#2563eb", "color": "#ffffff", "font-weight": "600"},
    }
)
if selected_page == "Stat Pack":
    st.title("📋 Fixture Stat Pack & Expected Stats")
    sel_date_str = render_week_date_bar("sp")
    fix_df = get_unplayed_fixtures()
    LOWER_LEAGUES = {"Championship", "League One", "League Two", "National League"}
    if not fix_df.empty:
        fix_df = fix_df[~fix_df["competition"].isin(LOWER_LEAGUES)]
    df_all = load_team_data("All Competitions")

    if df_all.empty:
        st.info("Go to **Import** first to load match reports and fixture schedules.")
        st.stop()

    day_fix = fix_df[fix_df["date"] == sel_date_str] if not fix_df.empty else pd.DataFrame()
    if day_fix.empty:
        upcoming = fix_df[fix_df["date"] > sel_date_str] if not fix_df.empty else pd.DataFrame()
        if not upcoming.empty:
            nxt = upcoming.iloc[0]
            st.warning(f"📅 **No games scheduled on {sel_date_str}.** Next fixture: **{nxt['home_team']} vs {nxt['away_team']}** ({nxt['competition']}) on **{nxt['date']}**.")
            if st.button(f"Jump to Next Fixture Date ({nxt['date']})", type="primary"):
                jump_to_date("sp", nxt["date"])
        else:
            st.info(f"📅 **No games scheduled on {sel_date_str}** and no future fixtures imported yet.")
        st.stop()

    col_comp, col_f, col_c = st.columns([1.2, 2.3, 1.2])
    day_comps = ["All Competitions"] + sorted(day_fix["competition"].dropna().unique().tolist())
    sel_day_comp = col_comp.selectbox("🏆 Competition", day_comps, key="sp_day_comp")
    filtered_day_fix = day_fix if sel_day_comp == "All Competitions" else day_fix[day_fix["competition"] == sel_day_comp]

    labels = [f"{r['time']} | {r['home_team']} vs {r['away_team']} ({r['competition']})" for _, r in filtered_day_fix.iterrows()]
    chosen = filtered_day_fix.iloc[labels.index(col_f.selectbox(f"⚽ Fixtures on {sel_date_str}", labels, key="sp_fix"))]
    home_team, away_team, f_date, f_time, f_comp, default_ref = chosen["home_team"], chosen["away_team"], chosen["date"], chosen["time"], chosen["competition"], chosen["referee"]

    avail_pools = get_available_pools_for_teams(df_all, home_team, away_team)
    model_pool = col_c.selectbox("Stats Database Pool", avail_pools, key="sp_pool")
    df_pool, p_pool = load_team_data(model_pool), load_player_data(model_pool)

    saved_h_form, saved_h_xi = get_team_default_lineup(home_team)
    saved_a_form, saved_a_xi = get_team_default_lineup(away_team)
    def_h_form = saved_h_form if saved_h_form in FORMATIONS else get_most_used_formation(df_pool, home_team)
    def_a_form = saved_a_form if saved_a_form in FORMATIONS else get_most_used_formation(df_pool, away_team)

    with st.expander("⚙️ Customize Formations, Individual Positions, Referee & Colours", expanded=False):
        r1, r2, r3, r4, r5 = st.columns([1.6, 1, 1, 0.8, 0.8])
        refs = sorted([r for r in df_all["referee"].unique() if r != "Unknown"])
        ref_opts = ([default_ref] if default_ref not in refs else []) + refs + ["Custom..."]
        sel_ref = r1.selectbox("Match Referee", ref_opts)
        if sel_ref == "Custom...":
            sel_ref = r1.text_input("Type Referee Name", value=default_ref)
        h_form = r2.selectbox(f"{home_team} Formation", FORMATIONS, index=FORMATIONS.index(def_h_form), key=f"hform_{home_team}")
        a_form = r3.selectbox(f"{away_team} Formation", FORMATIONS, index=FORMATIONS.index(def_a_form), key=f"aform_{away_team}")
        h_color = r4.color_picker("Home", get_team_color(home_team, "#DC2626"), key=f"hc_{home_team}")
        a_color = r5.color_picker("Away", get_team_color(away_team, "#1D4ED8"), key=f"ac_{away_team}")

        def_h_xi = saved_h_xi if (saved_h_xi and h_form == saved_h_form) else get_default_xi_slots(p_pool, home_team, h_form)
        def_a_xi = saved_a_xi if (saved_a_xi and a_form == saved_a_form) else get_default_xi_slots(p_pool, away_team, a_form)
        h_all_p = sorted(p_pool[p_pool["squad"] == home_team]["player"].unique())
        a_all_p = sorted(p_pool[p_pool["squad"] == away_team]["player"].unique())
        h_slots = FORMATION_SLOTS.get(h_form, FORMATION_SLOTS["4-2-3-1"])
        a_slots = FORMATION_SLOTS.get(a_form, FORMATION_SLOTS["4-2-3-1"])

        c_h, c_a = st.columns(2)
        hp_use, ap_use = [], []
        with c_h:
            badge_h = " *(Saved Default)*" if saved_h_xi else ""
            st.markdown(f"**{home_team} Starting XI ({h_form})**{badge_h}")
            for idx, sl in enumerate(h_slots):
                if h_all_p:
                    def_p = def_h_xi[idx] if idx < len(def_h_xi) and def_h_xi[idx] in h_all_p else h_all_p[0]
                    hp_use.append(st.selectbox(f"{sl}", h_all_p, index=h_all_p.index(def_p), key=f"hpos_{home_team}_{h_form}_{idx}"))
            bh1, bh2 = st.columns(2)
            if bh1.button(f"💾 Save {home_team} Lineup", key=f"save_h_{home_team}", use_container_width=True):
                save_team_default_lineup(home_team, h_form, hp_use)
                st.success(f"Saved {home_team} default lineup for all future fixtures!")
            if saved_h_xi and bh2.button("🔄 Reset to Auto-XI", key=f"rst_h_{home_team}", use_container_width=True):
                delete_team_default_lineup(home_team)
                st.rerun()

        with c_a:
            badge_a = " *(Saved Default)*" if saved_a_xi else ""
            st.markdown(f"**{away_team} Starting XI ({a_form})**{badge_a}")
            for idx, sl in enumerate(a_slots):
                if a_all_p:
                    def_p = def_a_xi[idx] if idx < len(def_a_xi) and def_a_xi[idx] in a_all_p else a_all_p[0]
                    ap_use.append(st.selectbox(f"{sl}", a_all_p, index=a_all_p.index(def_p), key=f"apos_{away_team}_{a_form}_{idx}"))
            ba1, ba2 = st.columns(2)
            if ba1.button(f"💾 Save {away_team} Lineup", key=f"save_a_{away_team}", use_container_width=True):
                save_team_default_lineup(away_team, a_form, ap_use)
                st.success(f"Saved {away_team} default lineup for all future fixtures!")
            if saved_a_xi and ba2.button("🔄 Reset to Auto-XI", key=f"rst_a_{away_team}", use_container_width=True):
                delete_team_default_lineup(away_team)
                st.rerun()

    h_stats, a_stats = get_team_summary_stats(df_pool, home_team), get_team_summary_stats(df_pool, away_team)
    if not h_stats or not a_stats:
        st.warning(f"Not enough match data in '{model_pool}' for {home_team} or {away_team} yet.")
        st.stop()

    html = build_broadcast_statpack_html(
        home_team, away_team, f_comp, f_date, f_time, sel_ref, h_stats, a_stats,
        get_referee_card_data(df_pool, sel_ref),
        get_player_prop_rows(p_pool, home_team, hp_use),
        get_player_prop_rows(p_pool, away_team, ap_use),
        get_pitch_players_data(p_pool, home_team, hp_use), h_form,
        get_pitch_players_data(p_pool, away_team, ap_use), a_form,
        calculate_match_poisson(df_pool, home_team, away_team, sel_ref), h_color, a_color
    )
    st.markdown(html, unsafe_allow_html=True)
    if st.button("📸 Prepare Stat Pack PNG", type="primary"):
        png_data = html_to_png_bytes(html, width=1380, height=1720)
        st.download_button("⬇️ Download Stat Pack (.PNG)", png_data, f"StatPack_{home_team}_vs_{away_team}_{f_date}.png".replace(" ", "_"), "image/png")
elif selected_page == "Probabilities":
    st.title("📊 Poisson Probabilities & 100% Hit Rate Shortlist")
    sel_date_str = render_week_date_bar("prob")
    fix_df = get_unplayed_fixtures()
    df_all = load_team_data("All Competitions")

    if df_all.empty:
        st.info("Import match reports first.")
        st.stop()

    day_fix = fix_df[fix_df["date"] == sel_date_str] if not fix_df.empty else pd.DataFrame()
    if day_fix.empty:
        upcoming = fix_df[fix_df["date"] > sel_date_str] if not fix_df.empty else pd.DataFrame()
        if not upcoming.empty:
            nxt = upcoming.iloc[0]
            st.warning(f"📅 **No games scheduled on {sel_date_str}.** Next fixture: **{nxt['home_team']} vs {nxt['away_team']}** on **{nxt['date']}**.")
            if st.button(f"Jump to Next Fixture Date ({nxt['date']})", type="primary", key="jump_prob"):
                jump_to_date("prob", nxt["date"])
        else:
            st.info(f"📅 **No games scheduled on {sel_date_str}.**")
        st.stop()

    c_comp, c1, c2 = st.columns([1.2, 2.3, 1.2])
    day_comps = ["All Competitions"] + sorted(day_fix["competition"].dropna().unique().tolist())
    default_idx = day_comps.index("Premier League") if "Premier League" in day_comps else 0
    sel_day_comp = c_comp.selectbox("🏆 Competition", day_comps, index=default_idx, key="prob_day_comp")
    filtered_day_fix = day_fix if sel_day_comp == "All Competitions" else day_fix[day_fix["competition"] == sel_day_comp]

    labels = [f"{r['time']} | {r['home_team']} vs {r['away_team']} ({r['competition']})" for _, r in filtered_day_fix.iterrows()]
    chosen = filtered_day_fix.iloc[labels.index(c1.selectbox(f"⚽ Fixtures on {sel_date_str}", labels, key="prob_fix"))]
    home_team, away_team, f_date, f_time, f_comp, default_ref = chosen["home_team"], chosen["away_team"], chosen["date"], chosen["time"], chosen["competition"], chosen["referee"]

    avail_pools = get_available_pools_for_teams(df_all, home_team, away_team)
    pool_idx = avail_pools.index("Premier League") if "Premier League" in avail_pools else 0
    model_pool = c2.selectbox("Stats Database Pool", avail_pools, index=pool_idx, key="prob_pool")


    df_pool, p_pool = load_team_data(model_pool), load_player_data(model_pool)
    pois = calculate_match_poisson(df_pool, home_team, away_team, default_ref)
    if not pois:
        st.warning("Not enough completed matches in this database pool to calculate probabilities.")
        st.stop()

    st.subheader("🎯 Best Probabilities & Last 5 Hit Rates")
    f1, f2, f3 = st.columns([1.5, 1.5, 1])
    search_txt = f1.text_input("Search markets (e.g. Corners, 2+ Goals, Fouls)...")
    side_filter = f2.selectbox("Side Filter", ["All", "Home Team Stats", "Away Team Stats", "Match Totals"])
    stat_filter = f3.pills("Stat Category", ["All", "Goals", "Shots", "SonT", "Corners", "Fouls", "Cards", "Offsides"], default="All")

    probs_df = generate_all_market_probabilities(df_pool, home_team, away_team, pois)
    view_df = probs_df.copy()
    if side_filter != "All":
        view_df = view_df[view_df["Side"] == side_filter]
    if stat_filter and stat_filter != "All":
        view_df = view_df[view_df["Stat"] == stat_filter]
    if search_txt.strip():
        view_df = view_df[view_df["Market"].str.contains(search_txt.strip(), case=False, na=False)]
    export_df = view_df.copy()
    pois_res = calculate_match_poisson(df_pool, home_team, away_team, default_ref)
    if isinstance(pois_res, dict):
        # Support standard key names returned by calculate_match_poisson
        h_p = pois_res.get("home_win", pois_res.get("home_prob", pois_res.get("p_home", 0)))
        d_p = pois_res.get("draw", pois_res.get("draw_prob", pois_res.get("p_draw", 0)))
        a_p = pois_res.get("away_win", pois_res.get("away_prob", pois_res.get("p_away", 0)))
        # Convert 0-1 floats to percentages if needed
        if h_p <= 1.0 and d_p <= 1.0 and a_p <= 1.0:
            h_p, d_p, a_p = h_p * 100.0, d_p * 100.0, a_p * 100.0
        if (h_p + d_p + a_p) > 0:
            extra_1x2 = pd.DataFrame([
                {"Market": f"Match Result - {home_team} (Home)", "Poisson %": round(h_p, 1)},
                {"Market": "Match Result - Draw", "Poisson %": round(d_p, 1)},
                {"Market": f"Match Result - {away_team} (Away)", "Poisson %": round(a_p, 1)},
            ])
            export_df = pd.concat([extra_1x2, export_df], ignore_index=True)

    export_df.insert(0, "Match", f"{home_team} vs {away_team}")
    st.download_button(
        "📥 Export All Markets CSV (for Betfair Analyzer)",
        data=export_df.to_csv(index=False).encode("utf-8"),
        file_name=f"All_Markets_{home_team}_vs_{away_team}.csv".replace(" ", "_"),
        mime="text/csv"
    )


    rows_html = ""
    for _, r in view_df.head(60).iterrows():
        pct = float(r["Poisson %"])
        bar_col = "#16a34a" if pct >= 80 else ("#2563eb" if pct >= 60 else "#64748b")
        rows_html += (
            f"<tr style='border-bottom:1px solid #e2e8f0;'>"
            f"<td style='text-align:left;padding:7px 12px;font-weight:600;color:#0f172a;width:38%;'>{r['Market']}</td>"
            f"<td style='text-align:center;padding:7px 8px;font-size:12px;color:#334155;width:19%;white-space:nowrap;'>{r['Home L5 Hit Rate']}</td>"
            f"<td style='text-align:center;padding:7px 8px;font-size:12px;color:#334155;width:19%;white-space:nowrap;'>{r['Away L5 Hit Rate']}</td>"
            f"<td style='padding:7px 12px;width:24%;'>"
            f"<div style='display:flex;align-items:center;gap:8px;'>"
            f"<div style='flex:1;height:8px;background:#e2e8f0;border-radius:4px;overflow:hidden;'>"
            f"<div style='width:{pct:.1f}%;height:100%;background:{bar_col};'></div></div>"
            f"<span style='font-weight:700;font-size:12px;color:#0f172a;min-width:44px;text-align:right;'>{pct:.1f}%</span>"
            f"</div></td></tr>"
        )
    if not rows_html:
        rows_html = "<tr><td colspan='4' style='padding:14px;color:#64748b;'>No markets match your current filters.</td></tr>"

    st.markdown(
        "<div style='max-height:420px;overflow-y:auto;background:#fff;border-radius:10px;border:1px solid #cbd5e1;box-shadow:0 1px 3px rgba(0,0,0,0.06);margin-bottom:16px;'>"
        "<table style='width:100%;table-layout:fixed;border-collapse:collapse;text-align:center;font-family:Segoe UI,Arial,sans-serif;font-size:12.5px;'>"
        "<thead style='position:sticky;top:0;background:#f8fafc;color:#475569;border-bottom:1px solid #cbd5e1;z-index:2;'>"
        "<tr><th style='text-align:left;padding:8px 12px;width:38%;'>Market</th><th style='text-align:center;padding:8px 8px;width:19%;'>Home L5 Hit Rate</th><th style='text-align:center;padding:8px 8px;width:19%;'>Away L5 Hit Rate</th><th style='text-align:center;padding:8px 12px;width:24%;'>Poisson Chance</th></tr>"
        f"</thead><tbody>{rows_html}</tbody></table></div>",
        unsafe_allow_html=True
    )

    h_hdr, h_ctrl = st.columns([2.5, 1])
    h_hdr.subheader("🔥 100% & 80%+ Last-5 Hit Rate Shortlist")
    min_p_apps = h_ctrl.selectbox("Min Player Apps", [1, 2, 3, 4, 5], index=1, format_func=lambda x: f"{x}+ Apps")

    m_100 = probs_df[probs_df["Both_100"]][["Market", "Home L5 Hit Rate", "Away L5 Hit Rate", "Poisson %"]]
    m_80 = probs_df[(~probs_df["Both_100"]) & (probs_df["Comb_HR"] >= 80)][["Market", "Home L5 Hit Rate", "Away L5 Hit Rate", "Poisson %"]]

    p_all_80 = get_player_props_by_hit_rate(p_pool, home_team, away_team, min_rate=80, min_apps=min_p_apps)
    p_100 = p_all_80[p_all_80["Hit_Rate"] == 100].reset_index(drop=True)
    p_80 = p_all_80[(p_all_80["Hit_Rate"] >= 80) & (p_all_80["Hit_Rate"] < 100)].reset_index(drop=True)

    shortlist_html = build_100_pct_shortlist_html(
        home_team, away_team, f_comp, f_date, f_time, m_100, m_80, p_100, p_80,
        get_team_color(home_team, "#DC2626"), get_team_color(away_team, "#1D4ED8")
    )
    st.markdown(shortlist_html, unsafe_allow_html=True)

    max_rows = max(len(m_100) + len(m_80), len(p_100) + len(p_80), 6)
    dyn_height = 290 + (max_rows * 31)
    if st.button("📸 Prepare 100% & 80%+ Shortlist PNG", type="primary"):
        png_data = html_to_png_bytes(shortlist_html, width=1240, height=dyn_height)
        st.download_button("⬇️ Download Shortlist (.PNG)", png_data, f"Shortlist_100_80_{home_team}_vs_{away_team}_{f_date}.png".replace(" ", "_"), "image/png")

    st.divider()
    st.subheader("🛠️ Single-Match Bet Builder (Andy's Bet Club Odds)")
    sb1, sb2 = st.columns([2.2, 1.1])
    sm_target = sb1.slider("Target Builder Odds", min_value=1.50, max_value=15.00, value=3.50, step=0.25, format="%.2f", key="sm_target")
    fetch_sm = sb2.button("⚡ Sync Match Odds", key="btn_sm_odds", type="primary", use_container_width=True)

    with st.expander("📋 Backup: Paste Match Bet Builder Source (Ctrl+U, Ctrl+A, Ctrl+C)", expanded=False):
        sm_paste = st.text_area("Paste page source here if auto-sync is blocked", height=100, key="sm_paste")
        if st.button("Import Pasted Match Odds", key="btn_sm_paste"):
            _, msg = fetch_abc_match_odds(home_team, away_team, f_date, force_refresh=True, pasted_html=sm_paste)
            st.toast(msg)
            st.rerun()

    if fetch_sm:
        _, msg = fetch_abc_match_odds(home_team, away_team, f_date, force_refresh=True)
        st.toast(msg)

    active_m_odds, _ = fetch_abc_match_odds(home_team, away_team, f_date, force_refresh=False)
    sm_pick = build_single_match_builder(probs_df, home_team, away_team, active_m_odds, target_odds=sm_target, player_props_df=p_all_80)
    if sm_pick:
        legs, est_total, comb_prob = sm_pick
        legs_html = "".join([
            f"<div style='display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid #e2e8f0;font-size:13px;'>"
            f"<span><b>{lg['market']}</b> <small style='color:#64748b;'>(Poisson {lg['poisson']:.0f}%)</small></span>"
            f"<span style='background:#0f172a;color:#fff;padding:2px 8px;border-radius:6px;font-weight:700;'>{lg['odds']:.2f}</span></div>"
            for lg in legs
        ])
        st.markdown(
            f"<div style='background:#fff;border-radius:10px;padding:12px 16px;border-left:5px solid #2563eb;box-shadow:0 1px 3px rgba(0,0,0,0.08);'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;'>"
            f"<span style='font-weight:800;font-size:15px;color:#0f172a;'>{home_team} vs {away_team} — {len(legs)}-Leg Builder</span>"
            f"<span style='background:#16a34a;color:#fff;padding:4px 12px;border-radius:14px;font-weight:800;font-size:13px;'>Builder Odds: ~{est_total:.2f} (Prob {comb_prob:.1f}%)</span></div>"
            f"{legs_html}</div>",
            unsafe_allow_html=True
        )
    else:
        st.info("Click **⚡ Sync Match Odds** (or paste the Bet Builder page source above) to generate a combination.")

elif selected_page == "Accumulator":
    st.title("🎯 Hit Rate & Poisson Accumulator & Bet Builder")
    sel_date_str = render_week_date_bar("acc")
    fix_df = get_unplayed_fixtures()
    df_pool = load_team_data("All Competitions")
    if fix_df.empty or df_pool.empty:
        st.info("Import your Scores & Fixtures schedule and completed match reports first.")
        st.stop()

    s1, s2, s3 = st.columns([1.4, 1.4, 1.2])
    slate_win = s1.selectbox("📅 Slate Window", ["Single Day", "Full Weekend / 3-Day Slate", "Current Week (7 Days)"], key="acc_win")
    acca_mode = s2.selectbox("🎲 Builder Type", ["All Markets", "Results Only", "Goals Only"], key="acc_mode")
    fetch_acc_btn = s3.button("⚡ Sync Acca Odds", type="primary", use_container_width=True)

    d_start = datetime.date.fromisoformat(sel_date_str)
    if slate_win == "Full Weekend / 3-Day Slate":
        d_end = d_start + datetime.timedelta(days=2)
    elif slate_win == "Current Week (7 Days)":
        d_end = d_start + datetime.timedelta(days=6)
    else:
        d_end = d_start

    slate = fix_df[(fix_df["date"] >= d_start.strftime("%Y-%m-%d")) & (fix_df["date"] <= d_end.strftime("%Y-%m-%d"))]
    if slate.empty:
        upcoming = fix_df[fix_df["date"] > sel_date_str]
        if not upcoming.empty:
            nxt = upcoming.iloc[0]
            st.warning(f"📅 **No games scheduled in this window.** Next matchday is **{nxt['date']}** ({nxt['competition']}).")
            if st.button(f"Jump to Next Matchday ({nxt['date']})", type="primary"):
                jump_to_date("acc", nxt["date"])
        else:
            st.info("📅 **No games scheduled in this window.**")
        st.stop()

    with st.expander("📋 Backup: Paste Acca Stats Page Source (Ctrl+U, Ctrl+A, Ctrl+C)", expanded=False):
        acc_paste = st.text_area("Paste page source here if auto-sync is blocked", height=100, key="acc_paste")
        if st.button("Import Pasted Acca Odds", key="btn_acc_paste"):
            _, msg = fetch_abc_acca_odds(slate, force_refresh=True, pasted_html=acc_paste)
            st.toast(msg)
            st.rerun()

    if fetch_acc_btn:
        _, msg = fetch_abc_acca_odds(slate, force_refresh=True)
        st.toast(msg)

    active_odds_map, _ = fetch_abc_acca_odds(slate, force_refresh=False)

    r1_c1, r1_c2, r1_c3 = st.columns([1.2, 1.4, 1.4])
    mkt_filter = r1_c1.selectbox("Markets", ["All", "Goals", "Corners", "Cards", "Result"])
    comp_opts = ["All Competitions"] + sorted(slate["competition"].unique().tolist())
    sel_comp = r1_c2.selectbox("Competitions", comp_opts)
    scope_mode = r1_c3.selectbox("Last 5 Form Scope", ["All Matches (Last 5)", "Home / Away Split (Last 5)"])

    r2_c1, r2_c2 = st.columns(2)
    min_hr = r2_c1.slider("Min. Hit Rate %", min_value=50, max_value=100, value=80, step=10, format="%d%%")
    min_pois = r2_c2.slider("Min. Poisson Chance %", min_value=0, max_value=95, value=60, step=5, format="%d%%")
    live_only_toggle = st.toggle("✅ Show Only Markets With Live Odds", value=False, key="acc_live_only")

    feed_df = generate_slate_accumulator_feeds(slate, df_pool, calculate_match_poisson, venue_split=(scope_mode.startswith("Home")))
    if feed_df.empty:
        st.warning("Not enough completed match data for these teams to generate hit rates yet.")
        st.stop()

    priced_df = attach_odds_to_feed(feed_df, active_odds_map)
    if sel_comp != "All Competitions":
        priced_df = priced_df[priced_df["comp"] == sel_comp]

    st.subheader(f"🤖 Auto Bet Builders ({acca_mode} • {slate_win})")
    builders = build_multi_match_builders(priced_df, market_mode=acca_mode)
    b_cols = st.columns(3)
    for col_box, (b_title, _, b_data) in zip(b_cols, builders):
        with col_box:
            if b_data:
                combo, tot_o, comb_p = b_data
                legs_html = "".join([
                    f"<div style='padding:5px 0;border-bottom:1px solid #e2e8f0;font-size:12px;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;'><b>{c['title']}</b><span style='font-weight:800;color:#2563eb;'>{c['odds']:.2f}</span></div>"
                    f"<div style='font-size:11px;color:#475569;'>{c['fixture']} &bull; <span style='background:#e0f2fe;color:#0369a1;padding:1px 5px;border-radius:4px;font-weight:700;'>{c['bookmaker']}</span> (L5 {c['hit_rate']}%)</div></div>"
                    for c in combo
                ])
                st.markdown(
                    f"<div style='background:#fff;border-radius:10px;padding:10px 12px;border-top:4px solid #0f172a;box-shadow:0 1px 3px rgba(0,0,0,0.08);height:100%;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>"
                    f"<span style='font-weight:800;font-size:13px;color:#0f172a;'>{b_title}</span>"
                    f"<span style='background:#16a34a;color:#fff;padding:2px 8px;border-radius:10px;font-weight:800;font-size:12px;'>{tot_o:.2f}</span></div>"
                    f"{legs_html}</div>",
                    unsafe_allow_html=True
                )
            else:
                st.info(f"{b_title}: Click **⚡ Sync Acca Odds** (or paste page source) to build.")

    st.divider()
    if live_only_toggle:
        filtered = priced_df[priced_df["is_live"]].copy()
    else:
        filtered = priced_df[(priced_df["hit_rate"] >= min_hr) & (priced_df["poisson"] >= min_pois)].copy()
    if mkt_filter != "All":
        filtered = filtered[filtered["category"] == mkt_filter]

    filtered = filtered.sort_values(["hit_rate", "poisson"], ascending=[False, False]).reset_index(drop=True)
    st.caption(f"Showing **{len(filtered)}** of {len(priced_df)} markets • {scope_mode}")

    h_col1, h_col2, h_col3, h_col4, h_col5, h_col6 = st.columns([0.7, 2.5, 2.1, 1.0, 1.0, 0.9])
    h_col1.markdown("**Kick Off**")
    h_col2.markdown("**Bet / Fixture**")
    h_col3.markdown("**Form Breakdown**")
    h_col4.markdown("**Hit Rate**")
    h_col5.markdown("**Poisson %**")
    h_col6.markdown("**Odds**")
    st.divider()

    for idx, r in filtered.iterrows():
        c1, c2, c3, c4, c5, c6 = st.columns([0.7, 2.5, 2.1, 1.0, 1.0, 0.9])
        c1.markdown(f"<div style='padding-top:10px;color:#475569;font-weight:600;'>{r['time']}</div>", unsafe_allow_html=True)
        c2.markdown(
            f"<div style='font-size:15px;font-weight:700;color:#0f172a;'>{r['title']}</div>"
            f"<div style='font-size:13px;color:#334155;'>{r['fixture']}</div>"
            f"<div style='font-size:11.5px;color:#64748b;'>{r['comp']} &bull; {r['category']}</div>",
            unsafe_allow_html=True
        )
        with c3:
            with st.expander("📊 Show stats"):
                st.markdown(f"<div style='font-size:12px;line-height:1.7;'><div><b>{r['exp_txt']}</b></div><div>{r['h_lbl']}: {r['h_dots']}</div><div>{r['a_lbl']}: {r['a_dots']}</div></div>", unsafe_allow_html=True)
        hr_col = "#16a34a" if r["hit_rate"] == 100 else ("#0ea5e9" if r["hit_rate"] >= 80 else "#f59e0b")
        p_col = "#16a34a" if r["poisson"] >= 75 else ("#2563eb" if r["poisson"] >= 60 else "#64748b")
        o_bg = "#0f172a" if r["is_live"] else "#64748b"
        c4.markdown(f"<div style='display:flex;align-items:center;gap:6px;padding-top:6px;'><div style='width:42px;height:42px;border-radius:50%;border:3.5px solid {hr_col};display:flex;align-items:center;justify-content:center;font-size:11.5px;font-weight:800;color:#0f172a;'>{r['hit_rate']}%</div></div>", unsafe_allow_html=True)
        c5.markdown(f"<div style='display:flex;align-items:center;gap:6px;padding-top:6px;'><div style='width:46px;height:42px;border-radius:10px;background:{p_col};color:#fff;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:800;'>{r['poisson']:.0f}%</div></div>", unsafe_allow_html=True)
        c6.markdown(f"<div style='padding-top:6px;text-align:center;'><div style='background:{o_bg};color:#fff;padding:4px 6px;border-radius:8px;font-weight:800;font-size:12.5px;'>{r['odds']:.2f}</div><div style='font-size:10px;font-weight:700;color:#0369a1;margin-top:2px;'>{r['bookmaker']}</div></div>", unsafe_allow_html=True)
        st.markdown("<hr style='margin:6px 0;border:none;border-top:1px solid #e2e8f0;'>", unsafe_allow_html=True)
elif selected_page == "Results":
    st.title("🏆 Completed Match Results & Standings")
    df_all_res = load_team_data("All Competitions")
    if df_all_res.empty:
        st.info("No completed match reports imported yet.")
        st.stop()

    res_comps = sorted(df_all_res["competition"].dropna().unique().tolist())
    def_idx = res_comps.index("Premier League") if "Premier League" in res_comps else 0
    f_col1, f_col2 = st.columns([1.4, 1])
    sel_res_comp = f_col1.selectbox("🏆 Select Competition", res_comps, index=def_idx, key="res_comp_sel")
    df_comp = df_all_res[df_all_res["competition"] == sel_res_comp]

    chron = df_comp.sort_values("date", ascending=True).copy()
    team_gp = {}
    mws = []
    for _, r in chron.iterrows():
        ht, at = r["home_team"], r["away_team"]
        mw = max(team_gp.get(ht, 0), team_gp.get(at, 0)) + 1
        team_gp[ht] = mw
        team_gp[at] = mw
        mws.append(mw)
    chron["MW"] = mws

    avail_mws = sorted(chron["MW"].unique().tolist(), reverse=True)
    mw_opts = [f"Matchweek {m}" for m in avail_mws] + ["All Matchweeks"]
    sel_mw_lbl = f_col2.selectbox("📅 Matchweek", mw_opts, index=0, key="res_mw_sel")

    if sel_mw_lbl == "All Matchweeks":
        df_res = chron.sort_values("date", ascending=False).reset_index(drop=True)
    else:
        mw_num = int(sel_mw_lbl.replace("Matchweek ", ""))
        df_res = chron[chron["MW"] == mw_num].sort_values("date", ascending=False).reset_index(drop=True)

    show_table = sel_res_comp not in ["FA Cup", "EFL Cup"]
    if show_table:
        col_cards, col_tbl = st.columns([1.25, 1])
    else:
        col_cards = st.container()

    def stat_bar_row(label, hv, av, hcol, acol):
        tot = max(hv + av, 1)
        hp = (hv / tot) * 100
        ap = (av / tot) * 100
        return (
            f"<div style='margin-bottom:8px;'>"
            f"<div style='display:flex;justify-content:space-between;font-size:12px;font-weight:700;color:#0f172a;margin-bottom:3px;'>"
            f"<span>{hv}</span><span style='color:#475569;font-weight:600;'>{label}</span><span>{av}</span></div>"
            f"<div style='display:flex;gap:4px;height:7px;'>"
            f"<div style='flex:1;background:#e2e8f0;border-radius:4px;display:flex;justify-content:flex-end;overflow:hidden;'>"
            f"<div style='width:{hp:.1f}%;background:{hcol};border-radius:4px;'></div></div>"
            f"<div style='flex:1;background:#e2e8f0;border-radius:4px;display:flex;justify-content:flex-start;overflow:hidden;'>"
            f"<div style='width:{ap:.1f}%;background:{acol};border-radius:4px;'></div></div>"
            f"</div></div>"
        )

    with col_cards:
        st.subheader(f"📋 {sel_mw_lbl} ({len(df_res)} matches)")
        for idx, r in df_res.iterrows():
            hc = get_team_color(r["home_team"], "#0f172a")
            ac = get_team_color(r["away_team"], "#dc2626")
            st.markdown(
                f"<div style='background:#fff;border-radius:8px;padding:7px 12px;border-left:4px solid {hc};border-right:4px solid {ac};box-shadow:0 1px 2px rgba(0,0,0,0.07);margin-bottom:2px;'>"
                f"<div style='display:flex;justify-content:space-between;font-size:10.5px;color:#64748b;margin-bottom:3px;'>"
                f"<span><b>MW {r['MW']}</b> &bull; {r['competition']} &bull; {r['date']}</span>"
                f"<span>Ref: {r['referee']}</span></div>"
                f"<div style='display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px;'>"
                f"<div style='text-align:right;font-size:14px;font-weight:700;color:#0f172a;'>{r['home_team']}</div>"
                f"<div style='background:#0f172a;color:#fff;padding:2px 10px;border-radius:6px;font-size:14px;font-weight:800;'>{r['home_goals']} - {r['away_goals']}</div>"
                f"<div style='text-align:left;font-size:14px;font-weight:700;color:#0f172a;'>{r['away_team']}</div>"
                f"</div></div>",
                unsafe_allow_html=True
            )
            with st.expander("📊 Match Stats"):
                bars_html = (
                    stat_bar_row("Total Shots", int(r["home_shots"]), int(r["away_shots"]), hc, ac)
                    + stat_bar_row("Shots on Target", int(r["home_sot"]), int(r["away_sot"]), hc, ac)
                    + stat_bar_row("Corners", int(r["home_corners"]), int(r["away_corners"]), hc, ac)
                    + stat_bar_row("Fouls", int(r["home_fouls"]), int(r["away_fouls"]), hc, ac)
                    + stat_bar_row("Total Cards", int(r["home_total_cards"]), int(r["away_total_cards"]), hc, ac)
                    + stat_bar_row("Offsides", int(r["home_offsides"]), int(r["away_offsides"]), hc, ac)
                )
                st.markdown(f"<div style='padding:4px 6px;'>{bars_html}</div>", unsafe_allow_html=True)

    if show_table:
        with col_tbl:
            st.subheader(f"📊 {sel_res_comp} Table")
            standings = {}
            for _, r in chron.iterrows():
                ht, at = r["home_team"], r["away_team"]
                hg, ag = int(r["home_goals"]), int(r["away_goals"])
                for t in (ht, at):
                    if t not in standings:
                        standings[t] = {"Team": t, "P": 0, "W": 0, "D": 0, "L": 0, "GF": 0, "GA": 0, "Pts": 0, "Form": []}
                if sel_res_comp == "Champions League" and (standings[ht]["P"] >= 8 or standings[at]["P"] >= 8):
                    continue
                standings[ht]["P"] += 1
                standings[at]["P"] += 1
                standings[ht]["GF"] += hg
                standings[ht]["GA"] += ag
                standings[at]["GF"] += ag
                standings[at]["GA"] += hg
                if hg > ag:
                    standings[ht]["W"] += 1
                    standings[ht]["Pts"] += 3
                    standings[ht]["Form"].append("W")
                    standings[at]["L"] += 1
                    standings[at]["Form"].append("L")
                elif ag > hg:
                    standings[at]["W"] += 1
                    standings[at]["Pts"] += 3
                    standings[at]["Form"].append("W")
                    standings[ht]["L"] += 1
                    standings[ht]["Form"].append("L")
                else:
                    standings[ht]["D"] += 1
                    standings[ht]["Pts"] += 1
                    standings[ht]["Form"].append("D")
                    standings[at]["D"] += 1
                    standings[at]["Pts"] += 1
                    standings[at]["Form"].append("D")

            t_rows = []
            for t, s in standings.items():
                gd = s["GF"] - s["GA"]
                f_recent = s["Form"][-5:]
                l5 = "".join([
                    ("🟢\u0332" if x == "W" else ("⚪\u0332" if x == "D" else "🔴\u0332")) if idx == len(f_recent) - 1
                    else ("🟢" if x == "W" else ("⚪" if x == "D" else "🔴"))
                    for idx, x in enumerate(f_recent)
                ])
                t_rows.append({"Team": t, "P": s["P"], "W": s["W"], "D": s["D"], "L": s["L"], "GD": gd, "Pts": s["Pts"], "Last 5": l5})
            t_df = pd.DataFrame(t_rows).sort_values(["Pts", "GD", "W"], ascending=[False, False, False]).reset_index(drop=True)
            t_df.index = t_df.index + 1
            full_h = (len(t_df) + 1) * 35 + 8
            st.dataframe(t_df, use_container_width=True, height=full_h)
elif selected_page == "Team Stats":
    st.title("📈 Team Hit Rates & Last 5 Form")
    c1, c2, c3 = st.columns(3)
    df_all = load_team_data(c1.selectbox("Competition", ["All Competitions"] + COMPETITIONS))
    if df_all.empty:
        st.stop()
    sel_team = c2.selectbox("Team", sorted(set(df_all["home_team"]).union(set(df_all["away_team"]))))
    logs = get_team_match_logs(df_all, sel_team, c3.selectbox("Venue", ["All Games", "Home Only", "Away Only"]))
    t = st.columns(7)
    g_ln, sh_ln, sot_ln, cor_ln, fl_ln, crd_ln, off_ln = t[0].number_input("Goals",1,10,1), t[1].number_input("Shots",1,40,12), t[2].number_input("SoT",1,20,4), t[3].number_input("Corners",1,20,5), t[4].number_input("Fouls",1,30,10), t[5].number_input("Cards",1,10,2), t[6].number_input("Offsides",1,15,2)
    cfg = [("Team Goals", f"{g_ln}+ Goals", g_ln, False), ("BTTS", "BTTS Yes", 1, True), ("Match Goals", "O2.5 Goals", 3, False), ("Team Shots", f"{sh_ln}+ Shots", sh_ln, False), ("Team SoT", f"{sot_ln}+ SoT", sot_ln, False), ("Team Corners", f"{cor_ln}+ Corners", cor_ln, False), ("Team Fouls", f"{fl_ln}+ Fouls", fl_ln, False), ("Team Cards", f"{crd_ln}+ Cards", crd_ln, False), ("Team Offsides", f"{off_ln}+ Offsides", off_ln, False)]
    st.dataframe(pd.DataFrame([{"Stat": lbl, "Hit Rate": f"{((logs[col]==1 if b else logs[col]>=th).mean()*100):.1f}%", "Avg": f"{logs[col].mean():.2f}", "Last 5": format_form_dots(logs[col], th, b)[0], "Numbers": format_form_dots(logs[col], th, b)[1]} for col, lbl, th, b in cfg]), use_container_width=True, hide_index=True)

elif selected_page == "Player Stats":
    st.title("🏃 Player Hit Rates & Last 5 Form")
    c1, c2, c3, c4 = st.columns(4)
    p_df = load_player_data(c1.selectbox("Competition", ["All Competitions"] + COMPETITIONS))
    if p_df.empty:
        st.stop()
    sq = c2.selectbox("Squad", sorted(p_df["squad"].unique()))
    mm = c3.slider("Min Mins", 0, 90, 45, 5)
    sc = c4.selectbox("Stat", ["Shots", "Shots on Target (SoT)", "Fouls Committed", "Fouls Won"])
    col_m = {"Shots": "shots", "Shots on Target (SoT)": "sot", "Fouls Committed": "fouls_committed", "Fouls Won": "fouls_won"}[sc]
    ln = st.radio("Line:", [1, 2, 3, 4], horizontal=True, format_func=lambda x: f"{x}+ {sc}")
    sub = p_df[(p_df["squad"] == sq) & (p_df["minutes"] >= mm)]
    st.dataframe(pd.DataFrame([{"Player": pn, "Apps": len(g), "Hit Rate": f"{((g[col_m]>=ln).mean()*100):.1f}% ({(g[col_m]>=ln).sum()}/{len(g)})", "Avg": f"{g[col_m].mean():.2f}", "Last 5": format_form_dots(g.sort_values('date')[col_m], ln)[0], "Numbers": format_form_dots(g.sort_values('date')[col_m], ln)[1]} for pn, g in sub.groupby("player")]), use_container_width=True, hide_index=True)

elif selected_page == "Import":
    st.title("📥 Import FBref Match Reports & Fixture Schedules")
    t1, t2 = st.tabs(["1. Import Completed Match Report", "2. Import Full Scores & Fixtures Schedule"])
    with t1:
        cm = st.selectbox("Competition", COMPETITIONS, key="cm")
        rm = st.text_area("Paste Match Report Page Source (Ctrl+U, Ctrl+A, Ctrl+C)", height=180)
        if st.button("Import Match Report", type="primary"):
            try:
                st.success(parse_fbref_html(rm, cm))
            except Exception as e:
                st.error(f"Error: {e}")
    with t2:
        cf = st.selectbox("Competition", COMPETITIONS, key="cf")
        rf = st.text_area("Paste Scores & Fixtures Page Source (Ctrl+U, Ctrl+A, Ctrl+C)", height=180)
        if st.button("Import Fixture Schedule", type="primary"):
            try:
                st.success(parse_fbref_fixtures_html(rf, cf))
            except Exception as e:
                st.error(f"Error: {e}")

elif selected_page == "Database":
    st.title("🗄️ Database Records")
    if st.button("🕒 Fix European Kick-Off Times to UK Time (-1 hr)"):
        conn = get_db_connection()
        euro_comps = ("Champions League", "Europa League", "Conference League", "La Liga", "Serie A", "Bundesliga", "Ligue 1")
        rows = read_sql_df("SELECT fixture_key, time, competition FROM fixtures")
        for _, r in rows.iterrows():
            if r["competition"] in euro_comps and ":" in str(r["time"]):
                hh, mm = map(int, str(r["time"]).split(":")[:2])
                new_t = f"{(hh - 1) % 24:02d}:{mm:02d}"
                conn.execute("UPDATE fixtures SET time = ? WHERE fixture_key = ?", (new_t, r["fixture_key"]))
        conn.commit()
        conn.close()
        st.success("Updated European fixture kick-offs to UK time!")
        st.rerun()
    st.subheader("Scheduled Fixtures")
    st.dataframe(read_sql_df("SELECT * FROM fixtures ORDER BY date ASC"), use_container_width=True)
    st.subheader("Completed Team Matches")
    st.dataframe(read_sql_df("SELECT * FROM team_matches ORDER BY date DESC"), use_container_width=True)
    st.subheader("Player Match Logs")
    st.dataframe(read_sql_df("SELECT * FROM player_matches ORDER BY date DESC, squad, minutes DESC"), use_container_width=True)
if st.button("🧹 Remove Mis-Tagged Premier League Duplicates (Lower Leagues)"):
        conn = get_db_connection()
        c = conn.cursor()
        c.execute("""
            DELETE FROM fixtures
            WHERE competition = 'Premier League'
              AND EXISTS (
                  SELECT 1 FROM fixtures f2
                  WHERE f2.competition IN ('Championship', 'League One', 'League Two', 'National League')
                    AND f2.date = fixtures.date
                    AND f2.home_team = fixtures.home_team
                    AND f2.away_team = fixtures.away_team
              )
        """)
        c.execute("""
            DELETE FROM team_matches
            WHERE competition = 'Premier League'
              AND EXISTS (
                  SELECT 1 FROM team_matches tm2
                  WHERE tm2.competition IN ('Championship', 'League One', 'League Two', 'National League')
                    AND tm2.date = team_matches.date
                    AND tm2.home_team = team_matches.home_team
                    AND tm2.away_team = team_matches.away_team
              )
        """)
        conn.commit()
        conn.close()
        st.success("✅ Removed all mis-tagged Premier League duplicates!")
        st.rerun()


