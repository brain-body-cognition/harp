# Schema dictionary

HARP's relational tables share one schema across every dataset. Types use
Apache Arrow's names, and DuckDB shows `string` and `large_string` as
`VARCHAR`. A field is null where the source supplied no value. The
`channels` table describes each waveform column and its native sampling grid.

## `datasets`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset` | `large_string` | Stable HARP dataset key. |
| `role` | `large_string` | Source's contribution or recording role. |
| `version` | `large_string` | Source release or snapshot represented. |
| `licence` | `large_string` | Verified licence label for this dataset. |
| `access` | `large_string` | Distribution decision for this source. Public edition entries are `public_redistributable`. |
| `citation` | `large_string` | Canonical source citation locator. |

## `participants`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `participant_id` | `large_string` | HARP participant key used by source-linked rows. |
| `dataset` | `large_string` | Dataset namespace for the participant. |
| `source_person` | `large_string` | Source participant key when a link is verified. |
| `age_years` | `double` | Typed age in years. |
| `sex` | `large_string` | Source-coded sex value. |
| `bmi` | `double` | Typed body mass index in kg/m². |
| `asthma_source` | `large_string` | Source asthma field or source-coded value. |
| `medication_source` | `large_string` | Source medication field or source-coded value. |
| `age_source` | `large_string` | Provenance for `age_years`. |
| `cohort` | `large_string` | Source cohort label. |
| `age_years_as_supplied` | `large_string` | Source age value preserved as text. |
| `bmi_as_supplied` | `large_string` | Source BMI value preserved as text. |
| `task_description` | `large_string` | Source task or recording description. |
| `clinical_group` | `large_string` | Source clinical group label. |
| `age_band` | `large_string` | Source age band. |
| `diagnosis` | `large_string` | Source diagnosis label. |
| `handedness` | `large_string` | Source handedness value. |
| `education_category` | `large_string` | Source education category. |
| `raven_score` | `double` | Raven score on the source instrument's scale. |
| `neo_n` | `double` | Source NEO neuroticism score and scale. |
| `neo_e` | `double` | Source NEO extraversion score and scale. |
| `neo_o` | `double` | Source NEO openness score and scale. |
| `neo_a` | `double` | Source NEO agreeableness score and scale. |
| `neo_c` | `double` | Source NEO conscientiousness score and scale. |
| `weight_kg` | `double` | Typed body mass in kilograms. |
| `height_cm` | `double` | Typed height in centimetres. |
| `bp_systolic` | `double` | Systolic blood pressure in mmHg where supplied. |
| `bp_diastolic` | `double` | Diastolic blood pressure in mmHg where supplied. |
| `phenotype_details` | `large_string` | JSON text retaining additional source phenotype fields. |
| `zygosity` | `large_string` | Source zygosity value. |

Typed phenotype fields are filled where the source definition supports the
conversion. The supplied-value columns and `phenotype_details` keep the
source's own values. Instrument scores use the source's scale.

## `sessions`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `session_id` | `large_string` | HARP session key. |
| `participant_id` | `large_string` | Linked participant key. |
| `session_basis` | `large_string` | Evidence or rule used to define the session link. |

## `runs`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `large_string` | Stable HARP recording key. |
| `dataset` | `large_string` | Dataset namespace. |
| `participant_id` | `large_string` | Verified participant link, when available. |
| `source_record` | `large_string` | Source record identifier. |
| `condition` | `large_string` | Source task or condition label. |
| `source_path` | `large_string` | Source-relative provenance path. |
| `waveform` | `large_string` | Relative path to the run's waveform Parquet file. |
| `fs_hz` | `double` | Run-level sampling rate in hertz. Consult `channels.fs_hz` for each signal's rate. |
| `n_samples` | `int64` | Run-level sample count. |
| `start_s` | `double` | First-sample time in seconds on the run reference. |
| `last_sample_s` | `double` | Last-sample time in seconds on the run reference. |
| `duration_s` | `double` | Recorded duration in seconds. |
| `channels` | `large_string` | JSON text listing channels represented in the run. |
| `units` | `large_string` | JSON text mapping source channel labels to unit strings. |
| `extractor_revision` | `large_string` | Extractor source revision used for derived measures. |
| `age_source_at_record` | `large_string` | Age provenance associated with the recording. |
| `session_id` | `large_string` | Session link, when available. |
| `time_reference_id` | `large_string` | Identifier for the run's shared time reference. |
| `time_zero` | `large_string` | Source description of the time origin. |
| `first_sample_to_scan_start_s` | `double` | First-sample offset from MRI scan start in seconds, when known. |

