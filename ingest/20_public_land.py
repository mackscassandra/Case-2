"""Public open land near each Big 4 office metro (USGS PAD-US 4.1). No key needed.

PAD-US (Protected Areas Database of the US) is the USGS's official national map of public parks,
forests and wildlife land; it does not depend on volunteers tagging things. We read its "Fee
managers" layer through USGS's public ArcGIS web service, so there is no multi-gigabyte download:
only the polygons near each office are fetched (about 1,000 for Austin, a few MB per metro in all)
and cached in data/raw/padus/ (git-ignored), so a re-run is quick and resumes where it stopped.

Measures, per office metro (one row per cbsa_code), each a share of the LAND within 30 miles of
the metro's office cities that is publicly owned:
  public_open_pct_30mi          and open to the public (PAD-US Pub_Access = OA). The outdoors score uses this.
  public_open_or_restricted_pct_30mi   open OR restricted access (OA + RA: wildlife refuges, permit areas).
                                Shown beside it because the choice matters: New Orleans is 0.4% by the first
                                and 7.7% by the second (refuges), Austin 2.6% vs 4.8%.
  Water is excluded from both the numerator and the denominator (buffers are clipped to the
  Census shoreline-clipped county boundaries), so coastal metros are not penalized for ocean.
  Overlapping polygons are merged before measuring, so nothing is counted twice.

What counts as public land: Category "Fee", owner type FED, STAT, LOC, DIST, JNT, TERR or TRIB.
Left out: private and non-profit land (NGO, PVT), unknown owner, and land with unknown (UK) or
closed (XA, mostly military bases) access. Restricted access (RA) is counted only in the second
measure; most RA acreage is offshore marine areas, which the land clip removes.

  python ingest/20_public_land.py
Writes data/processed/public_land_metro.parquet (89 rows). See docs/public_land.md.
"""
from __future__ import annotations

import json
import math
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
import shapely
from pyproj import CRS, Transformer
from shapely.geometry import MultiPoint, Point, Polygon
from shapely.ops import unary_union

from common import HEADERS, PROCESSED, RAW, save

RADIUS_MILES = 30
PADUS_VERSION = "4.1"
SERVICE = "https://services.arcgis.com/v01gqwM5QqNysAAi/ArcGIS/rest/services/Fee_Managers_PADUS/FeatureServer/0/query"
PUBLIC_OWNERS = ("FED", "STAT", "LOC", "DIST", "JNT", "TERR", "TRIB")
WHERE = (f"Category='Fee' AND Pub_Access IN ('OA', 'RA') "
         f"AND Own_Type IN ({', '.join(repr(o) for o in PUBLIC_OWNERS)})")
PAGE = 2000                 # the service's maximum records per request
SIMPLIFY_DEG = 0.0005       # ~50 m: drops vertices from the polygons we download; area error is well under 1%
CACHE = RAW / "padus"
METERS_PER_MILE = 1609.344


def project(geom, transformer: Transformer):
    """Reproject a shapely geometry (x=lon, y=lat in, whatever the transformer outputs)."""
    return shapely.transform(geom, lambda c: np.column_stack(transformer.transform(c[:, 0], c[:, 1])))


def polygons_only(geom):
    """Keep just the polygon parts of a geometry, repaired. Simplified slivers can collapse to lines or
    points, and a few downloaded shapes are mixed collections, which GEOS cannot overlay."""
    if geom is None or geom.is_empty:
        return Polygon()
    if geom.geom_type == "GeometryCollection":
        geom = unary_union([p for p in geom.geoms if p.geom_type in ("Polygon", "MultiPolygon")])
        if geom.is_empty:
            return Polygon()
    if geom.geom_type not in ("Polygon", "MultiPolygon"):
        return Polygon()
    try:
        g = shapely.make_valid(geom)
    except shapely.errors.GEOSException:
        g = geom.buffer(0)
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    parts = [q for q in getattr(g, "geoms", []) if q.geom_type in ("Polygon", "MultiPolygon")]
    return unary_union(parts) if parts else Polygon()


def local_crs(lat: float, lon: float) -> CRS:
    """Equal-area projection centred on the metro, so distances and areas are accurate anywhere (also AK, HI, PR)."""
    return CRS.from_proj4(f"+proj=laea +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +no_defs")


def land_buffer(points_ll: list[tuple[float, float]], counties: gpd.GeoDataFrame, radius_miles: float = RADIUS_MILES):
    """The land within radius_miles of any of the points. Returns (geometry in the local CRS, local CRS, WGS84 bounds)."""
    lats = [p[0] for p in points_ll]
    lons = [p[1] for p in points_ll]
    crs = local_crs(sum(lats) / len(lats), sum(lons) / len(lons))
    to_local = Transformer.from_crs(4326, crs, always_xy=True)
    to_ll = Transformer.from_crs(crs, 4326, always_xy=True)
    pts = MultiPoint([project(Point(lon, lat), to_local) for lat, lon in points_ll])
    buf = pts.buffer(radius_miles * METERS_PER_MILE)
    minx, miny, maxx, maxy = project(buf, to_ll).bounds
    near = counties.iloc[list(counties.sindex.query(Polygon([(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy)])))]
    land = unary_union([polygons_only(project(g, to_local)) for g in near.geometry])
    return buf.intersection(land), crs, (minx, miny, maxx, maxy)


