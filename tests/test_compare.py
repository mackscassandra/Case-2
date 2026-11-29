"""Saved-metro comparison: facts table and the priority-driven summary."""
from recommender.compare import compare_metros, compare_summary
from recommender.schemas import UserInputs


def test_compare_rows_keep_saved_order_and_ignore_filters(tables):
    inp = UserInputs(salary=80000, weights={"pay": 5, "taxes": 4}, exclude_states=("TX",))
    rows = compare_metros(tables, inp, ["35620", "12420"])        # NY, then Austin (TX is excluded)
    assert list(rows.index) == ["35620", "12420"]                   # saved metros always shown
    assert rows.loc["12420", "tax_pct"] == 0


def test_summary_follows_user_priorities(tables):
    inp = UserInputs(salary=80000, weights={"taxes": 5, "pay": 1})
    lines = compare_summary(compare_metros(tables, inp, ["35620", "12420"]), inp)
    assert lines[0].startswith("**Best overall fit")
    assert lines[1].startswith("**Taxes** (5/5): Austin leads")    # highest weight first


def test_summary_needs_two_metros(tables):
    inp = UserInputs(salary=80000, weights={"pay": 5})
    assert compare_summary(compare_metros(tables, inp, ["12420"]), inp) == []


def test_writeup_profiles_and_verdict(tables):
    from recommender.compare import compare_writeup
    inp = UserInputs(salary=80000, weights={"taxes": 5, "pay": 3})
    w = compare_writeup(compare_metros(tables, inp, ["35620", "12420"]), inp)
    assert [c["code"] for c in w["cities"]][0] in ("35620", "12420") and len(w["cities"]) == 2
    assert any(v.startswith("Choose Austin") and "taxes" in v for v in w["verdict"])


def test_recommend_codes_keeps_saved_metros_even_if_filtered(tables):
    from recommender import recommend_codes
    inp = UserInputs(salary=80000, weights={"pay": 5}, exclude_states=("TX",))
    res = recommend_codes(tables, inp, ["12420", "35620"])
    assert [r["metro"]["cbsa_code"] for r in res] == ["12420", "35620"]
