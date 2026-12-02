"""The reference implementation against the production forecast's own output.

expected/ was produced by the live Seat Forecast's code (its Python population rules and its
JavaScript model) running on sample_data/. Every figure must match exactly.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import pytest

from seat_forecast import forecast, load_csv, load_settings
from seat_forecast.api import forecast_rows
from seat_forecast.model import apportion, js_round, project
from seat_forecast.population import fill_missing_seats

ROOT = Path(__file__).resolve().parents[2]
TERMS = load_csv(ROOT / "sample_data" / "terms.csv")
SECTIONS = load_csv(ROOT / "sample_data" / "sections.csv")
SETTINGS = load_settings(ROOT / "config" / "forecast_settings.json")
SCENARIOS = sorted(p.name for p in (ROOT / "expected").iterdir() if p.is_dir())


def _read(path: Path) -> list[list[str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def _run(name: str):
    spec = json.loads((ROOT / "expected" / name / "totals.json").read_text())
    s = spec["scenario"]
    return spec, forecast(TERMS, SECTIONS, SETTINGS, fill=s["fill"], growth=s["growth"], bump=s["bump"],
                          trend=s["trend"], labs=s["labs"], filters=s["filters"])


def test_population_matches():
    r = forecast(TERMS, SECTIONS, SETTINGS)
    got = Counter(
        (r["terms"][x["t"]], x["col"], x["dep"], x["crs"], x["ttl"], x["typ"], x["mod"], x["cmp"], x["lvl"], x["ses"],
         str(x["enr"]), str(x["cap"])) for x in r["population"])
    want = Counter(tuple(row) for row in _read(ROOT / "expected" / "population.csv")[1:])
    assert got == want


@pytest.mark.parametrize("name", SCENARIOS)
def test_totals_match(name):
    spec, r = _run(name)
    assert r["terms"] == spec["terms"] and r["next"] == spec["next"]
    assert r["totals"] == spec["totals"]


@pytest.mark.parametrize("name", SCENARIOS)
def test_every_line_matches(name):
    _, r = _run(name)
    head, rows = forecast_rows(r)
    got = [head] + [[str(v) for v in row] for row in rows]
    want = _read(ROOT / "expected" / name / "forecast.csv")
    assert got[0] == want[0]
    for g, w in zip(got[1:], want[1:]):
        assert g == w, f"{g[:4]}"
    assert len(got) == len(want)


# --- worked examples from docs/METHOD.md ----------------------------------------------------------

def test_worked_example_recent_weighted():
    # 300, 360, 330 seats filled (invented): equal weights project 360, recent weights 345.
    assert js_round(project([300, 360, 330], 0.25, None)) == 360
    assert js_round(project([300, 360, 330], 0.25, [1, 2, 3])) == 345


def test_swing_cap():
    # A course that doubled is held to +25% of its latest Fall.
    assert project([100, 200, 400], 0.25, [1, 2, 3]) == 500


def test_never_negative_and_single_point():
    assert project([300, 100, 10], 0.25, [1, 2, 3]) == pytest.approx(7.5)
    assert project([None, None, 40], 0.25, [1, 2, 3]) == 40


def test_js_rounding_halves_up():
    assert js_round(2.5) == 3 and js_round(3.5) == 4


def test_apportion_adds_up():
    assert apportion(10, [1, 1, 1]) == [4, 3, 3]
    assert apportion(7, [0, 0]) == [4, 3]
    assert sum(apportion(517, [201, 197, 18])) == 517


def test_missing_seats_filled():
    rows = [
        {"max": 0, "enr": 12, "cross_list": None},                                   # no group: seats = enrolled
        {"max": 0, "enr": 0, "cross_list": None},                                    # did not run: left at 0
        {"max": 0, "enr": 10, "cross_list": "X1", "cross_list_max_enrolment": "40"}, # group seats 40, 5 claimed
        {"max": 5, "enr": 5, "cross_list": "X1", "cross_list_max_enrolment": "40"},
        {"max": 0, "enr": 4, "cross_list": "X1", "cross_list_max_enrolment": "40"},
    ]
    out = fill_missing_seats(rows)
    assert [r["max"] for r in out] == [12, 0, 25, 5, 10]
