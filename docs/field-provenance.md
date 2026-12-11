# What was recorded, what was calculated?

A respiratory waveform can look very similar whether it came from a belt, a pressure sensor or a calibrated flow meter. The physiological meaning of its amplitude depends on the instrument and its calibration. It is equally important to distinguish a signal supplied by a researcher from a signal that they have already processed, or an outcome subsequently extracted by HARP.

HARP uses the same HaRD data dictionary, source evidence and transformation records as other harmonised archives. Native waveforms and breath cycles stay at their actual scientific grain. A field's provenance is described once for the relevant source, measurement or scope. The recorded values do not need a copy of that description on every sample.

## Three examples

### 1. A distributed breathing waveform is not the same as a processed ECG

The spinal heat-pain MRI source (OpenNeuro ds004926) supplies breathing, ECG and stimulus markers at 1,000 Hz, together with a processed pupil trace at 100 Hz.

| Channel | Origin | What HARP does |
|---|---|---|
| Breathing `resp` | Source-recorded; unprocessed belt, physical calibration and polarity undocumented | Stores unchanged samples as `respiration` |
| ECG | Source-derived; researchers removed MRI artefacts using EEGLAB/FMRIB | Stores the distributed processed trace unchanged |
| R peaks | Source-derived automatic detection and manual correction | Preserves the supplied markers |
| Pupil size | Source-derived blink removal, interpolation, downsampling and 4 Hz filtering | Preserves all distributed samples; aligns the pupil time reference to heat markers |
| Heat onset | HARP-derived from source trigger edges (or validated BIDS onsets when required) | Records the onset on the verified reference clock |
| Respiratory cycles | HARP-derived by Phrenic | Stores extracted timing and QC as specialist breath observations |

The source physiology JSON and pupil JSON document these distinctions. The pupil values are not an unprocessed pupil measurement, even though HARP has preserved them exactly. Its time alignment is a different archive operation from the source researchers' filtering.

### 2. Decoding a recorded signal does not establish physiological calibration

BIDMC01 contains source WFDB digital data, a header and independent breathing annotations. To obtain the source's physical representation, the WFDB reader converts the digital samples with the supplied baseline and gain. The original header is evidence for that operation; the source samples themselves reside in the data member. Both members are referenced.

The RESP signal is thoracic impedance, not volumetric airflow. The header's gain and unit can justify a physical decoding of the recorded signal, but do not make its amplitude a tidal volume in litres. Publisher breath annotations are a separate source-authored observation; HARP converts their recorded sample indices to seconds. Phrenic respiratory cycles are an independent archive-derived result, not a copy of the publisher annotations.

### 3. A correction is different from a new derived measurement

Two permanent HARP errata illustrate the distinction.

- In the UCLA breath-hold dataset, source cue onsets were on the recording-start clock, while the physiology analysis used scan start. One source onset of 10.3 seconds with a recording start 10.3 seconds before the scan becomes 0.0 seconds on the scan clock. The original onset, corrected value, rationale and source evidence remain queryable. This same verified correction applies to 3,840 cues across 256 runs.
- In ds005418, the archived `rawflow` label was corrected from m³/s to L/min for 35 recordings. The numerical samples were not changed; the scale inference did not establish independent volumetric calibration. The correction record preserves the old label and the evidence for the current label. It does not license treating this sensor as a calibrated flow meter.

These corrections were already present in the frozen HARP release. The provenance addition represents them explicitly; it has not applied them again.

## Read the data dictionary and provenance

The HaRD reader exposes the common data dictionary (`field_definitions`) and `field_provenance` view alongside HARP native relations. The source claim categories distinguish `source_recorded`, `source_reported`, `source_derived` and `source_unspecified`. Archive operations distinguish `harmonised`, `derived` and `corrected`. A correction additionally has evidence of its original value. The current value remains in its scientific table.

For each channel, join its recording or measurement scope to the provenance view. Here is the actual source example query:

```sql
SELECT c.channel, p.category, s.local_ref, p.software, p.parameters
FROM channels c
JOIN field_provenance p
  ON p.target_table = 'channels' AND p.field_name = 'waveform'
 AND (
     (json_extract_string(p.entity_key, '$."$scope".run_id') = c.run_id
      AND json_extract_string(p.entity_key, '$."$scope".channel') = c.channel)
     OR json_extract_string(p.entity_key, '$."$scope".measurement_id') = c.measurement_id
 )
LEFT JOIN sources s ON p.source_id = s.source_id
WHERE c.channel IN ('respiration', 'ecg', 'pupil_size', 'RESP', 'time_s')
ORDER BY c.channel, p.category;
```

The resulting rows identify the raw MRI breathing signal, the source-processed ECG and pupil values, the recorded impedance signal and its WFDB decoding, and the HARP-generated time axis. A transformation with multiple input assets naturally has more than one input row.

A physiological data dictionary query can focus on the measurements a researcher intends to use:

```sql
SELECT dataset_id, field_name, units, description
FROM field_definitions
WHERE target_table = 'breaths'
  AND field_name IN ('inst_rate_bpm', 'excursion', 'vt_l', 'qc_pass')
ORDER BY dataset_id, field_name;
```

In particular, rate and cycle duration have time-based units; sensor excursion does not generally have a shared physical scale; and a breath-level QC pass says that a cycle was reliably detected, not that its amplitude was volumetrically calibrated. The v0.7 edition nulls unsupported `vt_l` and absolute peaks, retains their historical relative detector-scale proxies, and distinguishes volumetric eligibility from detector QC. It has not replayed the historical timing, candidate sigh or shape estimates. See [the measurement correction](volume-measurement-correction.md) for source-backed evidence and replay scope.

## Source preservation and coverage

The original source members are not rewritten. The actual spinal and BIDMC adapters retain their relative locators, source labels, component checksums and the distinction between distributed values and archive transformations. Physical data are still stored at the native scientific grain. The historical acquisition manifests identify additional source members and their expected digests. Those are documented historical receipts rather than a claim that every upstream file was downloaded again during migration.

A source author may not have documented every upstream preprocessing operation. For the frozen archive, the provenance marks unresolved waveform origin as `source_unspecified` rather than assuming that the distributed signal was recorded raw. Explicit upstream-derived Auricle fields are identified separately. The source coverage can be extended as actual raw sources and documentary evidence become available.

### Technical verification

The following counts describe the earlier provenance validation on shared-schema tooling 0.2.2 (`f4aced1a415b4f6c1f6b801854428df62af2202e`); see the correction report for the HaRD 0.3.0 edition. On the two actual public source examples, all 12 original component sources have exact SHA256 receipts. The full 26-dataset frozen archive has 324 recording/component sources with documented digests (165 primary original recording sources and 159 associated WFDB components), 2,017 evidence-backed or archive-defined field definitions, and 4,869 scoped derived-field records. Correction evidence comprises the 3,840 cue values and 35 unit labels above.

Both actual-source and frozen candidates rebuilt and validated. All three raw waveform Parquet files were byte-identical to the earlier independently sample-verified actual raw build. The complete 110-check continuity suite preserved the prior 5,160 runs, 3,434,289 breaths, 86,281 trials, native values and sampled waveform clocks. The linked AOMIC within-person rest-to-working-memory respiratory rate difference remains about +1.27 breaths/min across the same 189 people. Six provenance and independent-adapter completion tests passed.

The historical source snapshots and restricted data remain intact; the public v0.7 edition contains only the redistributable sources. The original source assets in the validation environment remain unchanged. Complete original-source replays are still required for the other cohorts.