## `channels`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `large_string` | Run containing the signal. |
| `channel` | `large_string` | Stored waveform column name. |
| `fs_hz` | `double` | Native channel sampling frequency in hertz. |
| `n_samples` | `int64` | Number of samples in this channel. |
| `waveform` | `large_string` | Relative Parquet path containing the channel. |
| `unit` | `large_string` | Physical or source unit for the stored values. |
| `standard_name` | `large_string` | Harmonised signal name. |
| `source_label` | `large_string` | Original source channel label. |
| `clock_id` | `large_string` | Source clock identity when recorded. |
| `time_reference_id` | `large_string` | Reference used for the channel time values. |
| `time_zero` | `large_string` | Description of the channel time origin. |
| `start_s` | `double` | First-sample time in seconds. |
| `time_column` | `string` | Stored sample-time column for an irregular grid. Null for a regular grid. |
| `time_scale` | `double` | Optional multiplicative conversion from `time_column` ticks (for example integer milliseconds) to archive seconds on `time_reference_id`. |
| `time_offset` | `double` | Optional additive clock offset in seconds applied with `time_scale` (`time_s = time_column * time_scale + time_offset`). |
| `polarity_evidence` | `large_string` | Evidence for the stored signal polarity. |
| `prefilter` | `large_string` | Source acquisition or preprocessing filter description. |
| `scale` | `double` | Multiplicative conversion from stored samples to physical values. |
| `offset` | `double` | Additive conversion offset in the channel's physical unit. |
| `digital_min` | `double` | Minimum recorded digital value where declared. |
| `digital_max` | `double` | Maximum recorded digital value where declared. |
| `transducer` | `large_string` | Source transducer description. |
| `missing_code` | `double` | Stored sample code representing missing data, when defined. |
| `measurement` | `large_string` | Measurement family or channel interpretation. |

For a regular channel, sample time is `start_s + sample_index / fs_hz`. An
irregular channel uses the named `time_column`. A unit such as `source units`
means that the source did not document a physical calibration.

## `sensor_qc`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `large_string` | Run assessed. |
| `source_channel` | `large_string` | Source channel assessed. |
| `hardware_passband` | `large_string` | Documented hardware frequency range. |
| `nonfinite_fraction` | `double` | Fraction of non-finite samples, from 0 to 1. |
| `source_quality` | `large_string` | Source or signal quality classification. |
| `polarity_evidence` | `large_string` | Evidence for channel polarity. |
| `observed_fraction` | `double` | Fraction of the expected recording observed, from 0 to 1. |
| `exact_zero_fraction` | `double` | Fraction of samples exactly equal to zero. |
| `clip_fraction` | `double` | Fraction flagged as clipped, from 0 to 1. |
| `detector_flags` | `large_string` | JSON or text flags from signal checks. |
| `minimum_nonzero_flow_l_s` | `double` | Minimum non-zero flow threshold in litres per second. |
| `loose_fraction` | `double` | Fraction meeting the loose source-quality criterion. |
| `detector_fs_hz` | `double` | Sampling rate used by the detector in hertz. |
| `native_rail_fraction` | `double` | Fraction of samples at a documented digital rail. |
| `qc_status` | `large_string` | Run-level classification from phrenic cohort QC (`pass`, `advisory`, `warning`, or `unusable`). |
| `qc_pass_fraction` | `double` | Fraction of extracted breaths passing phrenic breath-level QC, from 0 to 1. |
| `usable_pct` | `double` | Percentage of recording duration outside loose or disconnected mask intervals. |
| `motion_pct` | `double` | Percentage of recording duration flagged with motion artefact. |
| `sqi_mean` | `double` | Mean continuous time-frequency signal quality index across the recording, from 0 to 1. |
| `sqi_p10` | `double` | Tenth percentile of the continuous signal quality index, from 0 to 1. |
| `low_sqi_pct` | `double` | Percentage of windows falling below the phrenic low-SQI threshold. |
| `spectral_f0_bpm` | `double` | Dominant respiratory spectral fundamental frequency in breaths per minute. |
| `spectral_f0_prominence_db` | `double` | Prominence of the spectral fundamental peak in decibels. |
| `harmonic_concentration` | `double` | Fraction of respiratory spectral energy concentrated in the fundamental and harmonics. |
| `cross_channel_coherence_at_f0` | `double` | Maximum cross-channel coherence at the respiratory fundamental frequency when secondary channels are present. |
| `cross_channel_coherence_json` | `large_string` | JSON mapping of per-channel coherence at the respiratory fundamental frequency. |
| `polarity_status` | `large_string` | Polarity inference outcome recorded by phrenic (`verified`, `inferred`, `ambiguous`, or `unknown`). |
| `rsa_alignment` | `double` | Cardiac respiratory-sinus-arrhythmia alignment score when companion ECG or PPG is present. |
| `rsa_phase_lag_s` | `double` | Estimated cardiac RSA phase lag in seconds when companion ECG or PPG is present. |
| `qc_warnings` | `large_string` | JSON list of run-level QC warnings from phrenic. |
| `qc_advisories` | `large_string` | JSON list of run-level QC advisories from phrenic. |

