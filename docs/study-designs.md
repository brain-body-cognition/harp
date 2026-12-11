# HARP study designs

HARP links study methods, recording conditions, instruments, source variable definitions and evidence to its physiological recordings. The curation register in [sources/study_designs/](../sources/study_designs/) records the source-backed study descriptions. Unreported details remain null.

## Design and source relations

| Relation | Contains | Join on |
|---|---|---|
| `study_metadata` (HARP) | Posture, sensor family, hardware, MRI parameters, cohort coverage and source locator | `runs.dataset_id = study_metadata.dataset_id`; `study_metadata.study_id = studies.study_id` |
| `condition_metadata` (HARP) | Breathing regime, task domain, modalities, acquisition parameters and evidence tier | `runs.condition_id = condition_metadata.condition_id` |
| `studies`, `conditions` (HaRD) | Study identity, condition label and protocol summary | `study_id`, `condition_id` |
| `field_definitions` (HaRD) | Variable definitions from source sidecars and codebooks | `dataset_id`, `source_id` |
| `assertions`, `evidence_documents`, `sources` (HaRD) | Source-backed claims, evidence and original locators | `evidence_document_id`, `source_id` |

Both local and streamed editions expose the relations declared in the edition's manifests. The specialist curation tables are optional; use left joins if retaining recordings without a curated description.

Find spontaneous breathing recordings in studies involving fMRI:

```sql
SELECT r.dataset_id, s.posture, s.respiratory_sensor_family,
       c.breathing_regime, count(*) AS runs
FROM runs r
JOIN study_metadata s USING (dataset_id)
JOIN condition_metadata c USING (dataset_id, condition_id)
WHERE c.breathing_regime = 'spontaneous'
  AND s.co_modalities LIKE '%fmri%'
GROUP BY ALL
ORDER BY runs DESC;
```

This query groups recording rows, not unique people. Study-level sensor and posture descriptions represent the source study's protocol; consult `channels` and the [measurement guide](volume-measurement-correction.md) to establish calibration for a particular recording and signal.

To inspect the source-backed curation, use the HaRD source and evidence relations:

```sql
SELECT a.entity_table, a.entity_key, a.field_name,
       a.original_value, s.local_ref
FROM assertions a
JOIN evidence_documents d USING (evidence_document_id)
JOIN sources s USING (source_id)
WHERE s.source_type = 'curated_evidence'
LIMIT 10;
```

The original curated evidence record contains the attested value, source locator and evidence tier. It is not necessarily a verbatim quotation. `field_provenance` also exposes source claims and archive transformations in a searchable view; see [field provenance](field-provenance.md).

The published archive is immutable: to add original data or revise the curation, build a fresh archive using the [local adapter workflow](local-completion.md), retaining the source and revision information.

## Hosted public cohorts

The public archive includes these curated study descriptions. Coverage refers to eligible recordings within each source's documented scope, not necessarily every file deposited by the original investigators.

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

The public archive also contains `auricle`, `barcelona_sicu` and `fantasia`; curated `study_metadata` rows are not yet available for these sources. `ds000113` has a historical source-register entry but is not represented in the current public release.

## Local-completion cohorts

These cohorts are harmonised locally with `harp-ingest` once you obtain the original data under their upstream terms.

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

Specialist fields are documented in the [HARP schema dictionary](schema-dictionary.md). The [HaRD data dictionary](https://github.com/brain-body-cognition/hard/blob/main/docs/data-dictionary.md) defines the common study, condition, source and evidence relations.
