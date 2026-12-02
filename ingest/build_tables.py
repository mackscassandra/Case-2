"""Join every processed dataset into the two tables the app reads:
  data/processed/zip_features.parquet    one row per ZIP (ZCTA)
  data/processed/metro_features.parquet  one row per metro (CBSA)
Missing datasets are skipped with a warning, so this runs at any stage.
"""
import numpy as np
import pandas as pd

from common import PROCESSED, save


def load(name: str, cols=None) -> pd.DataFrame | None:
    p = PROCESSED / f"{name}.parquet"
    if not p.exists():
        print(f"  (missing {name}, skipped)")
        return None
    df = pd.read_parquet(p, columns=cols)
    return df.drop(columns="geometry", errors="ignore")


def join(base: pd.DataFrame, other: pd.DataFrame | None, key: str) -> pd.DataFrame:
    if other is None:
        return base
    other = other.drop(columns=[c for c in other.columns if c in base.columns and c != key])
    return base.merge(other, on=key, how="left")


# The FBI API returns zeros (not blanks) for agencies that didn't submit data: e.g. the
# Jackson, Orlando and New Orleans police departments show 0 violent and 0 property crimes.
# An agency serving 1,000+ people with zero of both is treated as not reporting.
ZERO_MEANS_MISSING_ABOVE_POP = 1_000
# If agencies covering less than 75% of a metro's agency population reported, the metro's
# rate is left blank (the engine fills it with the median and flags it as estimated).
MIN_REPORTING_POP_SHARE = 0.75


# FBI name -> FDLE name, after lowercasing and dropping punctuation.
FDLE_NAME_ALIASES = {"miamidade county police department": "miamidade police department"}


def fill_crime_gaps(c: pd.DataFrame, z: pd.DataFrame) -> pd.DataFrame:
    """Substitute other sources where an agency's 2024 FBI data is missing or partial.

    - fdle_fibrs_agency (11d): Florida agencies, from the state's own data (most recent
      believable year; Orange County Sheriff 2025).
    - fbi_crime_fallback (11b): otherwise, the agency's most recent full earlier FBI year (e.g. New
      Orleans PD 2023, Jackson PD 2020). Partial-year 2024 agencies with no full earlier
      year are dropped, since a few months of counts would understate their crime.
    - pr_police_crime (11c): Puerto Rico Police totals per municipio, added as one
      "agency" each (the FBI download has no Puerto Rico agencies).
    crime_source records which source each agency's counts came from.
    """
    c = c.copy()
    c["crime_source"] = "FBI"
    fb = load("fbi_crime_fallback")
    fb = fb.set_index("ori") if fb is not None else None
    partial = fb[fb["reason"] == "partial_year"].index if fb is not None else []
    need = ~c["reported"] | c["ori"].isin(partial)

    fl = load("fdle_fibrs_agency")
    if fl is not None:
        key = lambda s: (s.str.lower().str.replace("'s", "s", regex=False)
                         .str.replace(r"[^a-z0-9 ]", "", regex=True).str.strip()
                         .replace(FDLE_NAME_ALIASES))
        fl = fl.assign(k=key(fl["agency_name"])).drop_duplicates("k").set_index("k")
        k = key(c["agency_name"].fillna(""))
        hit = need & c["ori"].str.startswith("FL") & k.isin(fl.index)
        for col in ["violent_count", "property_count", "crime_year"]:
            c.loc[hit, col] = k[hit].map(fl[col]).values
        c.loc[hit, ["crime_source", "reported"]] = ["Florida FDLE (FIBRS)", True]
        need &= ~hit
        print(f"  crime: {int(hit.sum())} Florida agencies use FDLE data")

    if fb is not None:
        sub = fb[fb["fallback_year"].notna()]
        hit = need & c["ori"].isin(sub.index)
        for col in ["violent_count", "property_count"]:
            c.loc[hit, col] = c.loc[hit, "ori"].map(sub[col])
        c.loc[hit, "crime_year"] = c.loc[hit, "ori"].map(sub["fallback_year"]).astype(int)
        c.loc[hit, "crime_source"] = "FBI (earlier year)"
        c.loc[hit, "reported"] = True
        need &= ~hit
        print(f"  crime: {int(hit.sum())} agencies use an earlier FBI year")
    # Partial-year 2024 agencies with no substitute: a few months of counts would understate crime.
    drop = need & c["ori"].isin(partial)
    c.loc[drop, "reported"] = False
    print(f"  crime: {int(drop.sum())} partial-year agencies dropped (no substitute)")
    pr = load("pr_police_crime")
    if pr is not None:
        # Municipio population and metro from the ZIPs in it (each ZCTA is assigned to one county).
        zp = z[z["county_fips"].str.startswith("72", na=False)]
        pop = zp.groupby("county_fips").agg(population=("pop_total", "sum"), cbsa_code=("cbsa_code", "first"))
        pr = pr.join(pop, on="county_fips")
        rows = pd.DataFrame({
            "ori": "PR-" + pr["county_fips"], "agency_name": pr["municipio"] + " (Policía de Puerto Rico)",
            "cbsa_code": pr["cbsa_code"], "population": pr["population"],
            "violent_count": pr["violent_count"], "property_count": pr["property_count"],
            "reported": True, "crime_year": pr["crime_year"], "crime_source": "Puerto Rico Police",
        })
        rows = rows[rows["cbsa_code"].notna()]
        c = pd.concat([c, rows], ignore_index=True)
        print(f"  crime: {len(rows)} Puerto Rico municipios added")
    return c


