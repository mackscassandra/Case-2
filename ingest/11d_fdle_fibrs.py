"""Florida (FDLE) FIBRS offenses by agency, for Florida agencies missing from the FBI pull.

The FBI's agency data is badly incomplete for Florida: Orlando PD has no usable year 2019-2024,
and Orange, Seminole and Palm Beach County Sheriff sent only part of 2024. FDLE publishes what
every agency submitted to the state's incident-based system (FIBRS):
https://www.fdle.state.fl.us/crime-public-safety/crime-data/florida-incident-based-report-reporting-system-fibrs
("Dataset" link; FDLE blocks automated downloads, so the file is saved by hand to
data/manual/fdle_fibrs_offenses.xlsx).

Mapped to the FBI's violent/property crime:
  violent  = murder and non-negligent manslaughter, forcible sex offenses, robbery,
             aggravated assault (FDLE's "forcible sex offenses" also includes fondling, which
             the FBI's rape count leaves out, so violent crime runs slightly high)
  property = burglary, all larceny types, motor vehicle theft, arson

Many agencies' submissions are incomplete in some years (Orange County Sheriff: 83 violent
crimes per 100k in 2024, 421 in 2025; Orlando PD under 15 per 100k in every year). For each
agency the most recent believable year is kept, preferring CRIME_YEAR, then later, then
earlier years. A year is believable when it has 10+ months with crime, a combined
violent + property rate of at least MIN_RATE per 100k, and at least half the agency's best
year. Agencies with no believable year (Orlando PD, Seminole County Sheriff) are left out.

Output: data/processed/fdle_fibrs_agency.parquet, one row per agency with a usable year.
"""
import pandas as pd

from common import MANUAL, save

CRIME_YEAR = 2024
YEAR_PREFERENCE = [2024, 2025, 2023, 2022, 2021]   # closest to the FBI's year first
MIN_MONTHS = 10
MIN_RATE = 250          # violent + property per 100k; the lowest-crime US cities are well above this
MIN_SHARE_OF_BEST = 0.5
SRC = MANUAL / "fdle_fibrs_offenses.xlsx"
VIOLENT = ["Murder and Non-Negligent Manslaughter", "Forcible Sex Offenses", "Robbery", "Aggravated Assault"]
PROPERTY = ["Burglary", "Larceny - Pocket Picking", "Larceny - Purse Snatching", "Larceny - Shoplifting",
            "Larceny - From Motor Vehicle", "Larceny - Motor Vehicle Parts", "Larceny - From Building",
            "Larceny - Coin-Operated Machine", "Larceny - All Other", "Motor Vehicle Theft", "Arson"]


def read_year(year: int) -> pd.DataFrame:
    d = pd.read_excel(SRC, sheet_name=f"FIBRS Offense {year}", header=None)
    # Row 1 names each offense once, over its 12 month columns; row 2 has the months.
    offense = d.iloc[1].where(d.iloc[1].astype(str).str.strip().ne("nan")).ffill()
    body = d.iloc[3:].reset_index(drop=True)
    body = body[body[1].notna()]
    out = pd.DataFrame({"county": body[0].astype(str).str.strip(),
                        "agency_name": body[1].astype(str).str.strip(),
                        "population": pd.to_numeric(body[2], errors="coerce")})

    def total(names):
        cols = [c for c in d.columns if c >= 3 and str(offense[c]).strip() in names]
        missing = set(names) - {str(offense[c]).strip() for c in cols}
        if missing:
            raise SystemExit(f"offense columns not found in {year}: {missing}")
        vals = body[cols].apply(pd.to_numeric, errors="coerce")
        return vals.sum(axis=1), vals

    out["violent_count"], v = total(VIOLENT)
    out["property_count"], p = total(PROPERTY)
    # Months with any violent or property crime (a full year of reporting should have ~12).
    months = sorted({str(x) for x in d.iloc[2, 3:] if str(x).startswith(str(year))})
    month_of = {c: str(d.iloc[2, c]) for c in d.columns if c >= 3}
    both = pd.concat([v, p], axis=1)
    by_month = both.T.groupby(both.columns.map(month_of)).sum().T
    out["months_reported"] = (by_month[months] > 0).sum(axis=1)
    out["crime_year"] = year
    return out


def main():
    years = pd.concat([read_year(y) for y in YEAR_PREFERENCE], ignore_index=True)
    years = years[years["population"].gt(0)].copy()
    years["rate"] = (years["violent_count"] + years["property_count"]) / years["population"] * 1e5
    years["best_rate"] = years.groupby("agency_name")["rate"].transform("max")
    years["usable"] = (years["months_reported"].ge(MIN_MONTHS) & years["rate"].ge(MIN_RATE)
                       & years["rate"].ge(MIN_SHARE_OF_BEST * years["best_rate"]))
    years["pref"] = years["crime_year"].map({y: i for i, y in enumerate(YEAR_PREFERENCE)})
    best = (years[years["usable"]].sort_values("pref").groupby("agency_name", as_index=False).first())
    out = best[["county", "agency_name", "population", "violent_count", "property_count",
                "months_reported", "crime_year"]]
    print(f"  {years['agency_name'].nunique():,} Florida agencies; usable year found for {len(out):,}; "
          f"years used: {out['crime_year'].value_counts().sort_index().to_dict()}")
    keys = ("Orlando Police|Orange County Sheriff|Seminole County Sheriff|Osceola County Sheriff|"
            "Lake County Sheriff|Palm Beach County Sheriff|Miami-Dade Police|Broward")
    show = years[years["agency_name"].str.contains(keys)].sort_values(["agency_name", "crime_year"])
    print(show[["agency_name", "crime_year", "months_reported", "rate", "usable"]].round(0).to_string(index=False))
    save(out, "fdle_fibrs_agency")


if __name__ == "__main__":
    main()
