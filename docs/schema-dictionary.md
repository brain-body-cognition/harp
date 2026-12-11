# HARP schema dictionary

HARP archives contain two layers: shared HaRD scientific relations in `tables/` and respiratory-physiology relations in `native/`. The [HaRD data dictionary](https://github.com/brain-body-cognition/hard/blob/main/docs/data-dictionary.md) defines the common datasets, study design, participant records, observations, measurements, conditions, sources, citations, evidence, events and release tables.

Use `dataset_id`, not a source-local dataset label; participant identity is scoped by `dataset_id` and source participant records preserve unresolved identities. Shared `participants` carries resolved participant context; HARP preserves original phenotype attributes (such as BMI, clinical group, instrument scores and family information) in `participant_record_keys.attrs_json`. Use `field_definitions` for source units and coded levels. Native `recording_sessions` retains session-specific demographics where supplied.

The native manifest specifies the tables and their exact Arrow schemas for each edition. The dictionary below describes the fields in the public HARP edition; optional source-specific columns and detector outputs can differ in independently built archives. Missing source values remain null. DuckDB shows Arrow `string` and `large_string` as `VARCHAR`.

```sql
SELECT * FROM releases;
DESCRIBE channels;
DESCRIBE breaths;
```

Save the common release identity and matching manifest with your analyses. Unlike the shared tables, native relations preserve respiratory-specific signals or source details.

## `runs`

One row per HARP recording run, keyed by `run_id`. Source-specific columns may be absent in other editions.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset_id` | `string` | Canonical source dataset key in `datasets`. |
| `dataset_version_id` | `string` | Canonical dataset-version key in `dataset_versions`. |
| `participant_record_id` | `string` | Source participant-record key in `participant_records`; not necessarily a verified person identity. |
| `observation_unit_id` | `string` | Canonical observation unit in `observation_units`. |
| `source_id` | `string` | Source provenance key in `sources`. |
| `recording_session_id` | `string` | HARP recording-session key in `recording_sessions`; not necessarily a verified participant visit. |
| `condition_id` | `string` | Canonical condition key in `conditions`. |
| `run_id` | `string` | Stable HARP recording key. |
| `waveform` | `string` | Relative path to the run's waveform Parquet file. |
| `fs_hz` | `double` | Run-level sampling rate in hertz. Consult `channels.fs_hz` for each signal's rate. |
| `n_samples` | `int64` | Run-level sample count. |
| `start_s` | `double` | First-sample time in seconds on the run reference. |
| `last_sample_s` | `double` | Last-sample time in seconds on the run reference. |
| `duration_s` | `double` | Recorded duration in seconds. |
| `channels` | `string` | JSON text listing channels represented in the run. |
| `units` | `string` | JSON text mapping source channel labels to unit strings. |
| `extractor_revision` | `string` | Extractor source revision used for derived measures. |
| `age_source_at_record` | `string` | Age provenance associated with the recording. |
| `first_sample_to_scan_start_s` | `double` | First-sample offset from MRI scan start in seconds, when known. |
| `source_original_rate_hz` | `double` | Original source sampling rate in hertz. |
| `experiment` | `double` | Source experiment index. |
| `source_condition` | `string` | Original source condition label. |
| `source_run_type` | `string` | Original run-type label. |
| `target_pace_bpm` | `double` | Source-targeted breathing pace in breaths/minute. |
| `respiratory_phase_anchor` | `string` | Source-defined respiratory phase anchor. |
| `source_group` | `string` | Source cohort or group label. |
| `source_array_start_index` | `double` | Start index in source array. |
| `source_array_end_index_exclusive` | `double` | Exclusive end index in source array. |
| `source_section_index` | `double` | Source recording section index. |
| `source_sections_in_subject` | `double` | Source count of sections associated with a source subject. |
| `source_boundary_uncertain` | `bool` | Whether source section boundary is uncertain. |
| `source_boundary_margin_s` | `double` | Margin of source boundary uncertainty in seconds. |
| `source_boundary_evidence` | `string` | Evidence for segmentation boundary. |
| `task_block` | `double` | Source task-block number. |
| `source_block` | `double` | Source block index. |
| `source_trial` | `double` | Source trial index. |
| `source_nominal_stimulus_duration_s` | `double` | Nominal stimulus duration in seconds from source. |
| `source_time_reference` | `string` | Source definition of time reference. |
| `source_publication_final_n` | `double` | Source paper's reported final sample size. |
| `source_archive_n` | `double` | Source archive sample size. |
| `stimulus` | `string` | Source stimulus description or label. |
| `source_session` | `string` | Source session label. |
| `source_n_respiration` | `double` | Source respiration sample count. |
| `source_n_ecg` | `double` | Source ECG sample count. |
| `source_n_pupil` | `double` | Source pupil sample count. |
| `source_aligned_start_s` | `double` | Start time after source-provided alignment. |
| `source_tail_padding_samples` | `double` | Source tail padding sample count. |
| `source_harp_run_id` | `string` | Run identifier in the original HARP source snapshot. |
| `experiment_day` | `int64` | Source experiment day. |
| `pupil_clock_alignment` | `string` | Source-pupil clock alignment description. |
| `protocol_ordinal_valid` | `bool` | Whether protocol ordering is valid. |
| `sync_wdq_markers` | `double` | WDQ marker count in source alignment. |
| `sync_pupil_markers` | `double` | Pupil marker count in source alignment. |
| `sync_matched_markers` | `double` | Matched marker count. |
| `sync_offset_s` | `double` | Estimated alignment offset in seconds. |
| `sync_slope` | `double` | Estimated alignment slope. |
| `sync_max_abs_residual_s` | `double` | Maximum absolute alignment residual in seconds. |
| `sync_rms_residual_s` | `double` | Root-mean-square alignment residual in seconds. |
| `sync_raw_max_abs_difference_s` | `double` | Maximum absolute difference prior to alignment in seconds. |
| `sync_candidate_marker_count` | `double` | Candidate marker count for source alignment. |
| `source_session_number` | `int64` | Source session number. |
| `source_release` | `string` | Source release label. |
| `pupil_signal_present` | `bool` | Whether a pupil signal is present. |
| `source_day2_drug_code` | `int64` | Source-coded day-two drug condition. |
| `day2_drug_group` | `string` | Harmonised day-two drug group label. |
| `wdq_marker_count` | `int64` | Count of WDQ source markers. |
| `eyelink_marker_count` | `int64` | Count of EyeLink source markers. |
| `marker_metadata_status` | `string` | Status of source marker metadata. |
| `cogent_row_count` | `int64` | Count of Cogent source rows. |
| `trial_alignment_status` | `string` | Source trial-alignment status. |
| `eye_sync_status` | `string` | Eye signal synchronisation status. |
| `eye_sync_n_markers` | `int64` | Eye synchronisation marker count. |
| `eye_clock_offset_s` | `double` | Eye clock alignment offset in seconds. |
| `eye_clock_scale` | `double` | Eye clock alignment scale factor. |
| `eye_sync_residual_rms_s` | `double` | Eye clock alignment RMS residual in seconds. |
| `eye_sync_residual_max_s` | `double` | Maximum eye clock alignment residual in seconds. |
| `eye_sync_offset_only_max_s` | `double` | Maximum residual after offset-only eye clock alignment in seconds. |
| `time_reference_id` | `string` | Canonical time reference key in `time_references`. |

## `recording_sessions`

HARP recording-session context. Join to runs on `recording_session_id`; common participant and session keys may be null when no verified identity or visit link exists.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `recording_session_id` | `string` | HARP recording-session key in `recording_sessions`; not necessarily a verified participant visit. |
| `dataset_id` | `string` | Canonical source dataset key in `datasets`. |
| `participant_record_id` | `string` | Source participant-record key in `participant_records`; not necessarily a verified person identity. |
| `session_id` | `string` | Verified shared session key where available; join `sessions` on `(dataset_id, participant_id, session_id)`. |
| `participant_id` | `string` | Participant key within the dataset, where resolved; join shared participants on `(dataset_id, participant_id)`. |
| `session_basis` | `string` | Evidence or rule used to define the session link. |
| `session_details` | `string` | Source session details as JSON text. |
| `age_years` | `double` | Age in years at the associated recording session, when supplied. |
| `sex` | `string` | Source-coded sex value. |
| `bmi` | `double` | Body mass index in kg/m², when supplied. |
| `height_cm` | `double` | Height in centimetres, when supplied. |
| `weight_kg` | `double` | Body mass in kilograms, when supplied. |

## `channels`

One row per waveform column in a run; join on `(run_id, channel)` and consult `measurement_id` for its acquired measurement definition. Each channel has its own clock, sample count and rate.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `measurement_id` | `string` | Canonical measurement key in `measurements`. |
| `source_id` | `string` | Source provenance key in `sources`. |
| `time_reference_id` | `string` | Canonical time reference key in `time_references`. |
| `run_id` | `string` | Run containing the signal. |
| `channel` | `string` | Stored waveform column name. |
| `fs_hz` | `double` | Native channel sampling frequency in hertz. |
| `n_samples` | `int64` | Number of samples in this channel. |
| `waveform` | `string` | Relative Parquet path containing the channel. |
| `unit` | `string` | Stored signal unit, physical only when documented; otherwise native source or relative units. |
| `standard_name` | `string` | Harmonised signal name. |
| `source_label` | `string` | Original source channel label. |
| `clock_id` | `string` | Source clock identity when recorded. |
| `time_zero` | `string` | Description of the channel time origin. |
| `start_s` | `double` | First-sample time in seconds. |
| `time_column` | `string` | Stored sample-time column for an irregular grid. Null for a regular grid. |
| `polarity_evidence` | `string` | Evidence for the stored signal polarity. |
| `prefilter` | `string` | Source acquisition or preprocessing filter description. |
| `scale` | `double` | Multiplicative conversion applied to stored samples where supported. |
| `offset` | `double` | Additive conversion applied to stored samples where supported. |
| `digital_min` | `double` | Minimum recorded digital value where declared. |
| `digital_max` | `double` | Maximum recorded digital value where declared. |
| `transducer` | `string` | Source transducer description. |
| `missing_code` | `double` | Stored sample code representing missing data, when defined. |
| `measurement` | `string` | Measurement family or channel interpretation. |
| `source_column` | `string` | Column name in the upstream source. |
| `upstream_declared_unit` | `string` | Upstream unit label retained when interpretation was corrected. |
| `source_n_samples` | `double` | Source-reported sample count. |
| `source_member` | `string` | Physical source member locator. |
| `source_release_clock` | `string` | Clock reference in the source release. |
| `source_unit` | `string` | Unit label in the original source. |
| `calibration_evidence` | `string` | Evidence supporting the channel's physical calibration or lack thereof. |
| `source_clock` | `string` | Source clock identity. |
| `nonfinite_fraction` | `double` | Fraction of non-finite samples. |
| `zero_fraction` | `double` | Fraction of zero samples. |
| `usable_waveform` | `bool` | Whether the waveform is usable according to source/channel checks. |
| `clock_alignment_status` | `string` | Status of the channel clock alignment. |
| `calibration_source` | `string` | Locator or basis for calibration evidence. |
| `volumetric_flow_calibrated` | `bool` | Whether the channel has source-backed eligibility for physical volumetric flow. |

For a regular channel, sample time is `start_s + sample_index / fs_hz`. Where `time_column` is supplied, `Archive.read_waveform` uses the explicit sample times and canonical time reference. The unit `source units` indicates that a physical calibration is not established.

## `sensor_qc`

Source and detector quality summaries associated with a run and source channel, where computed.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `string` | Run assessed. |
| `source_channel` | `string` | Source channel assessed. |
| `hardware_passband` | `string` | Documented hardware frequency range. |
| `nonfinite_fraction` | `double` | Fraction of non-finite samples, from 0 to 1. |
| `source_quality` | `string` | Source or signal quality classification. |
| `polarity_evidence` | `string` | Evidence for channel polarity. |
| `observed_fraction` | `double` | Fraction of the expected recording observed, from 0 to 1. |
| `exact_zero_fraction` | `double` | Fraction of samples exactly equal to zero. |
| `clip_fraction` | `double` | Fraction flagged as clipped, from 0 to 1. |
| `detector_flags` | `string` | JSON or text flags from signal checks. |
| `minimum_nonzero_flow_l_s` | `double` | Minimum non-zero flow threshold in litres per second. |
| `loose_fraction` | `double` | Fraction meeting the loose source-quality criterion. |
| `detector_fs_hz` | `double` | Sampling rate used by the detector in hertz. |
| `native_rail_fraction` | `double` | Fraction of samples at a documented digital rail. |
| `qc_status` | `string` | Run-level classification from phrenic cohort QC (`pass`, `advisory`, `warning`, or `unusable`). |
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
| `cross_channel_coherence_json` | `string` | JSON mapping of per-channel coherence at the respiratory fundamental frequency. |
| `polarity_status` | `string` | Polarity inference outcome recorded by phrenic (`verified`, `inferred`, `ambiguous`, or `unknown`). |
| `rsa_alignment` | `double` | Cardiac respiratory-sinus-arrhythmia alignment score when companion ECG or PPG is present. |
| `rsa_phase_lag_s` | `double` | Estimated cardiac RSA phase lag in seconds when companion ECG or PPG is present. |
| `qc_warnings` | `string` | JSON list of run-level QC warnings from phrenic. |
| `qc_advisories` | `string` | JSON list of run-level QC advisories from phrenic. |

## `event_details`

Source-specific details for events whose times have been placed on a canonical HaRD clock. Join `events` using `event_id` for onset, duration, response time and time reference.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `event_id` | `string` | Canonical timed event key in `events`. |
| `run_id` | `string` | Run containing the event. |
| `event_number` | `int64` | Event order within the run. |
| `kind` | `string` | Source or harmonised event label. |
| `response_accuracy` | `string` | Source-coded response accuracy. |
| `details` | `string` | JSON text retaining source-specific event fields. |

## `breaths`

One extracted breath cycle per row; `run_id`, source channel, segment and breath number identify its source sequence. Direct respiratory detector output is from phrenic; indirect imaging-derived breath cycles use neuroresp. Exact extractor versions are retained per row.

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
| `vt_l` | `double` | Tidal volume in litres only where source-backed volumetric calibration supports it. |
| `clipped` | `bool` | Whether the breath signal is flagged as clipped. |
| `polarity_known` | `string` | Polarity status recorded for the measurement. |
| `source_sensor` | `string` | Canonical sensor family used for extraction. |
| `segment` | `int64` | Segment index when a run contains separate signal sections. |
| `tptif_ti` | `double` | Inspiratory peak time within the active inspiratory lobe, divided by lobe duration, unitless. |
| `tptef_te` | `double` | Expiratory peak time within the active expiratory lobe, divided by lobe duration, unitless. |
| `peak_timing_asym` | `double` | Inspiratory peak-time fraction minus expiratory peak-time fraction, unitless. |
| `flatness_in` | `double` | Mean inspiratory flow divided by peak inspiratory flow over the active lobe, unitless. |
| `flatness_ex` | `double` | Mean expiratory flow magnitude divided by peak expiratory flow magnitude over the active lobe, unitless. |
| `q_peak_in` | `double` | Peak inspiratory flow in litres per second only where source-backed volumetric flow calibration supports it. |
| `q_peak_ex` | `double` | Peak expiratory flow magnitude in litres per second only where source-backed volumetric flow calibration supports it. |
| `log_peak_flow_ratio` | `double` | Natural logarithm of inspiratory peak flow divided by expiratory peak flow, unitless. |
| `etco2` | `double` | End-tidal CO2 value in the capnogram's physical or source unit. |
| `etco2_time_s` | `double` | Time of the end-tidal CO2 point in seconds. |
| `phase3_slope` | `double` | Alveolar plateau slope on capnogram traces. |
| `start_s_hdi_lo` | `double` | Lower bound of the heuristic breath-onset timing interval in seconds. |
| `start_s_hdi_hi` | `double` | Upper bound of the heuristic breath-onset timing interval in seconds. |
| `insp_end_s_hdi_lo` | `double` | Lower bound of the heuristic inspiration-end timing interval in seconds. |
| `insp_end_s_hdi_hi` | `double` | Upper bound of the heuristic inspiration-end timing interval in seconds. |
| `depth_ratio` | `double` | Relative breath depth ratio on the detector's input scale. |
| `duration_ratio` | `double` | Relative duration ratio on the detector's time scale. |
| `is_sigh` | `bool` | Detector-classified sigh flag. |
| `sigh_confidence` | `double` | Detector-specific confidence for the sigh classification. |
| `sigh_strength` | `double` | Detector-specific relative sigh strength. |
| `post_sigh_pause_s` | `double` | Post-sigh pause duration in seconds. |
| `in_burst` | `bool` | Detector-classified burst membership. |
| `burst_id` | `int64` | Detector-specific burst index. |
| `has_inh_pause` | `bool` | Detector-classified inhalation pause flag. |
| `has_exp_pause` | `bool` | Detector-classified exhalation pause flag. |
| `event_censored` | `bool` | Whether event estimation was censored by detector or recording limits. |
| `censored_reason` | `string` | Recorded reason for censoring. |
| `qc_flags` | `string` | Comma-separated cycle-level QC flags when flagged, empty string otherwise. |
| `qc_pass` | `bool` | Whether the breath passes phrenic cycle-level quality checks. |
| `source_channel` | `string` | Stored HARP channel name used for breath timing. |
| `source_clock_id` | `string` | Matching `channels.clock_id` for `source_channel`. |
| `time_reference_id` | `string` | Canonical time reference key in `time_references`. |
| `extractor` | `string` | Extractor package name (`phrenic` for direct sensors, `neuroresp` for indirect recovery). |
| `extractor_version` | `string` | Semantic version and commit hash of the extractor build. |
| `integrated_signal_proxy` | `double` | Historical relative detector-scale integral retained for uncalibrated channels; not litres. |
| `peak_signal_proxy_in` | `double` | Historical relative detector-scale inspiratory peak retained for uncalibrated channels; not litres per second. |
| `peak_signal_proxy_ex` | `double` | Historical relative detector-scale expiratory peak retained for uncalibrated channels; not litres per second. |

Tidal volume and absolute flow require source-backed calibration independently of detector QC. Relative detector values are preserved in the three proxy fields rather than labelled in litres or litres per second. `excursion` and the CO₂ fields retain their source-defined units. A `qc_pass` indicates detector quality, not volumetric eligibility. See [measurement calibration](volume-measurement-correction.md).

## `trials`

HARP source-specific trial rows, associated with canonical trial observation units. Time fields are in seconds on their documented run reference.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `observation_unit_id` | `string` | Canonical observation unit in `observation_units`. |
| `dataset_id` | `string` | Canonical source dataset key in `datasets`. |
| `source_id` | `string` | Source provenance key in `sources`. |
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

## `study_metadata`

Optional source-curated specialist study-method descriptions. Join `studies` using `study_id` for study identity, and use `dataset_id` to associate runs. Population, clinical status, setting and eligibility are recorded in the shared `populations` relation when supplied. Study-level calibration summary is not proof of calibrated flow for every channel.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `dataset_id` | `string` | Canonical source dataset key in `datasets`. |
| `study_id` | `string` | Canonical study key in `studies`. |
| `source_id` | `string` | Source provenance key in `sources`. |
| `distribution` | `large_string` | Distribution scope (`public` or `local_completion`). |
| `citation_keys` | `large_string` | Source-register citation keys; use HaRD's linked citation API rather than parsing this field. |
| `source_url` | `large_string` | Canonical upstream dataset URL. |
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
| `preprocessing_notes` | `large_string` | Documented upstream filtering, resampling, polarity or event-alignment notes. |
| `source_locator` | `large_string` | Primary section, table or BIDS file locator for the study record. |
| `evidence_tier` | `large_string` | Highest provenance tier (`primary_fulltext`, `bids_sidecar`, `source_documentation`, `adapter_observed`). |
| `details` | `large_string` | JSON text holding study-specific apparatus, ethics or protocol metadata. |

## `condition_metadata`

Optional source-curated condition methods. Join `conditions` using `condition_id` for canonical condition labels and protocols, and `tasks` through `conditions.task_id` for source task descriptions and instructions where supplied.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `condition_id` | `string` | Canonical condition key in `conditions`. |
| `dataset_id` | `string` | Canonical source dataset key in `datasets`. |
| `source_id` | `string` | Source provenance key in `sources`. |
| `distribution` | `large_string` | Distribution scope (`public` or `local_completion`). |
| `breathing_regime` | `large_string` | Controlled breathing regime (`spontaneous`, `breath_hold`, `paced`, `gas_challenge`, `mechanical_load`, `voluntary_pattern`, `sleep`, `perioperative_ventilation`, `mixed`). |
| `task_domain` | `large_string` | Controlled task domain (`rest`, `cognitive`, `motor`, `naturalistic`, `sensory_localiser`, `sleep`, `clinical_monitoring`, `respiratory_challenge`, `speech_and_movement`, `ambulatory`, `diffusion_mri`). |
| `co_modalities` | `large_string` | Comma-separated co-recorded modalities active in this condition. |
| `mri_tr_s` | `double` | Functional or diffusion MRI repetition time in seconds, null when non-MRI or unreported. |
| `acquisition_params` | `large_string` | Concise summary of sampling, sequence, gas or loading parameters. |
| `source_locator` | `large_string` | Source file or paper section locator for the condition. |
| `evidence_tier` | `large_string` | Provenance tier for the condition record. |
| `details` | `large_string` | JSON text retaining condition-specific parameters such as PEEP level, phase encoding or ontology IDs. |

## `sensor_events`

Optional time-resolved signal artefacts and hardware faults, complementing `sensor_qc`. Core kinds include `rail_clip`, `dropout`, `flatline`, `strap_loose`, `motion_spike`, `saturation` and `disconnect`.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `string` | Run containing the artefact interval. |
| `event_number` | `int64` | One-based event index within `(run_id, source_channel, detector, detector_version)`. |
| `source_channel` | `string` | Stored channel column matching `channels.channel` (aligned with `sensor_qc.source_channel`). |
| `kind` | `string` | Controlled artefact or signal-fault label. |
| `onset_s` | `double` | Interval onset in seconds on `time_reference_id`. |
| `duration_s` | `double` | Interval duration in seconds (`>= 0`). |
| `severity` | `double` | Optional detector severity or confidence score. |
| `detector` | `string` | Detector or package name that produced the row. |
| `detector_version` | `string` | Detector version or source revision. |
| `source_clock_id` | `string` | Optional `channels.clock_id` for the assessed signal. |
| `time_reference_id` | `string` | Canonical time reference key in `time_references`. |
| `details` | `string` | Optional JSON text retaining detector-specific diagnostics. |

## `resp_events`

Optional detected physiological breathing events, complementing cycle-level `breaths`. Core kinds include `sigh`, `breath_hold`, `pause`, `burst`, `periodic_breathing`, `cough`, `swallow`, `apnoea` and `hypopnoea`.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `string` | Run containing the detected physiological event. |
| `event_number` | `int64` | One-based event index within `(run_id, detector, detector_version)`. |
| `kind` | `string` | Controlled physiological event label. |
| `onset_s` | `double` | Event onset in seconds on `time_reference_id`. |
| `duration_s` | `double` | Event duration in seconds (`>= 0`). |
| `onset_sd_s` | `double` | Optional onset uncertainty in seconds (for example posterior SD). |
| `score` | `double` | Optional detector confidence, probability or log-odds score. |
| `evidence_channels` | `string` | Comma-separated channel names supporting the detection. |
| `detector` | `string` | Detector or package name that produced the row. |
| `detector_version` | `string` | Detector version or source revision. |
| `time_reference_id` | `string` | Canonical time reference key in `time_references`. |
| `details` | `string` | Optional JSON text retaining amplitude, z-score or posterior summary fields. |

## Optional unplaced source events

When source events cannot be attached to a canonical time reference, a locally compiled archive may include `unplaced_events`. Such rows retain original event fields and their observation/source links without inventing clock alignment; do not treat them as placed events in `events`.

## Source evidence

The shared `field_definitions`, `assertions`, `evidence_documents`, `sources`, `derivations` and `field_provenance` reader view expose source claims and archive transformations. [Study methods](study-designs.md) and [field provenance](field-provenance.md) give concrete queries. For original source citation records use the shared HaRD citation API.
