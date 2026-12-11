<picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/brain-body-cognition/harp/main/docs/assets/logos/harp-lockup-dark.svg"><img src="https://raw.githubusercontent.com/brain-body-cognition/harp/main/docs/assets/logos/harp-lockup-light.svg" width="220" alt="HARP"></picture>

Respiration is measured in cognitive experiments, neuroimaging, sleep research, respiratory medicine and intensive care. These studies use different instruments, recording protocols and data formats. HARP (Harmonised Archive of Respiratory Physiology) brings this evidence together to enable research across studies, rather than requiring researchers to reconstruct each dataset separately.

HARP links continuous physiological signals and extracted breath cycles to participants, recordings and experimental conditions, while retaining native sampling rates and measurement definitions. Researchers can investigate how breathing responds to cognitive demand, how respiratory patterns differ between people and physiological states, and how measures compare across instruments. The archive is extensible: public data are available through Hugging Face, and source adapters allow further studies to be harmonised from their original files.

HARP uses [HaRD (Harmonised Research Data)](https://github.com/brain-body-cognition/hard) for the common study, participant, measurement and source information, with specialist tables and tools for physiological signals. Each original dataset retains its citation and licence.

The publicly downloadable collection contains:

<!-- harp-release-statistics:start -->
**26 datasets · over 5,000 recordings · 3,300 hours of physiology · 3.4 million detected breath cycles.**
<!-- harp-release-statistics:end -->

## Hosted public dataset on Hugging Face

The redistributable public archive is hosted on Hugging Face at
**[brain-body-cognition/harp-public](https://huggingface.co/datasets/brain-body-cognition/harp-public)**.
Inspect the tables in the Hugging Face Dataset Viewer, query them remotely from DuckDB, retrieve selected recordings or download a complete local copy of the matching data release.

## Quick start

Install the environment and query the hosted Hugging Face dataset. Use the dataset revision associated with the HARP software release.

```sh
python -m pip install \
  https://github.com/brain-body-cognition/hard/releases/download/v0.3.0/harmonised_research_data-0.3.0-py3-none-any.whl \
  https://github.com/brain-body-cognition/harp/releases/download/v0.7.0/harp_resp-0.7.0-py3-none-any.whl
harp-download --sql "SELECT dataset_id, count(*) AS runs FROM runs GROUP BY dataset_id"
```

To develop locally, clone this repository and install with `python -m pip install .` after installing HaRD. Add the `complete` extra for local-completion adapters.

| I want to | Start with |
|---|---|
| Stream without downloading | `harp-download --sql "..."`, `harp-download --db-only` or `Archive.connect_remote` |
| Download one dataset or everything | `harp-download --dataset ds002785`, or leave out `--dataset` for the full public archive |
| Read waveforms, breaths and trials | `Archive.find_channel(run_id, role)`, `Archive.read_waveform(run_id, channel)` and SQL on `breaths`, `events`, `trials` and `conditions` |
| Add non-redistributable datasets I hold | `harp-ingest --plan`, then `harp-ingest --dataset ... --source-dir ...` |
| Add my own dataset | A short adapter that calls `save_record`, run through `harp-ingest --adapter` |
| Export a locally available waveform to BIDS Physio | `bids_physio.py data/harp RUN_ID ./bids-out --include-breaths` |
| Cite what I used | `hard_data.cite(archive.db, ..., format="apa")` or `format="bibtex"` |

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
harp-download --sql "SELECT * FROM releases"
harp-download --db-only --output data/harp-remote
```

For relational queries without the HARP signal reader, use HaRD directly:

```python
from hard_data import connect_remote
from download_data import DEFAULT_CONFIG, load_distribution

repo_id, revision = load_distribution(DEFAULT_CONFIG, None, None)
with connect_remote(repo_id, revision) as db:
    print(db.execute("SELECT dataset_id, count(*) FROM runs GROUP BY dataset_id").df())
```

Download the waveforms from a selected study or obtain a complete local copy, with each downloaded file checked against the release manifest.

```sh
harp-download --dataset ds002785 --output data/harp-ds002785
harp-download --output data/harp
```

The complete relational catalogue is included in either download. For programmatic access, `hard_data.download_release(repo_id, revision, destination, datasets=["ds002785"], select_assets=select_harp_assets)` uses the HARP waveform selector from `download_data`.

## Read waveforms, breaths and trials

```python
from harp import Archive
from download_data import DEFAULT_CONFIG, load_distribution

repo_id, revision = load_distribution(DEFAULT_CONFIG, None, None)
with Archive.connect_remote(repo_id, revision=revision) as archive:
    run = "ds003974_sub-02_task-rest_acq-singleband"
    belt = archive.read_waveform(run, "respiration")
    print(belt.attrs["fs_hz"], belt.attrs["unit"])
    print(archive.db.execute(
        "SELECT dataset_id, count(*) AS breaths, median(inst_rate_bpm) AS rate_bpm "
        "FROM breaths b JOIN runs r USING (run_id) "
        "WHERE b.qc_pass GROUP BY r.dataset_id"
    ).df())
```

This uses the same pinned data revision as `harp-download`. Use `Archive("data/harp")` for a local copy. The [researcher guide](docs/researcher-guide.md) and [R example](examples/respiratory_summary.R) show how to compare experimental conditions and work with native signals. [Field provenance](docs/field-provenance.md) describes the measurements and their sources.

## Add non-redistributable studies locally

If you obtain a supported cohort under its own data use terms, HARP's adapters build a separate archive with the same tables, reader and BIDS Physio export. Your downloaded public edition stays intact.

```sh
harp-ingest --plan
harp-ingest --standalone --output data/harp-local \
  --dataset hcp --source-dir /data/hcp_physio
```

Researchers can also harmonise their own recordings and privately held study data using the adapter toolkit, keeping the resulting HaRD dataset locally. Write an adapter and pass it with `--adapter my_lab.py`. [Local completion](docs/local-completion.md) lists the supported cohorts and gives a complete adapter example.

## Compare experimental conditions

For a worked example, the [researcher guide](docs/researcher-guide.md#3-compare-rest-and-working-memory-within-people) compares breathing during rest and working memory within the same participants. The [measurement guide](docs/volume-measurement-correction.md) explains the distinction between relative sensor amplitude and physical respiratory volume.

## Cite HARP and the studies you used

Cite HARP with [CITATION.cff](CITATION.cff) and every source study whose data
you analysed. Install [Pandoc](https://pandoc.org/) for formatted APA or BibTeX references.

```python
from harp import Archive
from hard_data import cite

with Archive("data/harp") as archive:
    print(cite(archive.db, "ds002785", "peep", format="apa"))
    print(cite(archive.db, "ds002785", "peep", format="bibtex"))
```

HaRD reads citations directly from the archive’s linked bibliographic metadata. [CITATIONS.md](CITATIONS.md) and [references.bib](references.bib) list the original source references. [Rights and archive scope](docs/rights.md) explains each
study's licence and why some cohorts are added locally. HARP's code and documentation are [MIT licensed](LICENSE).

## Companion projects

| Project | Purpose |
| --- | --- |
| <a href="https://github.com/brain-body-cognition/hard"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/brain-body-cognition/hard/main/docs/assets/logos/hard-lockup-dark.svg"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/brain-body-cognition/hard/main/docs/assets/logos/hard-lockup-light.svg"><img src="https://raw.githubusercontent.com/brain-body-cognition/hard/main/docs/assets/logos/hard-lockup-light.svg" width="116" alt="HaRD"></picture></a> | Shared specification and Python tools for research data, study designs and statistical results. |
| <a href="https://github.com/brain-body-cognition/hera"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/brain-body-cognition/hera/main/docs/assets/logos/hera-lockup-dark.svg"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/brain-body-cognition/hera/main/docs/assets/logos/hera-lockup-light.svg"><img src="https://raw.githubusercontent.com/brain-body-cognition/hera/main/docs/assets/logos/hera-lockup-light.svg" width="116" alt="HERA"></picture></a> | Harmonised reading research, linking readers, words, text, fixations and experimental outcomes across languages. |
| <a href="https://github.com/brain-body-cognition/GenMA"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/brain-body-cognition/GenMA/main/docs/assets/logos/genma-lockup-dark.svg"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/brain-body-cognition/GenMA/main/docs/assets/logos/genma-lockup-light.svg"><img src="https://raw.githubusercontent.com/brain-body-cognition/GenMA/main/docs/assets/logos/genma-lockup-light.svg" width="116" alt="GenMA"></picture></a> | Generative meta-analysis of compatible experimental results, using HaRD as an input and output format. |

## Physiological tools

- **[neuroresp](https://github.com/brain-body-cognition/neuroresp)**: Open-source
  Python toolkit for recovering, cleaning and modelling human breathing across
  fMRI, belts, airflow, ECG and MEG. Used for HARP's breath extraction, with
  direct handoff via `archive.to_neuroresp(run_id, channel)`.
- **[phrenic](https://github.com/brain-body-cognition/phrenic)**: Mechanistic
  lung, chest-wall and multi-sensor modelling of human breathing in Python,
  with direct handoff via `archive.to_phrenic(run_id, channel)`.
