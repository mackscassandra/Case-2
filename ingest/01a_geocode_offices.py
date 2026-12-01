"""Replace ZIP-centroid office coordinates with street-address coordinates.

Reads data/manual/big4_offices.csv. For every row whose coord_source is "ZIP centroid" it asks the
free Census Geocoder for the street address (suite/floor text stripped) and, on a match, overwrites
lat/lon and sets coord_source = "Census geocoder". Rows with no match, or a match more than
MAX_KM from the old ZIP centroid (likely the wrong place), keep their old point and are listed.
Rows from other sources ("firm site") are left alone. Run before 01b_offices.py. No key needed.
"""
import math
import re
import time

import pandas as pd
import requests

from common import HEADERS, MANUAL

URL = "https://geocoding.geo.census.gov/geocoder/locations/address"
MAX_KM = 15
SOURCE = "Census geocoder"


def street_only(addr: str) -> str:
    """'695 Town Center Dr., Suite 1000' -> '695 Town Center Dr.'; drops '(Hollywood Park)' notes."""
    s = re.sub(r"\([^)]*\)", "", addr)
    parts = [x.strip() for x in s.split(",")]
    return next((x for x in parts if re.match(r"\d", x)), parts[0])


def km(lat1, lon1, lat2, lon2) -> float:
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def geocode(street, city, state, zipc):
    for attempt in range(3):
        try:
            r = requests.get(URL, headers=HEADERS, timeout=30, params={
                "street": street, "city": city, "state": state, "zip": zipc,
                "benchmark": "Public_AR_Current", "format": "json"})
            r.raise_for_status()
            m = r.json()["result"]["addressMatches"]
            return (m[0]["coordinates"]["y"], m[0]["coordinates"]["x"]) if m else None
        except (requests.RequestException, ValueError):
            time.sleep(2 * (attempt + 1))
    return None


def main():
    print("Geocoding office addresses")
    path = MANUAL / "big4_offices.csv"
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    todo = df.index[df["coord_source"].eq("ZIP centroid") & ~df["office_name"].str.startswith("EXAMPLE")]
    print(f"  {len(todo)} of {len(df)} rows use ZIP centroids")

    fixed, failed, far = 0, [], []
    for i in todo:
        r = df.loc[i]
        hit = geocode(street_only(r["address"]), r["city"], r["state"], r["zip"])
        if hit is None:
            failed.append(i)
            continue
        lat, lon = hit
        if km(lat, lon, float(r["lat"]), float(r["lon"])) > MAX_KM:
            far.append(i)
            continue
        df.loc[i, ["lat", "lon", "coord_source"]] = [f"{lat:.6f}", f"{lon:.6f}", SOURCE]
        fixed += 1
        time.sleep(0.1)

    print(f"  geocoded {fixed}; no match {len(failed)}; rejected as >{MAX_KM} km from ZIP {len(far)}")
    for label, idx in (("no match", failed), ("too far", far)):
        for i in idx:
            r = df.loc[i]
            print(f"    [{label}] {r['firm']} {r['office_name']}: {r['address']}, {r['city']}, {r['state']} {r['zip']}")
    df.to_csv(path, index=False)
    print("  wrote coordinates back to data/manual/big4_offices.csv")


if __name__ == "__main__":
    main()
