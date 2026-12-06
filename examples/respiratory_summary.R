#!/usr/bin/env Rscript

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
})

local_database <- Sys.getenv(
  "HARP_DUCKDB",
  "data/harp/resp_archive.duckdb"
)
remote_database <- Sys.getenv("HARP_REMOTE_DUCKDB_URL", "")

if (nzchar(remote_database)) {
  connection <- dbConnect(duckdb(), dbdir = ":memory:")
  dbExecute(connection, "LOAD httpfs")
  token <- Sys.getenv("HF_TOKEN", "")
  if (!nzchar(token)) {
    token_file <- path.expand("~/.cache/huggingface/token")
    if (file.exists(token_file)) {
      token <- trimws(readLines(token_file, n = 1, warn = FALSE))
    }
  }
  if (nzchar(token)) {
    dbExecute(
      connection,
      "CREATE SECRET harp_hf_http (TYPE http, BEARER_TOKEN ?)",
      params = list(token)
    )
  }
  remote_sql <- gsub("'", "''", remote_database, fixed = TRUE)
  dbExecute(
    connection,
    sprintf("ATTACH '%s' AS harp (READ_ONLY)", remote_sql)
  )
  edition_root <- dirname(remote_database)
  schema <- "harp."
} else {
  connection <- dbConnect(duckdb(), dbdir = local_database, read_only = TRUE)
  edition_root <- dirname(normalizePath(local_database))
  schema <- ""
}

# The catalogue views locate their Parquet files relative to this root.
dbExecute(
  connection,
  "SET VARIABLE resp_archive_root = ?",
  params = list(edition_root)
)

coverage <- dbGetQuery(
  connection,
  paste0(
    "SELECT d.dataset, d.version, count(r.run_id) AS runs, ",
    "count(DISTINCT r.participant_id) AS linked_people, ",
    "round(sum(r.duration_s) / 3600, 2) AS recorded_hours ",
    "FROM ", schema, "datasets d LEFT JOIN ", schema,
    "runs r USING (dataset) GROUP BY d.dataset, d.version ",
    "ORDER BY d.dataset"
  )
)
print(coverage, row.names = FALSE)

bmi <- dbGetQuery(
  connection,
  paste0(
    "SELECT dataset, count(*) AS participant_rows, ",
    "count(bmi) AS typed_bmi_n, round(avg(bmi), 1) AS mean_bmi_kg_m2 ",
    "FROM ", schema, "participants GROUP BY dataset ORDER BY dataset"
  )
)
print(bmi, row.names = FALSE)

breaths <- dbGetQuery(
  connection,
  paste0(
    "SELECT r.dataset, b.measurement, count(*) AS eligible_breaths, ",
    "round(avg(b.inst_rate_bpm), 1) AS mean_rate_bpm, ",
    "round(median(b.inst_rate_bpm), 1) AS median_rate_bpm, ",
    "round(avg(b.vt_l), 3) AS mean_tidal_volume_l ",
    "FROM ", schema, "breaths b JOIN ", schema, "runs r USING (run_id) ",
    "WHERE b.source_quality_eligible ",
    "GROUP BY r.dataset, b.measurement ORDER BY r.dataset, b.measurement"
  )
)
print(breaths, row.names = FALSE)

citations <- dbGetQuery(
  connection,
  paste0("SELECT dataset, citation FROM ", schema, "datasets ORDER BY dataset")
)
print(citations, row.names = FALSE)

dbDisconnect(connection, shutdown = TRUE)
