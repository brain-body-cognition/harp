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

Rebuilt partitions also record `neuroresp_version`, `source_channel` (the
stored sample column), and `source_clock_id` (the matching `channels.clock_id`).
For the original public partitions, join `sensor_qc.source_channel` to
`channels.channel` within the run. The extractor commit in `runs.extractor_revision`
identifies neuroresp 0.1.1 for this edition.

| Column | Arrow type | Meaning and unit |
|---|---|---|
| `run_id` | `string` | Run containing the extracted breath. |
| `breath_number` | `int64` | Breath sequence number within its source or segment. |
| `start_s` | `double` | Breath start time in seconds. |
| `insp_peak_s` | `double` | Inspiratory peak time in seconds. |
| `insp_end_s` | `double` | Inspiratory end time in seconds. |
| `exp_start_s` | `double` | Expiratory start time in seconds. |
| `exp_peak_s` | `double` | Expiratory peak time in seconds. |
| `exp_end_s` | `double` | Expiratory end time in seconds. |
| `end_s` | `double` | Breath end time in seconds. |
| `duration_s` | `double` | Breath duration in seconds. |
| `inst_rate_bpm` | `double` | Instantaneous respiratory rate in breaths per minute. |
| `ti_s` | `double` | Inspiratory time in seconds. |
| `te_active_s` | `double` | Active expiratory time in seconds. |
| `inh_pause_s` | `double` | Inspiratory pause duration in seconds. |
| `exp_pause_s` | `double` | Expiratory pause duration in seconds. |
| `duty_cycle` | `double` | Inspiratory-time proportion of the breath, unitless. |
| `ie_ratio` | `double` | Active inspiratory time divided by active expiratory time, unitless. |
| `tptif_ti` | `double` | Inspiratory peak time within the active inspiratory lobe, divided by lobe duration, unitless. |
| `tptef_te` | `double` | Expiratory peak time within the active expiratory lobe, divided by lobe duration, unitless. |
| `peak_timing_asym` | `double` | Inspiratory peak-time fraction minus expiratory peak-time fraction, unitless. |
| `flatness_in` | `double` | Mean inspiratory flow divided by peak inspiratory flow over the active lobe, unitless. |
| `flatness_ex` | `double` | Mean expiratory flow magnitude divided by peak expiratory flow magnitude over the active lobe, unitless. |
| `log_peak_flow_ratio` | `double` | Natural logarithm of inspiratory peak flow divided by expiratory peak flow, unitless. |
| `q_peak_in` | `double` | Inspiratory peak flow in the channel's stored physical or source unit. |
| `q_peak_ex` | `double` | Expiratory peak flow in the channel's stored physical or source unit. |
| `vt_l` | `double` | Tidal volume in litres when calibration supports volume estimation. |
| `vt_ti_l_s` | `double` | Tidal volume divided by inspiratory time, in litres per second. |
| `source` | `string` | Signal or extraction source for the estimate. |
| `segment` | `int64` | Segment index when a run contains separate signal sections. |
| `polarity_known` | `string` | Polarity status recorded for the measurement. |
| `clipped` | `bool` | Whether the breath signal is flagged as clipped. |
| `measurement` | `string` | Measurement family used to derive the cycle. |
| `source_quality_eligible` | `bool` | Whether the breath meets the recorded source-quality rule. |
| `mid_turning_s` | `double` | Mid-cycle turning-point time in seconds. |
| `excursion` | `double` | Signal excursion in the channel's physical or source unit. |
| `rise_fraction` | `double` | Time from the local minimum before a waveform peak to the peak, divided by the interval from that minimum to the following local minimum, unitless. |
| `time_reference_id` | `string` | Time reference shared with the source waveform and events. |

`q_peak_*` and `excursion` are in the unit given by the matching
`channels.unit` row. `vt_l` and `vt_ti_l_s` are filled where the source
records calibrated flow or volume. For calibrated flow, `vt_l` is the integrated
inspired volume and `vt_ti_l_s` is mean inspiratory flow.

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
| `neuroresp_version` | `large_string` | Extractor package version. |
| `created_utc` | `large_string` | Release creation time in ISO 8601 UTC format. |
| `n_datasets` | `int64` | Number of source datasets. |
| `n_runs` | `int64` | Number of recording runs. |
| `n_hours` | `double` | Total recorded hours. |
| `n_breaths` | `int64` | Number of extracted breath rows. |
| `n_trials` | `int64` | Number of trial rows. |

Save the `_harp_release` row with your results. `SELECT * FROM _harp_release`
gives the exact version, schema fingerprint and totals of the release you
analysed.
