"""Visual layer for the Streamlit app: CSS on top of .streamlit/config.toml, plus small HTML helpers.

Kept separate from app logic so design edits never touch scoring or data code.
Containers are styled by their `key` (Streamlit adds a `st-key-<key>` class), e.g. key="hero", key="card_12420",
key="card_sel_12420" (the city selected on the map), key="mapcol" (the sticky map panel).
"""
from __future__ import annotations

import html
import re

import streamlit as st

# Palette (team board): navy for structure, Burning Flame orange for highlights, rust for weak stats.
NAVY_DK, NAVY = "#1B2632", "#2C3B4D"          # Abyssal Anchorfish Blue, Blue Fantastic
NAVY_SOFT = "#DDE4EC"
# Score colors (natural green / ochre yellow / brick red): used ONLY for scores and good/bad stats.
GOOD, GOOD_SOFT, GOOD_TXT = "#4E8A57", "#DFEDDD", "#2E6A3A"
MID, MID_SOFT, MID_TXT = "#C99A2E", "#F6EBCB", "#7A5A12"
BAD, BAD_SOFT = "#B4473A", "#F6E0DB"


def tone_of(pct, good: float = 67, bad: float = 34) -> str:
    """good | mid | bad for a 0-100 number. Percentile bars use 67/34; match and fit scores use 70/50."""
    if pct is None:
        return "mid"
    return "good" if pct >= good else ("bad" if pct < bad else "mid")


def score_tone(score) -> str:
    return tone_of(score, 70, 50)
RUST, RUST_SOFT = "#A35139", "#F3DED6"       # Truffle Trouble: weak stats
FLAME = "#FFB162"                              # Burning Flame: highlights, selection
INK, MUTED, LINE, CARD, PAGE = "#1B2632", "#5F6670", "#D6CEBF", "#FBF8F2", "#EEE9DF"   # Palladian / Oatmeal neutrals
FIRM_DOT = {"Deloitte": "#7FA35A", "PwC": "#C0643F", "EY": "#C9A93E", "KPMG": "#4C6A93"}

