# HARP researcher guide

HARP brings respiratory recordings from many published studies into one
consistent format. Every study uses the same tables and column names, and
every signal keeps the sampling rate it was recorded at.

This guide walks through the jobs most researchers want to do, from a first
look at the data to citing what you used. The [README](../README.md) has the
short quick start.

The [study designs](study-designs.md) overview documents paper-level methods, condition protocols and variable dictionaries, and the [errata register](errata.md) records known source quirks, corrections and the releases they affect.

## Before you start

HARP's tables are stored as Parquet files, a compact column-based file format
that Python, R and most data tools can read. You query them with DuckDB, which
runs SQL directly on those files from inside Python or R with no database
server to set up. DuckDB can also query the hosted files on Hugging Face over
the internet, so you can explore HARP without downloading the archive.

Install HARP with `uv` or `pip`.

```sh
git clone https://github.com/brain-body-cognition/harp.git
cd harp
uv sync
```

If you prefer pip, install from the cloned repository with Hugging Face streaming support (add `complete` if you plan to run local-completion adapters).

```sh
python -m pip install ".[remote]"
```

For local-only editions, `python -m pip install .` installs just the reader. R users need the `DBI` and `duckdb` packages.

## 1. How HARP is organised

HARP has two kinds of data.

**Tables** describe what was recorded. Each table is stored as a single Parquet
file covering every study.

| Table | One row per |
|---|---|
| `datasets` | source study, with its version, licence and citation |
| `participants` | person, with age, sex, BMI and other source measures |
| `sessions` | visit or recording session |
| `runs` | continuous recording |
| `channels` | signal within a run, with its unit and sampling rate |
| `events` | task cue, annotation or scored event |
| `trials` | behavioural trial, with response time and accuracy |
| `breaths` | breath cycle extracted from a respiratory signal |
| `sensor_qc` | signal-quality check on a source channel |
| `study_designs` | source study methods, posture, hardware and MRI parameters (optional design table) |
| `condition_designs` | observed `(dataset, condition)` breathing regime and protocol summary (optional design table) |
| `field_definitions` | variable dictionary harvested from BIDS sidecars and codebooks (optional design table) |
| `study_evidence` | field-level provenance assertion linking methods fields to primary sources (optional design table) |
| `sensor_events` | time-resolved channel artefact or signal-fault interval (optional derived table) |
| `resp_events` | detected physiological breathing event across one or more channels (optional derived table) |

**Waveforms** hold the samples themselves, one Parquet file per sampling-rate grid in a run. A belt
recorded at 496 Hz stays at 496 Hz. MRI head-motion traces sit alongside it at
one value per brain volume.

Four keys link everything together. `dataset` names the study, such as
`ds002785` for AOMIC-PIOP1 or `peep` for the PEEP ventilation study.
`participant_id` identifies a person, `session_id` a visit, and `run_id` a
single recording. A breath, event or channel always carries its `run_id`, and
`runs` connects that recording to its participant and study.

The [schema dictionary](schema-dictionary.md) lists every column with its type
and unit.

## 2. Explore without downloading

The quickest way in is a SQL query against the hosted release. DuckDB fetches
only the parts of each file the query needs.

From the command line, run SQL directly against the hosted release.

```sh
uv run python download_data.py --sql \
  "SELECT dataset, count(*) AS runs, sum(duration_s) / 3600 AS hours
   FROM runs GROUP BY dataset ORDER BY dataset"
```

From Python, `Archive.connect_remote` opens the same tables. `archive.db` is
an ordinary DuckDB connection, and `.df()` returns a pandas DataFrame.

```python
from harp import Archive

with Archive.connect_remote("brain-body-cognition/harp-public", revision="v0.6.0") as archive:
    print(archive.db.execute("SELECT * FROM _harp_release").df())
    print(archive.db.execute("SELECT dataset, version, licence FROM datasets").df())
```

`_harp_release` gives the release version and its totals of studies,
recordings, hours and breaths. Keep a copy of that row with your results so
you can report exactly which release you analysed.

From R, point DuckDB at a table's Hugging Face path.

```r
library(DBI)
library(duckdb)

con <- dbConnect(duckdb())
runs <- dbGetQuery(con, "
  SELECT dataset, count(*) AS runs
  FROM 'hf://datasets/brain-body-cognition/harp-public@v0.6.0/data/parquet/runs.parquet'
  GROUP BY dataset ORDER BY dataset")
```

Change `runs.parquet` to any other table name to query it.

## 3. Download one dataset or the whole archive

Download a study when you want to work offline or read many waveforms.

```sh
uv run python download_data.py --dataset ds005418 --out data/harp
```

Repeat `--dataset` to add more studies, or leave it out to download the full
public archive. The downloader checks every file against the release's
SHA-256 checksums and writes a `resp_archive.duckdb` catalogue next to the
data.

Open the local copy with `Archive`.

```python
from harp import Archive

with Archive("data/harp") as archive:
    print(archive.db.execute("SELECT run_id, condition FROM runs WHERE dataset = 'ds005418'").df())
```

Everything in this guide works the same on a local copy and on the hosted
release.

## 4. Read waveforms and MRI motion into pandas

`read_waveform(run_id, channel)` returns a DataFrame with `time` and
`values` columns. The channel's unit, sampling rate and other details are in
`frame.attrs`. You can name the channel by its harmonised name, such as
`respiratory`, by its label in the source files, or look it up by physiological
role with `archive.find_channel(run_id, role)` (`airflow`, `belt`,
`rip_abdomen`, `capnogram`, `ecg`, `ppg` or `motion`).

