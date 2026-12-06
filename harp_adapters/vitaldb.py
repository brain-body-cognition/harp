"""VitalDB perioperative waveforms for cases with no recorded neuromuscular-blocker bolus.

Waveforms keep their native clocks (capnography at 62.5 Hz, ECG and PPG at
500 Hz) on separate grids. Numeric pump and monitor tracks are irregular
observations and are kept with exact timestamps in `irregular_tracks.parquet`,
which completion places under `supplementary/vitaldb/`. Track files missing
from `<source>/waveforms/` are downloaded from the open VitalDB API.
"""

from __future__ import annotations

import gzip
import json
import time
import urllib.request
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from harp_adapters.wave import map_items, save_record, stage_atomically

API = "https://api.vitaldb.net/"
WAVES = {
    "Primus/CO2": ("capnography", 62.5, "mmHg"),
    "SNUADC/ECG_II": ("ecg_ii", 500, "mV"),
    "SNUADC/ECG_V5": ("ecg_v5", 500, "mV"),
    "SNUADC/PLETH": ("ppg", 500, "arbitrary units"),
}
# Units follow the .vital track labels. Effect-site (CE) tracks carry no label,
# so their units follow the Orchestra pump drug concentrations.
NUMERIC = {
    "Orchestra/PPF20_CE": "ug/mL", "Orchestra/PPF20_RATE": "mL/h",
    "Orchestra/RFTN20_CE": "ng/mL", "Orchestra/RFTN20_RATE": "mL/h",
    "Orchestra/RFTN50_CE": "ng/mL", "Orchestra/RFTN50_RATE": "mL/h",
    "Primus/SET_RR_IPPV": "breaths/min", "Primus/PIP_MBAR": "mbar",
    "Solar8000/ETCO2": "mmHg",
}


def track_file(source_dir: Path, tid: str) -> Path:
    folder = source_dir / "waveforms"
    folder.mkdir(exist_ok=True)
    path = folder / f"{tid}.csv.gz"
    for attempt in range(3):
        if path.is_file():
            return path
        try:
            with urllib.request.urlopen(API + tid, timeout=120) as response:
                content = response.read()
            body = content if content[:2] == b"\x1f\x8b" else gzip.compress(content)
            with TemporaryDirectory(dir=folder) as temporary:
                partial_path = Path(temporary) / "track.csv.gz"
                partial_path.write_bytes(body)
                pd.read_csv(partial_path, nrows=1)
                partial_path.rename(path)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    return path


def read_track(path: Path, name: str):
    frame = pd.read_csv(path)
    if frame.shape[1] != 2 or frame.columns[1] != name:
        raise ValueError(f"Unexpected VitalDB track schema in {path.name}")
    return (
        pd.to_numeric(frame.iloc[:, 0], errors="coerce").to_numpy(float),
        pd.to_numeric(frame.iloc[:, 1], errors="coerce").to_numpy(float),
    )


def wave_signal(t, v, rate):
    """Validate the API's waveform anchors and return the start time, samples and end residual."""
    # The API timestamps a waveform at its first two samples and adds a terminal
    # time-only row marking the end of the stream.
    anchors = np.flatnonzero(np.isfinite(t))
    if len(anchors) != 3 or list(anchors[:2]) != [0, 1] or anchors[2] != len(t) - 1 or np.isfinite(v[-1]):
        raise ValueError("Unexpected VitalDB waveform anchor layout")
    if abs(t[1] - t[0] - 1 / rate) > 0.0011:
        raise ValueError("VitalDB waveform rate disagrees with nominal rate")
    samples = v[:-1]
    # The rounded end anchor absorbs a few ppm of device clock drift.
    residual = t[-1] - (t[0] + len(samples) / rate)
    if abs(residual) > 0.1:
        raise ValueError("VitalDB waveform clock discontinuity")
    return t[0], samples, abs(residual)


def build_grids(signals: dict) -> dict:
    grids = {}
    for rate, members in signals.items():
        start = min(m[1] for m in members)
        offsets = [(m[1] - start) * rate for m in members]
        if any(abs(o - round(o)) > 0.05 for o in offsets):
            raise ValueError("Incompatible equal-rate VitalDB clock phases")
        offsets = [round(o) for o in offsets]
        n = max(o + len(m[2]) for o, m in zip(offsets, members))
        waves, meta = {}, {}
        for (name, _, samples, unit, label), offset in zip(members, offsets):
            column = np.full(n, np.nan)
            column[offset : offset + len(samples)] = samples
            waves[name] = column
            meta[name] = {"unit": unit, "source_label": label, "start_s": start}
        waves["time_s"] = start + np.arange(n) / rate
        meta["time_s"] = {"unit": "s", "start_s": start}
        grids[rate] = (waves, meta)
    return grids


def convert(item, source_dir: Path, stage_dir: Path):
    case, tracks = item
    key = f"case{int(case['caseid'])}"
    signals, numeric, residuals = {}, [], []
    for row in tracks:
        t, v = read_track(track_file(source_dir, str(row["tid"])), row["tname"])
        if row["tname"] in WAVES:
            name, rate, unit = WAVES[row["tname"]]
            start, samples, residual = wave_signal(t, v, rate)
            residuals.append(residual)
            signals.setdefault(rate, []).append((name, start, samples, unit, row["tname"]))
        else:
            numeric.append(pd.DataFrame({"track": row["tname"], "time_s": t, "value": v, "unit": NUMERIC[row["tname"]]}))
    if not signals:
        return None
    grids = build_grids(signals)
    has_co2 = any(r["tname"] == "Primus/CO2" for r in tracks)
    primary = "capnography" if has_co2 else next(iter(next(iter(grids.values()))[0]))
    condition = "zero recorded NMB bolus; ventilation unconfirmed"
    quality = "native sidestream CO2; ventilation status unconfirmed"
    if not has_co2:
        condition += "; native sidestream CO2 absent"
        quality = "native sidestream CO2 absent; monitor ETCO2 and other recorded waveforms retained"
    quality += f"; maximum waveform end-anchor residual {max(residuals, default=0):.3f} s"

    def write(out):
        rid = save_record(out, "vitaldb", key, str(int(case["subjectid"])), condition, grids, primary,
                          session=key, source="VitalDB open API", quality=quality)
        if numeric:
            pd.concat(numeric, ignore_index=True).to_parquet(out / rid / "irregular_tracks.parquet", index=False)
        (out / rid / "source_tracks.json").write_text(json.dumps([r["tid"] for r in tracks]))
        return rid

    return stage_atomically(stage_dir, write)


def read_table(source_dir: Path, name: str) -> pd.DataFrame:
    path = source_dir / f"{name}.csv.gz"
    return pd.read_csv(path if path.exists() else source_dir / f"{name}.csv")


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    cases = read_table(source_dir, "cases")
    tracks = read_table(source_dir, "trks")
    cases = cases[(cases.intraop_rocu.fillna(0) <= 0) & (cases.intraop_vecu.fillna(0) <= 0)].sort_values("caseid")
    tracks = tracks[tracks.tname.isin(set(WAVES) | set(NUMERIC))]
    by_case = {cid: group.to_dict("records") for cid, group in tracks.groupby("caseid")}
    items = [(case, by_case.get(case["caseid"], [])) for case in cases.to_dict("records")]
    staged = map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), items, workers)
    return [rid for rid in staged if rid is not None]
