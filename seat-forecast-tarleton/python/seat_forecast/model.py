"""Steps 2 to 4: lines, the trend, seats to offer and sections needed.

A line-for-line port of reference_js/fall_planner_calc.js (and `project` from
reference_js/section_size_calc.js). Rounding follows JavaScript, which matters for matching:
Math.round rounds halves up (2.5 -> 3), unlike Python's round (2.5 -> 2).

Every rule here is in docs/METHOD.md, sections 2 to 5, with the reason for it.
"""

from __future__ import annotations

import math
from typing import Any

from .population import REMOTE


def js_round(x: float) -> int:
    """JavaScript's Math.round: halves go up."""
    return math.floor(x + 0.5)


def project(values: list[float | None], swing: float = 0.25, weights: list[float] | None = None) -> float | None:
    """Next term's figure: a (weighted) least-squares line through the terms that have a value,
    one step past the last term, held within `swing` of the latest value and never below 0."""
    pts = [(i, v, weights[i] if weights else 1) for i, v in enumerate(values) if v is not None]
    if not pts:
        return None
    last = pts[-1][1]
    if len(pts) == 1:
        return last
    sw = _sum(p[2] for p in pts)
    mx = _sum(p[2] * p[0] for p in pts) / sw
    my = _sum(p[2] * p[1] for p in pts) / sw
    sxx = _sum(p[2] * (p[0] - mx) ** 2 for p in pts)
    slope = _sum(p[2] * (p[0] - mx) * (p[1] - my) for p in pts) / sxx if sxx else 0
    nxt = my + slope * (len(values) - mx)
    return max(0, min(last * (1 + swing), max(last * (1 - swing), nxt)))


def _sum(xs) -> float:
    total = 0
    for x in xs:
        total += x
    return total


def recent_weights(n: int) -> list[int]:
    """1 for the oldest Fall, rising by one to the latest."""
    return list(range(1, n + 1))


def place(r: dict[str, Any]) -> str:
    """Where a section is taught, for the per-place breakdown: its campus (online already folded),
    plus the modality for anything taught on a campus other than face to face."""
    if r["mod"] in REMOTE or r["mod"] == "Face-to-face" or not r["mod"]:
        return r["cmp"]
    return f"{r['cmp']}, {r['mod']}"


def _split(p: dict[str, int]) -> dict[str, float] | None:
    return {"size": p["enrolled"] / p["sections"], "n": p["sections"]} if p["sections"] else None