## `events`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `string` | Run containing the event. |
| `event_number` | `int64` | Event order within the run. |
| `kind` | `string` | Source or harmonised event label. |
| `onset_s` | `double` | Event onset in seconds on the run time reference. |
| `duration_s` | `double` | Event duration in seconds when supplied. |
| `time_reference_id` | `string` | Event time reference. |
| `response_time_s` | `double` | Response latency in seconds where supplied. |
| `response_accuracy` | `string` | Source-coded response accuracy. |
| `details` | `string` | JSON text retaining source-specific event fields. |

## `breaths`

From HARP `v0.6.0` onward, direct respiratory breath cycles are extracted with
`phrenic` (`v0.7.0`, commit `7c25f0c`), while indirect imaging-derived breath
cycles (fMRI motion, MEG ECG, fNIRS) remain extracted with `neuroresp` and are
mapped onto the same column set. Each row records `extractor`,
`extractor_version`, `source_channel`, `source_clock_id`, and
`time_reference_id`. Earlier `v0.5.0` partitions remain immutable with their
original `neuroresp` columns.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `string` | Run containing the extracted breath. |
| `breath_number` | `int64` | Breath sequence number within its source or segment. |
| `start_s` | `double` | Breath start time in seconds. |
| `insp_start_s` | `double` | Active inspiration onset time in seconds. |
| `insp_peak_s` | `double` | Inspiratory peak time in seconds. |
| `insp_end_s` | `double` | Inspiratory end time in seconds. |
| `exp_start_s` | `double` | Expiratory start time in seconds. |
| `exp_peak_s` | `double` | Expiratory peak time in seconds. |
| `exp_end_s` | `double` | Expiratory end time in seconds. |
| `end_s` | `double` | Breath end time in seconds. |
| `duration_s` | `double` | Breath duration in seconds. |
| `inst_rate_bpm` | `double` | Instantaneous respiratory rate in breaths per minute. |
| `ti_s` | `double` | Inspiratory time in seconds. |
| `te_s` | `double` | Expiratory time in seconds. |
| `peak_dwell_s` | `double` | End-inspiratory peak dwell duration in seconds. |
| `trough_dwell_s` | `double` | End-expiratory trough dwell duration in seconds. |
| `duty_cycle` | `double` | Inspiratory-time proportion of the breath, unitless. |
| `ie_ratio` | `double` | Active inspiratory time divided by active expiratory time, unitless. |
| `excursion` | `double` | Signal excursion in the channel's physical or source unit. |
| `vt_l` | `double` | Tidal volume in litres when calibration supports volume estimation. |
| `clipped` | `bool` | Whether the breath signal is flagged as clipped. |
| `polarity_known` | `string` | Polarity status recorded for the measurement. |
| `source_sensor` | `string` | Canonical sensor family used for extraction. |
| `segment` | `int64` | Segment index when a run contains separate signal sections. |
| `tptif_ti` | `double` | Inspiratory peak time within the active inspiratory lobe, divided by lobe duration, unitless. |
| `tptef_te` | `double` | Expiratory peak time within the active expiratory lobe, divided by lobe duration, unitless. |
| `peak_timing_asym` | `double` | Inspiratory peak-time fraction minus expiratory peak-time fraction, unitless. |
| `flatness_in` | `double` | Mean inspiratory flow divided by peak inspiratory flow over the active lobe, unitless. |
| `flatness_ex` | `double` | Mean expiratory flow magnitude divided by peak expiratory flow magnitude over the active lobe, unitless. |
| `q_peak_in` | `double` | Inspiratory peak flow in the channel's stored physical or source unit. |
| `q_peak_ex` | `double` | Expiratory peak flow in the channel's stored physical or source unit. |
| `log_peak_flow_ratio` | `double` | Natural logarithm of inspiratory peak flow divided by expiratory peak flow, unitless. |
| `etco2` | `double` | End-tidal CO2 value in the capnogram's physical or source unit. |
| `etco2_time_s` | `double` | Time of the end-tidal CO2 point in seconds. |
| `phase3_slope` | `double` | Alveolar plateau slope on capnogram traces. |
| `start_s_hdi_lo` | `double` | Lower bound of the heuristic breath-onset timing interval in seconds. |
| `start_s_hdi_hi` | `double` | Upper bound of the heuristic breath-onset timing interval in seconds. |
| `insp_end_s_hdi_lo` | `double` | Lower bound of the heuristic inspiration-end timing interval in seconds. |
| `insp_end_s_hdi_hi` | `double` | Upper bound of the heuristic inspiration-end timing interval in seconds. |
| `qc_pass` | `bool` | Whether the breath passes phrenic cycle-level quality checks. |
| `qc_flags` | `string` | Comma-separated cycle-level QC flags when flagged, empty string otherwise. |
| `source_channel` | `string` | Stored HARP channel name used for breath timing. |
| `source_clock_id` | `string` | Matching `channels.clock_id` for `source_channel`. |
| `time_reference_id` | `string` | Time reference shared with the source waveform and events. |
| `extractor` | `string` | Extractor package name (`phrenic` for direct sensors, `neuroresp` for indirect recovery). |
| `extractor_version` | `string` | Semantic version and commit hash of the extractor build. |

