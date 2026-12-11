# HARP researcher guide

HARP makes it possible to move between a study's scientific context, respiratory cycles and the underlying native-rate signals. Use it to find suitable recordings, reanalyse respiratory timing and amplitude, and relate them to experimental conditions or other measured outcomes.

## 1. Open an edition

Use the HARP reader corresponding to the edition's version. The 0.7 format uses HaRD canonical tables and HARP specialist relations. It does not read historical editions. The frozen [v0.6 dataset](https://huggingface.co/datasets/brain-body-cognition/harp-public/tree/429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4) has its own [reader](https://github.com/brain-body-cognition/harp/tree/c96424b523ab3e3745a225ff23447f565c4f3cd9f).

Install the published wheels with Python 3.11 or later:

```sh
python -m pip install \
  https://github.com/brain-body-cognition/hard/releases/download/v0.3.0/harmonised_research_data-0.3.0-py3-none-any.whl \
  https://github.com/brain-body-cognition/harp/releases/download/v0.7.0/harp_resp-0.7.0-py3-none-any.whl
```

### Local copy

Use the path to your corrected canonical edition, for example:

```python
from harp import Archive

with Archive("data/harp-corrected") as archive:
    print(archive.db.execute("SELECT * FROM releases").df())
```

The `tables/` directory contains shared HaRD relations; `native/` contains HARP specialist relations. A native manifest describes their source revisions and contents. Use the versioned manifest and release information when reporting your analysis.

### Hosted canonical edition

Use the repository and immutable dataset revision identified in the release notes for the corresponding software version.

```python
from harp import Archive

with Archive.connect_remote(repo_id, revision=revision) as archive:
    print(archive.db.execute("SELECT * FROM releases").df())
```

Here `repo_id` and `revision` are the repository name and full canonical release commit specified in the release notes. For scripts and downloads use the same explicit version:

```sh
harp-download --repo-id "$HARP_REPO" --revision "$HARP_REVISION" --output data/harp-corrected
```

Set the two environment variables to the published canonical repository and revision. The common HaRD APIs `hard_data.connect_remote(repo_id, revision)` and `hard_data.download_release(repo_id, revision, destination, select_assets=select_harp_assets)` expose the same catalogue and verified download. Import `select_harp_assets` from `download_data` to include HARP waveform and source-notice files; an optional `datasets` list scopes the waveforms, not the relational catalogue. A local archive can also be constructed from original data using the [documented adapters](local-completion.md).

## 2. Explore study coverage

DuckDB runs SQL on Parquet files. You do not need to load all the native waveforms to explore which experiments are available.

```sql
SELECT r.dataset_id, count(*) AS recordings,
       count(DISTINCT r.participant_record_id) AS source_participant_records,
       round(sum(r.duration_s) / 3600, 2) AS recorded_hours
FROM runs r
GROUP BY r.dataset_id
ORDER BY recorded_hours DESC;
```

These are recording and source-participant counts, not a guarantee of unique people across studies. Use the common HaRD identity and observation-unit relations to investigate verified identity links. Unlinked recordings need not identify a person; source recording sessions and verified participant visits need not be equivalent.

| Relation | Contains |
|---|---|
| `datasets`, `dataset_versions`, `sources` | Original datasets, source versions, rights and source locations |
| `participant_records`, `participant_record_keys`, `observation_units` | Source participant records, record keys and observation contexts |
| `conditions`, `events` | Experimental conditions and events on documented reference clocks |
| `runs`, `channels` | Native recordings, signals, duration, units and sampling information |
| `breaths`, `sensor_qc` | Extracted respiratory cycles and signal quality |
| `event_details`, `trials` | HARP-specific annotations, behavioural and trial observations |
| `sensor_events`, `resp_events` | Time-resolved signal and respiratory events, where available |
| `field_definitions`, `field_provenance` | Measurement definitions, source evidence and archive transformations |

