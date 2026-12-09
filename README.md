# <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/brain-body-cognition/harp/main/docs/assets/logos/harp-lockup-dark.svg"><img src="https://raw.githubusercontent.com/brain-body-cognition/harp/main/docs/assets/logos/harp-lockup-light.svg" height="54" alt="HARP"></picture>

HARP, the Harmonised Archive of Respiratory Physiology, is a common format
and a set of dataset adapters for respiratory recordings. Every study shares
the same tables and column names, and every signal keeps its native sampling
rate. Redistributable studies are hosted ready to use on Hugging Face, and
open adapters harmonise non-redistributable cohorts locally into the identical
format. Each source study keeps its own licence and citation. The MIT licence
in this repository covers HARP code and documentation.

## Hosted public dataset on Hugging Face

The redistributable public archive is hosted on Hugging Face at
**[brain-body-cognition/harp-public](https://huggingface.co/datasets/brain-body-cognition/harp-public)**.
You can inspect tables directly in the Hugging Face Dataset Viewer, stream SQL
queries and individual waveforms over HTTPS without downloading the archive,
pull a single dataset, or download the full version-pinned release.

## Quick start

Install the environment and run a live query against the hosted Hugging Face
dataset with zero bulk download.

```sh
uv sync
uv run python download_data.py --sql "SELECT dataset, count(*) AS runs FROM runs GROUP BY dataset"
```

With pip, clone the repository and install the reader and streaming support with `python -m pip install ".[remote]"` (use `".[remote,complete]"` to run local-completion adapters, or `python -m pip install .` for local reads only).

| I want to | Start with |
|---|---|
| Stream without downloading | `download_data.py --sql "..."`, `download_data.py --db-only` or `Archive.connect_remote` |
| Download one dataset or everything | `download_data.py --dataset ds002785`, or leave out `--dataset` for the full public archive |
| Read waveforms, breaths and trials | `Archive.find_channel(run_id, role)`, `Archive.read_waveform(run_id, channel)` and SQL on `breaths`, `events`, `trials` and `study_designs` |
| Add non-redistributable datasets I hold | `complete_harp.py --plan`, then `complete_harp.py --dataset ... --source-dir ...` |
| Add my own dataset | A short adapter that calls `save_record`, run through `complete_harp.py --adapter` |
| Export to BIDS Physio | `bids_physio.py data/harp RUN_ID ./bids-out --include-breaths` |
| Cite what I used | `cite(archive.db, ..., format="apa")` or `format="bibtex"` |

The [researcher guide](docs/researcher-guide.md) walks through each of these. Consult [study designs](docs/study-designs.md) for paper-level methods, condition protocols and variable dictionaries, and the [errata register](docs/errata.md) for dataset-specific corrections and coverage limits.

## Why Parquet, DuckDB and BIDS Physio

- **Parquet** stores both the relational tables and native-rate waveforms in
  compact, column-oriented files readable from Python, R and Julia. Every
  sensor keeps its original sampling rate and physical units, and each file is
  individually addressable over HTTPS so you can fetch one trace or one column
  without unpacking a multi-gigabyte archive.
- **DuckDB** runs SQL directly on those Parquet files inside Python or R with
  no database server to install. It reads local archives and streams remote
  Hugging Face releases through the same queries, letting you filter cohorts,
  participants, breaths, trials and quality flags before touching raw signals.
- **BIDS Physio** bridges HARP cleanly into standard neuroimaging pipelines.
  `bids_physio.py` exports any regular-grid recording, including multi-rate
  physiological traces, paired `1/TR` Hz MRI motion channels, events and
  optional extracted breaths, to validated BIDS `_physio.tsv.gz`, `.json` and
  `_events.tsv` files (carrying required source notices alongside), and
  provides Python `read_physio()` and `read_events()` helpers for reading BIDS
  physiology files in custom adapters.

## Stream or download

Stream a query, or write a small catalogue file that streams on demand.

```sh
uv run python download_data.py --sql "SELECT * FROM _harp_release"
uv run python download_data.py --db-only --out data/harp-remote
```

Download one study, or the whole public archive, with every file checked
against the release's SHA-256 checksums.

```sh
uv run python download_data.py --dataset ds002785 --out data/harp
uv run python download_data.py --out data/harp
```

## Read waveforms, breaths and trials

```python
from harp import Archive

with Archive.connect_remote("brain-body-cognition/harp-public") as archive:
    run = "ds002785_sub-0001_task-anticipation_acq-seq_recording-respcardiac"
    belt = archive.read_waveform(run, "respiratory")
    print(belt.attrs["fs_hz"], belt.attrs["unit"])
    print(archive.db.execute(
        "SELECT dataset, count(*) AS breaths, median(inst_rate_bpm) AS rate_bpm "
        "FROM breaths b JOIN runs r USING (run_id) "
        "WHERE b.source_quality_eligible GROUP BY r.dataset"
    ).df())
```

Use `Archive("data/harp")` for a local copy. The
[Python](examples/respiratory_summary.py) and [R](examples/respiratory_summary.R)
summaries and the [belt and motion example](examples/aomic_motion_belt_check.py)
run end to end. The [schema dictionary](docs/schema-dictionary.md) describes
every column.

## Add non-redistributable studies locally

If you obtain a supported cohort under its own data use terms, HARP's
adapters build an expanded archive with the same tables, reader and BIDS
Physio export. Your downloaded public edition stays intact.

```sh
uv run python complete_harp.py --plan
uv run python complete_harp.py --base data/harp --out data/harp-expanded \
  --dataset hcp --source-dir /data/hcp_physio
```

To bring in your own recordings, write a short adapter that calls
`save_record` and pass it with `--adapter my_lab.py`.
[Local completion](docs/local-completion.md) lists the supported cohorts and
gives a complete adapter example.

## Cite HARP and the studies you used

Cite HARP with [CITATION.cff](CITATION.cff) and every source study whose data
you analysed.

```python
from harp import Archive, cite

with Archive("data/harp") as archive:
    print(cite(archive.db, "ds002785", "peep", format="apa"))
    print(cite(archive.db, "ds002785", "peep", format="bibtex"))
```

[CITATIONS.md](CITATIONS.md) and [references.bib](references.bib) hold the
full source list. [Rights and archive scope](docs/rights.md) explains each
study's licence and why some cohorts are added locally.

## Companion tools (`brain-body-cognition`)

- **[neuroresp](https://github.com/brain-body-cognition/neuroresp)**: Open-source
  Python toolkit for recovering, cleaning and modelling human breathing across
  fMRI, belts, airflow, ECG and MEG. Used for HARP's breath extraction, with
  direct handoff via `archive.to_neuroresp(run_id, channel)`.
- **[phrenic](https://github.com/brain-body-cognition/phrenic)**: Mechanistic
  lung, chest-wall and multi-sensor modelling of human breathing in Python,
  with direct handoff via `archive.to_phrenic(run_id, channel)`.
