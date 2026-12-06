# HARP errata

Use these records to select recordings, interpret source fields and identify corrections in earlier releases. Each ID stays with its finding across releases.

The catalogue checks target [public v0.5.0](https://huggingface.co/datasets/brain-body-cognition/harp-public/tree/v0.5.0). The [register](../sources/errata/issues.yaml) includes the queries, expected results, source checks and review history.

## HARP-E0001 · UCLA breath-hold cues used the recording clock

`ds000030` · 256 breath-hold runs

The first rest cue in the source _events.tsv equals the magnitude of the negative physiology StartTime. Importing these onsets verbatim put the cues late on the scan clock. A late cue window can reverse the apparent belt response during a hold.

- Median belt-to-cue lag (−8.00 s → +0.25 s)
- Median belt suppression (−17.5% → +81.45%)

Use scan-relative cue times for belt alignment. Add StartTime once to each source onset. The original onset remains in event details.

The correction first shipped in v0.4.3.

## HARP-E0002 · CO₂ delivery reached the mask after the valve command

`ds005418` · 35 gas runs across 105 blocks

Raw flow excursions of about ±40 per breath are physically implausible in m3/s. Capnogram-based segmentation missed breaths during hypercapnia. The valve changed state before inspired CO₂ rose at the mask. The unit affects ventilation estimates. Breath loss and valve-to-mask delay bias analyses aligned to gas exposure.

- Flow unit (m3/s → L/min)
- Median gas-block breath coverage (0.759 → 0.9863)
- Median valve-to-mask delay (15.84 s)

Use airflow for breath timing and co2_mask_arrival for exposure onset. The inferred flow scale still lacks independent calibration. HARP relabelled the unchanged samples and extracted breaths from rawflow. Alongside 105 valve commands, 105 co2_mask_arrival events mark the measured rise in inspired CO₂.

The correction first shipped in v0.4.3.

## HARP-E0003 · Missing ages excluded eligible runs

`ds002785`, `ds002790`, `wand`, `nki_rockland` · Four datasets

A documented-age requirement discarded eligible recordings when age was unreported. The earlier selection understated coverage and selected for complete demographics.

Retain missing ages as unknown and exclude documented ages below 18. NKI also excludes unknown-age sessions for people with a documented minor session. Restored 42 PIOP1, 8 PIOP2, 15 WAND and 46 NKI-Rockland runs.

The correction first shipped in v0.4.1.

## HARP-E0004 · BOAS has 62 respiratory nights

`boas` · 128 nights

EDF header review found a thoracic belt on 62 nights. The remaining 66 nights had no respiratory channel. Counting every PSG night would overstate the sample for respiratory analyses.

Include nights with a direct respiratory channel. All 62 qualifying nights were already in HARP.

## HARP-E0005 · CAP respiratory coverage and demographics joins

`capslpdb` · 108 EDFs

Of 108 EDFs, 74 lack direct airflow or effort. The demographics workbook contains trailing whitespace and transposes the SDB and RBD prefixes as SBD and RDB. Oximetry alone cannot supply the direct waveform, and malformed keys lose demographic links.

Select on the EDF channels and normalise the documented key variants before joining. All 34 qualifying runs link to adult demographics.

## HARP-E0006 · Uryga deposits contain summary tables

`uryga` · Three deposits

Zenodo deposits 12806431, 11260368 and 12808386 supply three CC0 1.0 summary tables with zero continuous waveforms. The last two are versions of the same deposit. These tables support summary-level comparisons. Breath timing cannot be reconstructed from them.

Keep the original tables together under supplementary/uryga/. Continuous-waveform run totals exclude these tables.

## HARP-E0007 · StudyForrest duplicates a language field and omits the licence field

`ds000113` · 15 participants

The participants.tsv header repeats french_read. The dataset_description.json omits License. The project copyright page identifies the ODC Public Domain Dedication and Licence. A name-based import can overwrite a response. The missing licence field obscures reuse terms.

Preserve both columns and cite the project’s rights statement. HARP stores french_read and french_read__2 and records ODC PDDL 1.0.

## HARP-E0008 · UCDDB retains unusual units, sound labels and stage codes

`ucddb` · 25 recordings

EDF headers use the physical dimension NV. Ten recordings label sound as Soud, and two contain undocumented sleep stage code 8. Automatic unit conversion or stage mapping would assign unsupported meanings.

Treat NV and stage 8 as source codes and account for both sound spellings. HARP preserves the source dimensions, labels and codes verbatim.

## HARP-E0009 · AABC availability flags, top-coded age and FACENAME accuracy

`aabc` · Release 2

Menopause_Adjud and STRAW10 mark data availability. Release 2 reports 129 visits as age 90 or older. In FACENAME, comparing a response key with a numeric answer invalidates respGNG.corr. These fields can misclassify menopausal status, age and task accuracy.

Use the flags for availability, retain an age lower bound and leave derived FACENAME accuracy missing. The local adapter carries the availability flags and age_truncated_at_90. The behavioural enrichment retains raw scoring inputs and leaves response_accuracy null.

The public edition distributes the local-completion adapter only.

## HARP-E0010 · LMU breathing requires a bipolar derivation

`lmu_eeg` · 108 runs

Both monopolar channels share slow drift. Their median correlation was 0.9998 across 108 runs. Single-channel estimates are dominated by drift.

- Median power in the 0.1–0.5 Hz band (3.49% on Resp1 → 76.85% on Resp1 − Resp2)

Derive Resp1 − Resp2 and verify polarity before detecting breaths. The adapter keeps both native channels and skips single-channel breath extraction.

The public edition distributes the local-completion adapter only.

## HARP-E0011 · WAND has conflicting licence statements and restarting clocks

`wand` · Session 6

The GIN LICENSE states CC BY 4.0. The registered DataCite metadata and dataset_description.json state CC BY-SA 4.0. Elapsed time resets between LabChart recording blocks. Reuse terms depend on the licence, and concatenation creates a discontinuous time axis.

Use local completion pending licence clarification. Analyse each block on its native clock. The portable adapter splits at negative time steps.

The public edition distributes the local-completion adapter only.

Revisit redistribution when the depositor reconciles the licence statements.

## HARP-E0012 · NKI-Rockland duplicate files, malformed inputs and rest event labels

`nki_rockland` · 7,235 eligible files

RawDataBIDS overlaps RawDataBIDSLatest by 4,697 files. Six eligible gzip streams were corrupt, five yielded empty files and one disagreed with its sidecar column count. Resting event tables can contain placeholder go and stop rows. Duplicates inflate coverage and the rest labels can be mistaken for performed trials.

Prefer the latest copy, exclude unreadable or inconsistent inputs and interpret events in the context of the scan. Staging accounted for all 12 failures. The portable adapter checks column counts and preserves source trial labels.

The public edition distributes the local-completion adapter only.

## HARP-E0013 · Reading Brain L1 physiology covers rest only

`ds003974`, `ds003872` · 50 L1 runs

Reading Brain L1 (ds003974) supplies 50 resting-state physiology runs and zero reading-run physiology files. The Reading Brain Project L2 Adults has accession ds003872. Reading-task behavioural data cannot be paired to an L1 reading-run belt trace.

Select the appropriate accession and restrict L1 physiology analyses to rest. The archive retains the 50 L1 rest runs.

## HARP-E0014 · Standalone BIDMC exports need the modified-data notice

`bidmc` · Standalone local exports

An earlier standalone BIDS export could leave the PhysioNet modified-data notice behind in the source edition. A recipient could lose the provenance notice when the export travels separately.

Carry the notice with the standalone export. bids_physio.py includes notices/bidmc.txt and references it in the exported description.

The correction first shipped in v0.5.0.
