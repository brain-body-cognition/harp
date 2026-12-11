# Respiratory waveform amplitude and physical volume

HARP can recover breathing timing from a thermistor, nasal pressure transducer or belt without measuring how many litres of air enter the lungs. An ADC gain, a waveform that looks like airflow, and a successful detector are not evidence of volumetric calibration. Only a source-documented volumetric flow measurement integrated in L/s supports tidal volume in litres.

## Correction of the frozen public core

The public v0.7 edition starts from public v0.6, pinned at Hugging Face revision `429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4`. It preserves native sample bytes, all historical respiratory-cycle timing, detector QC and relative depth. It removes unsupported absolute values, retaining the old signal integrals and peaks as explicitly relative, detector-scale proxies. These are not comparable physical quantities across instruments.

| Source | Historical values mislabelled litres | Physical measurement |
|---|---:|---|
| Apnea-ECG | 44,893 | Oronasal thermistor |
| CAP sleep | 36,962 | Nasal cannula/pressure; no demonstrated volumetric calibration |
| Challenge 2018 | 239,538 | Airflow-like signal recorded in µV |
| ds005418 | 2,596 | Unverified flow calibration (see HARP-E0002) |
| Perl 2019 | 15,032 | Nasal airflow in source units |
| PSG-IPA | 151,574 | Nasal pressure |
| UCDDB | 186,853 | Oronasal thermistor, despite nominal volume-flow header unit |
| **Total** | **677,448** | |

The 677,448 count is for volume integrals only. The corresponding inspiratory and expiratory peak fields were also relabelled for these breaths and for an additional 154,488 BOAS nasal-pressure breaths and 7,157 CAP Canula breaths whose archived litres were already null. Thus 839,093 values were moved to each of the two relative peak columns.

The 23,631 measurements from documented volumetric CPAP, PEEP and Canterbury sources remain eligible (not automatically accurate or QC-passing). There are 3,434,289 cycles in both the original and corrected edition. A hash of every unchanged breath field, including cycle keys, timing, excursion and QC, agreed across all rows (sum and XOR of row hashes). All waveform members remain referenced at the same pinned, immutable public snapshot; earlier versions are unchanged.

For unsupported channels, `vt_l` and absolute peak-flow fields `q_peak_in` and `q_peak_ex` are null even if `qc_pass` is true. The corresponding legacy relative values are retained as `integrated_signal_proxy`, `peak_signal_proxy_in` and `peak_signal_proxy_ex`. These refer to the detector's input scale (which may have been rescaled by historical preprocessing), not a new physical unit. `excursion` and dimensionless `depth_ratio` remain available. The historical `source_sensor` remains the detector family used at extraction time; the corrected channel metadata provides the actual physical source category. Deposition unit labels are preserved separately when changed to source units.

## Original-source examples

Same pinned Phrenic version (0.7.0 + 7c25f0c), same raw samples, same orientation option and detector sampling frequency. The old input classification is compared with the corrected physical classification, rather than comparing different versions of the detector.

| Source excerpt | Sensor | Old → corrected cycle count | Median rate (breaths/min) | Median litres, old → corrected |
|---|---|---:|---:|---:|
| Apnea-ECG a01r, 600–900 s | Thermistor | 41 → 44 | 14.162 → 14.760 | 0.295 → null |
| Same recording, same interval | Chest effort | 85 → 85 | 17.370 → 17.370 | null → null |
| PSG-IPA SN1, first 300 s | Nasal pressure | 102 → 104 | 19.898 → 20.138 | 243.885 → null |
| PEEP Subject01, rows 10,000:40,000 | Calibrated flow | 65 → 65 | 12.329 → 12.329 | 1.373 → 1.373 |
| CPAP Subject14 deep, full 57.41 s | Calibrated flow | 7 → 7 | 9.378 → 9.378 | 1.066 → 1.066 |

In all sample comparisons, applying the physical eligibility guard *alone* preserved every cycle boundary exactly. The changed counts in thermistor and pressure samples arose from correcting the sensor-specific detector input family. PSG-IPA was downsampled from 256 to 100 Hz in both paths. The native stored arrays were exactly equal to the source excerpt arrays. Full multi-channel cohort replay, with original source clocks, annotation and companion channels, has not been completed.

