"""Compare metros the user saved: one row of key facts per metro, plus a plain-English
summary of the differences that matter most for *this* user's priorities.

Everything here comes from the data tables and the user's weights (no AI text), so the
same inputs always give the same summary.
"""
from __future__ import annotations

import pandas as pd

from .criteria import load_criteria
from .schemas import UserInputs
from .scoring import offers_line, score_all_metros

# How each category is shown when comparing metros: (column in the comparison table,
# higher_is_better, formatter). Neighborhood categories summarize ZIPs near the offices.
# Commute to office is left out: it's a distance, which only exists per neighborhood.
# Transit use is shown next to walkability (same scored category, "Walkability and transit").
METRIC = {
    "pay":                 ("salary",            True,  lambda v: f"${v:,.0f}",  "expected salary"),
    "cost_of_living":      ("rpp_all",           False, lambda v: f"{v:.0f}",    "price level (US = 100)"),
    "taxes":               ("tax_pct",           False, lambda v: f"{v:.1f}%",   "state + local income tax"),
    "safety":              ("violent_per_100k",  False, lambda v: f"{v:,.0f}",   "violent crimes per 100k"),
    "young_professionals": ("pct_22_34",         True,  lambda v: f"{v:.0f}%",   "aged 22–34"),
    "housing":             ("median_rent",       False, lambda v: f"${v:,.0f}",  "typical monthly rent"),
    "walkability":         ("walk_index",        True,  lambda v: f"{v:.1f}",    "walkability (of 20)"),
    "fitness_outdoors":    ("parks_gyms",        True,  lambda v: f"{v:.1f}",    "gyms + parks per sq mi"),
    "food_coffee":         ("cafes_restaurants", True,  lambda v: f"{v:.1f}",    "cafés + restaurants per sq mi"),
    "nightlife":           ("bars",              True,  lambda v: f"{v:.1f}",    "bars per sq mi"),
    "family":              ("pct_kids",          True,  lambda v: f"{v:.0f}%",   "of households have kids"),
}


NEARBY_QUANTILE = 0.75   # same summary the city ranking uses (ingest/build_tables.py)


def _zip_medians(zips: pd.DataFrame, codes: list[str]) -> pd.DataFrame:
    """Neighborhood measures summarized per metro (ZIPs near an office where available).

    Rent is the median (typical rent). Amenities and walkability are the 75th percentile,
    the better neighborhoods near the offices, matching what the city ranking scores.
    """
    z = zips[zips["cbsa_code"].isin(codes)].copy()
    if "miles_to_office" in z and z["miles_to_office"].notna().any():
        near = z[z["miles_to_office"].notna()]
        z = near if len(near) else z
    def col(name):
        return z[name] if name in z else pd.Series(float("nan"), index=z.index)
    z = z.assign(parks_gyms=col("per_sqmi_park").fillna(0) + col("per_sqmi_gym").fillna(0),
                 cafes_restaurants=col("per_sqmi_cafe").fillna(0) + col("per_sqmi_restaurant").fillna(0),
                 bars=col("per_sqmi_bar"), median_rent=col("rent_est"), walk_index=col("walk_index"))
    g = z.groupby("cbsa_code")
    out = g[["walk_index", "parks_gyms", "cafes_restaurants", "bars"]].quantile(NEARBY_QUANTILE)
    out["median_rent"] = g["median_rent"].median()
    return out


def compare_metros(tables: dict[str, pd.DataFrame], inputs: UserInputs, codes: list[str]) -> pd.DataFrame:
    """One row per saved metro (in the order saved) with scores and comparable facts."""
    if not codes:
        return pd.DataFrame()
    allm = score_all_metros(tables["metro"], tables["offices"], tables["state_taxes"], tables["local_taxes"],
                            tables["salary_base"], inputs, tables.get("state_income_tax"))
    m = allm[allm["cbsa_code"].isin(codes)].set_index("cbsa_code")
    out = pd.DataFrame(index=[c for c in codes if c in m.index])
    out["metro"] = m["cbsa_name"]
    out["score"] = m["score"]
    for c in [c for c in m.columns if c.startswith(("cat_", "imputed_"))]:
        out[c] = m[c]
    out["low_confidence"] = m["low_confidence"]
    out["salary"], out["net"], out["real_take_home"] = m["salary"], m["net"], m["real_take_home"]
    out["tax_pct"] = m["income_tax_rate"] * 100
    out["rpp_all"] = m.get("rpp_all")
    out["violent_per_100k"] = m.get("violent_per_100k")
    out["pct_22_34"] = m.get("pct_age_22_34") * 100
    out["pct_kids"] = m.get("pct_hh_with_kids") * 100 if "pct_hh_with_kids" in m else float("nan")
    tcol = "nearby_pct_transit" if "nearby_pct_transit" in m else "pct_transit"   # what the score uses
    out["transit_pct"] = m[tcol] * 100 if tcol in m else float("nan")
    out["summer_high_f"] = m.get("summer_high_f")
    out["winter_low_f"] = m.get("winter_low_f")
    off = tables["offices"]
    off = off[off["firm"].isin(inputs.firms) & offers_line(off, inputs.service_line).ne(False)]
    out["offices"] = off.groupby("cbsa_code").size().reindex(out.index).fillna(0).astype(int)
    if "zip" in tables:
        out = out.join(_zip_medians(tables["zip"], list(out.index)))
    return out


def compare_summary(rows: pd.DataFrame, inputs: UserInputs, max_points: int = 4) -> list[str]:
    """Sentences on the differences that matter most, ordered by the user's weights."""
    if len(rows) < 2:
        return []
    labels, _ = load_criteria()
    short = rows["metro"].str.split(",").str[0].str.split("-").str[0]
    lines = []
    ranked = rows.sort_values("score", ascending=False)
    best, second = ranked.index[0], ranked.index[1]
    lines.append(f"**Best overall fit for your priorities: {short[best]}** (score {rows.at[best, 'score']:.0f}"
                 f" vs {rows.at[second, 'score']:.0f} for {short[second]}).")

    weighted = sorted([(w, k) for k, w in inputs.weights.items() if w and k in METRIC], reverse=True)
    weakest_for_best = []
    for w, cat in weighted[:max_points]:
        col, higher, fmt, unit = METRIC[cat]
        vals = rows[col].dropna() if col in rows else pd.Series(dtype=float)
        if len(vals) < 2 or vals.max() == vals.min():
            continue
        top = vals.idxmax() if higher else vals.idxmin()
        low = vals.idxmin() if higher else vals.idxmax()
        lines.append(f"**{labels[cat]}** ({w:.0f}/5): {short[top]} leads with {fmt(vals[top])} {unit}, "
                     f"vs {fmt(vals[low])} in {short[low]}.")
        if low == best:
            weakest_for_best.append(labels[cat])
    if weakest_for_best:
        lines.append(f"**Trade-off:** {short[best]} is your best fit overall but trails the others on "
                     f"{', '.join(weakest_for_best)}.")
    est = [short[i] for i in rows.index if rows.at[i, "low_confidence"]]
    if est:
        lines.append(f"Some figures for {', '.join(est)} are estimated (missing data filled with the median).")
    return lines
