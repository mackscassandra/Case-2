"""Public-land share step on SYNTHETIC geometry (no network, no real data)."""
import importlib.util
import math
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import GeometryCollection, LineString, Polygon, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingest"))
spec = importlib.util.spec_from_file_location("pl", ROOT / "ingest" / "20_public_land.py")
pl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pl)


def _parcels(rows):
    return gpd.GeoDataFrame({"Pub_Access": [r[0] for r in rows]}, geometry=[r[1] for r in rows], crs=3857)


def test_share_counts_overlaps_once_and_clips_to_land():
    land = box(0, 0, 10 * pl.METERS_PER_MILE, 10 * pl.METERS_PER_MILE)           # 100 sq mi
    m = pl.METERS_PER_MILE
    parcels = _parcels([
        ("OA", box(0, 0, 5 * m, 4 * m)),            # 20 sq mi
        ("OA", box(3 * m, 0, 5 * m, 4 * m)),        # lies inside the first: must not add 8 more
        ("OA", box(8 * m, 0, 14 * m, 10 * m)),      # half outside the land: only 2 x 10 = 20 sq mi count
    ])
    s = pl.public_share(land, parcels)
    assert math.isclose(s["open_sqmi"], 40, rel_tol=1e-6) and math.isclose(s["open_pct"], 0.40, rel_tol=1e-6)
    assert math.isclose(s["land_sqmi"], 100, rel_tol=1e-6)


def test_access_codes_select_which_land_counts():
    m = pl.METERS_PER_MILE
    land = box(0, 0, 10 * m, 10 * m)
    parcels = _parcels([("OA", box(0, 0, 2 * m, 10 * m)), ("RA", box(5 * m, 0, 8 * m, 10 * m))])
    assert math.isclose(pl.public_share(land, parcels, ("OA",))["open_pct"], 0.20, rel_tol=1e-6)
    assert math.isclose(pl.public_share(land, parcels, ("OA", "RA"))["open_pct"], 0.50, rel_tol=1e-6)


def test_no_parcels_is_zero_not_missing():
    land = box(0, 0, 1000, 1000)
    empty = _parcels([("OA", box(0, 0, 1, 1))]).iloc[0:0]
    assert pl.public_share(land, empty)["open_pct"] == 0.0


def test_polygons_only_survives_mixed_and_degenerate_shapes():
    mixed = GeometryCollection([box(0, 0, 2, 2), LineString([(0, 0), (5, 5)])])
    assert pl.polygons_only(mixed).area == 4
    assert pl.polygons_only(LineString([(0, 0), (1, 1)])).is_empty
    assert math.isclose(pl.polygons_only(Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])).area, 2.0)   # bow-tie repaired


def test_buffer_is_a_30_mile_circle_and_water_is_removed():
    lat, lon = 30.27, -97.74
    inland = gpd.GeoDataFrame({"county_fips": ["1"]}, geometry=[box(lon - 2, lat - 2, lon + 2, lat + 2)], crs=4326)
    land, crs, bounds = pl.land_buffer([(lat, lon)], inland)
    assert math.isclose(land.area / pl.METERS_PER_MILE ** 2, math.pi * 30 ** 2, rel_tol=0.01)
    coastal = gpd.GeoDataFrame({"county_fips": ["1"]}, geometry=[box(lon - 2, lat - 2, lon, lat + 2)], crs=4326)  # sea to the east
    half, _, _ = pl.land_buffer([(lat, lon)], coastal)
    assert 0.45 < half.area / land.area < 0.55
    assert bounds[0] < lon < bounds[2] and bounds[1] < lat < bounds[3]


def test_two_office_cities_in_one_metro_are_not_double_counted():
    lat, lon = 30.27, -97.74
    cty = gpd.GeoDataFrame({"county_fips": ["1"]}, geometry=[box(lon - 2, lat - 2, lon + 2, lat + 2)], crs=4326)
    one, _, _ = pl.land_buffer([(lat, lon)], cty)
    near, _, _ = pl.land_buffer([(lat, lon), (lat + 0.01, lon)], cty)       # ~0.7 miles apart
    assert near.area < one.area * 1.05


def test_where_clause_keeps_public_owners_and_excludes_private():
    assert "'LOC'" in pl.WHERE and "'FED'" in pl.WHERE
    assert "'PVT'" not in pl.WHERE and "'NGO'" not in pl.WHERE
    assert "Pub_Access IN ('OA', 'RA')" in pl.WHERE
