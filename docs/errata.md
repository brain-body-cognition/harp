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