The simultaneous publisher volume signal provides a useful cross-check. On the CPAP sample, the median absolute discrepancy between extracted volume and publisher volume change during the extracted inspiration was 0.000065 L across seven breaths (r=.999997). On the PEEP sample it was 0.225 L across 65 breaths (r=.974), with extracted median 1.373 L versus publisher change median 1.616 L. Calibration eligibility therefore does not mean every detector estimate is accurate. In the frozen PEEP cohort 25 QC-passing estimates exceed 6 L (maximum 7.773 L); the 10.194 L maximum is QC-rejected. Two original source files were checked at those archived inspiration boundaries. Subject65 (930.890–941.404 s), whose archived 10.194 L estimate was QC-rejected, has only 2.426 L publisher volume change and 2.689 L positive-flow integral; that archived estimate clearly does not correspond to the source interval. Subject66 (753.359–759.344 s), whose archived 7.773 L estimate passes QC, has 8.457 L publisher volume change and 8.458 L positive-flow integral. The latter is supported by the distributed signal but is not proof of physiological validity in an occlusion/mask protocol. Preserve the recorded results and separately examine extreme-volume and occlusion handling in full replay. Source file SHA-256 receipts: Subject65 `c401fbb82c80aa919445ad6f128278a180234317475212109764abc025c127dd`; Subject66 `48fcf6582b8ad72e53de58bac2a4ae366dc61b7214c4bc26a6927de8f1401850`.

Original source evidence:

- [Apnea-ECG](https://physionet.org/content/apnea-ecg/1.0.0/): specifies thermistor airflow and chest/abdominal respiratory effort.
- [UCDDB](https://physionet.org/content/ucddb/1.0.0/): specifies the oronasal thermistor and uncalibrated effort gauges, overriding nominal L/min labels.
- [Challenge 2018](https://physionet.org/content/challenge-2018/1.0.0/) and [channel definitions](https://moody-challenge.physionet.org/2018/data/): AIRFLOW amplitude is µV.
- [PSG-IPA](https://physionet.org/content/psg-ipa/1.0.0/): nasal pressure recording at 256 Hz.
- [CAP Sleep](https://physionet.org/content/capslpdb/1.0.0/): source EDF transducer names describe nasal cannula and pressure.
- [Perl et al. 2019](https://doi.org/10.1038/s41562-019-0556-z): deposited nasal airflow values are in source units.
- [CPAP pressure/flow/circumference](https://physionet.org/content/pressure-flow-circum-cpap/1.0.0/) and [PEEP](https://physionet.org/content/respiratory-dataset/1.0.0/): source processed flow and volume columns carry L/s and L with documented pressure-to-flow measurement protocol.
- [Canterbury simulated obstruction flow protocol](https://physionet.org/content/simulated-obstructive-disease/1.0.0/): Clifton et al. (2023), DOI 10.13026/xczc-3662; 20 participants with graded simulated airway obstruction. The processed Venturi flow and volume columns use L/s and L.

Reproduce the samples with `PYTHONPATH=. python scripts/validate_volume_samples.py --source <source-root> --out <new-sample-dir>`. Put Apnea-ECG `a01r.hea` and `a01r.dat` at the source root, PSG-IPA `Resp_events/PSG/SN1_Respiration.edf` at `psg_ipa/SN1_Respiration.edf`, and the CPAP/PEEP processed source files at the pinned paths in `sources/source_locations.csv`. The sample script verifies both CPAP and PEEP file digests against the acquisition manifest, and checks the recorded SHA-256 receipts of the Apnea-ECG and PSG-IPA downloads.

## Build and release decision

```sh
python prepare_volume_correction.py frozen/data corrected-stage
python build_hard.py --source corrected-stage --out corrected-hard \
  --revision 429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4 \
  --version 0.7.0 --distribution public \
  --waveform-base https://huggingface.co/datasets/brain-body-cognition/harp-public/resolve/429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4/data
```

The initial canonical correction was rebuilt and opened successfully with shared-schema tooling 0.3.0rc1 (schema 0.3.0). That reader returned 3,434,289 breath rows, 23,631 eligible volume values, 677,448 relative integrals and 86,281 trials.

The released code uses HaRD 0.3.0. Verify the exact field mappings:

```sh
python verify_volume_correction.py --before frozen/data --after corrected-hard
```

The semantic correction removes false physical values and preserves historical detector timings. The unchanged timings, shape measures, candidate sighs and QC still reflect the historical detector input family. It is not a substitute for full original-source replay. Before releasing a newly extracted edition, run `reextract_phrenic_v06.py` using corrected source measurement semantics and original waveform sources; compare timing, shape, polarity, candidate sighs and extreme calibrated values separately. Restricted source cohorts have not been replayed in this environment. Canterbury source replay is an outstanding check; the published protocol supports physical eligibility but the excerpt validation covers CPAP and PEEP. The new HaRD result contract can expose explicitly defined respiratory rate and physically eligible volume summaries; adding an archive-wide result layer is separate work, not a justification for synthetic outcomes.

**Erratum for v0.6:** do not interpret `vt_l` or purported peak flow as absolute physiology in uncalibrated sources. Use source-specific relative measures or timing instead, and cite the pinned historic edition when reproducing its previous analyses. This erratum is corrected in v0.7, while the historical v0.6 data remain available at the original pinned revision.
