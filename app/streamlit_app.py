"""Big 4 Firm & City Recommender (MVP).

Flow: a 3-step questionnaire -> results (map + ranked metro cards). The user's answers stay
editable in the left sidebar; editing re-ranks immediately. Metros can be saved (☆) and,
once 2+ are saved, compared side by side with a summary driven by the user's priorities.

Run:  streamlit run app/streamlit_app.py   (or ./preview.sh for a live-updating preview)
Reads only data/processed and data/manual. Nothing the user enters is stored.
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _fresh_local_modules() -> None:
    """Reload our own code (app/, recommender/) whenever any of its files changed since it was loaded.

    Streamlit reloads a changed module but not the package that re-exports from it, so after a pull
    `from recommender import UserInputs` could still return the old class (seen with prefer_states).
    Dropping all of our modules from sys.modules when anything changed makes the imports below fresh."""
    files = [*ROOT.glob("recommender/*.py"), *ROOT.glob("recommender/*.yaml"), *ROOT.glob("app/*.py")]
    stamp = max((f.stat().st_mtime_ns for f in files), default=0)
    if getattr(sys, "_case2_code_stamp", None) != stamp:
        for name in [m for m in sys.modules if m in ("app", "recommender") or m.startswith(("app.", "recommender."))]:
            del sys.modules[name]
        sys._case2_code_stamp = stamp


_fresh_local_modules()

# Live preview pulls new code while the app runs. If a rerun lands mid-update (a file half written),
# wait a moment and rerun instead of showing an error. Gives up after 3 tries so real bugs still surface.
try:
    from app.demo_data import demo_tables  # noqa: E402
    from app import style  # noqa: E402
    from app.map_labels import office_tips, zip_tips  # noqa: E402
    from recommender import UserInputs, load_tables, recommend, recommend_codes  # noqa: E402
    from recommender.compare import METRIC, compare_metros, compare_summary, compare_writeup  # noqa: E402
    from recommender.criteria import available_categories, load_criteria  # noqa: E402
    from recommender.schemas import FIRMS, SERVICE_LINES  # noqa: E402
    st.session_state["_import_retries"] = 0
except (ImportError, SyntaxError):
    import importlib
    import time
    tries = st.session_state.get("_import_retries", 0)
    if tries >= 3:
        raise
    st.session_state["_import_retries"] = tries + 1
    for mod in [m for m in sys.modules if m == "app" or m.startswith(("app.", "recommender"))]:
        sys.modules.pop(mod, None)
    importlib.invalidate_caches()
    time.sleep(1.5)
    st.rerun()

st.set_page_config(page_title="Big 4 Firm & City Recommender", page_icon="🗺️", layout="wide")
style.inject()

FIRM_COLORS = {"Deloitte": [134, 188, 37], "PwC": [224, 48, 30], "EY": [255, 230, 0], "KPMG": [0, 51, 141]}
# Priority scale: every priority starts in the middle (3) so the user sets their own emphasis.
LEVELS = {0: "Leave out", 1: "Minor", 2: "Nice to have", 3: "Matters", 4: "Important", 5: "Top priority"}
DEFAULT_LEVEL = 3
TOP_N = 8                                         # compact cards make room for more matches
MILES_MIN, MILES_MAX, MILES_DEFAULT = 5, 30, 15   # rent/walkability go to 30 mi; parks/cafés/bars data stops at 15
OSM_MILES = 15


# ------------------------------------------------------------------ data
def _data_stamp() -> tuple:
    """Names + modification times of the processed data and manual files. Passed to get_tables so the
    cached tables reload by themselves when a pull brings new data (e.g. a teammate's crime fix)."""
    from recommender.data import PROCESSED
    files = sorted(PROCESSED.glob("*.parquet")) + sorted((PROCESSED.parent / "manual").glob("*.csv"))
    return tuple((f.name, f.stat().st_mtime_ns) for f in files)


@st.cache_data(show_spinner="Loading data...", max_entries=1)
def get_tables(stamp: tuple = ()) -> tuple[dict[str, pd.DataFrame], bool]:
    try:
        return load_tables(), False
    except FileNotFoundError:
        return demo_tables(), True


DATA_STAMP = _data_stamp()
tables, using_demo = get_tables(DATA_STAMP)
labels, crits = load_criteria()
have = available_categories(crits, tables)
def _metro_cols(cat: str) -> list[str]:
    return [c.column for c in crits if c.category == cat and c.level == "metro"]


# "The city": metro-wide measures. "The neighborhood": scored per ZIP; the lifestyle ones are
# also summarized per metro from ZIPs near the offices ("nearby_" columns), so they move the
# city ranking too.
city_cats = [k for k in labels if k in have and _metro_cols(k)
             and not any(c.startswith("nearby_") for c in _metro_cols(k))]
hood_cats = [k for k in labels if k in have and k not in city_cats]
both_cats = [k for k in hood_cats if _metro_cols(k)]
STATES = sorted(tables["offices"]["state"].dropna().unique())


# ------------------------------------------------------------------ answers (session state)
def default_answers() -> dict:
    return {"service_line": SERVICE_LINES[0], "firms": list(FIRMS), "salary": 80_000,
            "weights": {k: DEFAULT_LEVEL for k in city_cats + hood_cats},
            "no_tax": False, "exclude": [], "prefer": [], "max_rent": 0, "max_miles": MILES_DEFAULT}


ss = st.session_state
ss.setdefault("step", 1)
ss.setdefault("answers", default_answers())
ss.setdefault("saved", [])
ss.setdefault("open", set())
ss.setdefault("map_view", "This city")
ss.setdefault("view", "Your matches")
ss.setdefault("firm_tab", "All firms")
A = ss["answers"]


def to_inputs(a: dict) -> UserInputs:
    return UserInputs(service_line=a["service_line"], firms=tuple(a["firms"]), salary=float(a["salary"]),
                      weights={k: float(v) for k, v in a["weights"].items() if v},
                      no_state_income_tax=a["no_tax"], exclude_states=tuple(a["exclude"]),
                      prefer_states=tuple(s for s in a.get("prefer", []) if s not in a["exclude"]),
                      max_rent=float(a["max_rent"]) or None, max_miles_to_office=float(a["max_miles"]),
                      top_n_metros=TOP_N)


# ------------------------------------------------------------------ shared form sections
# `p` prefixes widget keys so the questionnaire and the sidebar never share a widget.
def about_you(p: str):
    A["service_line"] = st.radio("Which service line are you joining (or targeting)?", SERVICE_LINES,
                                 index=SERVICE_LINES.index(A["service_line"]), horizontal=True, key=f"{p}line")
    A["firms"] = st.multiselect("Which firms are you considering?", FIRMS, default=A["firms"], key=f"{p}firms")
    A["salary"] = st.number_input(
        "Your expected starting salary ($)", 40_000, 200_000, int(A["salary"]), 1_000, key=f"{p}salary",
        help="Your offer, or what you expect to be offered. We adjust it for each metro's accountant "
             "pay level (BLS) to estimate what you'd earn there.")


def priority(label: str, k: str, p: str) -> int:
    """1-5 slider whose value reads as a level ("3 · Matters"), starting in the middle."""
    v = int(A["weights"].get(k, DEFAULT_LEVEL))
    return st.select_slider(label, options=list(LEVELS), value=min(max(v, 0), 5), key=f"{p}w_{k}",
                            format_func=lambda n: f"{n} · {LEVELS[n]}")


def what_matters(p: str):
    style.level_legend(LEVELS)
    st.markdown("**The city**")
    for k in city_cats:
        A["weights"][k] = priority(labels[k], k, p)
    st.markdown("**The neighborhood**")
    if both_cats:
        st.caption(", ".join(labels[k] for k in both_cats) + " also shape which cities you see, using the "
                   "neighborhoods within 15 miles of each city's offices.")
    for k in hood_cats:
        A["weights"][k] = priority(labels[k], k, p)


def must_haves(p: str):
    A["no_tax"] = st.checkbox("Only states with no income tax on wages", A["no_tax"], key=f"{p}notax")
    A["prefer"] = st.multiselect("States you'd like to live in", STATES, default=A.get("prefer", []), key=f"{p}pref",
                                 help="Not a filter: cities in these states are always shown, listed first. "
                                      "Their match scores aren't changed.")
    A["exclude"] = st.multiselect("States you won't live in", STATES, default=A["exclude"], key=f"{p}excl")
    both = sorted(set(A["prefer"]) & set(A["exclude"]))
    if both:
        st.caption(f"{', '.join(both)} is in both lists; it stays excluded.")
    A["max_rent"] = st.number_input("Max monthly rent ($, 0 = no limit)", 0, 10_000, int(A["max_rent"]), 100,
                                    key=f"{p}rent")
    A["max_miles"] = st.slider("Max distance from the office (miles)", MILES_MIN, MILES_MAX, int(A["max_miles"]),
                               key=f"{p}miles")
    if A["max_miles"] > OSM_MILES:
        st.caption(f"Parks, cafés and nightlife data covers areas within {OSM_MILES} miles of any Big 4 office. "
                   "Farther out, those show as no data and count as average in the neighborhood fit.")


# ------------------------------------------------------------------ questionnaire
STEPS = {1: "About you", 2: "What matters to you", 3: "Must-haves"}


def questionnaire():
    step = ss["step"]
    with st.container(key="hero"):
        style.eyebrow("McCombs MPA · Career match")
        st.title("Find your Big 4 firm, city and neighborhood")
        style.hero_sub("Three short steps. You can change any answer later.")
        style.steps(step, STEPS)
    with st.container(key="panel"):
        if step == 1:
            st.subheader(":material/person: About you")
            st.caption("Answer for yourself as you are today. We use these details only to compare "
                       "cities for you; nothing is saved.")
            about_you("q_")
        elif step == 2:
            st.subheader(":material/tune: What matters to you")
            what_matters("q_")
        else:
            st.subheader(":material/checklist: Must-haves")
            st.caption("Places that fail these are left out. Leave them open if you're flexible.")
            must_haves("q_")
    back, nxt = st.columns(2)
    if step > 1 and back.button("← Back", width="stretch"):
        ss["step"] -= 1
        st.rerun()
    if step < 3:
        if nxt.button("Next →", type="primary", width="stretch", disabled=step == 1 and not A["firms"]):
            ss["step"] += 1
            st.rerun()
    elif nxt.button("See my matches", type="primary", width="stretch"):
        ss["step"] = "results"
        st.rerun()
    if step == 1 and not A["firms"]:
        st.caption("Pick at least one firm to continue.")


# ------------------------------------------------------------------ results
def toggle(label: str, options: list[str], state_key: str, **kw):
    """Segmented control whose choice lives in ss[state_key], not in the widget.

    On Streamlit 1.50 a segmented control can come back as None after some reruns (seen after saving a
    city), which flipped the map to "All matches". The widget gets its own key, is re-seeded from
    ss[state_key] every run, and only a real (non-empty) click changes ss[state_key]."""
    wkey = f"_w_{state_key}"
    ss[wkey] = ss[state_key]

    def _copy():
        if ss.get(wkey) is not None:
            ss[state_key] = ss[wkey]
    st.segmented_control(label, options, key=wkey, on_change=_copy, label_visibility="collapsed", **kw)


def save_and_select(code: str):
    toggle_save(code)
    ss["selected"] = code


def toggle_save(code: str):
    ss["saved"] = [c for c in ss["saved"] if c != code] if code in ss["saved"] else ss["saved"] + [code]


def open_saved(code: str | None = None):
    """Switch to the Saved results view (optionally focusing one saved city on the map)."""
    ss["view"] = "Saved results"
    if code:
        ss["selected"] = code
        ss["map_view"] = "This city"


@st.cache_data
def metro_names(stamp: tuple = ()) -> dict[str, str]:
    m = tables["metro"]
    return dict(zip(m["cbsa_code"], m["cbsa_name"]))


def sidebar():
    with st.sidebar:
        st.header("Your answers")
        st.caption("Change anything; results update right away.")
        with st.expander("About you", expanded=True, icon=":material/person:"):
            about_you("s_")
        with st.expander("What matters to you", icon=":material/tune:"):
            what_matters("s_")
        with st.expander("Must-haves", icon=":material/checklist:"):
            must_haves("s_")
        if ss["saved"]:
            st.header(f"Saved results ({len(ss['saved'])})")
            names = metro_names(DATA_STAMP)
            for code in list(ss["saved"]):
                c1, c2 = st.columns([5, 1], vertical_alignment="center")
                c1.button(style.metro_label(names.get(code, code))[0], key=f"opensaved_{code}", type="tertiary",
                          on_click=open_saved, args=(code,), help="Open in Saved results")
                c2.button("×", key=f"unsave_{code}", on_click=toggle_save, args=(code,), help="Remove")
            st.button("Compare saved" if len(ss["saved"]) >= 2 else "Open saved",
                      key="open_saved_all", icon=":material/bookmarks:", width="stretch",
                      on_click=open_saved, type="primary")
        st.divider()
        if st.button("Start over", width="stretch"):
            for k in [k for k in ss if k.startswith(("s_", "q_"))]:
                del ss[k]
            ss["answers"], ss["saved"], ss["step"], ss["open"] = default_answers(), [], 1, set()
            ss["view"] = "Your matches"
            ss.pop("selected", None)
            st.rerun()


def money(v) -> str:
    return "n/a" if v is None or pd.isna(v) else f"${v:,.0f}"


def metro_center(r: dict) -> tuple[float, float]:
    o = r["offices"].dropna(subset=["lat", "lon"])
    if not len(o):
        o = tables["offices"][tables["offices"]["cbsa_code"] == r["metro"]["cbsa_code"]].dropna(subset=["lat", "lon"])
    return (float(o["lat"].mean()), float(o["lon"].mean())) if len(o) else (39.0, -96.0)


def select(code: str, open_details: bool | None = None):
    """Make `code` the city shown on the map; optionally open/close its details."""
    ss["selected"] = code
    ss["map_view"] = "This city"
    if open_details is not None:
        ss["open"] = {c for c in ss["open"] if c != code} | ({code} if open_details else set())


PIN_PX, PIN_SEL_PX = 9, 12     # map pins are fixed screen sizes (pixels) at every zoom


def _fixed_px(px: int) -> dict:
    """Make a ScatterplotLayer draw at exactly `px` pixels whatever the zoom or deck.gl version:
    a tiny radius in meters, clamped up and down to the same pixel size."""
    return {"get_radius": 1, "radius_min_pixels": px, "radius_max_pixels": px}


def results_map(results: list[dict]):
    """The map beside the cards.

    This city: only the selected city's offices (firm colors) and suggested neighborhoods (orange rings),
    framed to fit them. All matches: one numbered pin per match (selected = rust, saved = orange ring).
    Clicking a pin selects that city and switches to This city."""
    sel = ss.get("selected")
    pins = []
    for rank, r in enumerate(results, 1):
        lat, lon = metro_center(r)
        code = r["metro"]["cbsa_code"]
        pins.append({"code": code, "rank": str(rank), "lat": lat, "lon": lon,
                     "tip_title": f"#{rank} {style.metro_label(r['metro']['cbsa_name'])[0]}",
                     "tip_detail": f"match {r['metro']['score']:.0f}/100" + (" · saved" if code in ss["saved"] else "")
                                   + " · click to open",
                     "line": [255, 177, 98] if code in ss["saved"] else [251, 248, 242]})
    pins = pd.DataFrame(pins)
    layers = []
    zoomed = ss.get("map_view", "This city") == "This city" and sel in set(pins["code"])
    if zoomed:
        r = next(r for r in results if r["metro"]["cbsa_code"] == sel)
        if len(r["zips"]):
            zp = zip_tips(r["zips"].assign(metro=r["metro"]["cbsa_name"]))
            layers.append(pdk.Layer("ScatterplotLayer", zp, id="zips", get_position="[lon, lat]",
                                    get_fill_color=[255, 177, 98, 90], get_line_color=[224, 138, 60], stroked=True,
                                    line_width_min_pixels=2, pickable=True, **_fixed_px(8)))
        off = office_tips(r["offices"].dropna(subset=["lat", "lon"]).copy())
        off["color"] = off["firm"].map(FIRM_COLORS)
        layers.append(pdk.Layer("ScatterplotLayer", off, id="offices", get_position="[lon, lat]", get_fill_color="color",
                                get_line_color=[27, 38, 50], stroked=True, line_width_min_pixels=2, pickable=True,
                                **_fixed_px(8)))
        # frame this city's offices + suggested ZIPs, never closer than a whole-metro view
        pts = pd.concat([r["offices"][["lat", "lon"]], r["zips"][["lat", "lon"]] if len(r["zips"]) else None]).dropna()
        view = pdk.data_utils.compute_view(pts[["lon", "lat"]], view_proportion=1)
        view.zoom = max(6.5, min(view.zoom - 1.2, 9.0))
    else:
        others, me = pins[pins["code"] != sel], pins[pins["code"] == sel]
        for df, fill, px, lid in ((others, [44, 59, 77], PIN_PX, "pins"), (me, [163, 81, 57], PIN_SEL_PX, "pins_sel")):
            layers += [pdk.Layer("ScatterplotLayer", df, id=lid, get_position="[lon, lat]", get_fill_color=fill,
                                 get_line_color="line", stroked=True, line_width_min_pixels=2.5, pickable=True,
                                 **_fixed_px(px)),
                       pdk.Layer("TextLayer", df, id=f"{lid}_n", get_position="[lon, lat]", get_text="rank",
                                 get_size=11, get_color=[255, 255, 255], font_weight=700)]
        view = pdk.data_utils.compute_view(pins[["lon", "lat"]], view_proportion=1)   # frame every pin
        view.zoom = max(1.5, min(view.zoom - 0.6, 6.0))
    event = st.pydeck_chart(pdk.Deck(layers=layers, map_style="light", initial_view_state=view,
                                     tooltip={"text": "{tip_title}\n{tip_detail}"}),
                            height=340, on_select="rerun", selection_mode="single-object",
                            key=f"map_{'city_' + str(sel) if zoomed else 'all'}")
    _pin_clicked(event)


def _pin_clicked(event):
    """A click on a city pin (All matches view) selects that city and zooms to it."""
    try:
        objs = (event.selection or {}).get("objects") or {}
    except AttributeError:
        return
    hit = (objs.get("pins") or objs.get("pins_sel") or [None])[0]
    code = hit.get("code") if hit else None
    if not code:                                   # nothing picked (or picked an empty spot): reset
        ss["_pin_handled"] = None
        return
    if code != ss.get("_pin_handled"):             # act once per new click; the map remembers old picks
        ss["_pin_handled"] = code
        ss["selected"], ss["map_view"] = code, "This city"
        st.rerun()


def map_panel(results: list[dict]):
    with st.container(key="mapcol"):
        names = {r["metro"]["cbsa_code"]: (i, r) for i, r in enumerate(results, 1)}
        sel = ss.get("selected")
        toggle("Map view", ["This city", "All matches"], "map_view", width="stretch",
               format_func=lambda v: (":material/location_city: " if v == "This city" else ":material/public: ") + v)
        results_map(results)
        if sel in names:
            rank, r = names[sel]
            m = r["metro"]
            style.map_caption(f"#{rank} {style.metro_label(m['cbsa_name'])[0]}", f"{m['score']:.0f} match", "", rank_pct=score_rank_pct(sel))
            if ss.get("map_view") == "This city":
                firms = sorted(r["offices"]["firm"].dropna().unique()) if len(r["offices"]) else []
                style.map_legend([("dot", style.FIRM_DOT.get(f, "#999"), f"{f} office") for f in firms]
                                 + [("ring", "#E08A3C", "Suggested neighborhood (ZIP)")])
            else:
                style.map_legend([("num", "#2C3B4D", "Your matches (number = rank)"),
                                  ("num", "#A35139", "Selected city"),
                                  ("ringnum", "#FFB162", "Saved"),
                                  ("hint", "", "Click a pin to open that city")])


def metro_card(rank: int, r: dict, line: str):
    m, offs, zips = r["metro"], r["offices"], r["zips"]
    code = m["cbsa_code"]
    is_sel, is_open, saved = code == ss.get("selected"), code in ss["open"], code in ss["saved"]
    rows = factor_table(to_inputs(A), DATA_STAMP)
    fr = rows.loc[code] if code in rows.index else pd.Series(dtype=object)
    top = sorted([k for k, w in A["weights"].items() if w and k in METRIC], key=lambda k: -A["weights"][k])[:3]
    bars = [(labels[k], None if pd.isna(fr.get(f"pct_{k}")) else round(fr.get(f"pct_{k}"))) for k in top]
    firms = ([(f, list(dict.fromkeys(g["office_name"].dropna()))) for f, g in offs.groupby("firm", sort=True)]
             if len(offs) else [])
    stats = [("Real take-home", money(m["real_take_home"]),
              "After-tax pay adjusted for local prices (BEA, US = 100). Shown for reference: salary, taxes and "
              "cost of living are scored separately so none counts twice"),
             ("After tax", money(m["net"]),
              "After federal, state and local income tax and payroll taxes (2026 rules, single filer)"),
             ("Salary", money(m["salary"]),
              "Your expected salary, adjusted for how much accountants earn in this metro (BLS)")]
    with st.container(key=f"card{'_sel' if is_sel else ''}_{code}"):
        with st.container(key=f"sum_{code}"):
            # invisible button stretched over the summary: clicking anywhere on it shows this city on the map
            st.button(f"Show {m['cbsa_name']} on the map", key=f"pick_{code}", on_click=select, args=(code,))
            pref = None
            if m.get("in_preferred_state") and len(offs):
                pref = ", ".join(sorted(set(offs["state"].dropna()) & set(A.get("prefer", []))))
            style.card_summary(rank, m["cbsa_name"], round(m["score"]), firms, line, stats, bars, saved,
                               score_rank_pct(code), pref or None)
        with st.container(horizontal=True, gap="small"):
            st.button("Hide details" if is_open else "Show details", key=f"open_{code}", width="content",
                      icon=":material/expand_less:" if is_open else ":material/expand_more:",
                      on_click=select, args=(code, not is_open), type="primary" if is_open else "secondary")
            st.button("On map", key=f"map_{code}", width="content", icon=":material/location_on:",
                      on_click=select, args=(code,), disabled=is_sel and ss.get("map_view") == "This city")
            st.button("★ Saved" if saved else "☆ Save", key=f"save_{code}", on_click=save_and_select, args=(code,),
                      width="content")
        if is_open:
            card_details(m, offs, zips, line, code)


def card_details(m, offs, zips, line, code):
    if m.get("low_confidence"):
        style.chips(["Some of this metro's data is missing and estimated with the median"], "warn")
    t1, t2, t3 = st.tabs([":material/tune: Your priorities", f":material/business: Offices ({len(offs)})",
                          f":material/home: Neighborhoods ({len(zips)})"])
    with t1:
        factor_rows(code)
    with t2:
        offices_table(offs, line)
    with t3:
        hoods_table(offs, zips)


@st.cache_data(show_spinner=False)
def factor_table(inputs: UserInputs, stamp: tuple = ()) -> pd.DataFrame:
    """Every office metro's value on each factor, plus its percentile among all office metros."""
    codes = sorted(tables["offices"]["cbsa_code"].dropna().unique())
    rows = compare_metros(tables, inputs, codes)
    for cat, (col, higher, _fmt, _unit) in METRIC.items():
        if col in rows:
            pct = rows[col].rank(pct=True, ascending=higher)          # best metro -> 1.0
            n = rows[col].notna().sum()
            rows[f"pct_{cat}"] = ((pct * n - 1) / max(n - 1, 1) * 100).where(rows[col].notna())
    # match score's rank among all office metros: colors the match ring (top third green, bottom third red)
    n = rows["score"].notna().sum()
    rows["pct_score"] = ((rows["score"].rank(pct=True) * n - 1) / max(n - 1, 1) * 100).where(rows["score"].notna())
    if "transit_pct" in rows:
        n = rows["transit_pct"].notna().sum()
        rows["pct_transit"] = ((rows["transit_pct"].rank(pct=True) * n - 1) / max(n - 1, 1) * 100
                               ).where(rows["transit_pct"].notna())
        if "pct_walkability" in rows:   # "Walkability and transit": average the two ranks
            rows["pct_walkability"] = rows[["pct_walkability", "pct_transit"]].mean(axis=1)
    return rows


def score_rank_pct(code: str):
    """Where this metro's match score ranks among all office metros (0-100), for the ring color."""
    rows = factor_table(to_inputs(A), DATA_STAMP)
    return None if code not in rows.index or pd.isna(rows.at[code, "pct_score"]) else float(rows.at[code, "pct_score"])


def factor_rows(code: str):
    rows = factor_table(to_inputs(A), DATA_STAMP)
    if code not in rows.index:
        st.caption("No factor data for this metro.")
        return
    r = rows.loc[code]
    weighted = sorted([k for k, w in A["weights"].items() if w and (k in METRIC or k == "commute")],
                      key=lambda k: -A["weights"][k])
    items = []
    for cat in weighted:
        w = int(A["weights"][cat])
        if cat == "commute":   # a distance: only meaningful per neighborhood
            items.append(style.factor_row(labels[cat], w, "Scored per neighborhood by distance to the "
                                          "office (see the Neighborhoods tab)", None, verdict="—"))
            continue
        col, _higher, fmt, unit = METRIC[cat]
        v, pct = r.get(col), r.get(f"pct_{cat}")
        value = "No data" if pd.isna(v) else f"{fmt(v)} {unit}"
        if cat == "walkability" and pd.notna(r.get("transit_pct")):
            value += f" · {r['transit_pct']:.1f}% of workers commute by public transit"
        items.append(style.factor_row(labels[cat], w, value, None if pd.isna(pct) else round(pct)))
    style.factor_list(items)
    extra = []
    if pd.notna(r.get("summer_high_f")):
        extra.append(f"Summer high {r['summer_high_f']:.0f}°F · winter low {r['winter_low_f']:.0f}°F")
    st.caption(" · ".join(extra + ["Bars compare this metro with all Big 4 office metros. Rent is the median of ZIPs "
                                   "within 15 miles of the offices; walkability and amenities describe the better "
                                   "neighborhoods there (75th percentile). Ordered by your priority; priorities set to 0 are left out."]))


def offices_table(offs: pd.DataFrame, line: str):
    rows = []
    for _, o in offs.iterrows():
        ok = bool(o["service_line_confirmed"])
        rows.append(style.office_row(o["firm"], o["office_name"], o.get("address"),
                                     f"{line} confirmed" if ok else f"{line} not verified", ok))
    style.rows(rows)


HOOD_TILE = {   # category -> (Material icon, label, value formatter for a ZIP row)
    "housing": ("home", "typical rent", lambda z: "n/a" if pd.isna(z.get("rent_est")) else
                f"{money(z['rent_est'])}/mo" + ("*" if z.get("rent_source") not in (None, "zillow") else "")),
    "commute": ("commute", "to the office", lambda z: f"{z['miles_to_office']:.1f} mi"),
    "walkability": ("directions_walk", "walkability (of 20)",
                    lambda z: "n/a" if pd.isna(z.get("walk_index")) else f"{z['walk_index']:.1f}"),
    "fitness_outdoors": ("park", "parks & gyms", lambda z: count_text(z, "n_park", "n_gym")),
    "food_coffee": ("local_cafe", "cafés & restaurants", lambda z: count_text(z, "n_cafe", "n_restaurant")),
    "nightlife": ("nightlife", "bars", lambda z: count_text(z, "n_bar")),
    "young_professionals": ("groups", "aged 22–34", lambda z: pct_text(z.get("pct_age_22_34"))),
    "family": ("family_restroom", "households with kids", lambda z: pct_text(z.get("pct_hh_with_kids"))),
}


def count_text(z, *cols) -> str:
    """Sum of OpenStreetMap counts, or 'n/a' where the ZIP is outside the 15-mile data area."""
    vals = [z.get(c) for c in cols]
    if all(v is None or pd.isna(v) for v in vals):
        return "n/a"
    return f"{int(sum(0 if v is None or pd.isna(v) else v for v in vals))}"


def pct_text(v) -> str:
    if v is None or pd.isna(v):
        return "n/a"
    return f"{v * 100:.0f}%" if v <= 1 else f"{v:.0f}%"


def hoods_table(offs: pd.DataFrame, zips: pd.DataFrame):
    office = f"{offs.iloc[0]['firm']} {offs.iloc[0]['office_name']}" if len(offs) else "the office"
    if not len(zips):
        st.caption(f"No ZIP codes near {office} fit your rent and distance limits. Loosen them in the sidebar.")
        return
    ranked = any(A["weights"].get(k) for k in hood_cats)
    st.caption(f"Areas to live within {A['max_miles']} miles of {office}, by ZIP code. "
               + ("Ranked by your neighborhood priorities." if ranked else
                  "Set a neighborhood priority in the sidebar to rank them."))
    style.zip_legend()
    w = A["weights"]
    cats = ["housing", "commute", "walkability"] + sorted(
        [k for k in HOOD_TILE if k not in ("housing", "commute", "walkability") and w.get(k)], key=lambda k: -w[k])
    cards = []
    for i, (_, z) in enumerate(zips.iterrows(), 1):
        tiles = []
        for cat in cats:
            if cat not in hood_cats and cat not in ("commute",):
                continue
            icon, lbl, fmt = HOOD_TILE[cat]
            sc = z.get(f"cat_{cat}")
            value = fmt(z)
            if value == "n/a":
                state = "na"                       # no data: don't show the median fill-in as "Average"
            else:
                state = "mid" if sc is None or pd.isna(sc) else ("good" if sc >= 67 else "bad" if sc <= 33 else "mid")
            tiles.append((icon, value, lbl, state))
        cards.append(style.zip_card(i, z["zcta"], tiles, round(z["score"]) if ranked else None))
    style.rows(cards)
    if (zips.get("rent_source") is not None) and (zips["rent_source"] != "zillow").any():
        st.caption("* Rent estimated from Census data where Zillow has no reading.")


def compare_table(rows: pd.DataFrame, inputs: UserInputs):
    show = pd.DataFrame({
        "Match score": rows["score"].round(0).astype(int),
        "Estimated salary": rows["salary"].map(money),
        "After tax": rows["net"].map(money),
        "Real take-home": rows["real_take_home"].map(money),
        "State + local income tax": rows["tax_pct"].map(lambda v: f"{v:.1f}%"),
        "Price level (US = 100)": rows["rpp_all"].round(0),
        "Typical rent": rows["median_rent"].map(money) if "median_rent" in rows else "n/a",
        "Violent crime per 100k": rows["violent_per_100k"].round(0),
        "Walkability (of 20)": rows["walk_index"].round(1) if "walk_index" in rows else None,
        "Commute by public transit": rows["transit_pct"].map(lambda v: "n/a" if pd.isna(v) else f"{v:.1f}%"),
        "Aged 22–34": rows["pct_22_34"].map(lambda v: f"{v:.0f}%"),
        "Summer high / winter low (°F)": [f"{h:.0f} / {lo:.0f}" if pd.notna(h) else "n/a"
                                          for h, lo in zip(rows["summer_high_f"], rows["winter_low_f"])],
        f"Offices ({inputs.service_line})": rows["offices"],
    })
    show.index = rows["metro"].str.split(",").str[0].to_list()   # set after building so rows stay aligned
    show = show.T.astype(str)
    st.dataframe(show, width="stretch")
    st.caption("Rent, walkability and amenities are medians of ZIPs near the metro's offices. "
               "Crime is blank where too few police agencies reported to the FBI.")


def results_page():
    sidebar()
    inputs = to_inputs(A)
    firms = ", ".join(A["firms"]) if len(A["firms"]) < 4 else "All Big 4"
    n_saved = len(ss["saved"])
    if ss.get("view") is None:                 # clicking the active option deselects it; keep a view
        ss["view"] = "Your matches"
    if ss["view"] == "Saved results" and not n_saved:
        ss["view"] = "Your matches"
    prefer = [s for s in A.get("prefer", []) if s not in A["exclude"]]
    style.topbar(ss["view"], [A["service_line"], firms, f"${A['salary']:,.0f} expected salary",
                              f"Within {A['max_miles']} mi of the office"]
                 + ([f"Prefers {', '.join(prefer)}"] if prefer else []))
    if not any(A["weights"].values()):
        st.info("Every priority is set to 0, so all cities score the same. Raise at least one in the sidebar.")
    if using_demo:
        st.warning("Showing demo data: the data pipeline hasn't been built on this computer.")
    if not A["firms"]:
        st.info("Pick at least one firm in the sidebar.")
        return
    try:
        matches = recommend(tables, inputs)
        saved = recommend_codes(tables, inputs, ss["saved"]) if n_saved else []
    except ValueError as e:
        st.error(str(e))
        return

    with st.container(key="viewnav"):
        toggle("View", ["Your matches", "Saved results"], "view",
               format_func=lambda v: f"{v} ({len(matches) if v == 'Your matches' else n_saved})")
    firm = "All firms"
    if ss["view"] == "Your matches" and len(A["firms"]) > 1:
        options = ["All firms"] + [f for f in FIRMS if f in A["firms"]]
        if ss.get("firm_tab") not in options:
            ss["firm_tab"] = "All firms"
        with st.container(key="firmnav"):
            toggle("Firm", options, "firm_tab", format_func=lambda f: f if f == "All firms" else f"{f} only")
        firm = ss["firm_tab"]
        if firm != "All firms":   # same scoring, limited to cities where this firm has a matching office
            matches = recommend(tables, dataclasses.replace(inputs, firms=(firm,)))
            st.caption(f"Cities where {firm} has an office offering {A['service_line']}, ranked by your priorities.")
    results = saved if ss["view"] == "Saved results" else matches
    if not results:
        st.warning("No metros meet your must-haves. Loosen one in the sidebar." if ss["view"] == "Your matches"
                   else "No saved cities yet. Tap ☆ Save on any match.")
        return
    codes = [r["metro"]["cbsa_code"] for r in results]
    if ss.get("selected") not in codes:
        ss["selected"] = codes[0]

    left, right = st.columns([1.45, 1], gap="medium")
    with right:
        map_panel(results)
    with left:
        if ss["view"] == "Saved results":
            saved_view(inputs, results)
        else:
            if n_saved == 0:
                st.caption(":material/bookmark: Save cities (☆ Save) to open them in Saved results and compare them.")
            for rank, r in enumerate(results, 1):
                metro_card(rank, r, A["service_line"])

    style.footer("Political data is never used in scoring. Data: Census ACS, BEA, BLS, FBI, EPA, Zillow, "
                 "OpenStreetMap contributors, NOAA, Dewey/WageScape, PolicyEngine. Your answers are not saved.")


def saved_view(inputs: UserInputs, results: list[dict]):
    """Saved cities: a written comparison (2+), the side-by-side numbers, then each saved city's card."""
    if len(results) >= 2:
        rows = compare_metros(tables, inputs, ss["saved"])
        with st.container(key="compare_card"):
            style.writeup(compare_writeup(rows, inputs), compare_summary(rows, inputs)[1:])
            with st.expander("Side-by-side numbers", icon=":material/table_chart:"):
                compare_table(rows, inputs)
    else:
        st.caption(":material/compare_arrows: Save one more city to see a written comparison.")
    ranked = sorted(results, key=lambda r: -r["metro"]["score"])
    for rank, r in enumerate(ranked, 1):
        metro_card(rank, r, A["service_line"])


if ss["step"] == "results":
    results_page()
else:
    questionnaire()
