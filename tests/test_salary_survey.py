"""Salary survey step on SYNTHETIC responses (made-up numbers, not real data)."""
import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingest"))
spec = importlib.util.spec_from_file_location("survey", ROOT / "ingest" / "19_salary_survey.py")
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


def _r(firm="KPMG", stream="Audit", salary="$75,000", year=2025, level=sv.ENTRY_LEVEL, yoe=0,
       country="United States", currency="$ USD"):
    return {"Firm Name": firm, "Stream": stream, "Salary": salary, "Year of Entry": year, "Level dropdown": level,
            "Years of experience": yoe, "Country": country, "Currency": currency, "Created": f"{int(year)}-06-01T00:00:00.000Z"}


def test_entry_level_filter():
    df = pd.DataFrame([
        _r(),                                   # keep
        _r(firm="RSM"),                         # not Big 4
        _r(country="Canada", currency="$ CAD"), # not US
        _r(level="Manager / Controller"),       # not staff level
        _r(yoe=4),                              # too experienced
        _r(salary="$900"),                      # implausible
        _r(stream="Industry"),                  # not a service line we use
        _r(stream="Tax", salary="$80,000"),     # keep (pooled with audit)
    ])
    e = sv.entry_level(df)
    assert sorted(e["salary"]) == [75000, 80000]
    assert set(e["line"]) == {"Audit", "Tax"}          # kept separate


def test_advisory_streams_are_grouped():
    e = sv.entry_level(pd.DataFrame([_r(stream=s) for s in ("Consulting", "Financial Advisory", "Risk")]))
    assert set(e["line"]) == {"Advisory"}


def test_summary_uses_latest_window_then_falls_back_then_drops():
    rows = []
    rows += [_r(firm="KPMG", salary=f"${70000 + i * 100}", year=2025) for i in range(sv.MIN_N)]   # enough in 2025+
    rows += [_r(firm="EY", salary="$90,000", year=2025) for _ in range(5)]                        # 5 recent ...
    rows += [_r(firm="EY", salary="$80,000", year=2024) for _ in range(sv.MIN_N)]                 # ... widen to 2024+
    rows += [_r(firm="PwC", salary="$70,000", year=2025) for _ in range(5)]                       # too few: dropped
    s = sv.summarize(sv.entry_level(pd.DataFrame(rows))).set_index("firm")
    assert s.loc["KPMG", "entry_year_from"] == 2025 and s.loc["KPMG", "n"] == sv.MIN_N
    assert s.loc["EY", "entry_year_from"] == 2024 and s.loc["EY", "n"] == sv.MIN_N + 5
    assert "PwC" not in s.index


def test_draft_salary_base_columns_match_the_app():
    rows = [_r(salary=f"${70000 + i * 100}") for i in range(sv.MIN_N)]
    s = sv.summarize(sv.entry_level(pd.DataFrame(rows)))
    d = sv.draft_salary_base(s)
    assert d.iloc[0]["service_line"] == "Audit" and d.iloc[0]["firm"] == "KPMG"
    assert list(d.columns) == ["firm", "service_line", "level", "salary_low", "salary_high",
                               "location_of_posting", "source", "source_url", "as_of"]
    assert d.iloc[0]["salary_low"] < d.iloc[0]["salary_high"]


def test_audit_and_tax_get_their_own_rows():
    rows = [_r(stream="Audit", salary=f"${70000 + i * 100}") for i in range(sv.MIN_N)]
    rows += [_r(stream="Tax", salary=f"${80000 + i * 100}") for i in range(sv.MIN_N)]
    d = sv.draft_salary_base(sv.summarize(sv.entry_level(pd.DataFrame(rows)))).set_index("service_line")
    assert set(d.index) == {"Audit", "Tax"}
    assert d.loc["Tax", "salary_low"] > d.loc["Audit", "salary_high"]
