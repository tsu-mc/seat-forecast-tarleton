# Databricks notebook source
# MAGIC %md
# MAGIC # 25 · Let the app read the forecast tables
# MAGIC The app signs in to the warehouse as its own service principal. This gives that principal
# MAGIC `USE CATALOG` on the catalog and `USE SCHEMA` + `SELECT` on the forecast schema, nothing else.
# MAGIC The person or principal running the job needs the right to grant these (owner or MANAGE).

# COMMAND ----------
dbutils.widgets.text("catalog", "main")
dbutils.widgets.text("schema", "seat_forecast")
dbutils.widgets.text("app_name", "seat-forecast")
catalog, schema, app_name = (dbutils.widgets.get(k) for k in ("catalog", "schema", "app_name"))

from databricks.sdk import WorkspaceClient
sp = WorkspaceClient().apps.get(app_name).service_principal_client_id
print(f"app {app_name} runs as service principal {sp}")

# COMMAND ----------
try:
    spark.sql(f"GRANT USE CATALOG ON CATALOG `{catalog}` TO `{sp}`")
    print(f"granted USE CATALOG on {catalog}")
except Exception as e:  # already covered by a broader grant, or no right to grant on the catalog
    print(f"NOTE: could not grant USE CATALOG on {catalog} ({str(e).splitlines()[0]}). "
          f"If the app shows a permissions error, ask a catalog owner to run: "
          f"GRANT USE CATALOG ON CATALOG `{catalog}` TO `{sp}`")
spark.sql(f"GRANT USE SCHEMA, SELECT ON SCHEMA `{catalog}`.`{schema}` TO `{sp}`")
print(f"granted USE SCHEMA, SELECT on {catalog}.{schema}")
