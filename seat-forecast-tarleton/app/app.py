"""Fall Seat Forecast: Databricks App.

Serves the production page (template.html, unchanged apart from four placeholders) with its data
payload built from the persisted sf_population table. Everything after loading the population
(lines, trend, seats, sections, places, totals, filters, sliders, CSV) runs in the browser in the
page's own production code, so figures match the production page by construction.

The population is read once and cached (SF_CACHE_SECONDS, default 15 min); the warehouse is never
queried per slider or filter change. Only section-level counts are read: no student records, no
instructor names.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import logging
import os
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from databricks import sql
from databricks.sdk.core import Config
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

import payload

HERE = Path(__file__).parent
CATALOG = os.environ.get("SF_CATALOG", "main")
SCHEMA = os.environ.get("SF_SCHEMA", "seat_forecast")
WAREHOUSE_ID = os.environ["DATABRICKS_WAREHOUSE_ID"]
CACHE_SECONDS = int(os.environ.get("SF_CACHE_SECONDS", "900"))
TZ = ZoneInfo(os.environ.get("SF_TIMEZONE", "America/Chicago"))
INSTITUTION = os.environ.get("SF_INSTITUTION", "Tarleton State University")
SHORT_NAME = os.environ.get("SF_SHORT_NAME", "Tarleton")
MASTHEAD = os.environ.get("SF_MASTHEAD", "").strip() or INSTITUTION  # line above the title
TEMPLATE = (HERE / "template.html").read_text(encoding="utf-8")
SETTINGS = json.loads((HERE / "forecast_settings.json").read_text(encoding="utf-8"))

log = logging.getLogger("seat_forecast")
app = FastAPI(title="Fall Seat Forecast")
_cfg = Config()
_lock = threading.Lock()
_cache: dict = {"at": 0.0, "payload": None, "built": None}


def _query(cur, q: str) -> list[dict]:
    cur.execute(q)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def _load() -> dict:
    with sql.connect(server_hostname=_cfg.host.replace("https://", ""),
                     http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
                     credentials_provider=lambda: _cfg.authenticate) as conn, conn.cursor() as cur:
        fq = f"`{CATALOG}`.`{SCHEMA}`"
        pop = _query(cur, f"SELECT t, col, dep, crs, ttl, typ, mod, cmp, lvl, ses, enr, cap, ord "
                          f"FROM {fq}.sf_population ORDER BY t, ord")
        win = _query(cur, f"SELECT t, term, season, year, role, data_as_of FROM {fq}.sf_terms_used ORDER BY t")
        built = _query(cur, f"SELECT * FROM {fq}.sf_build_log ORDER BY built_at DESC LIMIT 1")
    last = built[0] if built else {}
    return {"payload": payload.build(pop, win, SETTINGS), "built": last.get("built_at"),
            # unknown source counts as sample, so invented figures are never shown unlabelled
            "source": last.get("data_source") or "sample"}


def current() -> dict:
    with _lock:
        if _cache["payload"] is None or time.time() - _cache["at"] > CACHE_SECONDS:
            got = _load()
            _cache.update(got, at=time.time())
        return _cache


def _stamp(built) -> str:
    if not built:
        return ""
    if isinstance(built, dt.datetime):
        if built.tzinfo is None:
            built = built.replace(tzinfo=dt.timezone.utc)
        b = built.astimezone(TZ)
        return f"{b.day} {b.strftime('%b %Y')}, {b.strftime('%I:%M %p').lstrip('0')} {b.tzname()}"
    return str(built)


def _brand(source: str) -> tuple[str, str, dict]:
    sample = source == "sample"
    notice = ("  <p class=\"notice\"><b>Sample data.</b> These figures come from the invented sample set the "
              f"forecast ships with, not from {html.escape(INSTITUTION)} records. They are replaced when the "
              "registrar data is connected.</p>") if sample else ""
    note = ("the invented sample set, one course section scan per term. " if sample else
            "one course section scan per term from the registrar's schedule data, section-level counts only. ") \
        + "No instructor names or student records are on this page."
    return notice, MASTHEAD, {"short": SHORT_NAME, "dataNote": note}


@app.get("/", response_class=HTMLResponse)
def page():
    c = current()
    p = c["payload"]
    notice, line, brand = _brand(c["source"])
    out = (TEMPLATE
           .replace("__SF_PAYLOAD__", payload.to_script_json(p))
           .replace("__SF_COPY_MADE__", json.dumps(_stamp(c["built"])))
           .replace("__SF_BRAND__", payload.to_script_json(brand))
           .replace("__SF_NOTICE__", notice)
           .replace("__SF_INST_LINE__", html.escape(line))
           .replace("__SF_INST__", html.escape(INSTITUTION))
           .replace("__SF_NEXT__", p["next"] or "Fall"))
    return HTMLResponse(out, headers={"Cache-Control": "no-store"})


@app.get("/api/payload")
def api_payload():
    return JSONResponse(current()["payload"])


@app.post("/api/reload")
def api_reload():
    with _lock:
        _cache["payload"] = None
    c = current()
    return {"rows": len(c["payload"]["rows"]), "next": c["payload"]["next"]}


@app.get("/healthz")
def healthz():
    return {"ok": True}
