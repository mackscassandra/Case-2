# Methodology and limits

What the app does, how it scores, where every number comes from, and what it cannot tell you.
For deeper notes on three data choices see [rent_estimate.md](rent_estimate.md),
[salary_sources.md](salary_sources.md) and [public_land.md](public_land.md).

## What it does
A McCombs MPA graduate answers three short steps: which **service line** (Audit, Tax or Advisory),
which **firms** they would consider, and an **expected starting salary** (optional once
`data/manual/salary_base.csv` is filled in); then how much each of 12 things **matters** (0 to 5) and
any **must-haves**. The app recommends Big 4 **metros**, the **offices** in each, and **neighborhoods
(ZIP codes)** near the best office, on a map. Answers live only in the browser session and are never saved.
Everything is precomputed in `ingest/`, so the app makes no network calls and calls no paid APIs.

## How a recommendation is made

**1. Which metros are eligible.** A metro needs at least one office of a chosen firm that offers the
chosen service line. An office that is explicitly coded "not offered" is dropped; the 10 specialty
sites (Deloitte Digital studios, EY wavespace and so on) are coded "not offered" for every line, so they
are never recommended. Must-haves "no state income tax" and "exclude states" remove metros whose
offices are all in disallowed states.

**2. Salary.** The base is the user's number, or the firm and line row in `salary_base.csv`
(self-reported entry-level pay; see salary_sources.md). It is scaled to each metro by the BLS wage ratio
for accountants and auditors (the metro's median wage divided by the national median). If a metro has no
wage data the base is used unscaled (Barre, VT is the one such office metro).

**3. Take-home pay.** Federal income tax and FICA use the 2026 brackets for a single filer with the
standard deduction. State income tax and state payroll tax (such as California SDI) come from a
PolicyEngine-US calculation for every state at $40,000 to $200,000, interpolated to the salary; the
fallback is one effective rate at $75,000. Local income tax is a flat rate for the metros that have one.
The state used is the one where most of the metro's eligible offices are (New York's metro has New Jersey
offices; Washington's has Virginia offices). **Real take-home** is take-home divided by the BEA price
level (US = 100). It is shown on the cards but not scored, so pay, taxes and prices are not counted twice.

**4. The score.** There are 12 categories (listed below); the user gives each a 0 to 5 importance.
- Each measure becomes a **percentile rank, 0 to 100, across the Big 4 metros** (flipped when lower is
  better, so 100 is always best).
- Measures inside one category are **averaged**.
- The **overall score** is the importance-weighted average of the category scores.
- A missing value is replaced by the median and the card is marked **lower confidence**. A category the
  user cares about but that has no data is listed as skipped, never silently ignored.

Because everything is a rank, the score says "better than X% of Big 4 metros", not "worth X dollars".

**5. Neighborhoods.** Within the chosen metro, ZIPs within the maximum distance of the best office
(default 15 miles) are scored the same way, using ZIP-level measures. Must-haves for maximum rent and
minimum walkability filter the ZIPs first.

## What each category measures
| Category | Metro-level measures | ZIP-level measures |
| --- | --- | --- |
| Salary | metro-scaled starting salary | |
| Cost of living | BEA overall price level | |
| Taxes | state + local income tax and state payroll tax as a share of salary | |
| Safety | violent and property crime per 100,000 | |
| Young-professional crowd | share of people aged 22 to 34 | same, per ZIP |
| Rent | | Zillow rent, or an estimate from Census rent |
| Walkability and transit | walkability and transit use near the offices | EPA walkability index; transit commuting share |
| Gyms, parks, nature and public land | public open land within 30 miles; gyms, parks and nature reserves near the offices | gyms, parks, nature reserves per sq mi |
| Cafés and restaurants | cafés and restaurants near the offices | per sq mi |
| Nightlife | bars near the offices | per sq mi |
| Commute to office | | distance to the office |
| Family-friendliness | | childcare per sq mi; share of households with children |

"Near the offices" means the 75th percentile of the ZIPs within 15 miles of an office, so lifestyle
priorities can move the city ranking, not only the ZIP ranking inside a city.

**Political data is never scored, and the app does not show it.** County election results are collected
(they sit in `zip_features`) but nothing in the app uses them; the code also refuses any criterion that
looks political (`recommender/criteria.py`, with a test).

## Data sources and when they are from
| Data | Source | Vintage |
| --- | --- | --- |
| Demographics, rent, home values, commuting | Census ACS 5-year | 2024 |
| Cost of living (price level) | BEA Regional Price Parities | 2024 |
| Wages for accountants and auditors | BLS OEWS | 2025 |
| Rent and home value by ZIP | Zillow Research (ZORI, ZHVI) | latest month in the file, Oct 2026 |
| Walkability | EPA National Walkability Index | as published (the file carries no year) |
| Crime | FBI Crime Data Explorer, by police agency | 2024 |
| Gyms, cafés, bars, parks and more | OpenStreetMap (© contributors, ODbL) | pulled Nov 2026, within 15 miles of each office |
| Public open land | USGS PAD-US | 4.1 |
| Climate | NOAA climate normals | 1991 to 2020 |
| Federal tax rules | `recommender/config/tax_params_2026.yaml` | 2026 |
| State income tax | PolicyEngine-US, by salary | tax year 2026 |
| Starting salaries | crowd-sourced Big 4 salary survey (self-reported) | entry year 2025 and later (some 2024) |
| Offices | hand-collected list (`data/manual/big4_offices.csv`) | Nov 2026 |
| Which lines each office offers | WageScape job postings | 2022 onward |
| Election results (collected, not used by the app) | county returns | 2024 |

Vintages differ, so a comparison mixes 2024 survey data with 2025 wages and a 2026 rent snapshot.

## Known limits
- **Salaries are self-reported and unverified**, from a survey that skews toward large cities; some
  firm and line medians rest on only 25 to 40 answers. They are a guide, not an offer.
- **Service lines per office are inferred.** An office offers a line when its firm posted at least 3 jobs
  in that line in the metro since 2022. Postings name a city, not a building, so a firm's offices in one
  metro share codes. It is not a firm's official list.
- **Missing data.** Crime is blank for Orlando and Miami because too few agencies reported; Barre, VT has
  no price-level or wage data. Missing values are replaced by the median, and the metro is flagged as
  lower confidence when the missing value feeds a category the user weighted (Barre's salary is the
  unscaled base).
- **Rent for about half the ZIPs is an estimate** (Census rent scaled to Zillow's level, typical error
  about 11%); each ZIP shows which kind it is.
- **Amenity counts stop 15 miles from an office.** The distance slider goes to 30 miles (rent and
  walkability have data that far) and defaults to 15; past 15 the app warns that parks, cafés and
  nightlife show as no data and count as average.
- **Public land measures access to land, not its quality**, and counts only land coded open to the public
  (a second column also counts restricted-access refuges).
- **Few choices in small markets.** 25 of the 88 metros have one Big 4 office, so a small metro can rank
  high on pay and cost of living while offering one employer. The cards list which firms are there.
- **A metro is the Census definition**, not a city, and the 30-mile and 15-mile circles are the same for
  every metro.
- **This is a comparison tool, not advice.** It does not know visa status, interview odds, a specific
  offer, or what a team is like.

## Reproducing it
`pip install -r requirements.txt`, copy `.env.example` to `.env` with the free API keys, and
`python ingest/run_all.py` rebuilds every table (about 20 to 40 minutes, cached after the first run).
`./run_app.sh` starts the app and `python -m pytest tests` runs the checks.
