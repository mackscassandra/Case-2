"""FBI crime, earlier years, for agencies that are missing or incomplete in 11_fbi_crime.py's year.

Some big police departments sent the FBI nothing (or only part of a year) for 2024. The API
returns zeros for them, so whole metros dropped below the coverage cutoff in build_tables.py
and got the median safety score: Orlando PD, New Orleans PD and Jackson PD among them.

For every such agency in a Big 4 office metro this script asks the same FBI API for 2023,
then 2022, ... back to OLDEST_YEAR, and keeps the most recent year that has (nearly) a full
year of data. build_tables.py substitutes those counts and records the year used.

An agency counts as missing or incomplete when, in fbi_crime_agency:
  - it serves 1,000+ people and shows 0 violent and 0 property crimes (didn't report), or
  - it serves 50,000+ people and fewer than MIN_MONTHS months of 2024 have any crime (partial
    year; e.g. Orange County Sheriff, FL shows 283 violent crimes for 960k people).

Needs FBI_API_KEY. Output: data/processed/fbi_crime_fallback.parquet (one row per agency
checked; fallback_year is blank when no usable earlier year exists).
"""
import importlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from common import HEADERS, PROCESSED, RAW, api_key, save

fbi = importlib.import_module("11_fbi_crime")   # same API base, paths and offense codes

CHECK_YEAR = fbi.YEAR          # the year 11_fbi_crime.py pulled (2024)
OLDEST_YEAR = 2019             # don't reach back further than this
MIN_MONTHS = 10                # months with any reported crime for a year to count as complete
ZERO_MEANS_MISSING_ABOVE_POP = 1_000
CHECK_MONTHS_ABOVE_POP = 50_000
CACHE = RAW / "fbi_fallback"
WORKERS = 6


def monthly(ori: str, offense: str, year: int, retries: int = 5) -> dict | None:
    """Raw API response for one agency, offense and year (cached on disk)."""
    path = CACHE / f"{ori}_{offense}_{year}.json"
    if path.exists():
        return json.loads(path.read_text())
    params = {"from": f"01-{year}", "to": f"12-{year}", "API_KEY": api_key("FBI_API_KEY")}
    url = fbi.BASE + fbi.SUMMARY_PATH.format(ori=ori, offense=offense)
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=fbi.TIMEOUT)
            if r.status_code == 429:
                time.sleep(float(r.headers.get("Retry-After", 10 * attempt)))
                continue
            js = {} if r.status_code == 404 else (r.raise_for_status() or r.json())
            CACHE.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(js))
            return js
        except (requests.RequestException, ValueError):
            time.sleep(2 * attempt)
    return None


def series(js: dict | None, agency_name: str | None) -> dict:
    """{month: count} for the agency's own series (not the state or US lines)."""
    try:
        actuals = js["offenses"]["actuals"]
    except (KeyError, TypeError):
        return {}
    key = f"{agency_name} Offenses"
    if key not in actuals:
        skip = ("United States", "Clearances")
        cands = [k for k in actuals if k.endswith("Offenses") and not k.startswith(skip)]
        # The response also has a series named after the state; keep the agency's.
        words = ("Police", "Sheriff", "Department", "Office", "Marshal", "Public Safety")
        cands = [k for k in cands if any(w in k for w in words)] or cands
        if len(cands) != 1:
            return {}
        key = cands[0]
    return {m: v for m, v in actuals[key].items() if v is not None}


def year_counts(ori: str, name: str | None, year: int) -> tuple[float, float, int]:
    """(violent, property, months with any crime) for one agency-year."""
    v = series(monthly(ori, "V", year), name)
    p = series(monthly(ori, "P", year), name)
    months = {m for m in set(v) | set(p) if (v.get(m) or 0) + (p.get(m) or 0) > 0}
    return float(sum(v.values())), float(sum(p.values())), len(months)


def check(a) -> dict:
    rec = {"ori": a.ori, "agency_name": a.agency_name, "cbsa_code": a.cbsa_code,
           "population": a.population, "reason": a.reason}
    if a.reason == "partial_year":
        _, _, rec[f"months_{CHECK_YEAR}"] = year_counts(a.ori, a.agency_name, CHECK_YEAR)
        if rec[f"months_{CHECK_YEAR}"] >= MIN_MONTHS:
            rec["reason"] = "complete"          # full year after all; nothing to replace
            return rec
    for year in range(CHECK_YEAR - 1, OLDEST_YEAR - 1, -1):
        v, p, months = year_counts(a.ori, a.agency_name, year)
        if months >= MIN_MONTHS:
            rec.update(fallback_year=year, violent_count=v, property_count=p, months_reported=months)
            break
    return rec


def main():
    api_key("FBI_API_KEY")
    ag = pd.read_parquet(PROCESSED / "fbi_crime_agency.parquet")
    pop = ag["population"].fillna(0)
    zero = ag["violent_count"].fillna(0).eq(0) & ag["property_count"].fillna(0).eq(0)
    ag["reason"] = None
    ag.loc[pop.ge(CHECK_MONTHS_ABOVE_POP) & ~zero, "reason"] = "partial_year"
    ag.loc[pop.ge(ZERO_MEANS_MISSING_ABOVE_POP) & zero, "reason"] = "not_reported"
    todo = ag[ag["reason"].notna()]
    if "--only" in sys.argv:                     # e.g. --only 36740,35380 (CBSA codes)
        todo = todo[todo["cbsa_code"].isin(sys.argv[sys.argv.index("--only") + 1].split(","))]
    print(f"  checking {len(todo):,} agencies "
          f"({todo['reason'].value_counts().to_dict()}) in {todo['cbsa_code'].nunique()} metros")

    with ThreadPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(check, todo.itertuples()))
    out = pd.DataFrame(rows)
    for c in ["fallback_year", "violent_count", "property_count", "months_reported", f"months_{CHECK_YEAR}"]:
        if c not in out:
            out[c] = pd.NA
    out["fallback_year"] = out["fallback_year"].astype("Int64")
    out["checked_year"] = CHECK_YEAR

    used = out["fallback_year"].notna()
    print(f"  earlier year found for {int(used.sum()):,} of {len(out):,} agencies; "
          f"years used: {out.loc[used, 'fallback_year'].value_counts().sort_index().to_dict()}")
    big = out[out["population"].ge(100_000)].sort_values("population", ascending=False)
    print(big[["agency_name", "cbsa_code", "population", "reason", "fallback_year",
               "violent_count", "property_count"]].head(40).to_string(index=False))
    save(out, "fbi_crime_fallback")


if __name__ == "__main__":
    main()