def _post(params: dict, retries: int = 5):
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(SERVICE, data=params, headers=HEADERS, timeout=120)
            if r.status_code == 429:
                time.sleep(float(r.headers.get("Retry-After", 5 * attempt)))
                continue
            r.raise_for_status()
            js = r.json()
            if "error" in js:
                raise requests.RequestException(str(js["error"]))
            return js
        except (requests.RequestException, ValueError) as e:
            print(f"    attempt {attempt} failed: {str(e)[:100]}")
            time.sleep(3 * attempt)
    raise SystemExit("PAD-US service request failed; try again later")


def fetch_padus(cbsa: str, bounds: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    """PAD-US public open polygons whose bounding box meets `bounds`, paged and cached per metro."""
    path = CACHE / f"{cbsa}_{PADUS_VERSION}_oa_ra.geojson"
    if path.exists():
        return gpd.read_file(path)
    env = {"xmin": bounds[0], "ymin": bounds[1], "xmax": bounds[2], "ymax": bounds[3], "spatialReference": {"wkid": 4326}}
    base = {"where": WHERE, "geometry": json.dumps(env), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects"}
    total = _post({**base, "returnCountOnly": "true", "f": "json"})["count"]
    feats = []
    for offset in range(0, total, PAGE):
        page = _post({**base, "f": "geojson", "outFields": "Own_Type,Pub_Access,GIS_Acres", "outSR": 4326,
                      "maxAllowableOffset": SIMPLIFY_DEG, "geometryPrecision": 5,
                      "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": PAGE})
        feats += page.get("features", [])
    if len(feats) != total:
        raise SystemExit(f"{cbsa}: expected {total} polygons, got {len(feats)}")
    CACHE.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame.from_features(feats, crs=4326) if feats else gpd.GeoDataFrame(
        {"Own_Type": [], "Pub_Access": [], "GIS_Acres": []}, geometry=[], crs=4326)
    gdf.to_file(path, driver="GeoJSON") if len(gdf) else path.write_text(json.dumps({"type": "FeatureCollection", "features": []}))
    return gdf


def public_share(land, parcels_local: gpd.GeoDataFrame, access: tuple[str, ...] = ("OA",)) -> dict:
    """Area (square miles) of land, of public land with the given access codes inside it, and the share.
    Everything is in the local equal-area CRS."""
    land_sqmi = land.area / METERS_PER_MILE ** 2
    keep = parcels_local[parcels_local["Pub_Access"].isin(access)] if len(parcels_local) else parcels_local
    if keep.empty or land.is_empty:
        return {"land_sqmi": land_sqmi, "open_sqmi": 0.0, "open_pct": 0.0}
    merged = unary_union([polygons_only(g) for g in keep.geometry])   # overlaps counted once
    open_sqmi = merged.intersection(land).area / METERS_PER_MILE ** 2
    return {"land_sqmi": land_sqmi, "open_sqmi": open_sqmi, "open_pct": open_sqmi / land_sqmi if land_sqmi else math.nan}


def main():
    print(f"Public open land within {RADIUS_MILES} miles of each office metro (PAD-US {PADUS_VERSION})")
    offices = pd.read_parquet(PROCESSED / "offices.parquet", columns=["cbsa_code", "city", "state", "lat", "lon"])
    counties = gpd.read_parquet(PROCESSED / "geo_county.parquet")
    pts = offices.dropna(subset=["cbsa_code", "lat", "lon"]).groupby(["cbsa_code", "city", "state"], as_index=False)[["lat", "lon"]].mean()
    rows = []
    for i, (cbsa, g) in enumerate(pts.groupby("cbsa_code"), 1):
        land, crs, bounds = land_buffer(list(zip(g["lat"], g["lon"])), counties)
        parcels = fetch_padus(cbsa, bounds)
        local = parcels.to_crs(crs) if len(parcels) else parcels
        s = public_share(land, local, ("OA",))
        s2 = public_share(land, local, ("OA", "RA"))
        rows.append({"cbsa_code": cbsa, "n_office_cities": len(g), "radius_miles": RADIUS_MILES,
                     "land_sqmi_30mi": s["land_sqmi"], "public_open_sqmi_30mi": s["open_sqmi"],
                     "public_open_pct_30mi": s["open_pct"],
                     "public_open_or_restricted_pct_30mi": s2["open_pct"], "n_padus_polygons": len(parcels),
                     "padus_version": PADUS_VERSION})
        if i % 10 == 0 or i == pts["cbsa_code"].nunique():
            print(f"  {i}/{pts['cbsa_code'].nunique()} metros", flush=True)
    df = pd.DataFrame(rows)
    for c in ("land_sqmi_30mi", "public_open_sqmi_30mi"):
        df[c] = df[c].round(1)
    for c in ("public_open_pct_30mi", "public_open_or_restricted_pct_30mi"):
        df[c] = (df[c] * 100).round(2)                                         # percent, 0-100
    save(df, "public_land_metro")
    names = pd.read_parquet(PROCESSED / "geo_cbsa.parquet", columns=["cbsa_code", "cbsa_name"])
    spot = df.merge(names, on="cbsa_code")
    print("  spot checks:")
    for code in ("12420", "35620", "16980"):
        r = spot[spot["cbsa_code"] == code].iloc[0]
        print(f"    {r['cbsa_name']} ({code}): {r['public_open_pct_30mi']:.1f}% open, "
              f"{r['public_open_or_restricted_pct_30mi']:.1f}% open or restricted, of {r['land_sqmi_30mi']:,.0f} sq mi of land "
              f"({r['n_padus_polygons']:,} polygons)")


if __name__ == "__main__":
    main()