`q_peak_*`, `excursion`, and `etco2` are in the unit given by the matching
`channels.unit` row. `vt_l` is filled where the source records calibrated flow
or volume. Additional breath-level event flags emitted by `phrenic`
(`depth_ratio`, `duration_ratio`, `is_sigh`, `sigh_confidence`, `sigh_strength`,
`post_sigh_pause_s`, `in_burst`, `burst_id`, `has_inh_pause`, `has_exp_pause`,
`event_censored`, `censored_reason`) are retained directly on `breaths`.

## `trials`

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset` | `string` | Dataset namespace. |
| `run_id` | `string` | Run containing the trial. |
| `trial_number` | `int64` | Trial order within the run or source block. |
| `trial_type` | `string` | Source or harmonised trial label. |
| `onset_s` | `double` | Trial onset in seconds on the run time reference. |
| `duration_s` | `double` | Trial duration in seconds when supplied. |
| `response_time_s` | `double` | Response latency in seconds where supplied. |
| `response_accuracy` | `string` | Source-coded accuracy value. |
| `details` | `string` | JSON text retaining source-specific trial fields. |
| `block_number` | `int64` | Block index when supplied. |
| `trial_source` | `string` | Source file or table used for the trial row. |

## `_harp_release`

This single-row table identifies the installed release.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `version` | `large_string` | HARP data release version. |
| `distribution` | `large_string` | Distribution name, such as `public`. |
| `repo_id` | `large_string` | Hugging Face dataset repository identifier. |
| `schema_fingerprint` | `large_string` | SHA-256 fingerprint of the ordered relational Parquet schemas. |
| `phrenic_version` | `large_string` | Direct respiratory extractor package version (`phrenic`). |
| `neuroresp_version` | `large_string` | Indirect imaging-recovery extractor package version (`neuroresp`). |
| `created_utc` | `large_string` | Release creation time in ISO 8601 UTC format. |
| `n_datasets` | `int64` | Number of source datasets. |
| `n_runs` | `int64` | Number of recording runs. |
| `n_hours` | `double` | Total recorded hours. |
| `n_breaths` | `int64` | Number of extracted breath rows. |
| `n_trials` | `int64` | Number of trial rows. |

Save the `_harp_release` row with your results. `SELECT * FROM _harp_release`
gives the exact version, schema fingerprint and totals of the release you
analysed.

## `study_designs`

Optional study-level methods table compiled from `sources/study_designs/`. Exposed automatically in DuckDB when present in a hosted or local edition.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset` | `large_string` | Stable HARP dataset key. |
| `distribution` | `large_string` | Distribution scope (`public` or `local_completion`). |
| `title` | `large_string` | Canonical study or deposit title. |
| `citation_keys` | `large_string` | Comma-separated keys matching `references.bib`, when listed. |
| `primary_doi` | `large_string` | Verified DOI of the primary publication or data descriptor. |
| `dataset_doi` | `large_string` | Verified DOI of the upstream data deposit. |
| `source_url` | `large_string` | Canonical upstream dataset URL. |
| `setting` | `large_string` | Recording setting (`laboratory`, `mri_scanner`, `sleep_laboratory`, `clinical_icu`, `operating_room`, `ambulatory`, `mixed`). |
| `population` | `large_string` | Concise participant population description. |
| `clinical_status` | `large_string` | Cohort clinical status (`healthy`, `clinical`, `mixed_healthy_and_clinical`). |
| `coverage_scope` | `large_string` | Whether HARP includes all eligible adult respiratory recordings from the source (`complete_eligible`) or a reproducible slice of a large clinical repository (`filtered_subset`). |
| `selection_rule` | `large_string` | Exact inclusion filter and upstream denominator when `coverage_scope` is `filtered_subset`, otherwise null. |
| `reported_n` | `large_string` | Sample size reported in source documentation alongside HARP staged coverage. |
| `age_summary` | `large_string` | Source-reported or staged age distribution summary. |
| `posture` | `large_string` | Primary recording posture (`supine`, `seated`, `standing`, `recumbent_sleep`, `ambulatory`, `mixed`), null when unreported. |
| `respiratory_sensor_family` | `large_string` | Comma-separated controlled respiratory sensor categories. |
| `sensor_placement` | `large_string` | Documented anatomical sensor placement, null when unreported. |
| `hardware_model` | `large_string` | Documented acquisition hardware and transducer model, null when unreported. |
| `airflow_calibrated` | `bool` | True where calibrated volumetric airflow or volume is recorded. |
| `co_modalities` | `large_string` | Comma-separated co-recorded modalities across the study. |
| `mri_scanner` | `large_string` | Documented MRI scanner manufacturer, model and coil, null for non-MRI studies. |
| `mri_field_strength_t` | `double` | MRI magnetic field strength in tesla, null for non-MRI studies. |
| `mri_tr_s_summary` | `large_string` | Summary of MRI repetition times in seconds across functional scans. |
| `inclusion_exclusion` | `large_string` | Documented eligibility and exclusion criteria, null when unreported. |
| `preprocessing_notes` | `large_string` | Documented upstream filtering, resampling, polarity or event-alignment notes. |
| `source_locator` | `large_string` | Primary section, table or BIDS file locator for the study record. |
| `evidence_tier` | `large_string` | Highest provenance tier (`primary_fulltext`, `bids_sidecar`, `source_documentation`, `adapter_observed`). |
| `details` | `large_string` | JSON text holding study-specific apparatus, ethics or protocol metadata. |

