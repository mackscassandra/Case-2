"""Visual layer for the Streamlit app: extra CSS on top of .streamlit/config.toml, plus small HTML helpers.

Kept separate from app logic so design edits never touch scoring or data code.
Containers are styled by their `key` (Streamlit adds a `st-key-<key>` class), e.g. key="hero", key="card_12420".
"""
from __future__ import annotations

import html
import re

import streamlit as st

SAGE, SAGE_SOFT, CLAY, CLAY_SOFT = "#4F6F62", "#E3ECE6", "#B5704F", "#F3E4DA"
INK, MUTED, LINE, CARD = "#2F2D2A", "#6E675D", "#DDD4C6", "#FFFDF9"

CSS = f"""
<style>
/* ---------- page ---------- */
.block-container {{ padding-top: 3.5rem; max-width: 1180px; }}
[data-testid="stCaptionContainer"], .stCaption {{ color: {MUTED}; }}

/* ---------- hero band (questionnaire + results headers) ---------- */
.st-key-hero {{
  background: linear-gradient(120deg, {SAGE_SOFT} 0%, #F1ECE3 55%, {CLAY_SOFT} 100%);
  border: 1px solid {LINE}; border-radius: 16px; padding: 1.6rem 1.8rem 1.2rem;
}}
.st-key-hero h1 {{ font-size: 2.1rem; letter-spacing: -0.02em; padding-bottom: .2rem; }}
.eyebrow {{ text-transform: uppercase; letter-spacing: .12em; font-size: .72rem; font-weight: 600;
            color: {CLAY}; margin-bottom: .25rem; }}

/* ---------- step indicator ---------- */
.steps {{ display: flex; gap: .5rem; margin: .4rem 0 .2rem; flex-wrap: wrap; }}
.step {{ display: flex; align-items: center; gap: .45rem; padding: .35rem .8rem; border-radius: 999px;
         font-size: .85rem; color: {MUTED}; background: rgba(255,255,255,.55); border: 1px solid {LINE}; }}
.step b {{ display: inline-grid; place-items: center; width: 1.35rem; height: 1.35rem; border-radius: 50%;
           background: {LINE}; color: {INK}; font-size: .75rem; }}
.step.on {{ color: {INK}; background: {CARD}; border-color: {SAGE}; font-weight: 600; }}
.step.on b, .step.done b {{ background: {SAGE}; color: #fff; }}

/* ---------- cards (questionnaire panel, metro cards, map) ---------- */
[class*="st-key-card"], .st-key-panel, .st-key-mapbox {{
  background: {CARD}; border: 1px solid {LINE} !important; border-radius: 14px;
  box-shadow: 0 1px 2px rgba(47,45,42,.04), 0 6px 18px rgba(47,45,42,.05); padding: 1.2rem 1.4rem;
}}
[class*="st-key-card"] h3 {{ font-size: 1.35rem; }}

/* metric tiles inside cards */
[data-testid="stMetric"] {{ background: #F8F4EE; border: 1px solid #EAE2D5; border-radius: 10px;
                            padding: .65rem .85rem; }}
[data-testid="stMetricLabel"] p {{ font-size: .78rem; color: {MUTED}; text-transform: uppercase;
                                   letter-spacing: .05em; }}

/* reason chips */
.chips {{ display: flex; flex-wrap: wrap; gap: .4rem; margin: .5rem 0 .2rem; }}
.chip {{ background: {SAGE_SOFT}; color: #34503F; border-radius: 999px; padding: .28rem .75rem;
         font-size: .83rem; }}
.chip.warn {{ background: {CLAY_SOFT}; color: #7A4630; }}
.chip.plain {{ background: #F1ECE3; color: {INK}; }}

/* callout for compare summary */
.callout {{ background: {CARD}; border: 1px solid {LINE}; border-left: 4px solid {CLAY};
            border-radius: 10px; padding: .9rem 1.1rem; margin-bottom: 1rem; }}
.callout p {{ margin: .25rem 0; }}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] h2 {{ font-size: 1.05rem; margin-top: .4rem; }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ background: {CARD}; border-radius: 10px; }}

/* ---------- tabs ---------- */
[data-testid="stTabs"] button[role="tab"] p {{ font-weight: 600; }}

/* ---------- list rows: neighborhoods (ZIPs) and offices ---------- */
.rows {{ display: flex; flex-direction: column; gap: .55rem; margin-top: .4rem; }}
.row {{ display: grid; grid-template-columns: 2.2rem 1fr auto; gap: .9rem; align-items: start;
        background: #FBF8F3; border: 1px solid #EAE2D5; border-radius: 12px; padding: .8rem 1rem; }}
.rank {{ width: 2rem; height: 2rem; border-radius: 50%; background: {SAGE_SOFT}; color: #34503F;
         display: grid; place-items: center; font-weight: 600; font-size: .9rem; }}
.row-title {{ font-weight: 600; font-size: 1rem; color: {INK}; }}
.row-title a {{ font-weight: 500; font-size: .8rem; color: {SAGE}; margin-left: .5rem; text-decoration: none; }}
.row-facts {{ color: {MUTED}; font-size: .86rem; margin-top: .15rem; line-height: 1.45; }}
.row-facts span + span::before {{ content: "·"; margin: 0 .45rem; color: #B9AE9E; }}
.row .chips {{ margin: .45rem 0 0; }}
.row .chip {{ font-size: .78rem; padding: .2rem .6rem; }}
.fit {{ text-align: center; min-width: 3.4rem; }}
.fit b {{ display: block; font-size: 1.35rem; color: {SAGE}; line-height: 1.1; }}
.fit small {{ color: {MUTED}; font-size: .7rem; text-transform: uppercase; letter-spacing: .05em; }}
.dot {{ width: .8rem; height: .8rem; border-radius: 50%; margin: .4rem auto 0; }}
.section-label {{ font-size: .78rem; font-weight: 600; text-transform: uppercase; letter-spacing: .06em;
                  color: {MUTED}; margin: 1.1rem 0 .1rem; }}

/* ---------- offices (one line each) ---------- */
.office {{ display: flex; flex-wrap: wrap; align-items: center; gap: .35rem .7rem; padding: .55rem .2rem;
           border-bottom: 1px solid #EFE8DC; font-size: .95rem; }}
.office:last-child {{ border-bottom: 0; }}
.office .dot {{ width: .7rem; height: .7rem; border-radius: 50%; margin: 0; flex: none; }}
.office .addr {{ color: {MUTED}; font-size: .88rem; }}
.office .chip {{ margin-left: auto; font-size: .8rem; }}

/* ---------- priority factors ---------- */
.factors {{ border: 1px solid #EAE2D5; border-radius: 12px; overflow: hidden; margin-top: .5rem; }}
.factor {{ display: grid; grid-template-columns: minmax(170px, 1.1fr) minmax(170px, 1.2fr) 1.3fr; gap: 1rem;
           align-items: center; padding: .7rem 1rem; background: #FBF8F3; border-bottom: 1px solid #EFE8DC; }}
.factor:last-child {{ border-bottom: 0; }}
.f-name {{ font-weight: 600; font-size: .98rem; color: {INK}; }}
.f-dots {{ display: flex; gap: 3px; margin-top: .3rem; }}
.f-dots i {{ width: 8px; height: 8px; border-radius: 50%; background: #E3DACB; }}
.f-dots i.on {{ background: {SAGE}; }}
.f-value {{ font-size: .98rem; color: {INK}; }}
.bar {{ height: 8px; border-radius: 999px; background: #ECE5D9; overflow: hidden; }}
.bar > div {{ height: 100%; border-radius: 999px; }}
.bar .good {{ background: #6F9681; }} .bar .mid {{ background: #C2A46B; }} .bar .low {{ background: {CLAY}; }}
.f-verdict {{ font-size: .82rem; color: {MUTED}; margin-top: .3rem; }}
@media (max-width: 760px) {{ .factor {{ grid-template-columns: 1fr; gap: .35rem; }} }}

.footer {{ color: {MUTED}; font-size: .78rem; border-top: 1px solid {LINE}; padding-top: .8rem; margin-top: 1rem; }}
</style>
"""


