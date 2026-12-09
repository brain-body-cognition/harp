# HARP study designs

HARP captures paper-level methods, condition protocols, variable dictionaries and field-level provenance in four Parquet tables compiled from [sources/study_designs/studies.yaml](../sources/study_designs/studies.yaml). Genuinely unreported details remain null, and verbatim task instructions are stored only where the source study published them directly.

## Design tables in DuckDB

| Table | One row per | Primary join key |
|---|---|---|
| `study_designs` | source study, with posture, sensors, hardware, MRI parameters and eligibility notes | `dataset` |
| `condition_designs` | observed `(dataset, condition)` pair, with breathing regime, task domain and protocol summary | `(dataset, condition)` |
| `field_definitions` | documented source variable from BIDS sidecars and dataset codebooks | `(dataset, field_name)` |
| `study_evidence` | field-level provenance assertion linking a recorded value to its source locator and evidence tier | `(dataset, scope, field)` |

When the four design Parquet files are present in a hosted or local edition, `Archive` and `Archive.connect_remote` expose them automatically in DuckDB.

```sql
SELECT r.dataset, s.posture, s.respiratory_sensor_family, c.breathing_regime, count(*) AS runs
FROM runs r
JOIN study_designs s USING (dataset)
JOIN condition_designs c USING (dataset, condition)
WHERE c.breathing_regime = 'spontaneous'
  AND s.co_modalities LIKE '%fmri%'
GROUP BY ALL
ORDER BY runs DESC;
```

To build the four Parquet files locally for an existing download, run `uv run python build_designs.py --out data/harp/parquet`.

## Hosted public cohorts

These redistributable studies ship in HARP Public on Hugging Face.

| Dataset | Coverage | Setting | Posture | Sensors | Calibrated flow | Breathing regimes | Evidence tier |
|---|---|---|---|---|---|---|---|
| `apnea_ecg` | complete | sleep laboratory | recumbent sleep | inductance belt, oronasal thermistor | No | sleep | `source_documentation` |
| `bbbd` | complete | laboratory | seated | strain belt | No | spontaneous | `primary_fulltext` |
| `bidmc` | complete | clinical ICU | unreported | thoracic impedance | No | spontaneous | `primary_fulltext` |
| `boas` | complete | sleep laboratory | recumbent sleep | respiratory belt, oronasal thermistor, nasal cannula pressure | No | sleep | `bids_sidecar` |
| `canterbury` | complete | laboratory | unreported | Venturi pneumotachograph | Yes | mechanical load | `source_documentation` |
| `capslpdb` | complete | sleep laboratory | recumbent sleep | nasal cannula pressure, oronasal thermistor, piezo belt, respiratory belt | No | sleep | `source_documentation` |
| `challenge` | subset | sleep laboratory | recumbent sleep | respiratory belt, oronasal thermistor | No | sleep | `source_documentation` |
| `cpap` | complete | laboratory | unreported | Venturi pneumotachograph, rotary-encoder belt | Yes | mechanical load, voluntary pattern | `source_documentation` |
| `ds000030` | complete | MRI scanner | supine | respiratory belt | No | breath hold, spontaneous | `primary_fulltext` |
| `ds000113` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `primary_fulltext` |
| `ds002785` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `primary_fulltext` |
| `ds002790` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `primary_fulltext` |
| `ds003872` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `bids_sidecar` |
| `ds003974` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `bids_sidecar` |
| `ds005418` | complete | MRI scanner | supine | sidestream capnography, uncalibrated airflow | No | gas challenge | `bids_sidecar` |
| `grip` | complete | MRI scanner | supine | nasal cannula capnography | No | spontaneous | `primary_fulltext` |
| `peep` | complete | laboratory | unreported | Venturi pneumotachograph, rotary-encoder belt | Yes | mechanical load | `source_documentation` |
| `perl2019` | complete | laboratory | unreported | nasal cannula pressure | No | spontaneous | `source_documentation` |
| `psg_ipa` | complete | sleep laboratory | recumbent sleep | nasal cannula pressure, respiratory belt | No | sleep | `primary_fulltext` |
| `schumann` | complete | laboratory | supine | strain belt | No | spontaneous | `primary_fulltext` |
| `shafiq` | complete | laboratory | supine | strain belt, oronasal thermistor | No | breath hold, spontaneous, voluntary pattern | `primary_fulltext` |
| `szymanski` | complete | laboratory | unreported | strain belt, accelerometer | No | breath hold, mixed, spontaneous, voluntary pattern | `primary_fulltext` |
| `ucddb` | complete | sleep laboratory | recumbent sleep | oronasal thermistor, strain belt | No | sleep | `source_documentation` |
| `wearable` | complete | mixed | mixed | inductance belt, piezo belt, force belt | No | paced, spontaneous, voluntary pattern | `source_documentation` |

## Local-completion cohorts

These cohorts are harmonised locally with `complete_harp.py` once you obtain the original data under their upstream terms.

| Dataset | Coverage | Setting | Posture | Sensors | Calibrated flow | Breathing regimes | Evidence tier |
|---|---|---|---|---|---|---|---|
| `aabc` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `primary_fulltext` |
| `capnobase` | complete | operating room | unreported | sidestream capnography | No | perioperative ventilation, spontaneous | `source_documentation` |
| `hcp` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `primary_fulltext` |
| `kluger` | complete | laboratory | seated | respiratory belt | No | spontaneous, voluntary pattern | `adapter_observed` |
| `lemon` | complete | MRI scanner | supine | pneumatic belt | No | spontaneous | `primary_fulltext` |
| `lmu_eeg` | complete | laboratory | unreported | oronasal thermistor | No | spontaneous | `primary_fulltext` |
| `nki_rockland` | complete | MRI scanner | supine | pneumatic belt | No | breath hold, spontaneous | `bids_sidecar` |
| `perez` | complete | laboratory | unreported | respiratory belt | No | spontaneous | `source_documentation` |
| `pspm_doxmem2` | complete | laboratory | seated | respiratory belt | No | spontaneous | `adapter_observed` |
| `pspm_fer02` | complete | laboratory | seated | respiratory belt | No | spontaneous | `adapter_observed` |
| `schaefer` | subset | mixed | mixed | uncalibrated airflow | No | paced, spontaneous | `adapter_observed` |
| `soroka` | complete | ambulatory | ambulatory | bilateral nasal cannula | No | mixed | `source_documentation` |
| `spinal_heat` | complete | MRI scanner | supine | respiratory belt | No | spontaneous | `adapter_observed` |
| `stetza_kayser` | complete | laboratory | seated | oronasal thermistor | No | spontaneous | `adapter_observed` |
| `vitaldb` | subset | operating room | unreported | sidestream capnography | No | perioperative ventilation | `primary_fulltext` |
| `wand` | complete | MRI scanner | supine | pneumatic belt, nasal cannula capnography | No | spontaneous | `primary_fulltext` |

## Evidence tiers

- `primary_fulltext`. Verified directly from the published primary article or data descriptor Methods and Data Records.
- `bids_sidecar`. Harvested directly from official BIDS JSON sidecars and dataset README files.
- `source_documentation`. Verified from PhysioNet, Zenodo, Figshare, Borealis or repository metadata pages and EDF headers.
- `adapter_observed`. Observed directly from source file structure and channel headers during harmonisation.

Full column definitions for all four tables appear in the [schema dictionary](schema-dictionary.md).
