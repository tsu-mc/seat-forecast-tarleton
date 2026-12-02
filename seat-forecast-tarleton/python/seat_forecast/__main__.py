"""Command line: python -m seat_forecast --terms T.csv --sections S.csv [--fill 0.85 ...] -o forecast.csv"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .api import forecast, load_csv, load_settings, write_forecast_csv

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="seat_forecast", description="Fall Seat Forecast, reference implementation")
    p.add_argument("--terms", default=ROOT / "sample_data" / "terms.csv")
    p.add_argument("--sections", default=ROOT / "sample_data" / "sections.csv")
    p.add_argument("--settings", default=ROOT / "config" / "forecast_settings.json")
    p.add_argument("--fill", type=float, help="fill target, 0.60 to 1.00 (default 0.85)")
    p.add_argument("--growth", type=float, help="enrollment growth, 0 to 0.10 (default 0)")
    p.add_argument("--bump", type=float, help="section size increase, 0 to 0.20 (default 0.10)")
    p.add_argument("--trend", choices=["recent", "equal"])
    p.add_argument("--no-labs", action="store_true", help="hide LAB sections")
    for k in ("col", "dep", "cmp", "mod", "lvl"):
        p.add_argument(f"--{k}", help=f"filter: exact {k} value")
    p.add_argument("-o", "--out", help="write the forecast CSV here")
    a = p.parse_args(argv)
    r = forecast(load_csv(a.terms), load_csv(a.sections), load_settings(a.settings),
                 fill=a.fill, growth=a.growth, bump=a.bump, trend=a.trend, labs=False if a.no_labs else None,
                 filters={k: getattr(a, k) for k in ("col", "dep", "cmp", "mod", "lvl") if getattr(a, k)})
    if a.out:
        write_forecast_csv(r, a.out)
    print(json.dumps({"terms": r["terms"], "next": r["next"], "totals": r["totals"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
