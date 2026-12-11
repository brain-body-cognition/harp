"""Write lossless native sample grids and extract breath timing for one recording.

A staged record is a directory named after its run identifier. It holds one
Parquet file per native sampling rate, `record.json` with the run, channel,
sensor-QC, participant and session rows, and optional `breaths.parquet`,
`events.parquet`, `trials.parquet` and `trials_extra.parquet` tables. Any other
file in the directory is carried into `supplementary/<dataset>/<run_id>/` of
the expanded archive.
"""

from __future__ import annotations

import json
import math
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from hard_data.readers.physiology import edf_grids

from event_tables import build_event_table, write_resp_events, write_sensor_events
from harp_adapters.calibration import channel_metadata, dataset_from_run, source_sensor, volumetric_factor, enforce_volume_eligibility

BATCH_ROWS = 131072
CORE_TRIAL_COLUMNS = (
    "dataset",
    "run_id",
    "trial_number",
    "trial_type",
    "onset_s",
    "duration_s",
    "response_time_s",
    "response_accuracy",
    "details",
    "block_number",
    "trial_source",
)
_POLARITY_VALUES = {"true", "false", "assumed"}
_DIRECT_RESP_SENSORS = {
    "airflow",
    "nasal_pressure",
    "capnogram",
    "rip",
    "rip_chest",
    "rip_abdomen",
    "belt",
    "ac_belt",
    "impedance",
    "thermistor",
    "mri_b0",
}
_DIRECT_FLOW_SENSORS = {"airflow", "nasal_pressure"}
_COMPANION_SENSORS = {"ecg", "ppg", "spo2", "motion"}


def extractor_revision(package_name: str = "phrenic") -> str:
    """Name the installed extractor build, by pinned commit when installed from one."""
    from importlib.metadata import PackageNotFoundError

    try:
        package = distribution(package_name)
    except PackageNotFoundError:
        return f"{package_name} uninstalled"
    origin = json.loads(package.read_text("direct_url.json") or "{}")
    url = origin.get("url", "")
    if "/archive/" in url:
        return url.rsplit("/", 1)[-1].removesuffix(".tar.gz")
    commit = origin.get("vcs_info", {}).get("commit_id")
    if commit:
        return commit
    return f"{package_name} {package.version}"


def extractor_version_label(package_name: str = "phrenic") -> str | None:
    """Return concise semantic+commit version label such as '0.7.0+7c25f0c'."""
    from importlib.metadata import PackageNotFoundError

    try:
        package = distribution(package_name)
    except PackageNotFoundError:
        return None
    origin = json.loads(package.read_text("direct_url.json") or "{}")
    url = origin.get("url", "")
    commit = origin.get("vcs_info", {}).get("commit_id")
    if not commit and "/archive/" in url:
        commit = url.rsplit("/", 1)[-1].removesuffix(".tar.gz")
    if commit:
        return f"{package.version}+{commit[:7]}"
    return package.version


PHRENIC_REVISION = extractor_revision("phrenic")
PHRENIC_VERSION = extractor_version_label("phrenic")
NEURORESP_VERSION = extractor_version_label("neuroresp")
REVISION = PHRENIC_REVISION


def _delta_clock_columns(table: pa.Table, explicit: tuple[str, ...] = ()) -> list[str]:
    chosen = set(explicit)
    for field in table.schema:
        if pa.types.is_integer(field.type) and (
            field.name in {"time_ms", "time_us", "time_ns", "timestamp_ms", "tracker_time_ms", "eyelink_time_ms"}
            or field.name.endswith(("_time_ms", "_time_us", "_time_ns", "_ticks"))
        ):
            chosen.add(field.name)
    return [name for name in table.column_names if name in chosen]


