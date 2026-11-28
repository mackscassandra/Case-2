"""Entry-level (staff) salaries by firm and service line from a crowd-sourced Big 4 salary survey.

Source: a public Google Sheet of self-reported salaries (SHEET_ID below; "anyone with the link
can view"). It is downloaded once with Google's CSV address and cached in data/raw/salary_survey/
(git-ignored). The raw rows are never committed: they are individual people's pay, plus gender
and ethnicity columns we do not use. Only the aggregates below are written.

  python ingest/19_salary_survey.py

Writes
  data/processed/salary_survey_entry.parquet    n, p25, median, p75 per firm x line, with the window used
  data/processed/salary_base_survey_draft.csv   draft rows for data/manual/salary_base.csv (not copied automatically)

Rules
  - US, USD, Deloitte / PwC / EY / KPMG, level "Staff / Accountant / Analyst / Associate",
    at most 1 year of experience, salary between $40,000 and $160,000
  - Audit, Tax and Advisory are separate lines (Consulting, Financial Advisory and Risk are
    "Advisory"). Audit and Tax differ by only $0-3k per firm in this data, so pooling them into
    one row is also reasonable (the app accepts a single "Audit & Tax" row; see docs/salary_sources.md).
  - Most recent window first: entry year >= 2025; if a firm x line has fewer than MIN_N answers
    there, widen to >= 2024; if still fewer, it is left out. The window used is recorded.
Self-reported and unverified; see docs/salary_sources.md for caveats.
"""
from __future__ import annotations

import pandas as pd

from common import PROCESSED, RAW, download, save

SHEET_ID = "1qnX5o_E-rrkFV4sZaY2ujNDeBx3-V-5yQOa8IsHi50Y"
URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&gid=0"
SOURCE_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit?usp=sharing"
DRAFT = PROCESSED / "salary_base_survey_draft.csv"

FIRMS = ("Deloitte", "PwC", "EY", "KPMG")
ENTRY_LEVEL = "Staff / Accountant / Analyst / Associate"
MAX_YEARS_EXPERIENCE = 1
SALARY_RANGE = (40_000, 160_000)
WINDOWS = (2025, 2024)     # try the most recent first
MIN_N = 25                 # answers needed for a firm x line to be reported
LINES = {"Audit": "Audit", "Tax": "Tax",
         "Consulting": "Advisory", "Financial Advisory": "Advisory", "Risk": "Advisory"}


def entry_level(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["firm"] = d["Firm Name"].astype(str).str.strip()
    d = d[d["firm"].isin(FIRMS) & (d["Country"] == "United States") & (d["Currency"] == "$ USD")]
    d["salary"] = pd.to_numeric(d["Salary"].astype(str).str.replace(r"[$,\s]", "", regex=True), errors="coerce")
    d["line"] = d["Stream"].map(LINES)
    d["entry_year"] = pd.to_numeric(d["Year of Entry"], errors="coerce")
    keep = ((d["Level dropdown"] == ENTRY_LEVEL) & (d["Years of experience"] <= MAX_YEARS_EXPERIENCE)
            & d["salary"].between(*SALARY_RANGE) & d["line"].notna() & d["entry_year"].notna())
    return d[keep]


def summarize(e: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (firm, line), g in e.groupby(["firm", "line"]):
        for start in WINDOWS:
            w = g[g["entry_year"] >= start]
            if len(w) >= MIN_N:
                rows.append({"firm": firm, "line": line, "n": len(w), "p25": w["salary"].quantile(.25),
                             "median": w["salary"].median(), "p75": w["salary"].quantile(.75),
                             "entry_year_from": start,
                             "as_of": pd.to_datetime(w["Created"], errors="coerce", utc=True).max().strftime("%Y-%m-%d")})
                break
    return pd.DataFrame(rows).round(0)


def draft_salary_base(s: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "firm": s["firm"], "service_line": s["line"], "level": "entry",
        "salary_low": s["p25"], "salary_high": s["p75"],
        "location_of_posting": "US (self-reported; mix of metros, skews to large ones)",
        "source": "Crowd-sourced Big 4 salary survey (self-reported, unverified): staff level, <=1 yr experience, "
                  "entry year >= " + s["entry_year_from"].astype(int).astype(str) + ", n=" + s["n"].astype(int).astype(str)
                  + "; low/high = 25th/75th percentile",
        "source_url": SOURCE_URL, "as_of": s["as_of"]})


def main():
    print("Big 4 entry-level salaries from the crowd-sourced survey")
    path = download(URL, RAW / "salary_survey" / "survey.csv")
    raw = pd.read_csv(path, low_memory=False)
    missing = [c for c in ("Firm Name", "Stream", "Level dropdown", "Years of experience", "Country", "Currency",
                           "Salary", "Year of Entry", "Created") if c not in raw.columns]
    if missing:
        raise SystemExit(f"The sheet no longer has columns {missing}. Columns found: {list(raw.columns)}")
    e = entry_level(raw)
    print(f"  {len(raw):,} responses -> {len(e):,} US Big 4 entry-level answers")
    s = summarize(e)
    print(s.to_string(index=False))
    save(s, "salary_survey_entry")
    DRAFT.parent.mkdir(parents=True, exist_ok=True)
    draft_salary_base(s).to_csv(DRAFT, index=False)
    print(f"  draft rows for salary_base.csv: {len(s)} -> {DRAFT.relative_to(PROCESSED.parent.parent)}")


if __name__ == "__main__":
    main()
