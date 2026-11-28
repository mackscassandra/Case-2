"""Click through the app: questionnaire -> results -> save 2 -> compare -> start over."""
from pathlib import Path

import pytest

testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def _next(at):
    return [b for b in at.button if b.label in ("Next →", "See my matches")][0]


def test_full_flow():
    at = testing.AppTest.from_file(APP, default_timeout=180).run()
    for _ in range(3):
        _next(at).click().run()
        assert not at.exception
    cards = [s.value for s in at.subheader if s.value.startswith("#")]
    assert 1 <= len(cards) <= 5
    assert not [t for t in at.tabs if t.label.startswith("Compare")]   # no compare tab before 2 saves
    for _ in range(2):
        [b for b in at.button if b.label == "☆ Save"][0].click().run()
    labels = [t.label for t in at.tabs]
    assert labels[0] == "Matches" and "Compare saved (2)" in labels
    [b for b in at.sidebar.button if b.label == "Start over"][0].click().run()
    assert at.title[0].value.startswith("Find your Big 4")