See [HaRD](https://github.com/brain-body-cognition/hard) for the shared dictionary, the [source-era schema dictionary](schema-dictionary.md) for historical HARP field definitions, and [measurement provenance](field-provenance.md) for their interpretation. Use the corrected edition's live field definitions and channel metadata when interpreting measurements. The source-era dictionary is not the canonical schema.

## 3. Compare rest and working memory within people

AOMIC-PIOP1 contains paired rest and working-memory recordings. This example shows how to use HARP to compare those conditions within participants. The estimator first averages QC-passing instantaneous rate within a recording and then averages those recording means within a source participant and condition. The resulting matched differences have mean +1.27 breaths/min in 189 people.

```python
from harp import Archive

with Archive("data/harp-corrected") as archive:
    paired = archive.db.execute("""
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
    """).df()

print(len(paired), paired.difference_bpm.mean())
```

The estimator weights recordings equally within person and condition, then people equally. It avoids pooling individual breaths from unequal-length recordings. It is a descriptive demonstration, not a complete causal analysis of cognitive demand. [The R example](../examples/respiratory_summary.R) provides the same comparison directly from the canonical Parquet tables.

## 4. Read a signal

```python
from harp import Archive

run = "ds003974_sub-02_task-rest_acq-singleband"
with Archive("data/harp-corrected") as archive:
    channels = archive.db.execute("""
        SELECT channel, source_label, fs_hz, unit, measurement
        FROM channels WHERE run_id = ?
    """, [run]).df()
    print(channels)
    trace = archive.read_waveform(run, "respiration")
    print(trace.attrs["fs_hz"], trace.attrs["unit"])
    print(archive.source_citation(run))
```

`trace` is a pandas DataFrame with `time` and `values` columns. The values reflect documented scaling and missing-value codes. The time coordinates use the channel's recorded sampling grid and reference clock. Other signals may have different grids and origins, so inspect their clocks before alignment.

For an adjustable native channel selector use `archive.find_channel(run, "belt")` when a belt is present. A lower working rate can be requested via `archive.read_waveform(run, channel, fs_hz=50)` for regularly sampled data with the necessary resampling dependency installed. Keep native traces unchanged; use lower working rates for analyses where appropriate.

### `breaths` and experimental events

```sql
SELECT r.dataset_id, c.condition_label, count(*) AS eligible_cycles,
       median(b.inst_rate_bpm) AS median_instantaneous_rate
FROM breaths b
JOIN runs r USING (run_id)
JOIN conditions c USING (condition_id)
WHERE b.qc_pass
GROUP BY r.dataset_id, c.condition_label
ORDER BY r.dataset_id, c.condition_label;
```

This summary pools breath rows, not participants. Use recording- or participant-level summaries for individual-difference questions. `archive.events_for_run(run)` reads event onsets, durations and labels; inspect the source evidence and time references before placing events on a waveform.

## 5. Interpret breath size and quality

Physical tidal volume requires source-documented volumetric flow. Chest movement, nasal pressure, thermal airflow proxies and thoracic impedance can support valuable respiratory timing and relative amplitude analyses without measuring litres.

In the corrected collection, unsupported absolute values are missing in `vt_l` and absolute peak-flow fields. The relative values previously calculated on those channels are retained in `integrated_signal_proxy`, `peak_signal_proxy_in`, and `peak_signal_proxy_ex`. These quantities refer to the detector's input scale and do not automatically share a scale between instruments.

```sql
SELECT r.dataset_id, c.measurement, c.unit,
       count(*) AS cycles,
       count(b.vt_l) AS volume_values,
       count(b.vt_l) FILTER (WHERE b.qc_pass) AS qc_passing_volume_values,
       count(b.integrated_signal_proxy) AS relative_integrals
FROM breaths b
JOIN runs r USING (run_id)
JOIN channels c ON c.run_id = b.run_id AND c.channel = b.source_channel
GROUP BY r.dataset_id, c.measurement, c.unit
ORDER BY r.dataset_id, c.measurement;
```

A non-missing volume value represents a measurement eligible for physical interpretation, not proof of physiological validity. Inspect source calibration, polarity, protocol and signal quality. In particular, occlusion or mask protocols may affect volume estimates. A `qc_pass` value describes cycle detection quality, not calibration. Historical detector-family labels need not describe the corrected physical source category. See the detailed [measurement and correction guide](volume-measurement-correction.md).

## 6. Source provenance

A distributed waveform may already have been filtered or interpolated by its original researchers. HARP preserves this distinction. [What was recorded, what was calculated?](field-provenance.md) describes source-recorded, source-reported, source-derived, HARP-derived and corrected values, with examples of decoded impedance signals, processed pupillometry and corrected cue timings.

The common catalogue connects measurements, transformations and source records. For historical extraction results, consult the recorded software versions and source identities. The semantic correction edition preserves historical cycle timings; it does not assert that all recordings have undergone new sensor-aware extraction.

## 7. Reuse, cite and extend

HaRD provides linked CSL records directly via `hard_data.citations`; APA and BibTeX formatting requires [Pandoc](https://pandoc.org/).

Use [local completion](local-completion.md) to build canonical archives from original studies obtained under the appropriate terms. Use [BIDS Physio](https://bids.neuroimaging.io/) for interoperable regular-grid physiology exports where supported by the reader. Neuroresp and Phrenic can be used for further signal processing and modelling; their handoff methods use channel metadata and reject unsupported physical interpretations.

```python
from harp import Archive
from hard_data import cite

with Archive("data/harp-corrected") as archive:
    print(cite(archive.db, "ds002785", format="apa"))
```

Save the archive's release identity, data revision, analysis code and original studies with your results. See [CITATIONS.md](../CITATIONS.md), [rights](rights.md) and [errata](errata.md).