def write_verified_grid(path: Path, waves: dict, *, delta_columns: tuple[str, ...] = ()) -> int:
    """Write one sampling grid and confirm every stored sample equals its source value.

    Integer tracker-clock columns (such as `eyelink_time_ms` or `tracker_time_ms`)
    use standard Parquet v2 `DELTA_BINARY_PACKED` encoding so monotonic integer
    clocks compress ~1,000x tighter than drift-scaled float64 timestamps while
    staying bit-exact lossless across PyArrow and DuckDB.
    """
    table = pa.table(waves)
    delta_cols = _delta_clock_columns(table, delta_columns)
    if delta_cols:
        dict_cols = [name for name in table.column_names if name not in delta_cols]
        pq.write_table(
            table,
            path,
            compression="zstd",
            row_group_size=BATCH_ROWS,
            data_page_version="2.0",
            use_dictionary=dict_cols if dict_cols else False,
            column_encoding={name: "DELTA_BINARY_PACKED" for name in delta_cols},
        )
    else:
        pq.write_table(table, path, compression="zstd", row_group_size=BATCH_ROWS)
    for index, batch in enumerate(pq.ParquetFile(path).iter_batches(batch_size=BATCH_ROWS)):
        for column in range(batch.num_columns):
            stored = batch.column(column).to_numpy(zero_copy_only=False)
            source = table.column(column).slice(index * BATCH_ROWS, len(batch)).to_numpy()
            if not np.array_equal(stored, source, equal_nan=True):
                raise ValueError(f"{path.name}: waveform changed during storage")
    return table.num_rows


def _normalise_polarity(polarity_known) -> str:
    if isinstance(polarity_known, bool):
        return "true" if polarity_known else "false"
    value = str(polarity_known).strip().lower()
    if value not in _POLARITY_VALUES:
        raise ValueError(f"polarity_known must be one of {sorted(_POLARITY_VALUES)}, got {polarity_known!r}")
    return value


def sensor_kind_for_channel(channel_name: str, info: dict | None = None, *, flow: bool = False) -> str | None:
    """Map HARP channel metadata onto a phrenic.detect_respiration channel key."""
    meta = info or {}
    std = str(meta.get("standard_name") or "").strip().lower()
    name = str(channel_name or "").strip().lower()
    meas = str(meta.get("measurement") or "").strip().lower()
    unit = str(meta.get("unit") or "").strip().lower()
    prefilter = str(meta.get("prefilter") or meta.get("hardware_passband") or "").strip().lower()
    tokens = {std, name}
    text = " ".join(part for part in (std, name, meas) if part)

    physical = source_sensor(meta.get("dataset") or dataset_from_run(meta.get("run_id")), channel_name, meta)
    if physical:
        return "airflow" if physical == "airflow_proxy" else physical
    if std == "airflow_proxy":
        return "airflow"  # morphology only; absolute volume is gated separately
    if std == "thermistor" or "thermistor" in meas:
        return "thermistor"
    if flow:
        if "pressure" in text or "cannula" in text or "canula" in text:
            return "nasal_pressure"
        if "therm" in text:
            return "thermistor"
        return "airflow"

    if any(k in tokens for k in ("carbon_dioxide", "capnogram", "co2", "etco2")) or "capno" in text:
        return "capnogram"
    if any(k in tokens for k in ("nasal_pressure", "cannula", "canula")) or "nasal pressure" in meas:
        return "nasal_pressure"
    if any(k in tokens for k in ("nasal_thermal", "nasal_therm", "oral_therm", "thermistor", "ther", "termistore", "therm_neew")):
        return "thermistor"
    if any(k in tokens for k in ("airflow", "flow", "spiro", "rawflow", "flusso", "nasal_airflow")) or "airflow" in meas:
        return "airflow"
    if any(k in tokens for k in ("mri_b0", "b0", "b0_resp")):
        return "mri_b0"
    if any(k in tokens for k in ("thoracic_impedance", "impedance", "imp")) or "impedance" in meas:
        return "impedance"
    if any(k in tokens for k in ("abdominal_effort", "abdo", "addome", "adddome", "abdominal_displacement", "rip_abdomen", "abdomen")):
        return "rip_abdomen"
    if any(k in tokens for k in ("thoracic_effort", "torace", "toracico", "ribcage", "chest_displacement", "rip_chest", "thorax", "chest")):
        return "rip_chest"
    if "piezo" in text or ("ac" in prefilter.split() and ("belt" in text or "resp" in text)):
        return "ac_belt"
    if any(k in tokens for k in ("respiratory_belt", "respiratory", "respiration", "rawrespiration", "inductance_belt", "piezoelectric_belt", "force_belt", "belt", "resp", "sum")) or "belt" in text or "respirat" in meas:
        return "belt"
    if any(k in tokens for k in ("ecg", "rawecg", "ecg_ii", "ii", "ecg_v5", "v", "ecg1_ecg2", "ecg1", "ecg2", "ekg", "i", "iii", "avr", "mcl")):
        return "ecg"
    if any(k in tokens for k in ("ppg", "ppg_ear", "pulse", "pleth", "cardiac", "psg_pulse")) and unit not in {"bpm", "1/min", "/min", "beats/min"}:
        return "ppg"
    if any(k in tokens for k in ("spo2", "sao2", "oxygen_saturation")):
        return "spo2"
    if any(k in tokens for k in ("framewise_displacement", "motion", "acc_mag")):
        return "motion"
    return None


