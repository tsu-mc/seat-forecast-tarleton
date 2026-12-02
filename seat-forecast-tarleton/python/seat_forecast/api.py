"""The whole forecast in one call, and the CSV format the expected files use."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from . import model, population


def load_csv(path: str | Path) -> list[dict[str, Any]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{k: (v if v != "" else None) for k, v in row.items()} for row in csv.DictReader(f)]


def load_settings(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def forecast(terms: list[dict[str, Any]], sections: list[dict[str, Any]], settings: dict[str, Any], *,
             fill: float | None = None, growth: float | None = None, bump: float | None = None,
             trend: str | None = None, labs: bool | None = None, filters: dict[str, str] | None = None) -> dict[str, Any]:
    """Population, lines, plan and totals. Any knob left as None takes its default from settings."""
    fill = settings["defaultFill"] if fill is None else fill
    growth = settings.get("defaultGrowth", 0) if growth is None else growth
    bump = settings.get("defaultBump", 0.10) if bump is None else bump
    trend = settings.get("defaultTrend", "recent") if trend is None else trend
    labs = settings.get("labsByDefault", True) if labs is None else labs

    pop = population.build(terms, sections, settings)
    rows = population.select(pop["rows"], filters, labs)
    by_term = [[r for r in rows if r["t"] == i] for i in range(len(pop["terms"]))]
    planned = model.plan(model.lines(by_term), fill=fill, growth=growth, bump=bump, trend=trend,
                         max_swing=settings.get("maxSwing", 0.25))
    return {"terms": pop["terms"], "next": pop["next"], "population": pop["rows"],
            "planned": planned, "totals": model.totals(planned)}


def _cell(v: Any) -> Any:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def forecast_rows(result: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    """One row per line, then (for a line taught in 2+ places) a row per place."""
    years = result["terms"]
    head = ["course", "type", "row_kind", "where", "title", "college", "department",
            *[f"filled_{y.lower().replace(' ', '_')}" for y in years], "offered_last", "trend", "expected_students",
            "seats_to_offer", "avg_enrolled_per_section", "sections_latest", "avg_from_term", "section_size_used",
            "sections_needed", "note"]
    out = []
    for c in sorted(result["planned"], key=lambda c: (c["crs"], c["typ"])):
        many = len(c["places"]) > 1
        note = "" if c["offeredLast"] else (
            f"{years[-1]}: ran as {', '.join(c['elsewhere'])}" if c["elsewhere"] else f"not offered {years[-1]}")
        out.append([c["crs"], c["typ"], "line", "All (total)" if many else c["places"][0]["where"], c["ttl"], c["col"], c["dep"],
                    *c["hist"], int(c["offeredLast"]), c["trend"], c["expected"], c["toOffer"],
                    c["sizeLast"], c["sectionsLast"], years[c["sizeFrom"]], c["sections"]["size"], c["sections"]["n"], note])
        if many:
            for p in c["places"]:
                sec = p.get("sections")
                out.append([c["crs"], c["typ"], "place", p["where"], c["ttl"], c["col"], c["dep"],
                            *p["hist"], int(p["offeredLast"]), None, p.get("expected"), p.get("toOffer"),
                            p["sizeLast"], p["sectionsLast"], years[p["sizeFrom"]],
                            sec["size"] if sec else None, sec["n"] if sec else None,
                            "" if p["offeredLast"] else f"not offered here {years[-1]}"])
    return head, [[_cell(v) for v in row] for row in out]


def write_forecast_csv(result: dict[str, Any], path: str | Path) -> None:
    head, rows = forecast_rows(result)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)
