# Add non-redistributable datasets locally

Several important respiratory cohorts allow research use but forbid
redistribution. HARP therefore ships adapters for them. If you obtain a cohort
yourself, under its data use agreement or your institution's access, an
adapter converts your copy into the same tables, waveform layout and BIDS
Physio export as the public archive. The result is a separate expanded archive
that you open with the same reader. Your downloaded public edition stays
exactly as it was.

## See what is supported

```sh
uv run python complete_harp.py --plan
```

For every cohort the plan prints its upstream source, the access terms you
need to meet and the folder layout the adapter expects. Download the original
files from the upstream source into one folder per cohort, keeping the
layout shown.

| Name | Cohort | Access |
|---|---|---|
| `hcp` | HCP Young Adult physiology logs | HCP Open Access Data Use Terms |
| `aabc` | Aging Adult Brain Connectome Release 2 | AABC Release 2 Data Use Terms |
| `nki_rockland` | NKI-Rockland Sample open physiology | CC BY-NC 4.0 under the NKI-RS agreement |
| `vitaldb` | VitalDB perioperative waveforms | CC BY-NC-SA 4.0 |
| `wand` | Cardiff WAND 7T session 6 | CC BY-SA 4.0 |
| `capnobase` | CapnoBase respiratory rate benchmark | Borealis Terms of Use |
| `lemon` | MPI-LEMON resting MRI physiology | INDI MPI-LEMON terms |
| `lmu_eeg` | LMU respiration and memory EEG | CC BY-NC-SA 4.0 |
| `perez` | Perez et al. narrative attention | OSF terms |
| `soroka` | Soroka et al. 24-hour nasal airflow | Author deposit terms |
| `schaefer` | Schaefer et al. breathing and pupil, Experiments 4–5 | CC BY 4.0; article-linked view-only source |
| `kluger` | Kluger et al. respiratory and pupil coupling | Public OSF; data redistribution unconfirmed |
| `spinal_heat` | OpenNeuro ds004926 two-day heat pain physiology and pupil | CC0 |
| `stetza_kayser` | Stetza and Kayser perceptual reversals and respiration–pupil | Open Zenodo; data redistribution scope unconfirmed |
| `pspm_fer02` | Repeated-session fear conditioning: pupil, respiration, ECG and SCR | CC BY 4.0 |
| `pspm_doxmem2` | Threat-memory reminder: pupil, respiration, ECG, SCR and EMG | CC BY 4.0 (corrected v1.0.1) |

## Build an expanded archive

Point the command at your downloaded public edition, a new output folder and
the original files for each cohort. Use a full public download from
`download_data.py --out data/harp` (without `--dataset`), and ensure
conversion dependencies are installed via `uv sync` or
`python -m pip install ".[remote,complete]"`.

```sh
uv run python complete_harp.py \
  --base data/harp \
  --out data/harp-expanded \
  --dataset hcp --source-dir /data/hcp_physio \
  --dataset capnobase --source-dir /data/capnobase \
  --workers 8
```

Repeat `--dataset` and `--source-dir` in pairs, or list the folders in a JSON
file and pass `--sources-json sources.json`.

```json
{"hcp": "/data/hcp_physio", "capnobase": "/data/capnobase"}
```

The command stages each cohort from its original files and keeps every
native sample. It extracts breaths with the same detector used for the public
archive. Unchanged public waveforms, notices and supplementary files are
hardlinked into the new folder, so the expanded archive costs little extra
disk space when both sit on the same drive. The relational tables are merged
in DuckDB and then checked for unique keys, links from every row to its
recording, participant and session, and breaths and events that fall inside
their recording's time span. The command writes a fresh
`resp_archive.duckdb`, a `manifest.json` of SHA-256 checksums and a
`completion-report.json`.

Open the expanded archive exactly as you open the public one.

```python
from harp import Archive

with Archive("data/harp-expanded") as archive:
    print(archive.db.execute("SELECT dataset, count(*) FROM runs GROUP BY dataset").df())
```

`bids_physio.py` exports any expanded recording to BIDS Physio, as described
in the [researcher guide](researcher-guide.md).

## Read the completion report

`completion-report.json` records each requested cohort's outcome, how many
recordings were staged and the final row counts. A cohort that fails is
reported with its error and the expected layout, while the cohorts that
succeeded are still assembled. Fix the source folder and rerun into a new
`--out` location. The command refuses to write into a folder that already
holds files.

Cohorts added this way keep their own licences and data use terms, recorded in
the `datasets` table. Those terms govern any sharing of the expanded archive.

## Cohort notes

- HCP physiology is stored at 400 Hz as the original int16 counts for the
  trigger, belt and pulse channels.
- AABC logs are stored at 400 Hz. `menopause_adjudication_data_available` and
  `straw10_data_available` record whether those assessments exist and never
  encode menopausal status. Ages of 90 and above are stored as 90 with
  `age_truncated_at_90` set.
- WAND LabChart exports restart their clock at each recording block, so every
  block becomes its own run. The longest block is labelled as the rest scan.
