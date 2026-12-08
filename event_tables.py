"""Canonical Arrow schemas and atomic Parquet writers for derived HARP event tables.

Two separate tables mirror HARP's split between run-level sensor quality
(sensor_qc) and derived breath cycles (breaths):

- sensor_events: channel-scoped artefact and signal-fault intervals
  (run_id + source_channel).
- resp_events: run-scoped physiological event detections that may combine
  evidence across multiple channels (run_id).
"""

from __future__ import annotations

import json
import math
import numbers
import os
from pathlib import Path
import tempfile
from typing import Iterable, Mapping

import pyarrow as pa
import pyarrow.parquet as pq

DERIVED_EVENT_TABLES = (
    "sensor_events",
    "resp_events",
)

SENSOR_EVENT_KINDS = frozenset(
    {
        "rail_clip",
        "dropout",
        "flatline",
        "strap_loose",
        "motion_spike",
        "saturation",
        "disconnect",
    }
)

RESP_EVENT_KINDS = frozenset(
    {
        "sigh",
        "breath_hold",
        "pause",
        "burst",
        "periodic_breathing",
        "cough",
        "swallow",
        "apnoea",
        "hypopnoea",
    }
)

SENSOR_EVENT_SCHEMA = pa.schema(
    [
        ("run_id", pa.large_string()),
        ("event_number", pa.int64()),
        ("source_channel", pa.large_string()),
        ("kind", pa.large_string()),
        ("onset_s", pa.float64()),
        ("duration_s", pa.float64()),
        ("severity", pa.float64()),
        ("detector", pa.large_string()),
        ("detector_version", pa.large_string()),
        ("source_clock_id", pa.large_string()),
        ("time_reference_id", pa.large_string()),
        ("details", pa.large_string()),
    ]
)

RESP_EVENT_SCHEMA = pa.schema(
    [
        ("run_id", pa.large_string()),
        ("event_number", pa.int64()),
        ("kind", pa.large_string()),
        ("onset_s", pa.float64()),
        ("duration_s", pa.float64()),
        ("onset_sd_s", pa.float64()),
        ("score", pa.float64()),
        ("evidence_channels", pa.large_string()),
        ("detector", pa.large_string()),
        ("detector_version", pa.large_string()),
        ("time_reference_id", pa.large_string()),
        ("details", pa.large_string()),
    ]
)

_REQUIRED_TEXT = {
    "sensor_events": ("run_id", "source_channel", "kind", "detector", "detector_version"),
    "resp_events": ("run_id", "kind", "detector", "detector_version"),
}


def _require_text(row: Mapping, field: str, table_name: str, idx: int) -> str:
    val = row.get(field)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{table_name}[{idx}]: {field!r} must be a non-empty string")
    return val.strip()


def _is_missing(value) -> bool:
    if value is None:
        return True
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        return math.isnan(float(value))
    return False


def _optional_float(value, field: str, table_name: str, idx: int) -> float | None:
    if _is_missing(value):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{table_name}[{idx}]: {field!r} must be a number, not bool")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{table_name}[{idx}]: {field!r} must be finite")
    return num


def _required_float(value, field: str, table_name: str, idx: int) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{table_name}[{idx}]: {field!r} must be a finite number")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{table_name}[{idx}]: {field!r} must be a finite number") from exc
    if not math.isfinite(num):
        raise ValueError(f"{table_name}[{idx}]: {field!r} must be finite")
    return num


def _serialize_details(value) -> str | None:
    if _is_missing(value):
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _serialize_channels(value) -> str | None:
    if _is_missing(value):
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    items = [str(item).strip() for item in value if str(item).strip()]
    return ",".join(items) if items else None


