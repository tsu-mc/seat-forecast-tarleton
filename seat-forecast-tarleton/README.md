# Fall Seat Forecast for Tarleton State University, on Databricks

**To deploy it, start with [docs/DEPLOY.md](docs/DEPLOY.md).** In short: set your SQL warehouse ID
and catalog, run `databricks bundle deploy`, run the job (it should pass 27 of 27 checks, with 21,514
seats on the sample data), then start the app.

```
databricks.yml        the bundle: job "Seat Forecast refresh" + app "seat-forecast"
app/                  the app: the production page plus a small FastAPI server that feeds it sf_population
notebooks/            the job's tasks: load sample → build forecast → grant app → parity checks
tests_databricks/     the parity checks as they run in Databricks
tools/check_payload.js runs the page's own model on the app's data and compares with expected/
```

The rest of this file is the original hand-off README, unchanged.

---

# Fall Seat Forecast: hand-off package for Databricks

The Seat Forecast tells department heads how many seats each course should offer next Fall. It
fits a trend through each course's last three Falls, adds an assumed growth rate, and leaves
headroom to a fill target. This package has what you need to rebuild it on Databricks with live data,
plus an answer key that shows when the rebuild matches the current page.

**All data in this repository is invented.** "Example State University", its colleges,
departments, courses and campuses are made up. There are no student records and no instructor
names. The method and the code are the production ones.

## What's here

| Path | What it is | Start here if you are... |
|---|---|---|
| [CLAUDE.md](CLAUDE.md) | Instructions for Claude (or any AI assistant) helping with the build: sources of truth, fixed rules, pitfalls | using Claude |
| [docs/METHOD.md](docs/METHOD.md) | **The specification**: every rule, in order, with the reason for it | anyone |
| [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md) | The two input tables, column by column, and the values the rules depend on | mapping source data |
| [docs/SETTINGS.md](docs/SETTINGS.md) | Defaults and ranges of every setting | building the UI |
| [docs/UI_GUIDE.md](docs/UI_GUIDE.md) | The screen, top to bottom, and the CSV download | building the UI |
| [docs/VALIDATION.md](docs/VALIDATION.md) | How to prove a rebuild matches, and the usual causes of mismatches | testing |
| [docs/BUILD_OPTIONS.md](docs/BUILD_OPTIONS.md) | A suggested shape on Databricks: job, tables, app | planning |
| `sample_data/` | `terms.csv`, `sections.csv`: four Falls of invented section data in the contract's shape | |
| `expected/` | The production code's output on the sample: population, and 4 scenarios line by line | |
| `sql/seat_forecast.sql` | The forecast as SQL views (Databricks SQL; also runs in DuckDB) | data engineering |
| `python/seat_forecast/` | The forecast in plain Python, no dependencies, with tests | app building |
| `reference_js/` | The production page's JavaScript model, unchanged apart from removed comments | checking details |
| `ui_reference/seat-forecast-demo.html` | The production page itself, running on the sample data. Open it in a browser. | anyone |
| `config/forecast_settings.json` | The production settings | |

## Quick start

```bash
# Python reference: the default forecast on the sample data
cd python
PYTHONPATH=. python -m seat_forecast                      # prints the totals
PYTHONPATH=. python -m seat_forecast --fill 0.80 --growth 0.03 -o /tmp/forecast.csv

# Tests: Python against the answer key; with duckdb installed, the SQL too
pip install pytest duckdb
PYTHONPATH=. pytest -q                                    # 21 passed

# The production JavaScript against the answer key
cd .. && node reference_js/run_check.js
```

In Databricks: load the two sample CSVs as tables `terms` and `sections` (codes as strings), run
`sql/seat_forecast.sql`, and compare `sf_forecast_totals` with `expected/default/totals.json`
(21,514 seats to offer over 99 lines).

## The method in brief

1. **Population.** The newest three Falls with enrollment (an in-session Fall counts; the planned
   next Fall does not). Lecture, seminar, lab and lecture-lab sections with seats. Practicums and
   two colleges are left out, and online sections are treated as one campus.
2. **Lines.** One per course and section type, with seats filled in each Fall.
3. **Trend.** A weighted straight line through the three Falls (weights 1, 2, 3, newest heaviest),
   read one year on, held within ±25% of the latest Fall, rounded.
4. **Seats to offer** = ceiling( trend × (1 + growth) ÷ fill target ). Defaults: 0% growth, 85% fill.
5. **Sections needed** = expected students ÷ last Fall's average enrolled per section (+10%),
   worked per campus or online where a course runs in several places.
6. **Totals** over courses offered last Fall.

[docs/METHOD.md](docs/METHOD.md) has the details that make the numbers match exactly: rounding,
missing years, ties, and seats for sections printed with none.

## Status of the checks

At hand-off, on the sample data, the Python and SQL versions match the production output on
every line, every place and every total. That is 21 tests (15 Python, 6 SQL in DuckDB), plus the
production JavaScript on all four scenarios. The SQL has been run in DuckDB, **not yet in Databricks**.
It sticks to syntax both support, but that first run in Databricks is the first thing to check.

## Questions for the Databricks team

1. Which source tables hold sections and terms, and can they supply every required column in
   DATA_CONTRACT.md? In particular `data_as_of`, `start_date` and the cross-list fields.
2. Which app framework? If Databricks Apps can serve the existing page, option B in
   BUILD_OPTIONS.md avoids rebuilding the screen.
3. How often will the data refresh, and will finished Falls be kept at their final counts?
4. Who will have access, and how will they sign in?
