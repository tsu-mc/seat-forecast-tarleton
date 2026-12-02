"""Step 1: which sections the forecast counts.

Input is the two tables in docs/DATA_CONTRACT.md: `terms` (one row per term) and `sections`
(one row per section per term, its newest scan). Output is the population: one dict per counted
section, in the shape the model reads:

    t    index of the Fall it ran in, 0 = oldest of the window
    col  college            dep  department
    crs  course, "SUBJ-1234"   ttl  course title (the newest term's)
    typ  instruction type (LEC, LAB, LLB, SEM)
    mod  modality as printed (Face-to-face, Internet, Hybrid, ...)
    cmp  campus, with online and two-way video folded into "Online (any campus)"
    lvl  Lower-division / Upper-division / Graduate / Other, from the course number
    ses  part of term, grouped into four
    enr  students enrolled     cap  seats offered (the section's maximum enrollment)

Every rule here is in docs/METHOD.md, section 1, with the reason for it.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

ONLINE = "Online (any campus)"
REMOTE = ("Internet", "Two-Way Interactive Video")
UNSTATED = "Not stated"

PLANNED, IN_SESSION, COMPLETED = "planned", "inSession", "completed"

_FIRST_DIGIT = re.compile(r"\D*(\d)")
_LEVELS = (("12", "Lower-division (1000-2000)"), ("34", "Upper-division (3000-4000)"), ("5678", "Graduate (5000+)"))


def level_of(course_number: str) -> str:
    m = _FIRST_DIGIT.match(course_number or "")
    if not m:
        return "Other"
    for digits, name in _LEVELS:
        if m.group(1) in digits:
            return name
    return "Other"


def session_of(part_of_term: str) -> str:
    label = (part_of_term or "").lower()
    if label.startswith("full"):
        return "Full term (16 week)"
    if "8 week" in label and label.startswith("1st"):
        return "1st 8 week"
    if "8 week" in label and label.startswith("2nd"):
        return "2nd 8 week"
    return "Other session"


def _text(v: Any, missing: str) -> str:
    if v is None:
        return missing
    s = str(v).strip()
    return s or missing


def _count(v: Any) -> int:
    """A whole number, or 0 for blank / missing / not a number."""
    if v is None or isinstance(v, bool):
        return 0
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip()
    if not s:
        return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def main_start(rows: Iterable[dict[str, Any]], fallback: str = "") -> str:
    """The day most of a term's sections start (its main session); ties go to the earlier day."""
    counts = Counter(str(r["start_date"]) for r in rows if r.get("start_date"))
    if not counts:
        return fallback
    return min(counts, key=lambda d: (-counts[d], d))


def role(start: str, end: str, data_as_of: str) -> str:
    """Completed, in session or planned, as of the day the data was pulled (never as of today)."""
    if not start or not data_as_of:
        return COMPLETED
    if data_as_of < start:
        return PLANNED
    if data_as_of <= end:
        return IN_SESSION
    return COMPLETED


def _canonical(r: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(r.get(k) or "") for k in ("subject", "course_number", "section", "crn"))


def fill_missing_seats(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give seats to sections printed with a maximum of 0 that still had students.

    A cross-listed one takes its share (by enrollment) of the group's seats no member claims, and
    never fewer than its own enrollment; any other is given its enrollment. A section with neither
    seats nor students is left alone: it did not run.
    """
    groups: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        g = _text(r.get("cross_list"), "")
        if g:
            groups.setdefault(g, []).append(i)
    out = []
    for i, r in enumerate(rows):
        if r["max"] > 0 or r["enr"] <= 0:
            out.append(r)
            continue
        seats = r["enr"]
        members = groups.get(_text(r.get("cross_list"), ""), [])
        limit = max((_count(rows[j].get("cross_list_max_enrolment")) for j in members), default=0)
        if members and limit > 0:
            claimed = sum(rows[j]["max"] for j in members)
            pool = sum(rows[j]["enr"] for j in members if rows[j]["max"] == 0 and rows[j]["enr"] > 0)
            spare = limit - claimed
            if spare > 0 and pool > 0:
                seats = max(r["enr"], _round_half_even(spare * r["enr"] / pool))
        out.append({**r, "max": seats, "seats_inferred": True})
    return out


def _round_half_even(x: float) -> int:
    # The production code is Python here (seats.py), so this is Python's own round().
    return round(x)


def build(terms: list[dict[str, Any]], sections: list[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
    """The population and the terms it covers.

    Returns {"terms": [term names, oldest first], "next": "Fall 2027", "rows": [...], "titles": {...}}.
    """
    season = settings.get("season", "Fall")
    years = int(settings.get("years", 3))
    organised = set(settings["organisedInstructionTypes"])
    exclude_types = set(settings.get("excludeTypes", []))
    exclude_colleges = set(settings.get("excludeColleges", []))

    by_term: dict[str, list[dict[str, Any]]] = {}
    for r in sections:
        by_term.setdefault(r["term"], []).append(r)

    # Which Falls: the newest `years` with enrollment (completed or in session). A planned term,
    # pulled before its main session began, has no students yet and is never a year of history.
    found = []
    for t in terms:
        if str(t["season"]).casefold() != season.casefold():
            continue
        rows = by_term.get(t["term"], [])
        start = main_start(rows, fallback=str(t.get("term_start") or ""))
        found.append({**t, "year": int(t["year"]), "role": role(start, str(t["term_end"]), str(t["data_as_of"]))})
    found.sort(key=lambda t: (t["year"], t["term"]))
    history = [t for t in found if t["role"] != PLANNED][-years:]
    names = [t["term"] for t in history]

    out, titles = [], {}
    for i, name in enumerate(names):
        parsed = []
        for r in sorted(by_term.get(name, []), key=_canonical):
            subject, number = _text(r.get("subject"), ""), _text(r.get("course_number"), "")
            parsed.append({
                **r,
                "course": f"{subject}-{number}" if subject and number else subject or number,
                "number": number,
                "max": _count(r.get("max_enrolment")),
                "enr": _count(r.get("enrolled")),
            })
        for r in fill_missing_seats(parsed):
            typ = _text(r.get("inst_type"), UNSTATED)
            if typ not in organised or r["max"] <= 0:
                continue
            titles[r["course"]] = _text(r.get("title"), UNSTATED)  # the newest term's title wins
            col = _text(r.get("college"), UNSTATED)
            if typ in exclude_types or col in exclude_colleges:
                continue
            mod = _text(r.get("lec_method"), UNSTATED)
            cmp = _text(r.get("campus"), UNSTATED)
            out.append({
                "t": i, "col": col, "dep": _text(r.get("department"), UNSTATED), "crs": r["course"],
                "typ": typ, "mod": mod, "cmp": ONLINE if mod in REMOTE else cmp,
                "lvl": level_of(r["number"]), "ses": session_of(_text(r.get("part_of_term"), "")),
                "enr": r["enr"], "cap": r["max"],
            })
    for r in out:
        r["ttl"] = titles.get(r["crs"], "")
    nxt = f"{season} {history[-1]['year'] + 1}" if history else None
    return {"terms": names, "next": nxt, "rows": out, "titles": titles}


def select(rows: list[dict[str, Any]], filters: dict[str, str] | None = None, labs: bool = True) -> list[dict[str, Any]]:
    """The page's filters: exact match on any of col, dep, cmp, mod, lvl, typ, ses; and the labs switch,
    which hides LAB only (LLB is a combined lecture-lab and always shows)."""
    f = {k: v for k, v in (filters or {}).items() if v}
    return [r for r in rows if all(r[k] == v for k, v in f.items()) and (labs or r["typ"] != "LAB")]