- NKI-Rockland sessions with a documented age under 18 are excluded, as are
  undated sessions from anyone with a documented minor session.
- VitalDB keeps capnography and airway pressure at 62.5 Hz and ECG and PPG at
  500 Hz on separate grids. Numeric monitor and pump tracks (including SpO₂,
  BIS, volatile gases and dexmedetomidine infusion rates where available)
  retain their exact timestamps under `supplementary/vitaldb/<run_id>/`. The
  filtered clinical case table, including an Orchestra rocuronium-rate-track
  presence flag, is `supplementary/vitaldb/cases.parquet`. A source directory
  can be empty: the adapter obtains the API case and track lists and caches
  the selected source CSV files in that directory. For example
  `mkdir -p data/vitaldb-raw`, then
  `uv run python complete_harp.py --standalone --dataset vitaldb --source-dir data/vitaldb-raw --out data/vitaldb-harp`.
  CO₂ samples are stored unchanged. Effective native units are classified per
  recording from the source quantisation grid: mbar (0.1 units/code), mmHg
  (0.075 units/code), or source units (ambiguous). The source catalogue's nominal
  mmHg label and the classification are kept in `source_unit` and
  `calibration_evidence`. Airway pressure uses mbar (source hPa, numerically identical), with caveats
  documented for known nonstandard gains. See the [VitalDB metrology atlas](https://vitaldb.metrology-atlas.org/observations/primus-waveform-gains.html).
- CapnoBase reads the MATLAB v7.3 case files and keeps the rater breath and
  artefact labels as events.
- LMU `Resp1` and `Resp2` are monopolar channels dominated by shared drift.
  Both are stored unchanged without breath extraction. Derive breathing from
  `Resp1 − Resp2` after checking its polarity.
- Soroka nasal signals are stored at their native 6 Hz with native polarity,
  and the sleep interval located in the full recording is stored as an event.

## Write an adapter for your own dataset

Any lab can bring its own recordings into HARP with a short adapter file. The
adapter describes the study and stages each recording with `save_record`,
which writes the native samples, checks they survived storage, extracts
breaths from the channel you name and records the run, channel and
participant rows.

```python
# my_lab.py
from pathlib import Path

import pandas as pd

from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record

COHORT = Cohort(
    name="my_lab", title="My lab breathing study", upstream="https://doi.org/10.xxxx/yyyy",
    access="Lab data, local use", layout="<source>/<participant>.csv with time_s and belt columns",
    module="my_lab", role="laboratory respiratory belt", version="2026", licence="Lab data",
)


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    run_ids = []
    for path in sorted(source_dir.glob("*.csv")):
        table = pd.read_csv(path)
        waves = {"time_s": table.time_s.to_numpy(), "belt": table.belt.to_numpy()}
        meta = {"time_s": {"unit": "s"}, "belt": {"unit": "V", "measurement": "chest movement"}}
        run_ids.append(save_record(stage_dir, "my_lab", path.stem, path.stem, "rest",
                                   {100: (waves, meta)}, "belt", source=path.name))
    return run_ids
```

Register the file with `--adapter` and run it like any supported cohort.

```sh
uv run python complete_harp.py --adapter my_lab.py --plan
uv run python complete_harp.py --adapter my_lab.py \
  --base data/harp --out data/harp-with-my-lab \
  --dataset my_lab --source-dir /data/my_lab
```

To build a standalone local HARP archive for your lab study without downloading
the public edition first, pass `--standalone` (or call
`complete_harp.build_local_archive`). The resulting folder uses the exact same
tables, DuckDB catalogue and BIDS Physio export, and can be merged into a full
archive later.

```sh
uv run python complete_harp.py --adapter my_lab.py --standalone \
  --out data/my-lab-harp \
  --dataset my_lab --source-dir /data/my_lab
```

`grids` maps each native sampling rate to its sample columns and per-column
metadata. Give each rate its own entry when channels were recorded on
different clocks. Pass `events=[(kind, onset_s, duration_s), ...]` for task
markers, `trials=df` for trial tables (core columns go into `trials.parquet`
and any study-specific typed columns go automatically into
`supplementary/<dataset>/trials_extra.parquet`, exposed in DuckDB as
`trials_extra_<dataset>`), `phenotype={...}` for participant fields,
`session=` for repeat visits, `polarity_known="true"` (with optional
`polarity_evidence`) for calibrated belts so breath-shape metrics are computed,
and `flow=True` for calibrated airflow in litres per second. Add `scale` and
`offset` to a channel's metadata to store native integer ADC counts (`int16`
or `int32`) with their physical conversion so lossless native-rate Parquet
files stay compact. The
adapters in `harp_adapters/` show how published cohorts handle BIDS sidecars,
EDF files, MATLAB files and multi-rate recordings; for ADInstruments LabChart
`.adicht` recordings, install `python -m pip install ".[labchart]"` and open
files with `harp_adapters.labchart.read_adicht`.