def crime_by_metro(z: pd.DataFrame) -> pd.DataFrame | None:
    c = load("fbi_crime_agency")
    if c is None:
        return None
    c = c[c["population"].gt(0)].copy()
    all_zero = c["violent_count"].eq(0) & c["property_count"].eq(0)
    c["reported"] = c["reported"] & ~(all_zero & c["population"].ge(ZERO_MEANS_MISSING_ABOVE_POP))
    c = fill_crime_gaps(c, z)
    r = c[c["reported"]]
    g = r.groupby("cbsa_code")
    filled = r[r["crime_source"].ne("FBI")].groupby("cbsa_code")["population"].sum()
    out = pd.DataFrame({
        "violent_per_100k": g["violent_count"].sum() / g["population"].sum() * 1e5,
        "property_per_100k": g["property_count"].sum() / g["population"].sum() * 1e5,
        "crime_agencies_reporting": g.size(),
        "crime_agencies_total": c.groupby("cbsa_code").size(),
        "crime_pop_coverage": g["population"].sum() / c.groupby("cbsa_code")["population"].sum(),
        # Share of the reporting population whose counts came from another source or year,
        # and the oldest data year used (2024 = FBI only).
        "crime_filled_pop_share": filled.reindex(g.size().index).fillna(0) / g["population"].sum(),
        "crime_year_oldest": g["crime_year"].min(),
    }).reset_index()
    out["crime_pop_coverage"] = out["crime_pop_coverage"].fillna(0)
    low = out["crime_pop_coverage"] < MIN_REPORTING_POP_SHARE
    out.loc[low, ["violent_per_100k", "property_per_100k"]] = float("nan")
    print(f"  crime: {int(low.sum())} metros blanked (<{MIN_REPORTING_POP_SHARE:.0%} of population reporting)")
    return out


MIN_ZIPS_FOR_METRO_RATIO = 5
MIN_CENSUS_RENT = 300   # ACS reports $99-$250 for a few tiny rural ZIPs (bottom-coded); not usable


