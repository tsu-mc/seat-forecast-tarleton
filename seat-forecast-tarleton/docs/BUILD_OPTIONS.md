# Suggested build on Databricks

A suggestion, not a requirement. Your team knows the platform. What matters is that the figures
match ([VALIDATION.md](VALIDATION.md)).

## The shape of it

```
source system (sections, terms)
      │  scheduled job (daily, or after each data refresh)
      ▼
  terms, sections            ← views mapping your tables to DATA_CONTRACT.md
      │  sql/seat_forecast.sql
      ▼
  sf_population              ← persist as a table: the only thing the app needs to load
  sf_forecast_lines / _places / _totals   ← default-settings forecast, for dashboards and Genie
      │
      ▼
  Databricks App             ← loads sf_population once, recomputes on every slider / filter change
```

**Why the app recomputes rather than querying the forecast table.** Filters change each line's
history (METHOD, "Filters"), and the sliders change every figure. The whole model is a few
thousand rows of arithmetic, so computing it in the app is instant. A round trip to a SQL warehouse
on every slider move would be slow. `sf_forecast_*` at default settings is still worth persisting
for reporting.

## Two ways to build the app

**A. Python app (Streamlit, Dash or Gradio).** Load `sf_population` through the SQL connector, then
call the reference model directly:

```python
from seat_forecast import model, population

rows = population.select(pop_rows, filters={"col": college}, labs=include_labs)
by_term = [[r for r in rows if r["t"] == i] for i in range(3)]
planned = model.plan(model.lines(by_term), fill=fill, growth=growth, bump=bump, trend=trend)
totals = model.totals(planned)
```

`sf_population` has the fields `model.lines` reads (`t, col, dep, crs, ttl, typ, mod, cmp, lvl,
ses, enr, cap`), plus `ord`. Sort by `t, ord` before building lines so the tie-breaks match.

**B. Keep the existing page.** `ui_reference/seat-forecast-demo.html` already does all of steps 2
to 6 in the browser from one embedded JSON payload. If Databricks Apps can serve it (for example
from a small Node or Python app), the only new piece is an endpoint returning the payload from
`sf_population`. This is the least rebuilding. The payload's format is the `const V = {...}` line
in the page: `rowFormat`, dictionaries per field, rows, terms, settings.

## Refresh and dates

- Rebuild after each data refresh. Set `terms.data_as_of` to that refresh's date. It drives which
  Fall is in session and the page's "as of" line.
- Once Fall 2026 ends and its data is final, the window stays 2024 to 2026 until Fall 2027 has
  enrollment. When Fall 2027 is in session it becomes the newest Fall, and the page forecasts Fall 2028
  with no change to the code.

## Access

Section-level counts only. No student data. Its audience is department heads and deans. Who can
open the app is for us to agree on. Instructor names, if your source has them, should stay out of
the app's tables.