def _decimate_for_detector(signal: np.ndarray, fs: float, start: float, sensor_kind: str) -> tuple[np.ndarray, float, np.ndarray]:
    """Anti-alias high-rate regular signals for detector speed while preserving NaN gaps."""
    arr = np.asarray(signal, dtype=float)
    target = None
    if sensor_kind in _DIRECT_FLOW_SENSORS and fs > 100.0:
        target = 100.0
    elif sensor_kind in _DIRECT_RESP_SENSORS and fs > 100.0:
        target = 50.0
    elif sensor_kind in {"ecg", "ppg"} and fs > 250.0:
        target = 250.0
    if target is None:
        return arr, float(fs), start + np.arange(len(arr), dtype=float) / float(fs)
    from scipy.signal import resample_poly

    ratio = Fraction(target / float(fs)).limit_denominator(1000)
    new_fs = float(fs) * ratio.numerator / ratio.denominator
    finite = np.isfinite(arr)
    if not finite.any():
        n_out = max(1, int(math.ceil(len(arr) * ratio.numerator / ratio.denominator)))
        return np.full(n_out, np.nan, dtype=float), new_fs, start + np.arange(n_out, dtype=float) / new_fs
    lo, hi = float(np.nanmin(arr)), float(np.nanmax(arr))

    def _preserve_flat_rails(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
        # Clamp Gibbs overshoot and restore constant source spans so clipped rails stay detectable.
        dst = np.clip(dst, lo, hi)
        if ratio.numerator == 1 and ratio.denominator > 1:
            step = ratio.denominator
            n_blk = min(len(src) // step, len(dst))
            if n_blk > 0:
                blk = src[: n_blk * step].reshape(n_blk, step)
                flat = np.isfinite(blk).all(axis=1) & (blk.max(axis=1) == blk.min(axis=1))
                dst[:n_blk] = np.where(flat, blk[:, 0], dst[:n_blk])
        else:
            scale = ratio.denominator / ratio.numerator
            src_i0 = np.floor(np.arange(len(dst)) * scale).astype(int)
            src_i1 = np.minimum(len(src), np.ceil((np.arange(len(dst)) + 1) * scale).astype(int))
            for i in range(len(dst)):
                seg = src[src_i0[i] : max(src_i0[i] + 1, src_i1[i])]
                if seg.size and np.isfinite(seg).all() and seg.min() == seg.max():
                    dst[i] = seg[0]
        return dst

    if finite.all():
        out = _preserve_flat_rails(arr, resample_poly(arr, ratio.numerator, ratio.denominator, padtype="line"))
        return out, new_fs, start + np.arange(len(out), dtype=float) / new_fs
    n_out = max(1, int(math.ceil(len(arr) * ratio.numerator / ratio.denominator)))
    out = np.full(n_out, np.nan, dtype=float)
    # Resample each contiguous finite run without smearing NaNs across gaps.
    idx = np.flatnonzero(finite)
    if idx.size:
        splits = np.where(np.diff(idx) > 1)[0] + 1
        for run in np.split(idx, splits):
            seg = arr[run[0] : run[-1] + 1]
            if len(seg) < 8:
                continue
            seg_out = _preserve_flat_rails(seg, resample_poly(seg, ratio.numerator, ratio.denominator, padtype="line"))
            dst0 = int(round(run[0] * ratio.numerator / ratio.denominator))
            dst1 = min(n_out, dst0 + len(seg_out))
            if dst1 > dst0:
                out[dst0:dst1] = seg_out[: dst1 - dst0]
    return out, new_fs, start + np.arange(n_out, dtype=float) / new_fs


def _canonicalise_breaths(
    breaths: pd.DataFrame,
    *,
    run_id: str,
    source_channel: str,
    source_clock_id: str | None,
    time_reference_id: str,
    extractor: str = "phrenic",
    extractor_ver: str | None = None,
) -> pd.DataFrame:
    """Attach HARP key and provenance columns onto a phrenic breath DataFrame."""
    from phrenic.landmarks import LANDMARK_COLUMNS

    frame = breaths.copy()
    for col in LANDMARK_COLUMNS:
        if col not in frame.columns:
            frame[col] = np.nan
    if "qc_flags" not in frame.columns:
        frame["qc_flags"] = pd.Series([""] * len(frame), dtype="string")
    else:
        frame["qc_flags"] = frame["qc_flags"].fillna("").astype("string")
    if "qc_pass" not in frame.columns:
        frame["qc_pass"] = pd.Series([True] * len(frame), dtype="bool")
    else:
        frame["qc_pass"] = frame["qc_pass"].fillna(False).astype("bool")
    if "polarity_known" in frame.columns:
        frame["polarity_known"] = frame["polarity_known"].astype("string")
    if "source_sensor" in frame.columns:
        frame["source_sensor"] = frame["source_sensor"].astype("string")
    if "censored_reason" in frame.columns:
        frame["censored_reason"] = frame["censored_reason"].astype("string")
    if "run_id" in frame.columns:
        frame = frame.drop(columns=["run_id"])
    if "breath_number" in frame.columns:
        frame = frame.drop(columns=["breath_number"])
    frame.insert(0, "run_id", run_id)
    frame.insert(1, "breath_number", np.arange(1, len(frame) + 1, dtype=np.int64))
    frame["source_channel"] = source_channel
    frame["source_clock_id"] = source_clock_id
    frame["time_reference_id"] = time_reference_id
    frame["extractor"] = extractor
    frame["extractor_version"] = extractor_ver or PHRENIC_VERSION or "0.7.0"
    return frame


def normalise_indirect_breaths(
    breaths: pd.DataFrame,
    *,
    run_id: str,
    source_channel: str,
    source_clock_id: str | None,
    time_reference_id: str,
    extractor: str = "neuroresp",
    extractor_ver: str | None = None,
) -> pd.DataFrame:
    """Map indirect (fMRI/MEG/fNIRS) neuroresp breaths onto the v0.6.0 HARP schema."""
    frame = breaths.copy()
    rename = {
        "te_active_s": "te_s",
        "inh_pause_s": "peak_dwell_s",
        "exp_pause_s": "trough_dwell_s",
        "source": "source_sensor",
    }
    for old, new in rename.items():
        if old in frame.columns and new not in frame.columns:
            frame = frame.rename(columns={old: new})
    if "qc_pass" not in frame.columns:
        if "source_quality_eligible" in frame.columns:
            frame["qc_pass"] = frame["source_quality_eligible"].fillna(True).astype("bool")
        else:
            frame["qc_pass"] = True
    if "qc_flags" not in frame.columns:
        frame["qc_flags"] = pd.Series([""] * len(frame), dtype="string")
    drop_legacy = [c for c in ("mid_turning_s", "rise_fraction", "vt_ti_l_s", "source_quality_eligible", "measurement", "neuroresp_version") if c in frame.columns]
    if drop_legacy:
        frame = frame.drop(columns=drop_legacy)
    mapped = _canonicalise_breaths(
        frame,
        run_id=run_id,
        source_channel=source_channel,
        source_clock_id=source_clock_id,
        time_reference_id=time_reference_id,
        extractor=extractor,
        extractor_ver=extractor_ver or NEURORESP_VERSION or "0.1.2",
    )
    return enforce_volume_eligibility(mapped, calibrated_channels=set())


def extract_phrenic_record(
    channels: dict[str, tuple[np.ndarray, float, np.ndarray]],
    *,
    run_id: str,
    source_channel: str,
    evidence_channels: list[str] | tuple[str, ...] | None = None,
    source_clock_id: str | None = None,
    time_reference_id: str | None = None,
    channel_map: dict[str, tuple[str, str | None]] | None = None,
    polarity: str | int = "auto",
    tier2: bool = False,
    compensate_lag: bool = False,
    age: float | None = None,
    sex: str | None = None,
    height_cm: float | None = None,
    bmi: float | None = None,
    start_bound_s: float | None = None,
    end_bound_s: float | None = None,
    calibrated_channels: set[str] | None = None,
) -> dict:
    """Run phrenic v0.7.0 detection and return canonical HARP breaths, events, and QC."""
    import phrenic

    tref = time_reference_id or run_id
    res = phrenic.detect_respiration(
        channels,
        polarity=polarity,
        compensate_lag=compensate_lag,
        tier2=tier2,
        age=age,
        sex=sex,
        height_cm=height_cm,
        bmi=bmi,
        run_id=run_id,
    )
    rec = phrenic.qc_record(res, run_id=run_id)
    resolved_channel = source_channel
    resolved_clock = source_clock_id
    if channel_map:
        pkey = str(res.primary_channel or "").strip()
        if pkey.endswith(" (no timing)"):
            pkey = pkey.removesuffix(" (no timing)")
        if pkey == "rip (chest+abdomen)" and "rip_chest" in channel_map:
            resolved_channel, resolved_clock = channel_map["rip_chest"]
        elif pkey in channel_map:
            resolved_channel, resolved_clock = channel_map[pkey]
        elif res.primary_sensor in channel_map:
            resolved_channel, resolved_clock = channel_map[res.primary_sensor]
    breaths = res.breaths.copy()
    if not breaths.empty:
        if start_bound_s is not None:
            breaths = breaths[breaths["start_s"] >= start_bound_s - 0.001].copy()
        if end_bound_s is not None:
            breaths = breaths[breaths["end_s"] <= end_bound_s + 0.05].copy()
    breaths_df = _canonicalise_breaths(
        breaths,
        run_id=run_id,
        source_channel=resolved_channel,
        source_clock_id=resolved_clock,
        time_reference_id=tref,
        extractor="phrenic",
        extractor_ver=PHRENIC_VERSION,
    )
    enforce_volume_eligibility(breaths_df, calibrated_channels=calibrated_channels or set())
    ev_chans = list(dict.fromkeys(evidence_channels)) if evidence_channels else [resolved_channel]
    resp_events_df, sensor_events_df = phrenic.to_harp_event_tables(
        res.annotation,
        run_id,
        source_channel=resolved_channel,
        evidence_channels=ev_chans,
        source_clock_id=resolved_clock,
        time_reference_id=tref,
    )
    if PHRENIC_VERSION:
        if not resp_events_df.empty:
            resp_events_df["detector_version"] = PHRENIC_VERSION
        if not sensor_events_df.empty:
            sensor_events_df["detector_version"] = PHRENIC_VERSION
    # Validate against HARP Arrow event schemas strictly.
    if not resp_events_df.empty:
        build_event_table("resp_events", resp_events_df, strict_kinds=True)
    if not sensor_events_df.empty:
        build_event_table("sensor_events", sensor_events_df, strict_kinds=True)

    coh_map = dict((res.qc_summary or {}).get("cross_channel_coherence_at_f0") or {})
    coh_vals = [float(v) for v in coh_map.values() if v is not None and math.isfinite(float(v))]
    coh_scalar = max(coh_vals) if coh_vals else None
    coh_json = json.dumps(coh_map, sort_keys=True) if coh_map else None

    qc_fields = dict(
        source_channel=resolved_channel,
        observed_fraction=float(rec.usable_pct / 100.0) if rec.usable_pct is not None else None,
        clip_fraction=float(rec.clipped_pct / 100.0) if rec.clipped_pct is not None else None,
        loose_fraction=float(rec.loose_pct / 100.0) if rec.loose_pct is not None else None,
        detector_flags="; ".join(rec.warnings) if rec.warnings else "",
        detector_fs_hz=float(res.primary_fs) if res.primary_fs else None,
        qc_status=rec.status,
        qc_pass_fraction=float(rec.qc_pass_fraction),
        usable_pct=float(rec.usable_pct),
        motion_pct=float(rec.motion_pct),
        sqi_mean=float(rec.sqi_mean) if rec.sqi_mean is not None else None,
        sqi_p10=float(rec.sqi_p10) if rec.sqi_p10 is not None else None,
        low_sqi_pct=float(rec.low_sqi_pct) if rec.low_sqi_pct is not None else None,
        spectral_f0_bpm=float(rec.spectral_f0_bpm) if rec.spectral_f0_bpm is not None else None,
        spectral_f0_prominence_db=(
            float(rec.spectral_f0_prominence_db) if rec.spectral_f0_prominence_db is not None else None
        ),
        harmonic_concentration=(
            float(rec.harmonic_concentration) if rec.harmonic_concentration is not None else None
        ),
        cross_channel_coherence_at_f0=coh_scalar,
        cross_channel_coherence_json=coh_json,
        polarity_status=rec.polarity_status,
        rsa_alignment=float(rec.rsa_alignment) if rec.rsa_alignment is not None else None,
        rsa_phase_lag_s=float(rec.rsa_phase_lag_s) if rec.rsa_phase_lag_s is not None else None,
        qc_warnings=json.dumps(list(rec.warnings)) if rec.warnings else None,
        qc_advisories=json.dumps(list(rec.advisories)) if rec.advisories else None,
    )
    return dict(
        breaths=breaths_df,
        resp_events=resp_events_df,
        sensor_events=sensor_events_df,
        qc_fields=qc_fields,
        cohort_qc=rec,
        result=res,
    )


def _write_trials(base: Path, dataset: str, rid: str, trials) -> None:
    frame = trials.copy() if isinstance(trials, pd.DataFrame) else pd.DataFrame(list(trials))
    if frame.empty:
        return
    frame["dataset"] = dataset
    frame["run_id"] = rid
    if "trial_number" not in frame.columns or frame["trial_number"].isna().all():
        frame["trial_number"] = np.arange(1, len(frame) + 1, dtype=np.int64)
    else:
        if frame["trial_number"].isna().any():
            raise ValueError(f"{rid}: trials.trial_number contains missing values")
        frame["trial_number"] = frame["trial_number"].astype(np.int64)
    if frame["trial_number"].duplicated().any():
        raise ValueError(f"{rid}: trials contains duplicate trial_number values")
    if "details" in frame.columns:
        frame["details"] = frame["details"].map(
            lambda v: None if v is None or (isinstance(v, float) and np.isnan(v))
            else (v if isinstance(v, str) else json.dumps(v, sort_keys=True, ensure_ascii=False, allow_nan=False))
        )
    core_cols = [col for col in CORE_TRIAL_COLUMNS if col in frame.columns]
    frame[core_cols].to_parquet(base / "trials.parquet", index=False, compression="zstd")
    extra_cols = [col for col in frame.columns if col not in CORE_TRIAL_COLUMNS]
    if extra_cols:
        frame[["run_id", "trial_number", *extra_cols]].to_parquet(
            base / "trials_extra.parquet", index=False, compression="zstd"
        )


def detect_breaths(signal, fs, start, clock, flow, polarity_known="false", *, calibrated=False):
    """Return breaths, observed fraction, flags and detector rate for the timing channel."""
    import phrenic

    regular = clock is None or np.allclose(np.diff(clock), 1 / fs, atol=1e-5, rtol=1e-3)
    if not regular:
        return pd.DataFrame(), None, "irregular source clock; retain source annotations", fs
    sensor = "airflow" if flow else "belt"
    pol = _normalise_polarity(polarity_known)
    det_sig, det_fs, det_t = _decimate_for_detector(signal, fs, start, sensor)
    res = phrenic.detect_respiration(
        {sensor: (det_sig, det_fs, det_t)},
        polarity=1 if (flow or pol == "true") else "auto",
    )
    rec = phrenic.qc_record(res)
    flags = "; ".join(rec.warnings) if rec.warnings else ""
    frame = res.breaths.copy()
    if not calibrated or not flow:
        frame["source_channel"] = "signal"
        enforce_volume_eligibility(frame, calibrated_channels=set())
        frame = frame.drop(columns=["source_channel"])
    return frame, float(rec.usable_pct / 100.0), flags, det_fs


def save_record(
    out,
    dataset,
    key,
    person,
    condition,
    grids,
    channel,
    events=(),
    phenotype=None,
    session=None,
    source="",
    origin=0.0,
    flow=False,
    quality="source recording",
    extract_breaths=True,
    run_fields=None,
    polarity_known="false",
    polarity_evidence=None,
    trials=None,
    source_trace=None,
):
    """Stage one recording as `out/<dataset>_<key>/` and return its run identifier.

    `grids` maps each native sampling rate to `(samples, metadata)`, where
    `samples` maps column names to arrays and `metadata` maps column names to
    channel fields such as `unit`, `scale`, `offset` or `measurement`. A
    `time_s` column supplies an explicit source clock. `channel` names the
    column used for breath timing. `events` holds `(kind, onset_s, duration_s)`.
    Pass `polarity_known="true"` (with optional `polarity_evidence`) for
    calibrated belts to enable inhale/exhale shape metrics in `clean_belt`.
    Pass `trials` as a DataFrame or sequence of dicts; core trial columns go
    into `trials.parquet` and extra typed columns go into `trials_extra.parquet`.
    """
    pol = _normalise_polarity(polarity_known)
    rid = f"{dataset}_{key}"
    base = Path(out) / rid
    base.mkdir()
    grids = {rate: (waves, {name: channel_metadata(dataset, name, meta.get(name, {}))
                            for name in waves}) for rate, (waves, meta) in grids.items()}
    channel_rows = []
    timing = None
    for rate, (waves, meta) in grids.items():
        path = base / f"{int(rate * 1000)}mHz.parquet"
        n = write_verified_grid(path, waves)
        rel = f"waveforms/{dataset}/{rid}/{path.name}"
        for name in waves:
            channel_rows.append(
                dict(run_id=rid, channel=name, fs_hz=rate, n_samples=n, waveform=rel, **meta.get(name, {}))
            )
        if channel in waves:
            clock = np.asarray(waves["time_s"]) if "time_s" in waves else None
            timing = (rate, rel, np.asarray(waves[channel]), meta.get(channel, {}), clock)
    if timing is None:
        raise ValueError(f"{rid}: timing channel {channel!r} is absent")
    fs, waveform, values, info, clock = timing
    signal = values.astype(float)
    if "missing_code" in info:
        signal[values == info["missing_code"]] = np.nan
    signal = signal * info.get("scale", 1.0) + info.get("offset", 0.0)
    start = origin if clock is None else float(clock[0])
    last = start + (len(values) - 1) / fs if clock is None else float(clock[-1])
    regular = clock is None or np.allclose(np.diff(clock), 1 / fs, atol=1e-5, rtol=1e-3)
    qc_extra = dict(
        observed_fraction=None,
        clip_fraction=None,
        loose_fraction=None,
        detector_flags="breath extraction not run",
        detector_fs_hz=fs,
    )
    calibrated_channels = {c["channel"] for c in channel_rows
                           if volumetric_factor(dataset, c["channel"], c) is not None}
    if extract_breaths:
        if not regular:
            qc_extra["detector_flags"] = "irregular source clock; retain source annotations"
        else:
            primary_kind = sensor_kind_for_channel(channel, info, flow=flow) or ("airflow" if flow else "belt")
            factor = volumetric_factor(dataset, channel, info)
            det_sig, det_fs, det_t = _decimate_for_detector(signal if factor is None else signal * factor, fs, start, primary_kind)
            bundle = {primary_kind: (det_sig, det_fs, det_t)}
            evidence_names = [channel]
            channel_map = {primary_kind: (channel, info.get("clock_id"))}
            # Add companion channels (e.g. second RIP strap, ECG, PPG, SpO2, motion) when present.
            for rate, (waves, meta) in grids.items():
                g_clock = np.asarray(waves["time_s"]) if "time_s" in waves else None
                g_regular = g_clock is None or np.allclose(np.diff(g_clock), 1 / rate, atol=1e-5, rtol=1e-3)
                if not g_regular:
                    continue
                g_start = origin if g_clock is None else float(g_clock[0])
                for name, arr in waves.items():
                    if name in (channel, "time_s"):
                        continue
                    c_meta = meta.get(name, {})
                    c_kind = sensor_kind_for_channel(name, c_meta, flow=False)
                    if c_kind is None or c_kind in bundle:
                        continue
                    if c_kind not in _DIRECT_RESP_SENSORS and c_kind not in _COMPANION_SENSORS:
                        continue
                    c_vals = np.asarray(arr)
                    c_sig = c_vals.astype(float)
                    if "missing_code" in c_meta:
                        c_sig[c_vals == c_meta["missing_code"]] = np.nan
                    c_sig = c_sig * c_meta.get("scale", 1.0) + c_meta.get("offset", 0.0)
                    if not np.isfinite(c_sig).any():
                        continue
                    factor = volumetric_factor(dataset, name, c_meta)
                    c_det, c_fs, c_t = _decimate_for_detector(c_sig if factor is None else c_sig * factor, rate, g_start, c_kind)
                    channel_map[c_kind] = (name, c_meta.get("clock_id"))
                    bundle[c_kind] = (c_det, c_fs, c_t)
                    evidence_names.append(name)
            extracted = extract_phrenic_record(
                bundle,
                run_id=rid,
                source_channel=channel,
                evidence_channels=evidence_names,
                source_clock_id=info.get("clock_id"),
                time_reference_id=rid,
                polarity=1 if (channel in calibrated_channels or pol == "true") else "auto",
                end_bound_s=last,
                channel_map=channel_map,
                calibrated_channels=calibrated_channels,
            )
            qc_extra = extracted["qc_fields"]
            if not extracted["breaths"].empty:
                extracted["breaths"].to_parquet(base / "breaths.parquet", index=False, compression="zstd")
            if not extracted["resp_events"].empty:
                write_resp_events(extracted["resp_events"], base / "resp_events.parquet", strict_kinds=True)
            if not extracted["sensor_events"].empty:
                write_sensor_events(extracted["sensor_events"], base / "sensor_events.parquet", strict_kinds=True)
    event_rows = [
        dict(run_id=rid, event_number=i, kind=k, onset_s=float(t), duration_s=float(d))
        for i, (k, t, d) in enumerate(events, 1)
    ]
    if event_rows:
        pd.DataFrame(event_rows).to_parquet(base / "events.parquet", index=False, compression="zstd")
    if trials is not None:
        _write_trials(base, dataset, rid, trials)
    pid = f"{dataset}_{person}" if person is not None else None
    sid = f"{dataset}_{session}" if session else None
    run = dict(
        run_id=rid,
        dataset=dataset,
        participant_id=pid,
        source_record=key,
        condition=condition,
        source_path=source,
        waveform=waveform,
        fs_hz=fs,
        n_samples=len(values),
        start_s=start,
        last_sample_s=last,
        duration_s=last - start + 1 / fs,
        channels=json.dumps([c["channel"] for c in channel_rows]),
        units=json.dumps({c["channel"]: c.get("unit") for c in channel_rows}),
        extractor_revision=REVISION,
        session_id=sid,
        **(run_fields or {}),
    )
    rails = [info[k] for k in ("digital_min", "digital_max") if k in info]
    if polarity_evidence is not None:
        pol_evidence = polarity_evidence
    elif channel in calibrated_channels:
        pol_evidence = "source calibrated flow, inspiration positive"
    elif pol == "true":
        pol_evidence = "source documented belt polarity, inspiration positive"
    else:
        pol_evidence = "unverified; timing only"
    sensor_qc = dict(
        run_id=rid,
        source_channel=channel,
        hardware_passband=info.get("prefilter", "undocumented"),
        nonfinite_fraction=float(np.mean(~np.isfinite(signal))),
        source_quality=quality,
        polarity_evidence=pol_evidence,
        native_rail_fraction=float(np.isin(values, rails).mean()) if rails else None,
    )
    sensor_qc.update(qc_extra)
    participant = dict(participant_id=pid, dataset=dataset, source_person=person, **(phenotype or {}))
    session_row = dict(session_id=sid, participant_id=pid, session_basis="source recording session")
    summary = dict(
        run=run,
        sensor_qc=sensor_qc,
        channels=channel_rows,
        participant=participant if pid else None,
        session=session_row if sid else None,
        source_trace=source_trace,
    )
    (base / "record.json").write_text(json.dumps(summary, allow_nan=False, default=str))
    return rid


def stage_atomically(stage_dir: Path, write) -> str:
    """Run `write(temporary_dir)` and publish its single record, reusing a finished one."""
    stage_dir = Path(stage_dir)
    with TemporaryDirectory(dir=stage_dir, prefix=".partial-") as temporary:
        rid = write(Path(temporary))
        target = stage_dir / rid
        if (target / "record.json").is_file():
            return rid
        if target.exists():
            shutil.rmtree(target)
        os.replace(Path(temporary) / rid, target)
    return rid


def map_items(convert, items, workers: int = 1) -> list:
    """Apply a picklable `convert` to every item, in parallel when `workers > 1`."""
    items = list(items)
    if workers <= 1:
        return [convert(item) for item in items]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(convert, items, chunksize=1))
