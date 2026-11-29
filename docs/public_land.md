# Public land near each office (`public_open_pct_30mi`)

**Decision (Nov 2026):** `metro_features` has a metro-level measure of how much of the land within 30
miles of a metro's Big 4 offices is public and open to visitors. It is a new part of the "Gyms, parks,
trails and public land" (outdoors) score, next to the ZIP-level gym, park and trail counts from
OpenStreetMap. Built by `ingest/20_public_land.py` into `data/processed/public_land_metro.parquet`
(89 rows, one per office metro).

## Why
- The OpenStreetMap amenity counts depend on volunteers tagging things and are ZIP-level, so they say
  little about hiking, camping or big parks an hour from the office.
- PAD-US is the USGS's official national map of public parks, forests and wildlife land, so it does not
  depend on volunteers.
- Trust for Public Land's ParkScore was not used: as far as we know it covers only the largest US cities,
  which would leave out many of our smaller office metros.

## Source
USGS PAD-US **4.1**, "Fee managers" layer (298,244 land-ownership polygons), read through USGS's public
ArcGIS web service (`Fee_Managers_PADUS`). That avoids a multi-gigabyte download: only the polygons near
each office are fetched (about 1,000 for Austin, about 13,000 for New York), 94 MB in total for all 89
metros, cached in the git-ignored `data/raw/padus/`. ScienceBase, the usual download host, blocks
automated access, so the web service is the practical route. The step records the version in
`padus_version`.

## Method
1. For each metro, take its office cities' coordinates and a 30-mile circle around each (one equal-area
   projection per metro, so distances are right in Alaska, Hawaii and Puerto Rico too).
2. Keep only the land: clip the circles to the Census shoreline-clipped county boundaries, so coastal
   metros are not penalized for ocean (Honolulu has 608 sq mi of land in its circle, not 2,827).
3. Fetch the PAD-US polygons that meet the circle, merge overlapping polygons so nothing is counted twice,
   and measure the area that falls on land.

**What counts as public land:** Category "Fee"; owner FED, STAT, LOC, DIST, JNT, TERR or TRIB. Private and
non-profit land (NGO, PVT), unknown owners, and land with unknown (UK) or closed (XA, mostly military bases)
access are left out.

## Two measures, because the access definition matters
| Column | Counts | Used for scoring |
| --- | --- | --- |
| `public_open_pct_30mi` | public land with open access (OA) | **yes** |
| `public_open_or_restricted_pct_30mi` | open (OA) plus restricted access (RA: wildlife refuges, permit areas) | shown for comparison |

They agree for most metros (New York 15.1% vs 15.6%, Chicago 6.8% vs 7.2%) but not all: **New Orleans is
0.4% by the first and 7.7% by the second, Austin 2.6% vs 4.8%**, because wildlife refuges and similar land
are coded restricted. The open-only measure is the conservative one and ranks Gulf Coast metros low partly
for that reason. To score on the other, change `column:` for `public_land` in `recommender/criteria.yaml`.

## Results (89 metros)
- Range 0.2% to 64% of land; median about 4%.
- Highest: Las Vegas 64%, Boise 43%, Anchorage 34%, Miami 31% (Everglades), Los Angeles 31%, Tucson 27%.
- Lowest: Jackson MS 0.2%, Shreveport 0.4%, New Orleans 0.4%, Baton Rouge 0.5%, Tulsa 0.9%, Memphis 0.9%.
- Spot checks (open / open-or-restricted): Austin 2.6% / 4.7%, New York 15.1% / 15.6%, Chicago 6.8% / 7.2%.
- Polygons are simplified to about 50 m when downloaded; at 5 m Austin moved from 2.57% to 2.71% and Denver
  from 16.14% to 16.13%, so the effect is small (it slightly undercounts very small parks).

## Caveats
- It measures how much public open land is within reach, not how good it is or how easy to get to; a
  desert tract counts the same as a forest.
- One radius (30 miles) for every metro: a metro with several far-apart office cities gets a bigger, merged
  area.
- PAD-US access codes are coarse; "unknown" access (UK) land is excluded, which matters mostly for some
  state-owned land in the West.
- After merging this, rebuild the feature tables (`python ingest/build_tables.py`) so `metro_features`
  gets the new column; until then the app simply shows the public-land part of the outdoors score as
  not available.
