"""The three demo personas. Assert properties, not exact city names."""
from recommender import UserInputs, recommend
from recommender.scoring import score_metros

METRO_ARGS = ("metro", "offices", "state_taxes", "local_taxes", "salary_base")


def test_single_hiker_low_taxes(tables):
    me = UserInputs(weights={"taxes": 5, "fitness_outdoors": 5, "young_professionals": 3}, top_n_metros=3)
    m = score_metros(*(tables[k] for k in METRO_ARGS), inputs=me)
    assert m.iloc[0]["state"] in {"TX", "WA", "FL"}        # a no-income-tax state wins
    assert m.iloc[0]["reasons"][0].startswith("Taxes")
    # Outdoors now counts at the city level: Denver's gyms/parks/nature beat Miami's.
    assert "19740" in set(m["cbsa_code"]) and "33100" not in set(m["cbsa_code"])


def test_family_planner_gets_family_zips(tables):
    me = UserInputs(weights={"family": 5, "safety": 4, "housing": 3}, max_miles_to_office=25)
    res = recommend(tables, me)
    austin = next(r for r in res if r["metro"]["cbsa_code"] == "12420")
    top = austin["zips"].iloc[0]
    zips = tables["zip"][tables["zip"]["cbsa_code"] == "12420"]
    assert top["pct_hh_with_kids"] >= zips["pct_hh_with_kids"].median()


def test_salary_only_ranks_by_salary(tables):
    me = UserInputs(weights={"pay": 5}, top_n_metros=6)
    m = score_metros(*(tables[k] for k in METRO_ARGS), inputs=me)
    assert list(m["cbsa_code"]) == list(m.sort_values("salary", ascending=False)["cbsa_code"])


def test_pay_taxes_and_prices_are_each_scored_once(tables):
    """Salary, taxes and cost of living use separate columns, so none is counted twice."""
    from recommender.criteria import load_criteria
    _, crits = load_criteria()
    cols = {c.category: {x.column for x in crits if x.category == c.category and x.level == "metro"}
            for c in crits}
    assert cols["pay"] == {"salary"}
    assert cols["taxes"] == {"income_tax_rate"}
    assert cols["cost_of_living"] == {"rpp_all"}


def test_nightlife_moves_the_city_ranking(tables):
    """Lifestyle priorities count toward the city ranking, not only the neighborhood one."""
    base = UserInputs(weights={"safety": 3}, top_n_metros=6)
    night = UserInputs(weights={"safety": 3, "nightlife": 5}, top_n_metros=6)
    a = score_metros(*(tables[k] for k in METRO_ARGS), inputs=base)
    b = score_metros(*(tables[k] for k in METRO_ARGS), inputs=night)
    assert "cat_nightlife" in b and list(a["cbsa_code"]) != list(b["cbsa_code"])
    assert b.iloc[0]["cbsa_code"] == "12420"   # most bars near the offices in the synthetic data


def test_every_result_explains_itself(tables):
    res = recommend(tables, UserInputs(weights={"pay": 5, "cost_of_living": 3, "walkability": 4}))
    for r in res:
        assert 1 <= len(r["metro"]["reasons"]) <= 3
        if len(r["zips"]):
            assert all(len(x) >= 1 for x in r["zips"]["reasons"])
