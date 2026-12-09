"""Schaefer et al. (2025): Experiment 4 blocks and Experiment 5 scan sections.

Experiment 1–3 phase/pupil pairs have no retained elapsed clock (invalid
samples already deleted); the separate Experiment 1–2 mm/time arrays do
not align. Experiment 5 preserves the sample grid but concatenates scans, without
a scan index. Single scans are unambiguous; nominal scan joins supported
by respiratory phase NaN padding are split into separate source-array
sections with boundary margins flagged. The one irregular-length
concatenated array remains in the raw source only.

Source: doi:10.1113/JP287205, OSF nk7zh (view-only link in the paper).
"""
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record

COHORT = Cohort(
    name="schaefer",
    title="Schaefer et al. (2025) Experiments 4–5 — breathing and pupil size",
    upstream="https://doi.org/10.1113/JP287205",
    access="CC BY 4.0; preprocessed data via article's OSF view-only link; raw on request",
    layout="data_exp4.mat and data_exp5.mat from OSF nk7zh",
    module="sl1309_schaefer",
    role="controlled breathing and visual-auditory MRI tasks; derived respiratory phase and pupil size",
    version="2025 paper OSF data",
    licence="CC BY 4.0 (OSF node metadata)",
)
CONDITIONS = {
    "NB": ("normal_breathing", None),
    "SB": ("slow_paced_breathing", 8.0),
    "FB": ("fast_paced_breathing", 16.0),
}
CHANNELS = {
    "respiratory_phase": ("respPhase", "degree", "derived respiratory phase from airflow"),
    "pupil_size_z": ("pupilSize", "z-score", "pupil size, participant-normalised"),
    "pupil_size_mm": ("pupilSizemm", "mm", "pupil size"),
    "pupil_size_px": ("pupilSizepx", "px", "pupil size"),
}
LANDMARKS = (
    "BreathMetrics airflow landmarks with linear interpolation: "
    "0° inhalation onset, 90° inhalation peak, "
    "180° exhalation onset, 270° exhalation peak."
)


def stage_exp4(source_dir: Path, stage_dir: Path) -> list:
    path = source_dir / "data_exp4.mat"
    data = loadmat(path, simplify_cells=True)["exp4"]
    run_ids = []
    for code, (condition, pace) in CONDITIONS.items():
        block = data[code]
        subject = np.asarray(block["subject"]).ravel()
        starts = np.r_[0, np.flatnonzero(np.diff(subject) != 0) + 1]
        ends = np.r_[starts[1:], len(subject)]
        ids = subject[starts]
        if len(np.unique(ids)) != len(ids):
            raise ValueError(f"{code}: participant blocks are non-contiguous")
        for start, end, pid in zip(starts, ends, ids, strict=True):
            # Each subject-condition is one five-minute recording; NaNs retain
            # the common sample grid. No interpolation or time compression.
            if not 18000 <= end - start <= 18500:
                raise ValueError(f"{code}: unexpected block length {end-start}")
            waves, metadata = {}, {}
            for name, (label, unit, measurement) in CHANNELS.items():
                values = np.asarray(block[label]).ravel()
                if len(values) != len(subject):
                    raise ValueError(f"{code}: source array lengths differ ({label})")
                waves[name] = values[start:end]
                metadata[name] = dict(source_label=label, unit=unit, measurement=measurement)
            person = f"exp4-{int(pid):03d}"
            key = f"{person}_{code}"
            run_ids.append(save_record(
                stage_dir,
                COHORT.name,
                key,
                person,
                condition,
                {60: (waves, metadata)},
                "respiratory_phase",
                source=f"{path.name}::{code}",
                quality="Source-preprocessed, aligned sample indices; NaNs retained",
                extract_breaths=False,
                polarity_evidence=LANDMARKS,
                run_fields=dict(
                    experiment=4,
                    source_condition=code,
                    source_run_type="source_single_block",
                    target_pace_bpm=pace,
                    respiratory_phase_anchor=LANDMARKS,
                ),
            ))
    return run_ids