## `condition_designs`

One row per observed `(dataset, condition)` pair, joining directly to `runs` via `USING (dataset, condition)`.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset` | `large_string` | Stable HARP dataset key. |
| `condition` | `large_string` | Exact condition label matching `runs.condition`. |
| `distribution` | `large_string` | Distribution scope (`public` or `local_completion`). |
| `breathing_regime` | `large_string` | Controlled breathing regime (`spontaneous`, `breath_hold`, `paced`, `gas_challenge`, `mechanical_load`, `voluntary_pattern`, `sleep`, `perioperative_ventilation`, `mixed`). |
| `task_domain` | `large_string` | Controlled task domain (`rest`, `cognitive`, `motor`, `naturalistic`, `sensory_localiser`, `sleep`, `clinical_monitoring`, `respiratory_challenge`, `speech_and_movement`, `ambulatory`, `diffusion_mri`). |
| `task_name` | `large_string` | BIDS `TaskName` or canonical condition label. |
| `task_description` | `large_string` | Verbatim BIDS `TaskDescription` when supplied by the source, otherwise null. |
| `instructions` | `large_string` | Verbatim participant instructions from BIDS or source files only, otherwise null. |
| `protocol_summary` | `large_string` | Concise curated summary of the recording condition. |
| `co_modalities` | `large_string` | Comma-separated co-recorded modalities active in this condition. |
| `mri_tr_s` | `double` | Functional or diffusion MRI repetition time in seconds, null when non-MRI or unreported. |
| `acquisition_params` | `large_string` | Concise summary of sampling, sequence, gas or loading parameters. |
| `source_locator` | `large_string` | Source file or paper section locator for the condition. |
| `evidence_tier` | `large_string` | Provenance tier for the condition record. |
| `details` | `large_string` | JSON text retaining condition-specific parameters such as PEEP level, phase encoding or ontology IDs. |

## `field_definitions`

Variable dictionary harvested from BIDS `participants.json`, `*_events.json`, `channels.json`, `phenotype/*.json` and source codebooks to document columns and JSON keys inside `phenotype_details` and `details`.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset` | `large_string` | Stable HARP dataset key. |
| `target_table` | `large_string` | HARP table or supplementary scope described (`participants`, `events`, `trials`, `channels`, `sessions`, `phenotype_supplementary`). |
| `json_container` | `large_string` | JSON column holding the key (`phenotype_details` or `details`), or null for a top-level column. |
| `field_name` | `large_string` | Original source variable or column name. |
| `long_name` | `large_string` | Source `LongName` when supplied. |
| `description` | `large_string` | Source variable description. |
| `units` | `large_string` | Source measurement units when supplied. |
| `levels_json` | `large_string` | JSON map of coded categorical levels when supplied. |
| `term_url` | `large_string` | Ontology or external `TermURL` when supplied. |
| `source_file` | `large_string` | Upstream BIDS sidecar URL or codebook source. |
| `evidence_tier` | `large_string` | Provenance tier for the variable definition. |

## `study_evidence`

Field-level provenance rows linking study-design, condition-design and field-dictionary entries to verifiable source locators.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset` | `large_string` | Stable HARP dataset key. |
| `scope` | `large_string` | Record scope (`study`, `condition:<condition>`, or `field_dictionary`). |
| `field` | `large_string` | Attested field name. |
| `value` | `large_string` | Recorded value or verbatim excerpt attested by the source. |
| `source_locator` | `large_string` | Exact paper section, table, BIDS file or repository locator. |
| `evidence_tier` | `large_string` | Provenance tier (`primary_fulltext`, `bids_sidecar`, `source_documentation`, `adapter_observed`). |
| `source_url_or_path` | `large_string` | Permanent DOI, PMC, OpenNeuro, PhysioNet or repository-relative path. |

## `sensor_events`

Optional channel-scoped table for time-resolved signal artefacts and hardware faults, complementing run-level `sensor_qc`. Exposed automatically in DuckDB when `parquet/sensor_events.parquet` is present in a hosted or local edition. Core `kind` values are `rail_clip`, `dropout`, `flatline`, `strap_loose`, `motion_spike`, `saturation` and `disconnect`.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `large_string` | Run containing the artefact interval. |
| `event_number` | `int64` | One-based event index within `(run_id, source_channel, detector, detector_version)`. |
| `source_channel` | `large_string` | Stored channel column matching `channels.channel` (aligned with `sensor_qc.source_channel`). |
| `kind` | `large_string` | Controlled artefact or signal-fault label. |
| `onset_s` | `double` | Interval onset in seconds on `time_reference_id`. |
| `duration_s` | `double` | Interval duration in seconds (`>= 0`). |
| `severity` | `double` | Optional detector severity or confidence score. |
| `detector` | `large_string` | Detector or package name that produced the row. |
| `detector_version` | `large_string` | Detector version or source revision. |
| `source_clock_id` | `large_string` | Optional `channels.clock_id` for the assessed signal. |
| `time_reference_id` | `large_string` | Shared run time reference matching `runs.time_reference_id`. |
| `details` | `large_string` | Optional JSON text retaining detector-specific diagnostics. |

## `resp_events`

Optional run-scoped table for detected physiological breathing events, complementing cycle-level `breaths` while keeping raw source annotations in `events` untouched. Exposed automatically in DuckDB when `parquet/resp_events.parquet` is present in a hosted or local edition. Core `kind` values are `sigh`, `breath_hold`, `pause`, `burst`, `periodic_breathing`, `cough`, `swallow`, `apnoea` and `hypopnoea`.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `large_string` | Run containing the detected physiological event. |
| `event_number` | `int64` | One-based event index within `(run_id, detector, detector_version)`. |
| `kind` | `large_string` | Controlled physiological event label. |
| `onset_s` | `double` | Event onset in seconds on `time_reference_id`. |
| `duration_s` | `double` | Event duration in seconds (`>= 0`). |
| `onset_sd_s` | `double` | Optional onset uncertainty in seconds (for example posterior SD). |
| `score` | `double` | Optional detector confidence, probability or log-odds score. |
| `evidence_channels` | `large_string` | Comma-separated channel names supporting the detection. |
| `detector` | `large_string` | Detector or package name that produced the row. |
| `detector_version` | `large_string` | Detector version or source revision. |
| `time_reference_id` | `large_string` | Shared run time reference matching `runs.time_reference_id`. |
| `details` | `large_string` | Optional JSON text retaining amplitude, z-score or posterior summary fields. |
