#!/usr/bin/env Rscript

# Query the corrected canonical HARP edition, not the historical v0.6 format.
# Set HARP_EDITION to a downloaded or built edition directory.
suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
})

edition <- Sys.getenv("HARP_EDITION", "data/harp-corrected")
connection <- dbConnect(duckdb(), dbdir = ":memory:")

mount <- function(table, folder) {
  path <- file.path(edition, folder, paste0(table, ".parquet"))
  sql <- paste0(
    "CREATE VIEW ", dbQuoteIdentifier(connection, table),
    " AS SELECT * FROM read_parquet(", dbQuoteString(connection, path), ")"
  )
  dbExecute(connection, sql)
}
for (table in c("conditions", "participant_record_keys", "releases")) {
  mount(table, "tables")
}
for (table in c("runs", "breaths", "channels")) {
  mount(table, "native")
}

print(dbGetQuery(connection, "SELECT * FROM releases"))

coverage <- dbGetQuery(connection, "
  SELECT dataset_id, count(*) AS recordings,
         count(DISTINCT participant_record_id) AS source_participant_records,
         round(sum(duration_s) / 3600, 2) AS recorded_hours
  FROM runs GROUP BY dataset_id ORDER BY dataset_id
")
print(coverage, row.names = FALSE)

paired <- dbGetQuery(connection, "
  WITH run_rate AS (
    SELECT k.source_record AS person, c.condition_label AS condition,
           avg(b.inst_rate_bpm) AS rate
    FROM breaths b JOIN runs r USING (run_id)
    JOIN conditions c USING (condition_id)
    JOIN participant_record_keys k USING (participant_record_id)
    WHERE r.dataset_id = 'ds002785'
      AND c.condition_label IN ('restingstate','workingmemory')
      AND b.qc_pass
    GROUP BY r.run_id, k.source_record, c.condition_label
  ), person_rate AS (
    SELECT person, condition, avg(rate) AS rate
    FROM run_rate GROUP BY person, condition
  )
  SELECT a.person, b.rate-a.rate AS difference_bpm
  FROM person_rate a JOIN person_rate b USING (person)
  WHERE a.condition='restingstate' AND b.condition='workingmemory'
  ORDER BY a.person
")
print(data.frame(
  matched_people = nrow(paired),
  mean_difference_bpm = mean(paired$difference_bpm)
), row.names = FALSE)

# Cycle counts and physical measurement eligibility concern breath rows,
# not independent people and not proof of physiologically accurate volume.
volume <- dbGetQuery(connection, "
  SELECT r.dataset_id, c.measurement, c.unit, count(*) AS cycles,
         count(b.vt_l) AS volume_values,
         count(b.vt_l) FILTER (WHERE b.qc_pass) AS qc_passing_volume_values,
         count(b.integrated_signal_proxy) AS relative_integrals
  FROM breaths b
  JOIN runs r USING (run_id)
  JOIN channels c ON c.run_id=b.run_id AND c.channel=b.source_channel
  GROUP BY r.dataset_id, c.measurement, c.unit
  ORDER BY r.dataset_id, c.measurement
")
print(volume, row.names = FALSE)

dbDisconnect(connection, shutdown = TRUE)