# Paper: four nominally 10m15s scans; actual single-source arrays are
# 61,882 or 61,883 samples. For each multi-scan subject array, corroborate
# inferred joins against phase NaN padding independently of the arithmetic.
# A 1-second conservative margin flags potentially misassigned samples on
# both sides of each inferred split. All source values are retained in the
# sections, but time starts at the first stored sample, not known scan onset.
SCAN_SAMPLES = 61882
MARGIN_SAMPLES = 100
GROUPS = {"norm": "normosmia", "anos": "congenital_anosmia"}


def stage_exp5(source_dir: Path, stage_dir: Path) -> list:
    path = source_dir / "data_exp5.mat"
    data = loadmat(path, simplify_cells=True)["exp5"]
    run_ids = []
    for code, group in GROUPS.items():
        block = data[code]
        subject = np.asarray(block["subject"]).ravel()
        starts = np.r_[0, np.flatnonzero(subject[1:] != subject[:-1]) + 1]
        ends = np.r_[starts[1:], len(subject)]
        ids = subject[starts]
        if len(np.unique(ids)) != len(ids):
            raise ValueError(f"{code}: participant blocks are non-contiguous")
        channels = {name: np.asarray(block[label]).ravel() for name, (label, _, _) in CHANNELS.items()
                    if name != "pupil_size_mm"}
        if any(len(v) != len(subject) for v in channels.values()):
            raise ValueError(f"{code}: source sample grids do not match")
        phase = channels["respiratory_phase"]
        for start, end, pid in zip(starts, ends, ids, strict=True):
            start, end = int(start), int(end)
            length = end - start
            n = round(length / SCAN_SAMPLES)
            # One shortened concatenated array has no defensible scan joins.
            if not (1 <= n <= 4 and 0 <= length - n * SCAN_SAMPLES <= n):
                continue
            cuts = [start + round(length * k / n) for k in range(1, n)]
            if any(not np.isnan(phase[c - 2:c + 2]).all() for c in cuts):
                raise ValueError(f"{code}: nominal scan joins lack phase-NaN padding")
            offsets = [start, *cuts, end]
            for k, (s, e) in enumerate(zip(offsets[:-1], offsets[1:], strict=True), 1):
                waves = {name: values[s:e] for name, values in channels.items()}
                metadata = {name: dict(source_label=CHANNELS[name][0],
                                       unit=CHANNELS[name][1], measurement=CHANNELS[name][2])
                            for name in waves}
                margin = np.zeros(e - s, dtype="uint8")
                if k > 1:
                    margin[:MARGIN_SAMPLES] = 1
                if k < n:
                    margin[-MARGIN_SAMPLES:] = 1
                waves["boundary_margin"] = margin
                metadata["boundary_margin"] = dict(
                    unit="1",
                    measurement="1 within one second of inferred scan join; 0 elsewhere",
                    source_label="HARP derived boundary flag",
                )
                person = f"exp5-{int(pid):03d}"
                key = f"{person}_{code}_section{k:02d}"
                run_ids.append(save_record(
                    stage_dir,
                    COHORT.name,
                    key,
                    person,
                    f"visual_auditory_{group}",
                    {100: (waves, metadata)},
                    "respiratory_phase",
                    source=f"{path.name}::{code}",
                    quality="Source-preprocessed; NaNs retained; see run boundary provenance",
                    extract_breaths=False,
                    polarity_evidence=LANDMARKS,
                    run_fields=dict(
                        experiment=5,
                        source_condition=code,
                        source_group=group,
                        source_run_type=("source_single_scan" if n == 1
                                         else "source_concatenated_section"),
                        source_array_start_index=s,
                        source_array_end_index_exclusive=e,
                        source_section_index=k,
                        source_sections_in_subject=n,
                        source_boundary_uncertain=(n > 1),
                        source_boundary_margin_s=1.0 if n > 1 else 0.0,
                        source_boundary_evidence=(
                            "Single scan length 61882–61883 samples; actual scan onset not supplied"
                            if n == 1 else
                            "Nominal equal-length scan sections, internal joins corroborated by "
                            "phase-NaN padding; exact scan boundary and scan ID not supplied. "
                            "Exclude boundary_margin=1. Time relative to first stored sample."
                        ),
                        respiratory_phase_anchor=LANDMARKS,
                    ),
                ))
    return run_ids


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    return stage_exp4(source_dir, stage_dir) + stage_exp5(source_dir, stage_dir)
