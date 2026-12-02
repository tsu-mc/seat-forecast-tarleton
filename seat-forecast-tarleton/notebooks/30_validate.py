# Databricks notebook source
# MAGIC %md
# MAGIC # 30 · Parity checks against the answer key (`expected/`)
# MAGIC Fails the job loudly if any figure moves. Runs:
# MAGIC * `tests_databricks/test_sql_spark.py`: `sql/seat_forecast.sql` **in Databricks** vs expected (population, every line and place, totals, other settings)
# MAGIC * `tests_databricks/test_reference_on_tables.py`: the Python reference fed from the Databricks tables, all 4 scenarios line by line; and the persisted `sf_population` the app loads
# MAGIC * `python/tests/test_parity.py`: the Python reference on the sample files (as shipped)
# MAGIC
# MAGIC Only meaningful while `terms`/`sections` hold the sample data. Results go to `validation_results`.

# COMMAND ----------
# pytest is preinstalled on most runtimes; install it only if missing (needs access to PyPI).
import importlib.util, subprocess, sys
if importlib.util.find_spec("pytest") is None:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "pytest"])

# COMMAND ----------
dbutils.widgets.text("catalog", "main")
dbutils.widgets.text("schema", "seat_forecast")
catalog, schema = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
spark.sql(f"USE CATALOG `{catalog}`"); spark.sql(f"USE SCHEMA `{schema}`")
spark.sql(f"CREATE OR REPLACE TEMPORARY VIEW sf_population_table_check AS SELECT * FROM `{catalog}`.`{schema}`.sf_population")

# COMMAND ----------
import os, sys, json, pytest, datetime as dt
root = "/Workspace" + os.path.dirname(os.path.dirname(dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()))
sys.path.insert(0, f"{root}/python")
sys.dont_write_bytecode = True

class Collect:
    def __init__(self): self.rows = []
    def pytest_runtest_logreport(self, report):
        if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
            self.rows.append((report.nodeid, report.outcome, (str(report.longrepr)[-2000:] if report.failed else "")))

c = Collect()
code = pytest.main(["-q", "-p", "no:cacheprovider", f"{root}/tests_databricks", f"{root}/python/tests/test_parity.py"], plugins=[c])
now = dt.datetime.now(dt.timezone.utc)
df = spark.createDataFrame([(now, n, o, d) for n, o, d in c.rows], "run_at timestamp, test string, outcome string, detail string")
df.write.mode("append").saveAsTable("validation_results")
display(df)
passed = sum(1 for r in c.rows if r[1] == "passed")
print(f"{passed}/{len(c.rows)} passed")
if code != 0:
    raise Exception(f"Parity checks FAILED ({len(c.rows) - passed} of {len(c.rows)}): figures no longer match expected/")
