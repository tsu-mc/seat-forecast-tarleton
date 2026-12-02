"""sql/seat_forecast.sql against the production forecast's output, run IN DATABRICKS (Spark SQL).

Same checks as python/tests/test_sql.py (which runs the SQL in DuckDB), with the DuckDB
connection swapped for the Spark session. Run by notebooks/30_validate.py.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _statements(sql: str) -> list[str]:
    body = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    return [s.strip() for s in body.split(";") if s.strip()]


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class SparkCon:
    """Just enough of DuckDB's connection API for these tests, over the Spark session."""

    def __init__(self, spark):
        self.spark = spark

    def execute(self, q):
        df = self.spark.sql(q)
        if q.lstrip().upper().startswith("SELECT") or q.lstrip().upper().startswith("WITH"):
            return _Result([tuple(r) for r in df.collect()])
        return _Result([])


@pytest.fixture(scope="module")
def con():
    """Runs sql/seat_forecast.sql in Databricks over the `terms` and `sections` tables of the
    current schema (loaded by notebooks/10_load_sample.py)."""
    from pyspark.sql import SparkSession
    spark = SparkSession.getActiveSession()
    c = SparkCon(spark)
    for s in _statements((ROOT / "sql" / "seat_forecast.sql").read_text()):
        c.execute(s)
    return c


def _expected(kind: str) -> dict[tuple, dict[str, str]]:
    with open(ROOT / "expected" / "default" / "forecast.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["row_kind"] == kind]
    return {(r["course"], r["type"]) + ((r["where"],) if kind == "place" else ()): r for r in rows}


def _num(v):
    return "" if v is None else (str(int(v)) if float(v).is_integer() else repr(float(v)))


def test_population_size(con):
    with open(ROOT / "expected" / "population.csv", newline="") as f:
        want = sum(1 for _ in f) - 1
    assert con.execute("SELECT COUNT(*) FROM sf_population").fetchone()[0] == want


def test_lines(con):
    want = _expected("line")
    cols = ["course", "type", "college", "department", "title", "filled_t0", "filled_t1", "filled_t2", "offered_last",
            "trend", "expected_students", "seats_to_offer", "avg_enrolled_per_section", "sections_latest",
            "section_size_used", "sections_needed"]
    got = con.execute(f"SELECT {', '.join(cols)} FROM sf_forecast_lines").fetchall()
    assert len(got) == len(want)
    terms = [k for k in next(iter(want.values())) if k.startswith("filled_")]
    for row in got:
        g = dict(zip(cols, row))
        w = want[(g["course"], g["type"])]
        assert (g["college"], g["department"], g["title"]) == (w["college"], w["department"], w["title"])
        assert [_num(g[f"filled_t{i}"]) for i in range(3)] == [w[t] for t in terms]
        assert str(int(g["offered_last"])) == w["offered_last"]
        for a, b in [("trend", "trend"), ("expected_students", "expected_students"), ("seats_to_offer", "seats_to_offer"),
                     ("sections_latest", "sections_latest"), ("section_size_used", "section_size_used"),
                     ("sections_needed", "sections_needed")]:
            assert _num(g[a]) == w[b], (g["course"], g["type"], a)
        assert float(g["avg_enrolled_per_section"]) == pytest.approx(float(w["avg_enrolled_per_section"]), rel=1e-12)


def test_places(con):
    want = {k: v for k, v in _expected("place").items() if v["offered_last"] == "1"}
    got = con.execute("SELECT crs, typ, place, expected_students, seats_to_offer, section_size_used, sections_needed "
                      "FROM sf_forecast_places").fetchall()
    assert len(got) == len(want)
    for crs, typ, place, e, o, size, n in got:
        w = want[(crs, typ, place)]
        assert (_num(e), _num(o), _num(size), _num(n)) == (
            w["expected_students"], w["seats_to_offer"], w["section_size_used"], w["sections_needed"]), (crs, typ, place)


def test_totals(con):
    import json
    t = json.loads((ROOT / "expected" / "default" / "totals.json").read_text())["totals"]
    got = con.execute("SELECT lines, not_offered_last, filled, trend, expected, seats_to_offer FROM sf_forecast_totals").fetchone()
    assert tuple(int(x) for x in got) == (t["lines"], t["notLast"], t["filled"], t["trend"], t["expected"], t["toOffer"])


@pytest.mark.parametrize("name", ["fill75_growth5_equal", "no_labs_no_bump"])
def test_other_settings(con, name):
    """Change the knobs in sf_settings and the totals follow the production page's."""
    import json
    spec = json.loads((ROOT / "expected" / name / "totals.json").read_text())
    s, t = spec["scenario"], spec["totals"]
    con.execute(f"""CREATE OR REPLACE TEMPORARY VIEW sf_settings AS SELECT 'Fall' AS season,
        CAST({s['fill']} AS DOUBLE) AS fill, CAST({s['growth']} AS DOUBLE) AS growth, CAST({s['bump']} AS DOUBLE) AS bump,
        '{s['trend']}' AS trend, CAST(0.25 AS DOUBLE) AS max_swing, {str(s['labs']).upper()} AS labs""")
    try:
        got = con.execute("SELECT lines, not_offered_last, filled, trend, expected, seats_to_offer FROM sf_forecast_totals").fetchone()
        assert tuple(int(x) for x in got) == (t["lines"], t["notLast"], t["filled"], t["trend"], t["expected"], t["toOffer"])
        with open(ROOT / "expected" / name / "forecast.csv", newline="", encoding="utf-8") as f:
            want = {(r["course"], r["type"]): r["sections_needed"] for r in csv.DictReader(f) if r["row_kind"] == "line"}
        got = dict(((c, ty), str(n)) for c, ty, n in con.execute("SELECT course, type, sections_needed FROM sf_forecast_lines").fetchall())
        assert got == want
    finally:
        for st in _statements((ROOT / "sql" / "seat_forecast.sql").read_text())[:1]:
            con.execute(st)
