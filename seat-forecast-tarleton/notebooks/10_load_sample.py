# Databricks notebook source
# MAGIC %md
# MAGIC # 10 · Load the sample data as `terms` and `sections`
# MAGIC Loads `sample_data/*.csv` (invented: Example State University) into the contract shape of
# MAGIC docs/DATA_CONTRACT.md. **Codes stay strings**: `course_number`, `section`, `crn` (`001` is not `1`).
# MAGIC For live data, replace this task with views over the registrar tables, same names and columns.

# COMMAND ----------
dbutils.widgets.text("catalog", "main")
dbutils.widgets.text("schema", "seat_forecast")
catalog, schema = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}`")
spark.sql(f"USE CATALOG `{catalog}`"); spark.sql(f"USE SCHEMA `{schema}`")

# COMMAND ----------
import os, pandas as pd
root = os.path.dirname(os.path.dirname(dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()))
data = f"/Workspace{root}/sample_data"

terms = pd.read_csv(f"{data}/terms.csv", dtype=str, keep_default_na=False)
sections = pd.read_csv(f"{data}/sections.csv", dtype=str, keep_default_na=False)

# Instructor names never come into the app's tables (CLAUDE.md, "Data and privacy").
sections = sections.drop(columns=["instructor"])

spark.createDataFrame(terms).createOrReplaceTempView("terms_raw")
spark.createDataFrame(sections).createOrReplaceTempView("sections_raw")

# COMMAND ----------
spark.sql("""
CREATE OR REPLACE TABLE terms AS
SELECT term, season, CAST(year AS INT) AS year,
       CAST(term_start AS DATE) AS term_start, CAST(term_end AS DATE) AS term_end,
       CAST(data_as_of AS DATE) AS data_as_of
FROM terms_raw""")

INTS = ["max_enrolment", "enrolled", "cross_list_max_enrolment", "room_capacity", "available_seats",
        "start_min", "end_min"]
DATES = ["start_date", "end_date"]
cols = []
for c in sections.columns:
    if c in INTS:
        cols.append(f"CAST(NULLIF({c}, '') AS INT) AS {c}")
    elif c in DATES:
        cols.append(f"CAST(NULLIF({c}, '') AS DATE) AS {c}")
    else:
        cols.append(f"NULLIF({c}, '') AS {c}")  # strings, including the codes
spark.sql(f"CREATE OR REPLACE TABLE sections AS SELECT {', '.join(cols)} FROM sections_raw")

# Mark these tables as the sample set: the app shows a "Sample data" notice while they feed it.
for t in ("terms", "sections"):
    spark.sql(f"ALTER TABLE {t} SET TBLPROPERTIES ('seat_forecast.data_source' = 'sample')")

print(spark.table("terms").count(), "terms;", spark.table("sections").count(), "sections")
display(spark.sql("DESCRIBE sections").filter("col_name in ('course_number','section','crn','max_enrolment','start_date')"))