CSS = f"""
<style>
@import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700&display=swap");
html, body, .stApp, .stApp p, .stApp label, .stApp input, .stApp button, .stApp textarea {{ font-family: "Inter", "Helvetica Neue", Arial, sans-serif; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .cs-title {{ font-family: "Plus Jakarta Sans", "Inter", "Helvetica Neue", Arial, sans-serif !important; font-weight: 700; }}
/* ---------- page + scale ---------- */
.stApp {{ background:
    radial-gradient(1200px 420px at 85% -120px, rgba(255,177,98,.14), transparent 60%),
    radial-gradient(900px 380px at -10% -80px, rgba(255,177,98,.35), transparent 60%), {PAGE}; }}
.block-container {{ padding-top: 3.2rem; padding-bottom: 2rem; max-width: 1320px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stCaptionContainer"], .stCaption {{ color: {MUTED}; }}
h1 {{ font-size: 1.9rem !important; letter-spacing: -.02em; }}
h3 {{ font-size: 1.15rem !important; }}

/* ---------- top band (questionnaire + results) ---------- */
.st-key-hero, .topbar {{
  background: linear-gradient(118deg, {NAVY_DK} 0%, {NAVY} 62%, #A35139 135%);
  border-radius: 16px; padding: 1.3rem 1.6rem 1.1rem; color: #F7F3EB;
  box-shadow: 0 10px 30px rgba(27,38,50,.25); position: relative; overflow: hidden; margin-bottom: 1rem;
}}
.st-key-hero::after, .topbar::after {{ content: ""; position: absolute; right: -60px; top: -80px; width: 260px;
  height: 260px; border-radius: 50%; background: radial-gradient(circle, rgba(255,177,98,.40), transparent 70%); }}
.st-key-hero h1, .topbar h1 {{ color: #FBF7F0 !important; padding: .1rem 0 .2rem; margin: 0; }}
.eyebrow {{ text-transform: uppercase; letter-spacing: .14em; font-size: .7rem; font-weight: 600; color: #FFB162; }}
.hero-sub {{ color: #D3DAE3; font-size: .9rem; margin: .1rem 0 .5rem; }}
.topbar .chips {{ margin-top: .5rem; }}
.topbar .chip {{ background: rgba(255,255,255,.13); color: #F7F3EB; border: 1px solid rgba(255,255,255,.18); }}

/* step indicator (on the dark band) */
.steps {{ display: flex; gap: .45rem; flex-wrap: wrap; position: relative; z-index: 1; }}
.step {{ display: flex; align-items: center; gap: .45rem; padding: .3rem .75rem; border-radius: 999px;
         font-size: .82rem; color: #C9D1DB; background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.16); }}
.step b {{ display: inline-grid; place-items: center; width: 1.3rem; height: 1.3rem; border-radius: 50%;
           background: rgba(255,255,255,.18); color: #fff; font-size: .72rem; }}
.step.on {{ color: {NAVY_DK}; background: #FBF7F0; font-weight: 600; }}
.step.on b {{ background: {FLAME}; color: {NAVY_DK}; }}
.step.done b {{ background: {NAVY}; }}

/* ---------- panels and cards ---------- */
.st-key-panel, .st-key-mapcol, [class*="st-key-card"] {{
  background: {CARD}; border: 1px solid {LINE}; border-radius: 14px;
  box-shadow: 0 1px 2px rgba(47,45,42,.04), 0 4px 14px rgba(47,45,42,.05);
}}
.st-key-panel {{ padding: 1.2rem 1.4rem; }}
[class*="st-key-card"] {{ padding: .85rem 1rem .8rem; margin-bottom: .55rem; transition: border-color .15s, box-shadow .15s; gap: .5rem; }}
[class*="st-key-card"]:hover {{ border-color: #B8AE9B; box-shadow: 0 6px 20px rgba(47,45,42,.08); }}
[class*="st-key-card_sel"] {{ border: 2px solid {FLAME}; box-shadow: 0 0 0 4px rgba(255,177,98,.25), 0 8px 22px rgba(27,38,50,.10); }}

/* sticky map panel: stays on screen while the list scrolls */
[data-testid="stColumn"]:has(.st-key-mapcol) {{ position: sticky; top: 3.4rem; align-self: flex-start; }}
.st-key-mapcol {{ padding: .8rem .9rem 1rem; }}
.map-cap {{ display: flex; align-items: center; gap: .5rem; margin-top: .45rem; flex-wrap: wrap; }}
.map-cap b {{ font-size: .95rem; color: {INK}; }}
.spill {{ border-radius: 999px; padding: .12rem .6rem; font-size: .78rem; font-weight: 700; }}
.spill.good {{ background: {GOOD}; color: #fff; }} .spill.plain {{ background: #E4DED2; color: {INK}; }} .spill.mid {{ background: {MID}; color: #2B2105; }} .spill.bad {{ background: {BAD}; color: #fff; }}
.map-cap small {{ width: 100%; color: {MUTED}; font-size: .76rem; }}

/* ---------- compact card summary ---------- */
.cs {{ display: grid; grid-template-columns: 2.1rem 1fr auto; gap: .8rem; align-items: start; margin-bottom: 1.1rem; }}
.cs-rank {{ width: 2.1rem; height: 2.1rem; border-radius: 10px; background: {NAVY_DK}; color: #FBF7F0;
            display: grid; place-items: center; font-weight: 700; font-size: .95rem; }}
[class*="st-key-card_sel"] .cs-rank {{ background: {FLAME}; color: {NAVY_DK}; }}
.cs-title {{ font-family: "Plus Jakarta Sans", sans-serif; font-weight: 700; font-size: 1.08rem; color: {INK}; line-height: 1.2; }}
.cs-title .star {{ color: {FLAME}; margin-left: .3rem; }}
.cs-sub {{ display: flex; flex-wrap: wrap; align-items: center; gap: .25rem .6rem; color: {MUTED}; font-size: .8rem; margin-top: .2rem; }}
.cs-sub .fd {{ display: inline-flex; align-items: center; gap: .3rem; }}
.cs-sub .fd i {{ width: .55rem; height: .55rem; border-radius: 50%; display: inline-block; }}
.cs-stats {{ display: flex; flex-wrap: wrap; gap: .35rem 1.4rem; margin-top: .55rem; }}
.cs-stats small {{ display: block; color: {MUTED}; font-size: .68rem; text-transform: uppercase; letter-spacing: .06em; }}
.cs-stats b {{ font-size: 1rem; color: {INK}; font-weight: 600; }}
.cs-bars {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(125px, 1fr)); gap: .35rem .9rem; margin-top: .6rem; }}
.mb small {{ display: flex; justify-content: space-between; gap: .4rem; white-space: nowrap; color: {MUTED}; font-size: .74rem; }}
.mb {{ min-width: 0; }}
.mb small .ml {{ min-width: 0; overflow: hidden; text-overflow: ellipsis; }}
.mb small b {{ color: {INK}; font-weight: 600; flex-shrink: 0; }}
.mb .bar {{ height: 5px; margin-top: .2rem; }}
.mb.good small b {{ color: {GOOD_TXT}; }} .mb.mid small b {{ color: {MID_TXT}; }}
.mb.bad small, .mb.bad small b {{ color: {BAD}; font-weight: 700; }}
.ring {{ --p: 50; --c: {GOOD}; width: 3.6rem; height: 3.6rem; border-radius: 50%; display: grid; place-items: center;
         background: conic-gradient(var(--c) calc(var(--p) * 1%), #E4DED2 0); }}
.ring > div {{ width: 2.85rem; height: 2.85rem; border-radius: 50%; background: {CARD}; display: grid;
               place-items: center; text-align: center; line-height: 1; }}
.ring b {{ font-size: 1.05rem; color: var(--c); }}
.ring small {{ display: block; font-size: .56rem; color: {MUTED}; text-transform: uppercase; letter-spacing: .05em; margin-top: .1rem; }}

/* metric tiles (card details) */
[data-testid="stMetric"] {{ background: #F7F3EB; border: 1px solid #E4DCCD; border-top: 3px solid {NAVY};
                            border-radius: 10px; padding: .5rem .75rem; }}
[data-testid="stMetricLabel"] p {{ font-size: .7rem; color: {MUTED}; text-transform: uppercase; letter-spacing: .05em; }}
[data-testid="stMetricValue"] {{ font-size: 1.2rem !important; }}

/* buttons */
.stButton button {{ white-space: nowrap; border-radius: 8px; font-size: .84rem; min-height: 2.1rem; padding: .2rem .7rem; }}
.stButton button[kind="secondary"] {{ background: #F7F3EB; border-color: {LINE}; }}
.stButton button[kind="secondary"]:hover {{ border-color: {NAVY}; color: {NAVY}; background: {NAVY_SOFT}; }}

/* tabs */
[data-testid="stTabs"] [role="tablist"] {{ gap: .3rem; }}
[data-testid="stTabs"] button[role="tab"] {{ padding: .25rem .8rem; border-radius: 8px 8px 0 0; }}
[data-testid="stTabs"] button[role="tab"] p {{ font-weight: 600; font-size: .86rem; }}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{ background: {NAVY_SOFT}; }}

/* ---------- chips ---------- */
.chips {{ display: flex; flex-wrap: wrap; gap: .35rem; margin: .4rem 0 .2rem; position: relative; z-index: 1; }}
.chip {{ background: {NAVY_SOFT}; color: #2C3B4D; border-radius: 999px; padding: .22rem .7rem; font-size: .8rem; }}
.chip.warn {{ background: {BAD}; color: #FFF6EE; font-weight: 600; }}
.chip.warn::before {{ content: "▼ "; font-size: .7em; }}
.chip.plain {{ background: #E9E3D7; color: {INK}; }}

/* compare summary */
.callout {{ background: {CARD}; border: 1px solid {LINE}; border-left: 4px solid {RUST};
            border-radius: 10px; padding: .8rem 1rem; margin-bottom: .9rem; font-size: .92rem; }}
.callout p {{ margin: .2rem 0; }}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {{ background: linear-gradient(180deg, {NAVY_DK} 0%, #223041 70%, #2C3B4D 100%); }}
[data-testid="stSidebar"] h2 {{ font-size: 1rem; margin-top: .3rem; color: {FLAME}; }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ background: rgba(255,255,255,.04); border-radius: 10px; }}
/* force light text in the dark sidebar, independent of the theme file */
[data-testid="stSidebar"], [data-testid="stSidebar"] p, [data-testid="stSidebar"] label,
[data-testid="stSidebar"] span, [data-testid="stSidebar"] summary,
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] * {{ color: #F6F2EA; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"], [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{ color: #C3CCD7; }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ border-color: #3B4B5F; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {{ background: rgba(255,255,255,.06); border-radius: 10px; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary:hover * {{ color: {FLAME}; }}
/* inputs inside the sidebar: dark fields, light text */
[data-testid="stSidebar"] [data-baseweb="select"] > div, [data-testid="stSidebar"] [data-baseweb="input"],
[data-testid="stSidebar"] [data-baseweb="input"] input, [data-testid="stSidebar"] [data-testid="stNumberInputContainer"],
[data-testid="stSidebar"] [data-testid="stNumberInputContainer"] input {{ background: #2C3B4D !important; color: #F6F2EA !important;
  border-color: #46576C !important; }}
[data-testid="stSidebar"] [data-testid="stNumberInputContainer"] button {{ background: #34465B !important; color: #F6F2EA !important; }}
[data-testid="stSidebar"] [data-baseweb="tag"] {{ background: #C8693F !important; }}
[data-testid="stSidebar"] [data-baseweb="tag"] span {{ color: #FFF8F0 !important; }}
[data-testid="stSidebar"] svg {{ color: #C3CCD7; }}
[data-testid="stSidebar"] h2, [data-testid="stSidebar"] h2 * {{ color: {FLAME} !important; }}
[data-testid="stSidebar"] [data-testid="stSliderTickBarMin"], [data-testid="stSidebar"] [data-testid="stSliderTickBarMax"],
[data-testid="stSidebar"] [data-testid="stSliderThumbValue"] {{ color: {FLAME}; }}
[data-testid="stSidebar"] .stButton button {{ background: transparent; color: #EEE9DF; border-color: #3B4B5F; }}
[data-testid="stSidebar"] .stButton button {{ white-space: normal; text-align: left; }}
[data-testid="stSidebar"] .stButton button[kind="tertiary"] {{ border: 0; padding-left: .2rem; justify-content: flex-start; }}
[data-testid="stSidebar"] .stButton button[kind="tertiary"]:hover p {{ color: {FLAME}; text-decoration: underline; }}
[data-testid="stSidebar"] .stButton button[kind="primary"] {{ background: #C8693F; border-color: #C8693F; color: #FFF8F0; }}
[data-testid="stSidebar"] .stButton button:hover {{ border-color: {FLAME}; color: {FLAME}; background: rgba(255,177,98,.08); }}

/* ---------- list rows: neighborhoods (ZIPs) ---------- */
.rows {{ display: flex; flex-direction: column; gap: .45rem; margin-top: .3rem; }}
.row {{ display: grid; grid-template-columns: 2rem 1fr auto; gap: .8rem; align-items: start;
        background: #F7F3EB; border: 1px solid #E2DACB; border-radius: 10px; padding: .65rem .85rem; }}
.rank {{ width: 1.8rem; height: 1.8rem; border-radius: 50%; background: {NAVY_SOFT}; color: #2C3B4D;
         display: grid; place-items: center; font-weight: 600; font-size: .82rem; }}
.row-title {{ font-weight: 600; font-size: .93rem; color: {INK}; }}
.row-title a {{ font-weight: 500; font-size: .78rem; color: {NAVY}; margin-left: .5rem; text-decoration: none; }}
.row-facts {{ color: {MUTED}; font-size: .82rem; margin-top: .1rem; line-height: 1.45; }}
.row-facts span + span::before {{ content: "·"; margin: 0 .45rem; color: #B3A88F; }}
.row .chips {{ margin: .35rem 0 0; }}
.row .chip {{ font-size: .74rem; padding: .16rem .55rem; }}
.fit {{ text-align: center; min-width: 3rem; }}
.fit b {{ display: block; font-size: 1.2rem; color: {NAVY}; line-height: 1.1; }}
.fit small {{ color: {MUTED}; font-size: .66rem; text-transform: uppercase; letter-spacing: .05em; }}

/* ---------- offices (one line each) ---------- */
.office {{ display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .65rem; padding: .5rem .2rem;
           border-bottom: 1px solid #E6DFD2; font-size: .9rem; }}
.office:last-child {{ border-bottom: 0; }}
.office .dot {{ width: .65rem; height: .65rem; border-radius: 50%; flex: none; }}
.office .addr {{ color: {MUTED}; font-size: .84rem; }}
.office .chip {{ margin-left: auto; font-size: .76rem; }}

/* ---------- priority factors ---------- */
.factors {{ border: 1px solid #E2DACB; border-radius: 12px; overflow: hidden; margin-top: .3rem; }}
.factor {{ display: grid; grid-template-columns: minmax(130px, 1fr) minmax(150px, 1.1fr) minmax(0, 1.35fr); gap: .9rem;
           align-items: center; padding: .6rem .9rem; background: #F7F3EB; border-bottom: 1px solid #E6DFD2; }}
.factor:last-child {{ border-bottom: 0; }}
.f-name {{ font-weight: 600; font-size: .9rem; color: {INK}; }}
.f-dots {{ display: flex; gap: 3px; margin-top: .25rem; }}
.f-dots i {{ width: 7px; height: 7px; border-radius: 50%; background: #D6CEBF; }}
.f-dots i.on {{ background: {NAVY}; }}
.f-value {{ font-size: .9rem; color: {INK}; }}
.bar {{ height: 7px; border-radius: 999px; background: #E4DED2; overflow: hidden; }}
.bar > div {{ height: 100%; border-radius: 999px; }}
.bar .good {{ background: {GOOD}; }} .bar .mid {{ background: {MID}; }} .bar .low {{ background: {BAD}; }}
.f-verdict {{ font-size: .76rem; color: {MUTED}; margin-top: .25rem; }}
.f-verdict.bad {{ color: {BAD}; font-weight: 700; }}
.f-verdict.good {{ color: {GOOD_TXT}; font-weight: 600; }}
.factor.bad {{ background: {BAD_SOFT}; box-shadow: inset 4px 0 0 {BAD}; }}
@media (max-width: 900px) {{ .factor {{ grid-template-columns: 1fr; gap: .3rem; }} }}
/* a narrow card (small window, map beside it): name | value on top, bar + verdict full width below */
.factors {{ container-type: inline-size; }}
@container (max-width: 520px) {{
  .factor {{ grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: .35rem .9rem; }}
  .factor > div:last-child {{ grid-column: 1 / -1; }}
}}

/* ---------- neighborhood stat tiles (icons + flags) ---------- */
.ms {{ font-family: "Material Symbols Rounded"; font-weight: normal; font-style: normal; font-size: 1.15rem;
       line-height: 1; letter-spacing: normal; text-transform: none; white-space: nowrap; direction: ltr;
       -webkit-font-feature-settings: "liga"; font-feature-settings: "liga"; -webkit-font-smoothing: antialiased; }}
.zc {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; padding: .7rem .85rem; }}
.zc-head {{ display: flex; align-items: center; gap: .6rem; }}
.zc-head .rank {{ background: {NAVY}; color: #fff; }}
.zc-head .zt {{ font-weight: 700; font-size: .98rem; color: {INK}; }}
.zc-head a {{ font-size: .78rem; color: {RUST}; text-decoration: none; font-weight: 600; }}
.zc-head .spill {{ margin-left: auto; }}
.zc-head .fitpill-old {{ margin-left: auto; background: {NAVY}; color: #fff; border-radius: 999px; padding: .15rem .6rem;
                     font-size: .78rem; font-weight: 600; }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); gap: .45rem; margin-top: .6rem; }}
.tile {{ display: grid; grid-template-columns: auto 1fr; gap: .1rem .5rem; align-items: center; border-radius: 10px;
         padding: .45rem .6rem; background: #F1ECE2; border: 1px solid #E2DACB; }}
.tile .ms {{ grid-row: span 2; color: {NAVY}; font-size: 1.35rem; }}
.tile .tv {{ font-weight: 700; font-size: .9rem; color: {INK}; line-height: 1.15; }}
.tile .tl {{ font-size: .72rem; color: {MUTED}; line-height: 1.2; }}
.tile .tf {{ grid-column: 1 / -1; font-size: .7rem; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; margin-top: .15rem; }}
.tile.good {{ background: {GOOD_SOFT}; border-color: #B5D2B2; }}
.tile.good .tf {{ color: {GOOD_TXT}; }}
.tile.mid {{ background: {MID_SOFT}; border-color: #E5CF92; }}
.tile.mid .tf {{ color: {MID_TXT}; }}
.tile.bad {{ background: {BAD}; border-color: {BAD}; }}
.tile.na {{ background: transparent; border-style: dashed; }}
.tile.na .ms, .tile.na .tv, .tile.na .tf {{ color: {MUTED}; }}
.tile.bad .ms, .tile.bad .tv, .tile.bad .tl, .tile.bad .tf {{ color: #FFF6EE; }}
.zlegend {{ display: flex; flex-wrap: wrap; gap: .35rem .9rem; font-size: .76rem; color: {MUTED}; margin: .2rem 0 .5rem; }}
.zlegend i {{ display: inline-block; width: .7rem; height: .7rem; border-radius: 3px; margin-right: .3rem; vertical-align: -1px; }}

/* ---------- view switch + saved-results comparison ---------- */
.st-key-viewnav {{ margin: -.2rem 0 .6rem; max-width: 520px; }}
.st-key-viewnav button p {{ font-weight: 600; }}
.st-key-compare_card {{ background: {CARD}; border: 1px solid {LINE}; border-top: 4px solid {FLAME}; border-radius: 14px;
  padding: 1rem 1.15rem .8rem; margin-bottom: .8rem; box-shadow: 0 4px 14px rgba(27,38,50,.06); }}
.wu-head {{ display: flex; gap: .6rem; align-items: flex-start; }}
.wu-head .ms {{ color: {RUST}; font-size: 1.5rem; }}
.wu-title {{ font-family: "Plus Jakarta Sans", sans-serif; font-weight: 700; font-size: 1.08rem; color: {INK}; }}
.wu-sub {{ font-size: .78rem; color: {MUTED}; margin-top: .1rem; }}
.wu-cities {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: .55rem; margin: .8rem 0 .6rem; }}
.wu-city {{ background: #F7F3EB; border: 1px solid #E2DACB; border-radius: 12px; padding: .65rem .75rem; }}
.wu-city .top {{ display: flex; align-items: center; justify-content: space-between; gap: .4rem; }}
.wu-city .nm {{ font-weight: 700; color: {INK}; }}
.wu-city .lbl {{ font-size: .68rem; text-transform: uppercase; letter-spacing: .06em; color: {MUTED}; margin-top: .45rem; }}
.wu-city .chips {{ margin: .2rem 0 0; }}
.wu-city .chip {{ font-size: .74rem; padding: .14rem .5rem; }}
.chip.g {{ background: {GOOD_SOFT}; color: {GOOD_TXT}; font-weight: 600; }}
.chip.r {{ background: {BAD}; color: #FFF6EE; font-weight: 600; }}
.chip.none {{ background: transparent; color: {MUTED}; padding-left: 0; }}
.wu-verdict {{ background: {NAVY}; color: #F3EEE6; border-radius: 12px; padding: .7rem .9rem; margin-bottom: .55rem; }}
.wu-verdict .lbl {{ font-size: .68rem; text-transform: uppercase; letter-spacing: .08em; color: {FLAME}; font-weight: 700; }}
.wu-verdict p {{ margin: .3rem 0 0; font-size: .92rem; color: #F3EEE6; }}
.wu-verdict p b {{ color: {FLAME}; }}
.wu-points p {{ margin: .25rem 0; font-size: .86rem; color: {INK}; }}

/* ---------- priority scale legend ---------- */
.levels {{ display: flex; flex-wrap: wrap; gap: .3rem; margin: .1rem 0 .7rem; }}
.levels span {{ display: inline-flex; align-items: center; gap: .35rem; font-size: .76rem; color: {MUTED};
               background: #F1ECE2; border: 1px solid #E2DACB; border-radius: 999px; padding: .15rem .6rem .15rem .2rem; }}
.levels b {{ display: inline-grid; place-items: center; width: 1.15rem; height: 1.15rem; border-radius: 50%;
            background: {NAVY}; color: #fff; font-size: .68rem; }}
.levels .hint {{ background: transparent; border: 0; padding-left: 0; }}
[data-testid="stSidebar"] .levels span {{ background: rgba(255,255,255,.06); border-color: #3B4B5F; color: #C3CCD7; }}
[data-testid="stSidebar"] .levels b {{ background: #C8693F; }}
[data-testid="stSidebar"] .levels .hint {{ background: transparent; border: 0; padding-left: 0; }}

/* ---------- map legend + view toggle ---------- */
.legend {{ display: flex; flex-wrap: wrap; gap: .3rem .85rem; margin-top: .4rem; font-size: .76rem; color: {INK}; }}
.legend span {{ display: inline-flex; align-items: center; gap: .35rem; }}
.legend i {{ display: inline-grid; place-items: center; width: .85rem; height: .85rem; border-radius: 50%; flex: none;
            font-style: normal; font-size: .55rem; font-weight: 700; color: #fff; }}
.legend i.ring {{ background: rgba(255,177,98,.35); border: 2px solid; width: .75rem; height: .75rem; }}
.legend i.num {{ width: 1rem; height: 1rem; border: 2px solid #FBF8F2; box-shadow: 0 0 0 1px #D6CEBF; }}
.legend i.ringnum {{ width: 1rem; height: 1rem; background: {NAVY}; border: 2.5px solid; }}
.legend .hint {{ color: {MUTED}; font-style: italic; }}
.st-key-mapcol [data-testid="stButtonGroup"] button {{ min-height: 2.4rem; font-size: .9rem; }}
.st-key-mapcol [data-testid="stBaseButton-segmented_controlActive"],
.st-key-viewnav [data-testid="stBaseButton-segmented_controlActive"] {{ background: {NAVY} !important; border-color: {NAVY} !important; }}
.st-key-mapcol [data-testid="stBaseButton-segmented_controlActive"] *,
.st-key-viewnav [data-testid="stBaseButton-segmented_controlActive"] * {{ color: #FBF8F2 !important; }}
.st-key-mapcol [data-testid="stBaseButton-segmented_control"]:hover,
.st-key-viewnav [data-testid="stBaseButton-segmented_control"]:hover {{ border-color: {FLAME} !important; background: rgba(255,177,98,.12) !important; }}

/* ---------- card title / office tags / clickable card ---------- */
.cs-metro {{ font-size: .74rem; color: {MUTED}; margin-top: .1rem; }}
.cs-offices {{ display: flex; flex-wrap: wrap; gap: .3rem; margin-top: .45rem; }}
.op {{ display: inline-flex; align-items: center; gap: .35rem; border-radius: 7px; padding: .16rem .5rem .16rem .4rem;
       font-size: .76rem; background: color-mix(in srgb, var(--fc) 14%, #FBF8F2); border: 1px solid color-mix(in srgb, var(--fc) 45%, #FBF8F2); }}
.op i {{ width: .55rem; height: .55rem; border-radius: 50%; background: var(--fc); }}
.op b {{ font-weight: 700; color: {INK}; }}
.op span {{ color: {MUTED}; }}
.op.none {{ background: transparent; border: 1px dashed {LINE}; color: {MUTED}; }}
[class*="st-key-sum_"] {{ position: relative; cursor: pointer; }}
[class*="st-key-sum_"]:hover .cs-title {{ color: {RUST}; }}
[class*="st-key-pick_"] {{ position: absolute !important; inset: 0 !important; width: 100% !important;
                           height: 100% !important; z-index: 2; margin: 0 !important; }}
[class*="st-key-pick_"] > div, [class*="st-key-pick_"] .stButton, [class*="st-key-pick_"] .stButton > div,
[class*="st-key-pick_"] [data-testid="stTooltipHoverTarget"] {{ width: 100% !important; height: 100% !important; }}
[class*="st-key-pick_"] button {{ width: 100% !important; height: 100% !important; opacity: 0; cursor: pointer; }}
.st-key-firmnav {{ margin: -.3rem 0 .7rem; }}
.st-key-firmnav [data-testid="stBaseButton-segmented_controlActive"] {{ background: {FLAME} !important; border-color: {FLAME} !important; }}
.st-key-firmnav [data-testid="stBaseButton-segmented_controlActive"] * {{ color: {NAVY_DK} !important; font-weight: 700; }}

.levels span.zero b {{ background: #8C877E; }}
[data-testid="stSidebar"] .levels span.zero b {{ background: #5B6675; }}
.pref {{ display: inline-flex; align-items: center; border-radius: 7px; padding: .16rem .55rem; font-size: .76rem;
         font-weight: 700; background: {FLAME}; color: {NAVY_DK}; }}

/* ---------- keep list content inside its card ----------
   Streamlit pulls the last markdown block up by ~1rem; give lists their own bottom space. */
.rows, .factors {{ margin-bottom: 1.1rem; }}
.office:last-child {{ margin-bottom: .9rem; }}
[class*="st-key-card"] [data-testid="stTabs"] [role="tabpanel"] {{ padding-bottom: .35rem; }}

/* ---------- app polish: hide Streamlit chrome, no reload flicker, smoother interactions ---------- */
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer {{ display: none !important; }}
[data-testid="stStatusWidget"] {{ visibility: hidden; }}
.stApp [data-stale="true"], .stApp .stale-element {{ opacity: 1 !important; transition: none !important; }}
.st-key-mapcol [data-testid="stElementToolbar"] {{ display: none !important; }}
[class*="st-key-card"] {{ transition: border-color .15s, box-shadow .15s, transform .15s; }}
[class*="st-key-card"]:hover {{ transform: translateY(-1px); }}
.stButton button, [data-testid="stBaseButton-segmented_control"], [data-testid="stBaseButton-segmented_controlActive"] {{
  transition: background .15s, border-color .15s, color .15s; }}
::-webkit-scrollbar {{ width: 10px; height: 10px; }}
::-webkit-scrollbar-thumb {{ background: #CFC6B5; border-radius: 999px; border: 2px solid {PAGE}; }}
::-webkit-scrollbar-track {{ background: transparent; }}
[data-testid="stSidebar"] ::-webkit-scrollbar-thumb {{ background: #3B4B5F; border-color: {NAVY_DK}; }}

.footer {{ color: {MUTED}; font-size: .74rem; border-top: 1px solid {LINE}; padding-top: .7rem; margin-top: 1rem; }}
</style>
"""