def inject() -> None:
    st.html(CSS)


def eyebrow(text: str) -> None:
    st.markdown(f'<div class="eyebrow">{html.escape(text)}</div>', unsafe_allow_html=True)


def steps(current: int, names: dict[int, str]) -> None:
    parts = []
    for n, name in names.items():
        cls = "on" if n == current else ("done" if n < current else "")
        parts.append(f'<div class="step {cls}"><b>{"✓" if n < current else n}</b>{html.escape(name)}</div>')
    st.markdown(f'<div class="steps">{"".join(parts)}</div>', unsafe_allow_html=True)


def tone(reason: str) -> str:
    """Terracotta for weak points ("lowest", or better than fewer than half), green otherwise."""
    m = re.search(r"better than (\d+)%", reason)
    return "warn" if "lowest" in reason or (m and int(m.group(1)) < 50) else ""


def chips(items: list[str], kind: str | None = None) -> None:
    if items:
        body = "".join(f'<span class="chip {tone(i) if kind is None else kind}">{html.escape(i)}</span>'
                       for i in items)
        st.markdown(f'<div class="chips">{body}</div>', unsafe_allow_html=True)


def callout(lines: list[str]) -> None:
    """Lines may contain **bold** markdown; rendered inside a styled box."""
    with st.container(key="callout_box"):
        st.markdown('<div class="callout">' + "".join(
            f"<p>{_bold(html.escape(line))}</p>" for line in lines) + "</div>", unsafe_allow_html=True)


FIRM_DOT = {"Deloitte": "#7FA35A", "PwC": "#C0643F", "EY": "#C9A93E", "KPMG": "#4C6A93"}


def label(text: str) -> None:
    st.markdown(f'<div class="section-label">{html.escape(text)}</div>', unsafe_allow_html=True)


def rows(items: list[str]) -> None:
    st.markdown('<div class="rows">' + "".join(items) + "</div>", unsafe_allow_html=True)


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
        bar, verdict = ("" if verdict else '<div class="bar empty"></div>'), verdict or "Not enough data to rank"
    else:
        tone_cls = "good" if pct >= 67 else ("mid" if pct >= 34 else "low")
        verdict = ("Best of all Big 4 metros" if pct == 100 else "Lowest of all Big 4 metros" if pct == 0
                   else f"Better than {pct}% of Big 4 metros")
        bar = f'<div class="bar"><div class="{tone_cls}" style="width:{max(pct, 3)}%"></div></div>'
    return (f'<div class="factor"><div><div class="f-name">{html.escape(name)}</div>'
            f'<div class="f-dots" title="Your priority: {weight} of 5">{dots}</div></div>'
            f'<div class="f-value">{html.escape(value)}</div>'
            f'<div>{bar}<div class="f-verdict">{html.escape(verdict)}</div></div></div>')


def factor_list(items: list[str]) -> None:
    st.markdown('<div class="factors">' + "".join(items) + "</div>", unsafe_allow_html=True)


def footer(text: str) -> None:
    st.markdown(f'<div class="footer">{html.escape(text)}</div>', unsafe_allow_html=True)


def _bold(s: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
