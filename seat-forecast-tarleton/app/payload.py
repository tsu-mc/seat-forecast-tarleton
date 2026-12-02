"""Builds the production page's data payload (`const V = {...}`) from sf_population.

The page (ui_reference/seat-forecast-demo.html) runs steps 2-6 of the forecast in the browser
from this one payload, so the app only has to supply it. Format, as in the reference page:

    rowFormat  field order of each row
    dict       one list of values per coded field; rows hold indexes into these lists
    rows       one array per counted section, sorted by (t, ord) so tie-breaks match
    titles     course -> title
    terms      the three Falls in the window, oldest first, with role and pull date
    next       the Fall being forecast
    dataDates  the "as of" line under the title
    settings   config/forecast_settings.json
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any, Iterable

ROW_FORMAT = ["t", "col", "dep", "crs", "typ", "mod", "cmp", "lvl", "ses", "enr", "cap", "room", "xl"]
CODED = ["col", "dep", "crs", "typ", "mod", "cmp", "lvl", "ses"]


def _date(v: Any) -> str:
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    return str(v)[:10]


def _pretty(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b %Y')}"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def data_dates(terms: list[dict[str, Any]]) -> dict[str, Any]:
    live = [t for t in terms if t["role"] != "completed"]
    done = [t["term"] for t in terms if t["role"] == "completed"]
    lines = [{"date": t["pulled"], "term": t["term"], "what": "enrollment"} for t in live]
    parts = [f"{t['term']} enrollment as of {_pretty(t['pulled'])}" for t in live]
    if done:
        parts.append(f"{_join(done)} {'is' if len(done) == 1 else 'are'} final")
    return {"lines": lines, "text": " \u00b7 ".join(parts)}


def build(population: Iterable[dict[str, Any]], window: Iterable[dict[str, Any]],
          settings: dict[str, Any]) -> dict[str, Any]:
    """population: rows of sf_population (t, col, dep, crs, ttl, typ, mod, cmp, lvl, ses, enr, cap, ord).
    window: rows of sf_terms_used (t, term, season, year, role, data_as_of)."""
    terms = [{"pulled": _date(w["data_as_of"]), "role": w["role"], "season": w["season"],
              "term": w["term"], "year": int(w["year"])}
             for w in sorted(window, key=lambda w: int(w["t"]))]
    rows_in = sorted(population, key=lambda r: (int(r["t"]), r.get("ord") or ""))
    dicts: dict[str, list[str]] = {k: [] for k in CODED}
    index: dict[str, dict[str, int]] = {k: {} for k in CODED}
    titles: dict[str, str] = {}
    rows = []
    for r in rows_in:
        out = []
        for k in ROW_FORMAT:
            if k in index:
                v = r[k]
                if v not in index[k]:
                    index[k][v] = len(dicts[k])
                    dicts[k].append(v)
                out.append(index[k][v])
            elif k in ("room", "xl"):
                out.append(0)  # not used by the seat forecast's model (FP); kept for the format
            else:
                out.append(int(r[k]))
        rows.append(out)
        titles.setdefault(r["crs"], r["ttl"])
    newest = terms[-1] if terms else None
    return {
        "dataAsOf": max((t["pulled"] for t in terms), default=""),
        "dataDates": data_dates(terms) if terms else {"lines": [], "text": ""},
        "dict": dicts,
        "next": f"{newest['season']} {newest['year'] + 1}" if newest else "",
        "rowFormat": ROW_FORMAT,
        "rows": rows,
        "settings": settings,
        "terms": terms,
        "titles": titles,
    }


def to_script_json(payload: dict[str, Any]) -> str:
    """JSON safe to place inside a <script> element."""
    s = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    return s.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e") \
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
