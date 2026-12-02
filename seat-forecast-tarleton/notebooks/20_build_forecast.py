# Databricks notebook source
# MAGIC %md
# MAGIC # 20 · Build the forecast tables
# MAGIC Runs `sql/seat_forecast.sql` (unchanged) over `terms` and `sections`, then persists:
# MAGIC
# MAGIC | Table | What |
# MAGIC |---|---|
# MAGIC | `sf_population` | the counted sections — **the only thing the app loads** |
# MAGIC | `sf_terms_used` | the three Falls in the window, with role and data date |
# MAGIC | `sf_forecast_lines` / `_places` / `_totals` | default-settings forecast, for reporting and Genie |
# MAGIC | `sf_build_log` | one row per build |

# COMMAND ----------
dbutils.widgets.text("catalog", "main")
dbutils.widgets.text("schema", "seat_forecast")
catalog, schema = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
spark.sql(f"USE CATALOG `{catalog}`"); spark.sql(f"USE SCHEMA `{schema}`")

# COMMAND ----------
import os
root = os.path.dirname(os.path.dirname(dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()))
SQL_FILE = f"/Workspace{root}/sql/seat_forecast.sql"

def statements(text):
    body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("--"))
    return [s.strip() for s in body.split(";") if s.strip()]

stmts = statements(open(SQL_FILE).read())
for s in stmts:
    spark.sql(s)
print(f"ran {len(stmts)} statements from sql/seat_forecast.sql")

# COMMAND ----------
spark.sql(f"""CREATE OR REPLACE TABLE `{catalog}`.`{schema}`.sf_population
  COMMENT 'Fall Seat Forecast population (METHOD step 1): counted sections, section-level counts only'
  AS SELECT * FROM sf_population""")
spark.sql("""CREATE OR REPLACE TABLE sf_terms_used AS
  SELECT w.t, w.term, t.season, w.year, w.role, t.data_as_of
  FROM sf_term_window w JOIN terms t ON t.term = w.term""")
for v in ["sf_forecast_lines", "sf_forecast_places", "sf_forecast_totals"]:
    spark.sql(f"CREATE OR REPLACE TABLE `{catalog}`.`{schema}`.{v} COMMENT 'Default settings: 85% fill, 0% growth, +10% section size, recent trend, labs on' AS SELECT * FROM {v}")

# 'sample' if notebooks/10_load_sample.py loaded the tables; anything else (views over live data) is 'live'.
props = {r.key: r.value for r in spark.sql("SHOW TBLPROPERTIES sections").collect()}
data_source = props.get("seat_forecast.data_source", "live")

spark.sql("CREATE TABLE IF NOT EXISTS sf_build_log (built_at TIMESTAMP, population_rows BIGINT, seats_to_offer BIGINT, lines BIGINT, data_source STRING)")
if "data_source" not in spark.table("sf_build_log").columns:
    spark.sql("ALTER TABLE sf_build_log ADD COLUMNS (data_source STRING)")
spark.sql(f"""INSERT INTO sf_build_log (built_at, population_rows, seats_to_offer, lines, data_source)
  SELECT current_timestamp(), (SELECT COUNT(*) FROM sf_population), seats_to_offer, lines, '{data_source}' FROM sf_forecast_totals""")
print("data source:", data_source)
display(spark.table("sf_forecast_totals"))
display(spark.table("sf_terms_used"))