```python
from harp import Archive

run = "ds002785_sub-0001_task-anticipation_acq-seq_recording-respcardiac"

with Archive.connect_remote("brain-body-cognition/harp-public", revision="v0.6.0") as archive:
    belt_channel = archive.find_channel(run, "belt")
    belt = archive.read_waveform(run, belt_channel)
    motion = archive.read_waveform(run, "framewise_displacement")

print(belt.attrs["fs_hz"], belt.attrs["unit"])      # 496.0 source units
print(motion.attrs["fs_hz"], motion.attrs["unit"])  # 0.5 mm
```

HARP stores every signal at its native sampling rate, and most timing, rate
and trial-locking analyses can query `breaths`, `events` and `trials`
directly without loading waveforms. When you need continuous respiratory
waveforms at a lower working rate (such as 50 Hz for belt phase or envelopes),
pass `fs_hz=` for zero-phase anti-aliased resampling, and cache derived
working grids inside your own analysis workspace
if a script loops over hundreds of high-rate recordings repeatedly.

```python
belt_50hz = archive.read_waveform(run, belt_channel, fs_hz=50)
```

The belt and the motion trace share the run's clock, so their `time` columns
line up directly. MRI runs include `trans_x`, `trans_y`, `trans_z`, `rot_x`,
`rot_y` and `rot_z`, and fMRIPrep runs also include `dvars` and `std_dvars`.

List the signals available in a recording from the `channels` table.

```sql
SELECT standard_name, source_label, fs_hz, unit
FROM channels
WHERE run_id = 'ds005418_sub-001_task-gas';
```

This CO₂ study returns airflow in L/min and inspired CO₂ in percent at 100 Hz,
plus motion traces on the volume grid. The
[belt and motion example](../examples/aomic_motion_belt_check.py) prints
summary tables and aligned sample values for a paired recording end to end.

With [neuroresp](https://github.com/brain-body-cognition/neuroresp) or
[phrenic](https://github.com/brain-body-cognition/phrenic) installed, you can
pass a trace straight from HARP using `archive.to_neuroresp(run_id, channel)`
or `archive.to_phrenic(run_id, channel)`. Each returns the analysis result
alongside channel metadata, including `result_time_offset_s` for converting
backend-relative timestamps back to archive seconds.

## 5. Query breaths, events, trials and extra fields

Each extracted breath has its timing, rate and shape in `breaths`. Join to
`runs` to group by study.

```sql
SELECT r.dataset, b.measurement,
       count(*) AS breaths,
       median(b.inst_rate_bpm) AS median_rate_bpm,
       median(b.vt_l) AS median_tidal_volume_l
FROM breaths b
JOIN runs r USING (run_id)
WHERE b.source_quality_eligible
  AND r.dataset IN ('peep', 'ds002785')
GROUP BY ALL;
```

`peep` records calibrated airflow, so it reports tidal volume in litres. The
AOMIC belt measures chest movement, so `vt_l` is empty there and breath size
appears in `excursion`.

Studies record many measures that are unique to them. HARP keeps these as JSON
text in a `details` column (`phenotype_details` in `participants`).
DuckDB's `->>` operator pulls out a field by name.

```sql
-- When CO2 actually reached the mask after each valve opened
SELECT kind, onset_s, details ->> 'delivery_lag_s' AS delivery_lag_s
FROM events
WHERE run_id = 'ds005418_sub-001_task-gas'
ORDER BY onset_s;

-- Gender-Stroop trials in AOMIC-PIOP1
SELECT trial_type, response_time_s, response_accuracy,
       details ->> 'response_hand' AS response_hand
FROM trials
WHERE dataset = 'ds002785' AND trial_type IN ('congruent', 'incongruent');

-- Smoking history in the PEEP study
SELECT participant_id, age_years, sex, bmi,
       phenotype_details ->> 'History of Smoking (Y/N)' AS smoker
FROM participants
WHERE dataset = 'peep';
```

## 6. Add restricted datasets you already hold

Some important cohorts allow research use but forbid redistribution, so they
are not on Hugging Face. If you have access to one of them, HARP's adapters
convert your copy into the same tables and waveform layout and add it to your
local catalogue.

```sh
uv run python complete_harp.py --plan
```

[Local completion](local-completion.md) lists the supported cohorts, the
folder layout each adapter expects and the command for each.

## 7. Add your own dataset

To bring in a study HARP does not yet support, write an adapter. An adapter
reads the source files and returns HARP's tables and waveforms, after which
the shared tools handle breath extraction, checks and cataloguing. Start from
the adapter template in [local completion](local-completion.md).

## 8. Export to BIDS Physio and cite what you used

`bids_physio.py` writes a recording from a local copy as BIDS
`_physio.tsv.gz` files, each with a JSON sidecar giving the columns,
sampling rate, units and start time.

```sh
uv run python bids_physio.py data/harp ds005418_sub-001_task-gas ./bids --include-breaths
```

`--include-breaths` adds the breath intervals to an events file.

Cite HARP itself, using [CITATION.cff](../CITATION.cff), and every study whose
data you used. `cite` builds a reference list for the studies you name, or for
every study in the connection if you name none.

```python
from harp import Archive, cite

with Archive("data/harp") as archive:
    print(cite(archive.db, "ds002785", "ds005418", "peep", format="apa"))
    print(cite(archive.db, "ds002785", "ds005418", "peep", format="bibtex"))
```

`format="apa"` gives APA 7 references ready to paste into a manuscript, and
`format="bibtex"` gives entries for a `.bib` file. The default returns a
link for each study. [references.bib](../references.bib) holds the full
bibliography, and [CITATIONS.md](../CITATIONS.md) lists each study's licence
alongside the corrections HARP applied to it.
