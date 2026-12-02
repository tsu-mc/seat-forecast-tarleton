# Deploying the Seat Forecast to your Databricks workspace

The repository is a Declarative Automation Bundle (DAB, formerly Databricks Asset Bundle). One deploy
creates two things:

| Resource | What it does |
|---|---|
| Job **Seat Forecast refresh** | `10_load_sample` loads the two input tables, then `20_build_forecast` runs `sql/seat_forecast.sql` and saves the results, `25_grant_app` lets the app read them, and `30_validate` runs 27 parity checks against `expected/` |
| App **seat-forecast** | The Seat Forecast page. It loads `sf_population` once (cached 15 minutes) and does all the calculations in the browser, so sliders and filters respond instantly |

Out of the box it runs on the **invented sample data** in `sample_data/`, and the page says so with
a "Sample data" notice. That first run proves the build in your workspace: it should produce
**21,514 seats to offer over 99 lines** and pass **27 of 27** checks. Then point it at your
registrar data (step 6) and the notice goes away.

## 1. Prerequisites

- A Databricks workspace with **Unity Catalog** and **Databricks Apps** enabled.
- **Serverless compute** for jobs and notebooks (the job uses it by default).
- A **SQL warehouse** (serverless recommended). You need its ID: SQL Warehouses → your warehouse →
  Overview, or `databricks warehouses list`.
- A catalog you can create a schema in (`USE CATALOG` + `CREATE SCHEMA`), and the right to grant on
  that schema. The job creates the schema if it is missing.
- A recent **Databricks CLI** (tested with v1.18; `databricks --version`), signed in to the workspace:
  `databricks auth login --host https://<your-workspace-url> --profile seat-forecast`

## 2. Configure

Set the workspace host in `databricks.yml` under `targets.dev.workspace.host`, or pass
`-p seat-forecast` (your CLI profile) to every command. Then choose values for these variables:

| Variable | Default | Set to |
|---|---|---|
| `warehouse_id` | `ec99fe1d23698f3e` | your SQL warehouse ID |
| `catalog` | `aiml` | the catalog for the forecast tables |
| `schema` | `seat_forecast` | the schema for the forecast tables |
| `app_users_group` | `users` (everyone in the workspace) | the group of department heads and deans |
| `app_name` | `seat-forecast` | must be unique in the workspace |
| `institution`, `short_name`, `masthead` | Tarleton State University, Tarleton, Tarleton State University | names shown on the page (`masthead` is the line above the title, e.g. add ", Office of the Provost") |
| `timezone` | `America/Chicago` | used for the "page refreshed" stamp and the schedule |

Pass them on the command line (`--var warehouse_id=ec99fe1d23698f3e`) or keep them in a
`variable-overrides` file. See the Databricks documentation on bundle variables.

## 3. Deploy

```bash
databricks bundle validate -t dev --var warehouse_id=ec99fe1d23698f3e --var catalog=aiml
databricks bundle deploy   -t dev --var warehouse_id=ec99fe1d23698f3e --var catalog=aiml
```

`-t dev` is development mode: resources get a `[dev <your name>]` prefix and schedules stay
paused. Use `-t prod` for the real deployment (step 7).

## 4. Build the tables, then start the app

```bash
databricks bundle run -t dev --var warehouse_id=<id> --var catalog=<catalog> seat_forecast_refresh
databricks bundle run -t dev --var warehouse_id=<id> --var catalog=<catalog> seat_forecast
```

The first command takes about 5 minutes on serverless. The second deploys the app code and starts
it (2–5 minutes the first time). Run the job first: the app reads the job's tables.

## 5. Check it

- **The job**: the `validate` task prints `27/27 passed`. Results are also in the table
  `<catalog>.<schema>.validation_results`.
- **The app**: open it from **Compute → Apps**, or from the URL printed by `bundle run`. The headline
  should read: "Tarleton filled **17,678** seats in Fall 2026. For Fall 2027, offer about
  **21,514** total seats." The "Sample data" notice is shown.
- **Optional, on a laptop with Node 18 or later**: `node reference_js/run_check.js` runs the production
  page's JavaScript on the answer key and should print 4 `ok` lines.

## 6. Connect your registrar data

1. Write two views named `terms` and `sections` over your source tables, with exactly the columns
   and types in [DATA_CONTRACT.md](DATA_CONTRACT.md). Watch the codes: `course_number`, `section`
   and `crn` must be **strings**. Report any value spelled differently from the contract (section
   types, modalities, college names) to the forecast's owner rather than guessing.
2. Create the views in the forecast schema, and drop the job's `load_sample` task (or replace
   `notebooks/10_load_sample.py` with a notebook that creates the views).
3. Leave out instructor names and anything student-level. The forecast needs section-level counts only.
4. Set `terms.data_as_of` to the date of each refresh. It decides which Fall is in session.

Once the job runs over views, `sf_build_log.data_source` becomes `live` and the page drops the
sample notice.

**About the checks on live data.** `30_validate` compares against the sample answer key, so on
live data it will report failures by design. Keep a second copy of the job pointed at a separate
schema (for example `seat_forecast_sample`) with the sample loader, so a code change that moves a
figure still fails loudly. Then compare your first live totals with the current production page
for the same day's data.

## 7. Production

In `databricks.yml`, fill in `targets.prod` (host, a shared `root_path`, and `run_as` a service
principal), then:

```bash
databricks bundle deploy -t prod --var warehouse_id=<id> --var catalog=<catalog> --var app_users_group=<group>
databricks bundle run    -t prod ... seat_forecast_refresh
databricks bundle run    -t prod ... seat_forecast
```

Unpause the job's schedule (daily at 5:00 by default) to match how often your data refreshes.

## Costs

The app is always running while started: on the default **Medium** size, about 12 DBU a day.
The job and the warehouse queries are small (a few thousand rows). Stop the app between planning
cycles with `databricks apps stop <app_name>`, and start it again with `databricks apps start <app_name>`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| App shows an error mentioning `PERMISSION_DENIED` or `USE CATALOG` | Have a catalog owner run the `GRANT USE CATALOG` statement that `25_grant_app` prints, then refresh |
| App shows an error that `sf_population` is not found | Run the job first (step 4) |
| App shows old figures after a job run | Wait up to 15 minutes, or restart the app |
| `validate` cannot install `pytest` | Your workspace blocks PyPI. Add `pytest` to the workspace's base environment, or skip the task |
| Totals are off by a few seats | See [VALIDATION.md](VALIDATION.md), "Things that commonly cause a mismatch" (rounding, decimals, codes read as numbers) |

## Removing it

`databricks bundle destroy -t dev` removes the job and the app. It does not drop the tables. Drop the schema
yourself if you want them gone.

## Changes from the hand-off package

- **`sql/seat_forecast.sql`**: the trend weights are now `CAST(... AS DOUBLE)`. On its first
  Databricks run the original gave 21,506 instead of 21,514, because Spark treats a bare `1.0` as a
  DECIMAL, and its decimal division keeps 6 decimal places. The method is unchanged.
- **The page**: Tarleton branding instead of "Example State University", purple instead of
  blue (WCAG 2.1 AA contrast kept in both themes), and the sample notice appears only on sample data.
  The arithmetic is the production page's own code, unchanged.
