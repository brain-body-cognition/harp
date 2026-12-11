# HARP errata

Each entry documents a dataset-specific correction, source quirk or coverage limit that affects how recordings should be selected or interpreted. Record IDs stay permanent across releases.

Automated checks run against [public v0.5.0](https://huggingface.co/datasets/brain-body-cognition/harp-public/tree/v0.5.0). The machine-readable [register](../sources/errata/issues.yaml) holds the SQL queries, expected outputs, source checks and review history.

## HARP-E0001 · UCLA breath-hold cues used the recording clock

`ds000030` · 256 breath-hold runs

In the source `_events.tsv` files, the first rest cue equals the magnitude of the negative physiology `StartTime`, so importing those onsets verbatim shifted every breath-hold cue late on the scan clock. When cues sit several seconds late, the apparent belt response during a breath hold can invert.

- Median belt-to-cue lag (−8.00 s → +0.25 s)
- Median belt suppression (−17.5% → +81.45%)

Align belt analyses to scan-relative cue times. HARP adds `StartTime` once to each source onset and preserves the original value in event details.

First shipped in v0.4.3.

## HARP-E0002 · CO₂ delivery reached the mask after the valve command

`ds005418` · 35 gas runs across 105 blocks

Raw flow swings of around ±40 per breath are physically implausible in m³/s, capnogram-based segmentation dropped breaths during hypercapnia, and the gas valve switched before inspired CO₂ reached the mask. Together these issues distort ventilation estimates, reduce breath coverage during gas blocks and shift analyses anchored to valve onset.

- Flow unit (m³/s → L/min)
- Median gas-block breath coverage (0.759 → 0.9863)
- Median valve-to-mask delay (15.84 s)

Use `rawflow` for breath timing and `co2_mask_arrival` for exposure onset, bearing in mind that the inferred flow scale still lacks independent calibration. HARP relabels the unchanged samples as L/min, extracts breaths from `rawflow` and adds 105 `co2_mask_arrival` events alongside the 105 valve commands.

First shipped in v0.4.3.

## HARP-E0003 · Missing ages excluded eligible runs

`ds002785`, `ds002790`, `wand`, `nki_rockland` · Four datasets

An earlier rule required a documented adult age on every row, discarding eligible recordings whenever a source table left age blank. That filter understated available coverage and selected for participants with complete demographics.

Keep rows with missing ages as unknown while excluding anyone documented as under 18 (and in NKI-Rockland, any undated session belonging to a participant with a documented minor session). This restored 42 PIOP1, 8 PIOP2, 15 WAND and 46 NKI-Rockland runs.

First shipped in v0.4.1.

## HARP-E0004 · BOAS has 62 respiratory nights

`boas` · 128 nights

Inspecting the source EDF headers confirmed a thoracic respiratory belt on 62 of the 128 nights, with no respiratory channel present on the remaining 66. Counting every polysomnography night would overstate the sample available for respiratory work.

Restrict analyses to nights carrying a direct respiratory channel. All 62 qualifying nights were already included in HARP.

## HARP-E0005 · CAP respiratory coverage and demographics joins

`capslpdb` · 108 EDFs

Of the 108 source EDFs, 74 lack a direct airflow or effort signal, and the demographics workbook includes trailing whitespace alongside transposed `SDB` and `RBD` prefixes written as `SBD` and `RDB`. Oximetry alone cannot supply a direct respiratory waveform, and uncleaned keys drop demographic matches.

Filter recordings by EDF channel headers and normalise the documented key typos before joining. All 34 qualifying respiratory runs in HARP join cleanly to adult demographics.

## HARP-E0006 · Uryga deposits contain summary tables

`uryga` · Three deposits

Zenodo deposits 12806431, 11260368 and 12808386 provide three CC0 1.0 summary tables with zero continuous waveforms, and the last two are versions of the same deposit. The files work for summary-level comparisons, while individual breath timing cannot be reconstructed from them.

Keep the source tables together under `supplementary/uryga/`. HARP excludes these deposits from continuous-waveform run counts.

## HARP-E0007 · StudyForrest duplicates a language field and omits the licence field

`ds000113` · 15 participants

The StudyForrest `participants.tsv` header repeats the `french_read` column name, and `dataset_description.json` leaves out `License` even though the project copyright page specifies the ODC Public Domain Dedication and Licence. A name-based import can silently overwrite one of the responses, and the blank licence field hides the dataset’s reuse terms.

Keep both columns distinct and cite the project’s published rights statement. HARP stores `french_read` alongside `french_read__2` and records ODC PDDL 1.0 in the catalogue.

## HARP-E0008 · UCDDB retains unusual units, sound labels and stage codes

`ucddb` · 25 recordings

UCDDB EDF headers record the physical unit as `NV`, ten files spell the sound channel `Soud`, and two recordings include an undocumented sleep stage code 8. Automatic unit conversion or stage remapping would invent meanings the source never defined.

Treat `NV` and stage 8 as source codes and match both spellings of the sound channel. HARP keeps the original physical dimensions, labels and stage codes verbatim.

## HARP-E0009 · AABC availability flags, top-coded age and FACENAME accuracy

`aabc` · Release 2

In AABC Release 2, `Menopause_Adjud` and `STRAW10` flag whether assessment data exist, 129 visits are top-coded as 90 or older, and FACENAME’s `respGNG.corr` compares a key string against a numeric answer. Reading these fields at face value misclassifies menopausal status, exact age and task accuracy.

Treat the flags as availability indicators, read top-coded ages as a lower bound and leave derived FACENAME accuracy unset. The local adapter carries the availability flags and `age_truncated_at_90`, while behavioural enrichment preserves the raw scoring inputs and leaves `response_accuracy` null.

The public edition distributes the local-completion adapter only.

## HARP-E0010 · LMU breathing requires a bipolar derivation

`lmu_eeg` · 108 runs

Both monopolar respiration channels (`Resp1` and `Resp2`) share heavy slow drift, with a median correlation of 0.9998 across all 108 runs. Single-channel estimates are dominated by that shared drift.

- Median power in the 0.1–0.5 Hz band (3.49% on `Resp1` → 76.85% on `Resp1 − Resp2`)

Compute the bipolar difference `Resp1 − Resp2` and check its polarity before extracting breaths. The local adapter keeps both native channels untouched and skips single-channel breath extraction.

The public edition distributes the local-completion adapter only.

## HARP-E0011 · WAND has conflicting licence statements and restarting clocks

`wand` · Session 6

The WAND GIN `LICENSE` file states CC BY 4.0 while the registered DataCite metadata and `dataset_description.json` state CC BY-SA 4.0, and elapsed time resets to zero between LabChart recording blocks. Redistribution depends on reconciling the licence, and concatenating blocks directly creates a discontinuous time axis.

Keep WAND on local completion until the licence is clarified, and analyse each block on its own clock. The portable adapter splits recordings whenever elapsed time steps backwards.

The public edition distributes the local-completion adapter only.

Revisit redistribution when the depositor reconciles the licence statements.

## HARP-E0012 · NKI-Rockland duplicate files, malformed inputs and rest event labels

`nki_rockland` · 7,235 eligible files

In NKI-Rockland, `RawDataBIDS` overlaps `RawDataBIDSLatest` across 4,697 files, twelve eligible inputs failed (six corrupt gzip streams, five empty files and one sidecar column-count mismatch), and resting event tables can contain placeholder go and stop rows. Duplicate paths inflate run counts, malformed inputs break staging and placeholder rest labels can be mistaken for performed task trials.

Prefer the latest directory, skip unreadable or mismatched files and read event labels in the context of the scan. Staging logged all 12 failed files, and the portable adapter checks column counts while preserving source event labels.

The public edition distributes the local-completion adapter only.

## HARP-E0013 · Reading Brain L1 physiology covers rest only

`ds003974`, `ds003872` · 50 L1 runs

Reading Brain L1 (`ds003974`) includes 50 resting-state physiology runs and zero physiology files during reading tasks, while the Reading Brain Project L2 Adults sits under separate accession `ds003872`. Reading-task behaviour in L1 cannot be paired with a concurrent reading-run belt trace.

Choose the accession matching the cohort you need and restrict L1 physiology analyses to rest. HARP retains all 50 L1 resting runs.

## HARP-E0014 · Standalone BIDMC exports need the modified-data notice

`bidmc` · Standalone local exports

An earlier standalone BIDS export could omit the PhysioNet modified-data notice that sits in the source archive. A downstream recipient would lose the required provenance notice if the exported folder travelled on its own.

Bundle the notice alongside every standalone BIDMC export. Running `bids_physio.py` now copies `notices/bidmc.txt` into the export and references it in the exported description.

First shipped in v0.5.0.

## HARP-E0015 · Schaefer preprocessed arrays have differing elapsed-clock guarantees

`schaefer` · Experiments 1–5; 251 usable Exp4 and Exp5 sections

Experiments 1–3 delete invalid samples without an aligned elapsed clock. Experiment 5 concatenates scans without a source scan index; 10 single-scan arrays are unambiguous and 80 sections are bounded by corroborating padding and flagged margins. Treating gap-deleted or concatenated arrays as uninterrupted time corrupts respiration–pupil lag estimates.

Use Exp4 blocks, exact Exp5 single scans and separately flagged approximate sections; exclude boundary margins and avoid cross-section lags. The native arrays are retained locally; elapsed clocks were assigned only to auditable blocks or supported sections.

Local HARP integration; no new public release.

## HARP-E0016 · Spinal Heat pupil and physiology recorders have separate origins

`spinal_heat` · 320 runs, 313 pupil traces; 308 aligned, five retained unaligned, seven absent

The source EyeLink and physiology time axes begin approximately 12–20 seconds apart; several pupil traces have insufficient or conflicting heat-marker evidence. Eye tracker hardware model differs between the paper and sidecars. Aligning by first sample gives a spurious lag of roughly a recording-start offset.

Use shared heat markers or independently verified BIDS scanner-relative timing. Per-run pupil alignment and residual evidence preserved, and only verified clocks entered the shared run grid.

Local HARP integration; no new public release.

## HARP-E0017 · BBBD Experiment 5 pupil derivatives omitted from prior HARP archive

`bbbd` · 288 runs across 48 source participants

The original experiment5.zip includes a matched 128 Hz pupil derivative for each of 288 runs. Previous HARP ingestion had respiration, ECG and EEG but no pupil channel. Pupil files contain 2–4 more trailing samples than the respiration files. The previous archive could not support paired pupil–respiration analyses.

Retain the native pupil clock, units and full source length; preserve the existing run identifiers and previously ingested channels. BBBD Exp5 pupil overlay adds one pupil channel to each existing run.

Local HARP integration; no new public release.

## HARP-E0018 · Stetza and Kayser data release has an extra source participant

`stetza_kayser` · 21 source IDs, 504 paired trial arrays

Released arrays contain 21 source IDs (504 paired trial arrays); the published analysis reports final N=20 among 32 recruited. The release alone does not identify the extra analysis exclusion. A reproduction cannot assume that the released 21 IDs equal the article final 20.

Retain all source IDs and predefine any analysis exclusion separately. Native 100 Hz paired traces and source phase/mask are retained.

Local HARP integration; no new public release.

## HARP-E0019 · VitalDB Primus waveforms have heterogeneous recorded gains

`vitaldb` · 438 CO2 and 436 AWP tracks in the 441-case local slice

The API nominally labels Primus/CO2 mmHg. In the selected 438 CO2 tracks, 368 are consistent with stored 0.1 units/code (effective mbar), 59 with 0.075 mmHg/code, and 11 are ambiguous. In 436 AWP tracks, 357 are consistent with 0.1/−20, 59 with 0.1064/−22, 2 with 0.01/0, and 18 ambiguous. A blanket mbar-to-mmHg conversion makes already-mmHg traces about 25% too small; erroneous AWP gains can bias ventilation gates.

Convert mbar CO2 to mmHg only for mbar-classified cases; leave independently identified mmHg tracks unscaled. Review ambiguous cases separately. For AWP, consult explicit per-track gain evidence before using an absolute threshold. The adapter preserves every released sample and exposes effective unit, source nominal unit and calibration evidence. AWP correction recipes are recorded for the identified nonstandard families; no hidden rescaling.

Corrected in local HARP; no public waveform release.

## HARP-E0024 · Canterbury CPAP and PEEP circumference bands exhibit rotary-spool stiction and one frozen PEEP recording

`cpap`, `peep` · 349 runs (peep_44 frozen)

In both `cpap` and `peep`, `chest_mm` and `abdomen_mm` come from spring-loaded inelastic tape measures coupled to rotary encoders rather than inductance belts, producing static-friction zero-step plateaus and a 150–440 ms mechanical lag behind Venturi lung inflation. In `peep_44` (Subject 44), both `chest_mm` and `abdomen_mm` are completely frozen at 108 mm across all 119,786 samples while Venturi `flow_l_s` remains intact. Treating rotary-encoder circumference bands as zero-lag elastic belts inflates cross-sensor timing error and causes false breath misses on `peep_44`.

- peep_44 chest_mm and abdomen_mm zero-step fraction (1.0000 (constant 108 mm) → 90 valid breaths from flow_l_s)
- Typical rotary-spool mechanical lag behind Venturi flow (150–440 ms)

Use `airflow` (`flow_l_s`) as the primary respiratory timing reference in `cpap` and `peep`, account for rotary-spool stiction and lag when benchmarking circumference bands, and exclude `peep_44` circumference channels as a hardware fault. HARP preserves all native 100 Hz samples verbatim and extracts `breaths` from calibrated Venturi `flow_l_s` (90 breaths on `peep_44`).

## HARP-E0020 · VitalDB prior adapter omitted ventilation and drug-monitoring tracks and clinical case table

`vitaldb` · 441 selected cases, 422 source patients

The existing zero-recorded-NMB-bolus subset omitted native AWP, Primus ETCO2, SpO2, BIS, volatile/dexmedetomidine numerics and the selected clinical case table; the source contains these tracks with variable coverage. The prior archive could not reproduce ventilation screening or paper descriptive tables without fetching separate source metadata.

Include all available requested tracks and the filtered clinical case table; record presence of the ROC_RATE track separately from zero bolus totals. Native AWP and irregular tracks added; cases.parquet includes the 441 clinical records and the ROC_RATE flag. Exact native values and timestamps independently read back.

Corrected in local HARP; no public waveform release.

## HARP-E0021 · FER02 source clocks cannot be matched in one session

`pspm_fer02` · 218 WDQ sessions, 215 pupil files; 214 verified pairs

The v1.1.0 added WDQ file for source subject 14 day 2 lacks markerinfo and its 35 marker times are incompatible with the same-named pupil recording (maximum ordinal affine residual about 19.7 s). Three other source sessions have incomplete marker coverage; two pupil recordings end before fixation. An assumed paired clock would generate false respiratory–pupil/cardiac lag measurements; unmatched Cogent labels cannot be assigned elapsed times.

Keep the incompatible WDQ/pupil traces as separate runs and retain Cogent labels without mapped onset. Reconstruct incomplete common marker sequences only where verified. Native source marker vectors and affine diagnostics retained; maximum residual 4.33 ms over the 214 verified pairs.

Local source harmonisation; public candidate only.

## HARP-E0025 · StudyForrest (ds000113) upstream respiratory column duplicates cardiac pulse oximeter bit-for-bit

`ds000113` · 238 runs (100% of ds000113)

Across all 238 adult cardresp recordings in OpenNeuro ds000113 v1.3.0 (112 ses-movie runs and 126 ses-localizer runs), column 3 (respiratory) of the raw *_recording-cardresp_physio.tsv.gz file is bit-for-bit identical to column 2 (cardiac, pulse oximeter). phrenic v0.7.0 cohort QC flagged cardiac-lock splitting (~60-86 bpm, 91.7% breath QC attrition) automatically during the v0.6.0 sweep. Treating the upstream respiratory column as a respiration belt produces cardiac-rate (~60-86 bpm) false cycles instead of breathing timing.

Preserve raw upstream files honestly in archival records, surface the corruption clearly in HARP errata and sensor_qc, and exclude ds000113 from respiratory timing analyses until an uncorrupted upstream release is available. Removed ds000113 from harp-public v0.6.0; retained raw files in internal archive with zero derived breaths and sensor_qc marked unusable.

Removed from harp-public v0.6.0; v0.5.0 remains immutable with this erratum documented.

## HARP-E0022 · DoxMem2 identifiers and eye files differ between Zenodo revisions

`pspm_doxmem2` · 79 source participants × 3 sessions

The v1.0.1 source CHANGES explicitly documents an eye-tracker correction and that subject numbering is not consistent between revisions. Combining revised eye data and original WDQ files by subject number can mispair recordings.

Use corrected v1.0.1 as a self-contained version; keep the original version separately and do not crosswalk IDs without source evidence. HARP harmonises only the corrected release; both source archives retained with hashes.

Local source harmonisation; public candidate only.

## HARP-E0023 · DoxMem2 clock evidence varies by session; pupil units differ between source and paper

`pspm_doxmem2` · 237 source sessions; 79 reminder single-marker fits; 1 multi-marker outlier

The paper describes pupil area, while the released pupil headers use diameter without a physical mm calibration. The reminder sessions have only one common CS marker. One multi-marker WDQ vector also has 45 marker times but 43 constant metadata labels, and its clock residual reaches about 79 ms. A single marker estimates only offset and cannot validate drift. Treating source pupil as physical mm, or ignoring a high-residual clock, risks misleading comparisons.

Use the recorded unit label without invented conversion; distinguish single-marker and high-residual timing from ordinary multi-marker fits, and check eye/SCR quality flags. Native sample arrays, all marker times and source label vectors retained; no imputation of mismatched label vectors.

Local source harmonisation; public candidate only.

## HARP-E0026 · Uncalibrated respiratory proxies were labelled as physical volume or flow

Public v0.6.0 · Apnea-ECG, CAP Sleep, Challenge 2018, ds005418, Perl 2019, PSG-IPA, UCDDB and BOAS.

A successful breath detector and an ADC gain do not establish volumetric calibration. In v0.6.0, 677,448 extracted respiratory integrals from uncalibrated sensors were assigned litres, and 839,093 values in each absolute peak field have unsupported volumetric interpretation (including 154,488 BOAS and 7,157 CAP nasal-pressure peaks with no litre value). Only 23,631 historical non-null litres from documented volumetric flow in the CPAP, PEEP and simulated-obstruction Canterbury cohorts remain eligible; eligibility is distinct from detector accuracy.

For the historical frozen edition do not interpret those quantities in L or L/s. In v0.7 unsupported physical values are null, with the old numerical outputs retained as relative signal integrals and peaks. Native sample bytes, timing, other shape measures and QC remain historical results; corrected sensor-specific extraction is a separate new-edition task. See the [measurement correction](volume-measurement-correction.md) for exact scope and evidence.

Corrected in HARP v0.7. The frozen v0.6 edition is unchanged.
