# Validation: proving a rebuild matches

`expected/` was produced by the **production** Seat Forecast code (its Python population rules
and the page's own JavaScript model) running on `sample_data/`. It is the answer key. A new
build matches when it produces the same figures from the same input.

## The answer key

| File | What it holds |
|---|---|
| `expected/population.csv` | The 2,281 sections the forecast counts (step 1 output), with online folded and titles resolved. Compare as a set of rows: order does not matter. |
| `expected/<scenario>/totals.json` | The scenario's settings and its headline totals. |
| `expected/<scenario>/forecast.csv` | Every line (`row_kind = line`) and, for lines in 2+ places, every place (`row_kind = place`), sorted by course and type. |

Scenarios:

| Scenario | Fill | Growth | Bump | Trend | Labs | Filters | Seats to offer |
|---|---|---|---|---|---|---|---|
| `default` | 85% | 0% | 10% | recent | on | none | 21,514 |
| `fill75_growth5_equal` | 75% | 5% | 10% | equal | on | none | 25,424 |
| `no_labs_no_bump` | 90% | 2% | 0% | recent | off | none | 18,442 |
| `one_college_online` | 85% | 10% | 20% | recent | on | one college, online campus | 1,179 |

`forecast.csv` columns: `course, type, row_kind, where, title, college, department,
filled_fall_2024, filled_fall_2025, filled_fall_2026, offered_last, trend, expected_students,
seats_to_offer, avg_enrolled_per_section, sections_latest, avg_from_term, section_size_used,
sections_needed, note`. On a line split by place, `section_size_used` is blank (each place has its
own) and `sections_needed` is the sum of the places'. On a place row, `trend` is blank (the trend
belongs to the line).

## Checks included

| Run | Checks | Needs |
|---|---|---|
| `cd python && pip install pytest && PYTHONPATH=. pytest` | Python: population, every line and place in all four scenarios, totals, worked examples | Python 3.10+ |
| same, with `pip install duckdb` | SQL, run in DuckDB: population size, every line and place for `default`, totals for the unfiltered scenarios | duckdb |
| `node reference_js/run_check.js` | The production JavaScript on the population, totals for all four scenarios | Node 18+ |

All pass at the time of hand-off (21 Python/SQL tests, 4 JavaScript checks).

## Checking in Databricks

1. Upload `sample_data/terms.csv` and `sample_data/sections.csv` as tables `terms` and `sections`.
   Read `course_number`, `section` and `crn` as **strings**.
2. Run `sql/seat_forecast.sql`.
3. Compare `sf_forecast_totals` with `expected/default/totals.json`, and `sf_forecast_lines` with the
   `line` rows of `expected/default/forecast.csv`.
4. Then point `terms` and `sections` at the live data and compare the totals with the current
   production page for the same day's data. We can send that day's figures on request.

## Things that commonly cause a mismatch

- **Rounding.** Use round-half-up (`floor(x + 0.5)`) for the trend, expected students and section
  size. Python's `round()` and Spark's `bround()` round halves to even. The one place that
  rounds half to even on purpose is the zero-seat fill-in (METHOD 1b).
- **Decimals.** Do the seats-to-offer division in floating point. See METHOD 4.
- **Codes read as numbers.** Section `001` read as `1` changes the tie-break order.
- **Missing years as zero.** A Fall a line did not run is null, not 0. Zero would pull the trend down.
- **Filtering after grouping.** Filters apply to sections before lines are built.
- **Using the planned term.** A Fall pulled before it started is not history.