def inject() -> None:
    st.html(CSS)


def _md(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def eyebrow(text: str) -> None:
    _md(f'<div class="eyebrow">{html.escape(text)}</div>')


def hero_sub(text: str) -> None:
    _md(f'<div class="hero-sub">{html.escape(text)}</div>')


def topbar(title: str, chip_items: list[str]) -> None:
    chips_html = "".join(f'<span class="chip">{html.escape(c)}</span>' for c in chip_items)
    _md(f'<div class="topbar"><div class="eyebrow">McCombs MPA · Career match</div>'
        f'<h1>{html.escape(title)}</h1><div class="chips">{chips_html}</div></div>')


def steps(current: int, names: dict[int, str]) -> None:
    parts = []
    for n, name in names.items():
        cls = "on" if n == current else ("done" if n < current else "")
        parts.append(f'<div class="step {cls}"><b>{"✓" if n < current else n}</b>{html.escape(name)}</div>')
    _md(f'<div class="steps">{"".join(parts)}</div>')


def tone(reason: str) -> str:
    """Terracotta for weak points ("lowest", or better than fewer than half), green otherwise."""
    m = re.search(r"better than (\d+)%", reason)
    return "warn" if "lowest" in reason or (m and int(m.group(1)) < 50) else ""


def chips(items: list[str], kind: str | None = None) -> None:
    if items:
        body = "".join(f'<span class="chip {tone(i) if kind is None else kind}">{html.escape(i)}</span>'
                       for i in items)
        _md(f'<div class="chips">{body}</div>')


def _bar(pct: int | None) -> str:
    if pct is None:
        return '<div class="bar"></div>'
    cls = {"good": "good", "mid": "mid", "bad": "low"}[tone_of(pct)]
    return f'<div class="bar"><div class="{cls}" style="width:{max(pct, 3)}%"></div></div>'


def metro_label(cbsa_name: str) -> tuple[str, str]:
    """'Boston-Cambridge-Newton, MA-NH' -> ('Boston, MA', 'Boston–Cambridge–Newton metro area').
    Census metro names list every principal city; the card title uses the first one and its state."""
    cities, _, states = cbsa_name.partition(", ")
    city = cities.split("-")[0].split("/")[0].replace("Urban ", "")
    state = states.split("-")[0]
    title = f"{city}, {state}" if state else city
    sub = (cities.replace("-", "–") + " metro area") if ("-" in cities or "/" in cities) else "Metro area"
    return title, sub


def office_pills(offices: list[tuple[str, list[str]]]) -> str:
    """One tag per firm in its color, naming its office(s): 'Deloitte · Boston', 'EY · 3 offices'."""
    out = []
    for firm, names in offices:
        color = FIRM_DOT.get(firm, MUTED)
        where = names[0] if len(names) == 1 else (" & ".join(names) if len(names) == 2 else f"{len(names)} offices")
        out.append(f'<span class="op" style="--fc:{color}"><i></i><b>{html.escape(firm)}</b>'
                   f'<span>{html.escape(where)}</span></span>')
    return "".join(out) or '<span class="op none">No offices for your firms</span>'


def card_summary(rank: int, name: str, score: int, firms: list[tuple[str, list[str]]], line: str,
                 stats: list[tuple[str, str, str]], bars: list[tuple[str, int | None]], saved: bool,
                 rank_pct: float | None = None, preferred_state: str | None = None) -> None:
    """The always-visible part of a metro card: rank, name, offices, 3 numbers, top-3 priority bars, match ring."""
    # Color = how this score ranks among all Big 4 office metros (top third green, bottom third red);
    # absolute cutoffs shift whenever criteria are added, ranks don't.
    tone = tone_of(rank_pct) if rank_pct is not None else score_tone(score)
    ring_color = {"good": GOOD, "mid": MID, "bad": BAD}[tone]
    ring_tip = ("Match score: how well this city fits your priorities (0–100)"
                + (f"; higher than {rank_pct:.0f}% of Big 4 office metros" if rank_pct is not None else ""))
    title, sub = metro_label(name)
    stat_html = "".join(f'<div title="{html.escape(t)}"><small>{html.escape(k)}</small><b>{html.escape(v)}</b></div>'
                        for k, v, t in stats)
    bar_html = "".join(f'<div class="mb {tone_of(p)}" title="{html.escape(k)}"><small><span class="ml">{html.escape(k)}</span><b>{"n/a" if p is None else f"{p}%"}</b></small>'
                       f'{_bar(p)}</div>' for k, p in bars)
    _md(f'<div class="cs"><div class="cs-rank">{rank}</div><div>'
        f'<div class="cs-title">{html.escape(title)}{"<span class=star>★</span>" if saved else ""}</div>'
        f'<div class="cs-metro">{html.escape(sub)} · {html.escape(line)}</div>'
        f'<div class="cs-offices">{office_pills(firms)}'
        + (f'<span class="pref">♥ In a state you picked ({html.escape(preferred_state)})</span>' if preferred_state else "")
        + '</div>'
        f'<div class="cs-stats">{stat_html}</div>'
        + (f'<div class="cs-bars" title="Your top priorities: how this city ranks among all Big 4 metros">{bar_html}</div>'
           if bars else "")
        + f'</div><div class="ring" style="--p:{score};--c:{ring_color}" title="{html.escape(ring_tip)}"><div><div><b>{score}</b><small>match</small></div></div></div></div>')


def map_caption(title: str, pill: str, note: str, rank_pct: float | None = None) -> None:
    _md(f'<div class="map-cap"><b>{html.escape(title)}</b><span class="spill {tone_of(rank_pct)}">{html.escape(pill)}</span>'
        + (f'<small>{html.escape(note)}</small>' if note else "") + '</div>')


def callout(lines: list[str]) -> None:
    """Lines may contain **bold** markdown; rendered inside a styled box."""
    _md('<div class="callout">' + "".join(f"<p>{_bold(html.escape(line))}</p>" for line in lines) + "</div>")


def label(text: str) -> None:
    _md(f'<div class="eyebrow" style="color:{MUTED};margin:.6rem 0 .1rem">{html.escape(text)}</div>')


def rows(items: list[str]) -> None:
    _md('<div class="rows">' + "".join(items) + "</div>")


def _facts(facts: list[str]) -> str:
    return '<div class="row-facts">' + "".join(f"<span>{html.escape(f)}</span>" for f in facts) + "</div>"


def zip_row(rank: int, zcta: str, facts: list[str], reasons: list[str], fit: int | None) -> str:
    """One neighborhood: rank, ZIP with a map link, key facts, why-chips, fit score."""
    url = f"https://www.google.com/maps/search/?api=1&query=ZIP+{html.escape(zcta)}"
    why = "".join(f'<span class="chip {tone(r)}">{html.escape(r)}</span>' for r in reasons)
    score = f'<div class="fit"><b>{fit}</b><small>fit</small></div>' if fit is not None else "<div></div>"
    return (f'<div class="row"><div class="rank">{rank}</div><div>'
            f'<div class="row-title">ZIP {html.escape(zcta)}<a href="{url}" target="_blank">View on map ↗</a></div>'
            f'{_facts(facts)}{f"<div class=chips>{why}</div>" if why else ""}</div>{score}</div>')


def office_row(firm: str, office: str, address, status: str, confirmed: bool) -> str:
    """One office on a single line: firm color, name, address, service-line status (tooltip explains it)."""
    color = FIRM_DOT.get(firm, MUTED)
    addr = "" if address is None or str(address) in ("", "nan", "None") else str(address)
    tip = ("The firm posted jobs in this service line in this metro since 2022 (WageScape)." if confirmed
           else "No job-posting data for this site, so we can't confirm the service line.")
    return (f'<div class="office"><span class="dot" style="background:{color}"></span>'
            f'<b>{html.escape(firm)} · {html.escape(office)}</b>'
            f'<span class="addr">{html.escape(addr)}</span>'
            f'<span class="chip {"" if confirmed else "warn"}" title="{html.escape(tip)}">'
            f'{"✓ " if confirmed else ""}{html.escape(status)}</span></div>')


def factor_row(name: str, weight: int, value: str, pct: int | None, verdict: str | None = None) -> str:
    """One priority: name + importance dots | this metro's value | bar vs all Big 4 metros."""
    dots = "".join(f'<i class="{"on" if i < weight else ""}"></i>' for i in range(5))
    if pct is None:
        bar, verdict = ("" if verdict else _bar(None)), verdict or "Not enough data to rank"
    else:
        verdict = ("Best of all Big 4 metros" if pct == 100 else "Lowest of all Big 4 metros" if pct == 0
                   else f"Better than {pct}% of metros")
        bar = _bar(pct)
    bad = pct is not None and pct < 34
    good = pct is not None and pct >= 67
    return (f'<div class="factor{" bad" if bad else ""}"><div><div class="f-name">{html.escape(name)}</div>'
            f'<div class="f-dots" title="Your priority: {weight} of 5">{dots}</div></div>'
            f'<div class="f-value">{html.escape(value)}</div>'
            f'<div>{bar}<div class="f-verdict{" bad" if bad else " good" if good else ""}">{"▼ " if bad else "▲ " if good else ""}{html.escape(verdict)}</div></div></div>')


def factor_list(items: list[str]) -> None:
    _md('<div class="factors">' + "".join(items) + "</div>")


def zip_card(rank: int, zcta: str, tiles: list[tuple[str, str, str, str]], fit: int | None) -> str:
    """One neighborhood: header (rank, ZIP, map link, fit) + icon tiles (icon, value, label, good|mid|bad)."""
    url = f"https://www.google.com/maps/search/?api=1&query=ZIP+{html.escape(zcta)}"
    flag = {"good": "▲ Strong here", "mid": "Average", "bad": "▼ Weak here", "na": "No data"}
    tile_html = "".join(
        f'<div class="tile {st_}"><span class="ms">{icon}</span><div class="tv">{html.escape(v)}</div>'
        f'<div class="tl">{html.escape(lbl)}</div><div class="tf">{flag[st_]}</div></div>'
        for icon, v, lbl, st_ in tiles)
    fit_html = f'<span class="spill {score_tone(fit)}">{fit} fit</span>' if fit is not None else ""
    return (f'<div class="zc"><div class="zc-head"><div class="rank">{rank}</div><span class="zt">ZIP {html.escape(zcta)}</span>'
            f'<a href="{url}" target="_blank">View on map ↗</a>{fit_html}</div><div class="tiles">{tile_html}</div></div>')


def zip_legend() -> None:
    _md(f'<div class="zlegend"><span><i style="background:{GOOD_SOFT};border:1px solid #B5D2B2"></i>Strong vs. other ZIPs near this office</span>'
        f'<span><i style="background:{MID_SOFT};border:1px solid #E5CF92"></i>Average</span>'
        f'<span><i style="background:{BAD}"></i>Weak: worth a closer look</span></div>'
        f'<div class="zlegend">Each tile is rated against other ZIPs near this office. Parks, cafés and bars '
        f'are rated by how many there are per square mile, so a small, busy ZIP can rate higher than a '
        f'big one with more places.</div>')


def writeup(w: dict, priority_lines: list[str]) -> None:
    """Saved-results comparison: headline, one profile per city, the 'choose X if' verdict, per-priority lines."""
    if not w:
        return
    def chips_html(items, cls):
        return "".join(f'<span class="chip {cls}">{html.escape(i)}</span>' for i in items) or \
            '<span class="chip none">none stand out</span>'
    cities = "".join(
        f'<div class="wu-city"><div class="top"><span class="nm">{html.escape(c["name"])}</span>'
        f'<span class="spill {"good" if i == 0 else "plain"}">{c["score"]:.0f} match</span></div>'
        f'<div class="lbl">Strong on</div><div class="chips">{chips_html(c["strengths"], "g")}</div>'
        f'<div class="lbl">Weak on</div><div class="chips">{chips_html(c["weaknesses"], "r")}</div></div>'
        for i, c in enumerate(w["cities"]))
    verdict = "".join(f"<p>{_verdict_html(v)}</p>" for v in w["verdict"])
    points = "".join(f"<p>{_bold(html.escape(line))}</p>" for line in priority_lines)
    _md(f'<div class="wu-head"><span class="ms">compare_arrows</span><div><div class="wu-title">{html.escape(w["headline"])}</div>'
        f'<div class="wu-sub">Written from your priorities and the data for each city. Strong / weak = top or bottom '
        f'third of all Big 4 office metros.</div></div></div>'
        f'<div class="wu-cities">{cities}</div>'
        f'<div class="wu-verdict"><div class="lbl">How to decide</div>{verdict}</div>'
        f'<div class="wu-points">{points}</div>')


def _verdict_html(v: str) -> str:
    """Bold the city name in 'Choose <city> if ...'."""
    if v.startswith("Choose ") and " if " in v:
        city, rest = v[len("Choose "):].split(" if ", 1)
        return f"Choose <b>{html.escape(city)}</b> if {html.escape(rest)}"
    return html.escape(v)


def level_legend(levels: dict[int, str]) -> None:
    """Compact key for the 1-5 priority sliders."""
    items = "".join(f'<span{" class=zero" if n == 0 else ""}><b>{n}</b>{html.escape(t)}</span>' for n, t in levels.items())
    _md(f'<div class="levels">{items}<span class="hint">Everything starts at 3. Set 0 to leave a factor out completely.</span></div>')


def map_legend(items: list[tuple[str, str, str]]) -> None:
    """items: (kind, color, label); kind = dot | ring | num | ringnum | hint."""
    out = []
    for kind, color, text in items:
        if kind == "hint":
            out.append(f'<span class="hint">{html.escape(text)}</span>')
        elif kind == "dot":
            out.append(f'<span><i style="background:{color};border:1.5px solid #1B2632"></i>{html.escape(text)}</span>')
        elif kind == "ring":
            out.append(f'<span><i class="ring" style="border-color:{color}"></i>{html.escape(text)}</span>')
        elif kind == "num":
            out.append(f'<span><i class="num" style="background:{color}">1</i>{html.escape(text)}</span>')
        else:
            out.append(f'<span><i class="ringnum" style="border-color:{color}">1</i>{html.escape(text)}</span>')
    _md('<div class="legend">' + "".join(out) + "</div>")


def footer(text: str) -> None:
    _md(f'<div class="footer">{html.escape(text)}</div>')


def _bold(s: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
