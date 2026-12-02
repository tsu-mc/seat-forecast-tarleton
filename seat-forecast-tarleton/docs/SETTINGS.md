# Settings

`config/forecast_settings.json` holds the production page's settings. The Python reads this file.
The SQL repeats the user-adjustable ones in `sf_settings` and writes the fixed lists (types,
colleges, online modalities) into the views.

## Adjustable by the user on the page

| Setting | Default | Range on the page | What it does |
|---|---|---|---|
| `defaultFill` | 0.85 | `minFill` 0.60 to `maxFill` 1.00, steps of 1% | Fill target. Seats to offer = expected ÷ fill. |
| `defaultGrowth` | 0 | 0 to `maxGrowth` 0.10, steps of 1% | Growth added on top of every course's trend. |
| `defaultBump` | 0.10 | 0 to 0.20 | "Raise section size": section size used for sections needed. |
| `defaultTrend` | `recent` | `recent` / `equal` | Trend weights 1,2,3 ("Recent Falls weighted more") or 1,1,1 ("All Falls weighted equally"). |
| `labsByDefault` | true | on / off | "Include lab sections". Off hides `LAB` lines, never `LLB`. |
| (filters) | all | College, Department, Campus, Modality, Level | Exact match. Each list shows only values that exist under the other filters, so a combination can never be empty. |
| (places) | on | on / off | "Show each campus and online". Display only: the figures do not change. |

## Fixed (change only together with us)

| Setting | Value | What it does |
|---|---|---|
| `season` | `Fall` | Which season is forecast. |
| `years` | 3 | How many Falls of history. The SQL is written for 3. |
| `maxSwing` | 0.25 | Trend held within ±25% of the latest Fall. |
| `organisedInstructionTypes` | LEC, SEM, LAB, LLB, PRA | Section types counted at all. |
| `excludeTypes` | PRA | Then left out (practicums). |
| `excludeColleges` | Not stated, Graduate Studies | Left out. |

The bump default (10%) is set in the page's code, not in the production config. It is included
here so all defaults sit in one place.
