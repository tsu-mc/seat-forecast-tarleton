"""The Python reference (python/seat_forecast), fed from the Databricks `terms` and `sections`
tables rather than the CSV files, against expected/ for all four scenarios, line by line.
Proves the loaded tables carry the data exactly (codes as strings, nulls, dates)."""

from __future__ import annotations

import csv
import datetime as dt
import json
from collections import Counter
from pathlib import Path

import pytest

from seat_forecast import forecast, load_settings
from seat_forecast.api import forecast_rows

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = load_settings(ROOT / "config" / "forecast_settings.json")
SCENARIOS = sorted(p.name for p in (ROOT / "expected").iterdir() if p.is_dir())


def _text(v):
    if v is None:
        return None
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()[:10]
    return str(v)


def _table(name):
    from pyspark.sql import SparkSession
    df = SparkSession.getActiveSession().table(name)
    return [{k: _text(v) for k, v in r.asDict().items()} for r in df.collect()]


@pytest.fixture(scope="module")
def data():
    return _table("terms"), _table("sections")


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_population_from_tables(data):
    terms, sections = data
    r = forecast(terms, sections, SETTINGS)
    got = Counter((r["terms"][x["t"]], x["col"], x["dep"], x["crs"], x["ttl"], x["typ"], x["mod"], x["cmp"],
                   x["lvl"], x["ses"], str(x["enr"]), str(x["cap"])) for x in r["population"])
    want = Counter(tuple(row) for row in _read(ROOT / "expected" / "population.csv")[1:])
    assert got == want


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenario_from_tables(data, name):
    terms, sections = data
    spec = json.loads((ROOT / "expected" / name / "totals.json").read_text())
    s = spec["scenario"]
    r = forecast(terms, sections, SETTINGS, fill=s["fill"], growth=s["growth"], bump=s["bump"],
                 trend=s["trend"], labs=s["labs"], filters=s["filters"])
    assert r["totals"] == spec["totals"]
    head, rows = forecast_rows(r)
    got = [head] + [[str(v) for v in row] for row in rows]
    assert got == _read(ROOT / "expected" / name / "forecast.csv")


def test_persisted_population_matches_view():
    """sf_population (the table the app loads) equals the expected population."""
    from pyspark.sql import SparkSession
    spark = SparkSession.getActiveSession()
    terms = {r.t: r.term for r in spark.table("sf_terms_used").collect()}
    got = Counter((terms[r.t], r.col, r.dep, r.crs, r.ttl, r.typ, r.mod, r.cmp, r.lvl, r.ses, str(r.enr), str(r.cap))
                  for r in spark.sql("SELECT * FROM sf_population_table_check").collect())
    want = Counter(tuple(row) for row in _read(ROOT / "expected" / "population.csv")[1:])
    assert got == want
