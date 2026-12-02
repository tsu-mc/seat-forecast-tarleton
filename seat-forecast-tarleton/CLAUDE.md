# Instructions for Claude: building the Fall Seat Forecast on Databricks

You are helping a Databricks team rebuild the Fall Seat Forecast as an app on Databricks with
live data. The forecast already runs in production. **The job is to reproduce it exactly**,
not to improve it. Every figure your build produces must match the production output.

## Sources of truth, in order

1. **`expected/`**: the answer key, produced by the production code on `sample_data/`. If
   anything disagrees with it, including the docs, this repository's code or your own reasoning,
   `expected/` is right.
2. **`docs/METHOD.md`**: the specification. Read it in full before writing forecast logic.
3. **`python/seat_forecast/`** and **`sql/seat_forecast.sql`**: working implementations that match
   `expected/` exactly. Port or reuse these instead of re-deriving the math.
4. `reference_js/`: the production page's own model, for settling details.
5. `ui_reference/seat-forecast-demo.html`: the production page on sample data. Build the screen
   to match it ([docs/UI_GUIDE.md](docs/UI_GUIDE.md)).

Also read [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md) before mapping source tables, and
[docs/VALIDATION.md](docs/VALIDATION.md) before declaring anything done.

## Rules that must not change

Do not change any of these, even if they look wrong or improvable. If you think one should change,
say so to the people you're working with and leave the code as specified. The forecast's owner
decides method changes.

- **Window**: the newest 3 **Fall** terms with enrollment. An in-session Fall counts. A planned Fall
  (data pulled before its main session started) never counts. Role comes from `data_as_of`, never
  today's date.
- **Population**: types LEC, SEM, LAB, LLB, PRA with seats > 0. Then drop PRA and the colleges
  `Not stated` and `Graduate Studies`. Fold `Internet` and `Two-Way Interactive Video` into the
  campus `Online (any campus)`. Sections with 0 seats but students get seats first (METHOD 1b).
- **Missing years are null, not 0.**
- **Trend**: weighted least squares at x = 0, 1, 2, read at x = 3. Weights 1, 2, 3 by default.
  Clamp to ±25% of the latest value, floor at 0.
- **Rounding**: round half **up**, i.e. `floor(x + 0.5)`, for the trend, expected students and
  section size. Seats to offer and sections needed round **up** (`ceil`). The only half-to-even
  rounding is the zero-seat fill-in.
- **Arithmetic in floating point (double)**, never DECIMAL. In SQL, `CAST(0.85 AS DOUBLE)`: a bare
  `0.85` is a DECIMAL and changes some results.
- **Filters apply to sections before lines are built.** A filtered forecast must be recomputed,
  not filtered out of the unfiltered table.
- **Places**: a line taught in 2+ places last Fall shares its own trend out by last Fall's
  enrollment (largest remainder). Each place's sections use that place's own section size.
- **Codes are strings**: `course_number`, `section`, `crn`. `001` is not `1`.

## Databricks SQL pitfalls

`sql/seat_forecast.sql` has been run in DuckDB only. **Run it in Databricks against the sample
first** and compare with `expected/default/` before touching live data. Watch for:

- Spark's `round()` is half-up for decimals, but `bround()` is half-even. Keep the explicit `FLOOR(x + 0.5)`.
- Regex escaping differs between engines. The script uses `[0-9]` instead of `\d` on purpose.
- `pivot`, `now` and similar words are reserved. Don't use them as aliases.
- Read the sample CSVs with `course_number`, `section` and `crn` as STRING (schema inference makes them ints).

## How to work

1. **Prove the method first, on the sample.** Load `sample_data/terms.csv` and
   `sample_data/sections.csv` as `terms` and `sections`. Run the SQL or the Python. Match
   `expected/default/totals.json` (21,514 seats to offer over 99 lines), then every row of
   `expected/default/forecast.csv`, then the other three scenarios.
2. **Map live data** to the two tables in DATA_CONTRACT.md with views. Report every required
   column you can't find, and every value spelled differently from the contract (types, modalities,
   college names). Don't silently substitute.
3. **Build the app** (options in [docs/BUILD_OPTIONS.md](docs/BUILD_OPTIONS.md)). Keep the parity
   tests running in CI or a job, so a later change that moves a figure fails loudly.
4. **Before calling it done**, show the comparison: your totals and a sample of lines against
   `expected/`, and against the production page for the same day's live data.

Local checks:

```bash
cd python && pip install pytest duckdb && PYTHONPATH=. pytest -q   # 21 passed
node reference_js/run_check.js                                     # 4 ok
```

## Data and privacy

- No student-level data, ever. The forecast needs only section-level counts.
- Don't bring instructor names into the app's tables, the page or the CSV, even if the source has them.
- The sample data is invented. Don't describe its figures as real.

## The app

- Users are department heads and deans, not analysts. Keep the page's plain wording.
- **Accessibility: WCAG 2.1 AA is required** (public university content, behind a login or not).
  Requirements are in [docs/UI_GUIDE.md](docs/UI_GUIDE.md).
- Sliders and filters must update instantly. Load the population once and compute in the app.
  Don't query the warehouse on every change.
