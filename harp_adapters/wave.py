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
from neuroresp.airflow import analyse_airflow
from neuroresp.belt import clean_belt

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


def extractor_revision() -> str:
    """Name the installed neuroresp build, by pinned commit when it was installed from one."""
    package = distribution("neuroresp")
    origin = json.loads(package.read_text("direct_url.json") or "{}")
    url = origin.get("url", "")
    if "/archive/" in url:
        return url.rsplit("/", 1)[-1].removesuffix(".tar.gz")
    return "neuroresp " + package.version


REVISION = extractor_revision()


def write_verified_grid(path: Path, waves: dict) -> int:
    """Write one sampling grid and confirm every stored sample equals its source value."""
    table = pa.table(waves)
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


def detect_breaths(signal, fs, start, clock, flow, polarity_known="false"):
    """Return breaths, observed fraction, flags and detector rate for the timing channel."""
    finite = np.isfinite(signal)
    regular = clock is None or np.allclose(np.diff(clock), 1 / fs, atol=1e-5, rtol=1e-3)
    if not regular:
        return pd.DataFrame(), None, "irregular source clock; retain source annotations", fs
    # Anti-alias long regularly sampled belt runs before timing. The stored
    # waveform keeps every native sample, including rails and disconnections.
    detector, detect_fs = signal, fs
    if not flow and fs > 32 and finite.all():
        ratio = Fraction(32 / int(fs)).limit_denominator(1000)
        from scipy.signal import resample_poly

        detector = resample_poly(signal, ratio.numerator, ratio.denominator)
        detect_fs = fs * ratio.numerator / ratio.denominator
    if flow:
        result = analyse_airflow(detector, detect_fs, start_time=start, calibrated=True)
        return result["breaths"], result["qc"]["coverage_frac"], ",".join(result["qc"]["flags"]), detect_fs
    pol = _normalise_polarity(polarity_known)
    _, breaths, summary, _ = clean_belt(
        detector,
        detect_fs,
        start_time=start,
        polarity_known=pol,
        compute_shape=(pol == "true"),
    )
    return breaths, summary["coverage_frac"], "", detect_fs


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
    breaths, observed, flags, detect_fs = pd.DataFrame(), None, "breath extraction not run", fs
    if extract_breaths:
        breaths, observed, flags, detect_fs = detect_breaths(
            signal, fs, start, clock, flow, polarity_known=pol
        )
    if not breaths.empty:
        breaths = breaths[breaths.end_s <= last + 1e-8].copy()
        breaths.insert(0, "run_id", rid)
        breaths.insert(1, "breath_number", np.arange(1, len(breaths) + 1))
        breaths["measurement"] = "airflow" if flow else info.get("measurement", "chest movement")
        breaths["source_quality_eligible"] = True
        breaths.to_parquet(base / "breaths.parquet", index=False, compression="zstd")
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
    elif flow:
        pol_evidence = "source calibrated flow, inspiration positive"
    elif pol == "true":
        pol_evidence = "source calibrated belt, inspiration positive"
    else:
        pol_evidence = "unverified; timing only"
    sensor_qc = dict(
        run_id=rid,
        source_channel=channel,
        hardware_passband=info.get("prefilter", "undocumented"),
        nonfinite_fraction=float(np.mean(~np.isfinite(signal))),
        source_quality=quality,
        polarity_evidence=pol_evidence,
        observed_fraction=observed,
        detector_flags=flags,
        detector_fs_hz=detect_fs,
        native_rail_fraction=float(np.isin(values, rails).mean()) if rails else None,
    )
    participant = dict(participant_id=pid, dataset=dataset, source_person=person, **(phenotype or {}))
    session_row = dict(session_id=sid, participant_id=pid, session_basis="source recording session")
    summary = dict(
        run=run,
        sensor_qc=sensor_qc,
        channels=channel_rows,
        participant=participant if pid else None,
        session=session_row if sid else None,
    )
    (base / "record.json").write_text(json.dumps(summary, allow_nan=False, default=str))
    return rid


def edf_grids(path):
    """Group EDF signals by native rate, keeping digital samples and their physical scaling."""
    import edfio

    edf = edfio.read_edf(path)
    grids = {}
    for signal in edf.signals:
        waves, meta = grids.setdefault(signal.sampling_frequency, ({}, {}))
        waves[signal.label] = signal.digital
        gain = (signal.physical_max - signal.physical_min) / (signal.digital_max - signal.digital_min)
        meta[signal.label] = dict(
            unit=signal.physical_dimension,
            scale=gain,
            offset=signal.physical_min - signal.digital_min * gain,
            digital_min=signal.digital_min,
            digital_max=signal.digital_max,
            prefilter=signal.prefiltering,
            transducer=signal.transducer_type,
        )
    return grids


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
