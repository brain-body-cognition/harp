# Add studies locally

The hosted archive contains studies eligible for its distribution terms. HARP also has adapters for cohorts that you can obtain under their own data-use agreements or licences. Your local copy remains subject to those original terms. Adapters preserve native sample grids and source measurement information, and compile a new canonical archive.

## Find an adapter

```sh
harp-ingest --plan
```

The plan describes original source access and expected input folders. Obtain each cohort under its own terms before starting.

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


## Build a local archive

Install HaRD first using the published wheel linked in the [researcher guide](researcher-guide.md), then clone HARP and install the completion extra:

```sh
python -m pip install ".[remote,complete]"
```

For a stand-alone archive of one or more sources, use a new output directory:

```sh
harp-ingest --standalone --output data/hcp-harp \
  --dataset hcp --source-dir /data/hcp_physio
```

Repeat `--dataset` and `--source-dir` together for additional sources. The command stages native records and compiles the canonical HaRD edition. It refuses to overwrite an existing output. If a requested source fails to stage, the default is to stop without a canonical output; use `--allow-partial` only when you deliberately want a subset.

To combine with existing public-source records, `--base` takes a complete *frozen native source snapshot*, not a canonical HARP dataset or partial download. The chosen source stage must have all required waveform members and must incorporate the measurement corrections appropriate to the new edition. Use the construction documented in the [volume measurement correction guide](volume-measurement-correction.md) and confirm the resulting edition's source and extraction provenance. A canonical edition cannot be used as a source-stage directory.

```python
from harp import Archive

with Archive("data/hcp-harp") as archive:
    print(archive.db.execute("""
        SELECT dataset_id, count(*) AS recordings
        FROM runs GROUP BY dataset_id
    """).df())
```

A source that supports timing does not necessarily support absolute volume. Adapter extraction uses channel metadata and physical eligibility rules; inspect the source evidence, output manifest and quality records before reusing the results. The frozen-core semantic edition's historical cycles are distinct from freshly extracted local records.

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
  `harp-ingest --standalone --dataset vitaldb --source-dir data/vitaldb-raw --output data/vitaldb-harp`.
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


Register the adapter and create a separate canonical edition from its original files:

```sh
harp-ingest --adapter my_lab.py --plan
harp-ingest --adapter my_lab.py --standalone \
  --dataset my_lab --source-dir /data/my_lab --output data/my-lab-harp
```

The sample adapter assumes the lab file has a 100 Hz sampling grid; replace that assumption with the documented acquisition rate and clock for your own data. Provide original source labels, measurement meaning, calibration and source provenance where available. Do not label chest movement or pressure as volumetric flow. See [measurement provenance](field-provenance.md) and the [researcher guide](researcher-guide.md).