def build_event_table(
    table_name: str,
    rows: Iterable[Mapping],
    *,
    strict_kinds: bool = False,
) -> pa.Table:
    """Validate and convert event dicts or a DataFrame into a typed Arrow table."""
    if table_name == "sensor_events":
        schema = SENSOR_EVENT_SCHEMA
        allowed_kinds = SENSOR_EVENT_KINDS
    elif table_name == "resp_events":
        schema = RESP_EVENT_SCHEMA
        allowed_kinds = RESP_EVENT_KINDS
    else:
        raise ValueError(f"Unknown derived event table: {table_name!r}")

    if hasattr(rows, "to_dict"):
        rows = rows.to_dict("records")

    normalised = []
    counters: dict[tuple, int] = {}
    seen_numbers: set[tuple] = set()
    for idx, raw in enumerate(rows):
        item = {}
        for field in _REQUIRED_TEXT[table_name]:
            item[field] = _require_text(raw, field, table_name, idx)
        if strict_kinds and item["kind"] not in allowed_kinds:
            raise ValueError(
                f"{table_name}[{idx}]: unknown kind {item['kind']!r}; "
                f"allowed: {', '.join(sorted(allowed_kinds))}"
            )

        onset = _required_float(raw.get("onset_s"), "onset_s", table_name, idx)
        raw_duration = raw.get("duration_s")
        duration = 0.0 if _is_missing(raw_duration) else _required_float(raw_duration, "duration_s", table_name, idx)
        if duration < 0.0:
            raise ValueError(f"{table_name}[{idx}]: 'duration_s' must be finite and >= 0")
        item["onset_s"] = onset
        item["duration_s"] = duration

        key = (
            (item["run_id"], item["source_channel"], item["detector"], item["detector_version"])
            if table_name == "sensor_events"
            else (item["run_id"], item["detector"], item["detector_version"])
        )
        raw_num = raw.get("event_number")
        if not _is_missing(raw_num):
            if isinstance(raw_num, bool):
                raise ValueError(f"{table_name}[{idx}]: 'event_number' must be an integer >= 1")
            event_number = int(raw_num)
            if event_number < 1:
                raise ValueError(f"{table_name}[{idx}]: 'event_number' must be >= 1")
            counters[key] = max(counters.get(key, 0), event_number)
        else:
            counters[key] = counters.get(key, 0) + 1
            event_number = counters[key]
        if (key, event_number) in seen_numbers:
            raise ValueError(f"{table_name}[{idx}]: duplicate event_number {event_number} for {key}")
        seen_numbers.add((key, event_number))
        item["event_number"] = event_number

        tref = raw.get("time_reference_id")
        item["time_reference_id"] = (
            tref.strip() if isinstance(tref, str) and tref.strip() else item["run_id"]
        )
        item["details"] = _serialize_details(raw.get("details"))

        if table_name == "sensor_events":
            item["severity"] = _optional_float(raw.get("severity"), "severity", table_name, idx)
            clock = raw.get("source_clock_id")
            item["source_clock_id"] = clock.strip() if isinstance(clock, str) and clock.strip() else None
        else:
            item["onset_sd_s"] = _optional_float(raw.get("onset_sd_s"), "onset_sd_s", table_name, idx)
            if item["onset_sd_s"] is not None and item["onset_sd_s"] < 0.0:
                raise ValueError(f"{table_name}[{idx}]: 'onset_sd_s' must be >= 0")
            item["score"] = _optional_float(raw.get("score"), "score", table_name, idx)
            item["evidence_channels"] = _serialize_channels(raw.get("evidence_channels"))
        normalised.append(item)

    columns = {field.name: [row[field.name] for row in normalised] for field in schema}
    return pa.table(columns, schema=schema)


def _write_atomic(table: pa.Table, path: Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        pq.write_table(table, tmp, compression="zstd")
        tmp.replace(target)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return target


def write_sensor_events(
    rows: Iterable[Mapping],
    path: Path | str,
    *,
    strict_kinds: bool = False,
) -> Path:
    """Validate and atomically write a sensor_events.parquet file."""
    table = build_event_table("sensor_events", rows, strict_kinds=strict_kinds)
    return _write_atomic(table, Path(path))


def write_resp_events(
    rows: Iterable[Mapping],
    path: Path | str,
    *,
    strict_kinds: bool = False,
) -> Path:
    """Validate and atomically write a resp_events.parquet file."""
    table = build_event_table("resp_events", rows, strict_kinds=strict_kinds)
    return _write_atomic(table, Path(path))