def lines(by_term: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """One line per course and section type. `by_term` is each Fall's rows, oldest first."""
    per = []
    for rows in by_term:
        m: dict[str, dict[str, Any]] = {}
        for r in rows:
            k = f"{r['crs']}|{r['typ']}"
            o = m.get(k)
            if o is None:
                o = m[k] = {"crs": r["crs"], "ttl": r["ttl"], "typ": r["typ"], "col": r["col"], "dep": r["dep"],
                            "enrolled": 0, "seats": 0, "sections": 0,
                            "inPerson": {"enrolled": 0, "sections": 0}, "online": {"enrolled": 0, "sections": 0}, "at": {}}
            o["enrolled"] += r["enr"]
            o["seats"] += r["cap"]
            o["sections"] += 1
            p = o["at"].setdefault(place(r), {"enrolled": 0, "seats": 0, "sections": 0})
            p["enrolled"] += r["enr"]
            p["seats"] += r["cap"]
            p["sections"] += 1
            part = o["online"] if r["mod"] in REMOTE else o["inPerson"]
            part["enrolled"] += r["enr"]
            part["sections"] += 1
        per.append(m)
    base = per[-1] if per else {}
    keys: dict[str, None] = {}
    for m in per:
        for k in m:
            keys.setdefault(k)
    out = []
    for k in keys:
        seen = [m.get(k) for m in per]
        latest = [x for x in seen if x is not None][-1]
        frm = max(i for i, x in enumerate(seen) if x is latest)
        now = seen[-1]
        out.append({
            "key": k, "crs": latest["crs"], "ttl": latest["ttl"], "typ": latest["typ"], "col": latest["col"], "dep": latest["dep"],
            "hist": [x["enrolled"] if x else None for x in seen],
            "offeredLast": now is not None,
            "sizeLast": latest["enrolled"] / latest["sections"], "sectionsLast": latest["sections"], "sizeFrom": frm,
            "inPerson": _split(latest["inPerson"]), "online": _split(latest["online"]),
            "elsewhere": None if now else [x["typ"] for x in base.values() if x["crs"] == latest["crs"]],
            "places": _places(seen),
        })
    return out


def _places(seen: list[dict[str, Any] | None]) -> list[dict[str, Any]]:
    names: dict[str, None] = {}
    for x in seen:
        if x:
            for w in x["at"]:
                names.setdefault(w)
    now = seen[-1]
    out = []
    for where in names:
        at = [(x["at"].get(where) if x else None) for x in seen]
        latest = [a for a in at if a is not None][-1]
        p = now["at"].get(where) if now else None
        out.append({
            "where": where, "hist": [a["enrolled"] if a else None for a in at], "offeredLast": p is not None,
            "enrolledLast": p["enrolled"] if p else 0, "seatsLast": p["seats"] if p else 0,
            "sizeLast": latest["enrolled"] / latest["sections"], "sectionsLast": latest["sections"],
            "sizeFrom": max(i for i, a in enumerate(at) if a is latest),
        })
    # Largest in the latest Fall first. JavaScript's localeCompare breaks the last tie; casefold
    # is close enough for campus names.
    out.sort(key=lambda p: (-p["enrolledLast"], -p["sectionsLast"], p["where"].casefold(), p["where"]))
    return out


def apportion(total: int, weights: list[float]) -> list[int]:
    """`total` split into whole numbers in proportion to `weights` (largest remainder), so the
    parts always add back up. Equal shares when every weight is 0."""
    w = weights if any(x > 0 for x in weights) else [1] * len(weights)
    all_ = _sum(w)
    raw = [(total * x) / all_ for x in w]
    out = [math.floor(x) for x in raw]
    left = total - _sum(out)
    for _, i in sorted(((x - out[i], i) for i, x in enumerate(raw)), key=lambda t: (-t[0], t[1])):
        if left > 0:
            out[i] += 1
            left -= 1
    return out


def sections_for(students: int, avg: float, bump: float) -> dict[str, int]:
    """Sections for the expected students at the latest Fall's average enrolled per section,
    raised by `bump`, rounded to whole students first."""
    size = max(1, js_round(avg * (1 + bump)))
    return {"size": size, "n": math.ceil(students / size)}


def _by_place(c: dict[str, Any], expected: int, to_offer: int, bump: float) -> list[dict[str, Any]] | None:
    on = [p for p in c["places"] if p["offeredLast"]]
    if len(on) < 2:
        return None
    by = [p["enrolledLast"] for p in on] if any(p["enrolledLast"] > 0 for p in on) else [p["seatsLast"] for p in on]
    e, o = apportion(expected, by), apportion(to_offer, by)
    out = []
    for p in c["places"]:
        if p in on:
            i = on.index(p)
            out.append({**p, "expected": e[i], "toOffer": o[i], "sections": sections_for(e[i], p["sizeLast"], bump)})
        else:
            out.append({**p, "expected": None, "toOffer": None, "sections": None})
    return out


def plan(lst: list[dict[str, Any]], fill: float, growth: float = 0.0, bump: float = 0.10,
         trend: str = "recent", max_swing: float = 0.25) -> list[dict[str, Any]]:
    """Next Fall for each line.

    trend     the line through the last three Falls (recent-weighted 1,2,3 by default, or equal),
              one step on, within max_swing of the latest Fall; rounded
    expected  trend grown by `growth`; rounded
    toOffer   seats so expected students fill `fill` of them; rounded up
    sections  per place where a line ran in 2+ places last Fall, else for the line
    """
    out = []
    for c in lst:
        t = js_round(project(c["hist"], max_swing, None if trend == "equal" else recent_weights(len(c["hist"]))))
        expected = js_round(t * (1 + growth))
        to_offer = math.ceil(expected / fill)
        at = _by_place(c, expected, to_offer, bump)
        sections = ({"size": None, "n": _sum(p["sections"]["n"] for p in at if p["offeredLast"])}
                    if at else sections_for(expected, c["sizeLast"], bump))
        out.append({**c, "trend": t, "expected": expected, "grown": expected - t, "toOffer": to_offer,
                    "sections": sections, "places": at or c["places"]})
    return out


def totals(planned: list[dict[str, Any]]) -> dict[str, int]:
    """Headline figures, over the lines that ran in the latest Fall."""
    on = [c for c in planned if c["offeredLast"]]
    return {
        "lines": len(on),
        "notLast": len(planned) - len(on),
        "filled": _sum(c["hist"][-1] for c in on),
        "trend": _sum(c["trend"] for c in on),
        "expected": _sum(c["expected"] for c in on),
        "grown": _sum(c["grown"] for c in on),
        "toOffer": _sum(c["toOffer"] for c in on),
    }