def add_rent_estimate(z: pd.DataFrame) -> pd.DataFrame:
    """Fill the ZIP rent gap. Zillow (ZORI) covers only ~25% of ZIPs (~52% in Big 4 metros).

    rent_est    = Zillow rent where it exists, else Census median gross rent scaled up to
                  Zillow's level, else the metro's median Zillow rent.
    rent_source = "zillow" | "census-scaled" | "metro-median" (blank if nothing is available).
    The scale factor is the median Zillow/Census ratio of the metro's ZIPs that have both
    (national median if the metro has fewer than MIN_ZIPS_FOR_METRO_RATIO). Census rent runs
    lower than market rent, and this scaling cut the median error vs Zillow from 18% to 11%.
    See docs/rent_estimate.md for the numbers behind this choice.
    """
    if "zori_latest" not in z or "median_gross_rent" not in z:
        return z
    z = z.copy()
    census = z["median_gross_rent"].where(z["median_gross_rent"] >= MIN_CENSUS_RENT)
    both = z["zori_latest"].notna() & census.notna()
    ratio = (z["zori_latest"] / census)[both]
    by_metro = ratio.groupby(z.loc[both, "cbsa_code"])
    metro_ratio = by_metro.median()[by_metro.count() >= MIN_ZIPS_FOR_METRO_RATIO]
    scale = z["cbsa_code"].map(metro_ratio).fillna(ratio.median())
    census_scaled = census * scale
    metro_median = z.groupby("cbsa_code")["zori_latest"].transform("median")
    z["rent_est"] = z["zori_latest"].fillna(census_scaled).fillna(metro_median)
    z["rent_source"] = np.select(
        [z["zori_latest"].notna(), census_scaled.notna(), metro_median.notna()],
        ["zillow", "census-scaled", "metro-median"], default="")
    z["rent_source"] = z["rent_source"].replace("", None)
    return z


# Neighborhood measures summarized per metro so they can count toward the CITY ranking,
# not only the ZIP ranking inside a city. Only ZIPs near an office are used (the ones with
# OSM data, i.e. a miles_to_office value: within OSM_RADIUS_MILES of any Big 4 office).
# The 75th percentile is used: it describes the better neighborhoods near the offices (the
# ones a grad would pick), and the median leaves most metros tied at zero for gyms, bars
# and nature reserves (45%, 39% and 80% of office metros), which percentile scoring can't
# tell apart. The app's metro cards show the same 75th-percentile values.
NEARBY_QUANTILE = 0.75
NEARBY_COLS = ["walk_index", "pct_transit", "per_sqmi_gym", "per_sqmi_park", "per_sqmi_nature",
               "per_sqmi_cafe", "per_sqmi_restaurant", "per_sqmi_bar"]


def nearby_by_metro(z: pd.DataFrame) -> pd.DataFrame | None:
    if "miles_to_office" not in z:
        return None
    near = z[z["miles_to_office"].notna() & z["cbsa_code"].notna()]
    cols = [c for c in NEARBY_COLS if c in near]
    g = near.groupby("cbsa_code")
    out = g[cols].quantile(NEARBY_QUANTILE).add_prefix("nearby_")
    out["nearby_zips"] = g.size()
    return out.reset_index()


def main():
    print("Building zip_features")
    z = load("geo_zcta", ["zcta", "land_sqmi", "lat", "lon", "county_fips", "state", "cbsa_code"])
    if z is None:
        raise SystemExit("Run 01_geography.py first")
    for name in ["acs_zcta", "zillow_zip", "epa_walkability_zip", "osm_amenities_zip"]:
        z = join(z, load(name), "zcta")
    # Political data: gathered in the data stage (06_elections.py) but unused afterwards. The app
    # neither scores nor displays it (scoring refuses political columns, see recommender/criteria.py).
    for name in ["elections_county"]:
        z = join(z, load(name), "county_fips")
    for name in ["bea_rpp_cbsa", "bls_accountant_wages_cbsa"]:
        z = join(z, load(name), "cbsa_code")
    z = add_rent_estimate(z)
    save(z, "zip_features")

    print("Building metro_features")
    m = load("geo_cbsa", ["cbsa_code", "cbsa_name", "is_metro"])
    for name in ["acs_cbsa", "bea_rpp_cbsa", "bls_accountant_wages_cbsa", "climate_metro", "public_land_metro"]:
        m = join(m, load(name), "cbsa_code")
    m = join(m, crime_by_metro(z), "cbsa_code")
    m = join(m, nearby_by_metro(z), "cbsa_code")
    # Note: acs_offices (12_census_offices.py) is deliberately not joined here; the app does not
    #   use it yet. It is long-format (office x acs_year x level). To add it, pick the latest
    #   acs_year and level="tract", then aggregate per cbsa_code (a column in
    #   data/manual/big4_offices.csv) or join on county_fips.
    save(m, "metro_features")


if __name__ == "__main__":
    main()
