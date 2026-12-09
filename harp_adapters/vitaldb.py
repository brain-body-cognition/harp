"""VitalDB perioperative waveforms for cases with no recorded neuromuscular-blocker bolus.

Waveforms keep their native clocks (capnography and airway pressure at 62.5 Hz,
ECG and PPG at 500 Hz) on separate grids. Numeric pump and monitor tracks are irregular
observations and are kept with exact timestamps in `irregular_tracks.parquet`,
which completion places under `supplementary/vitaldb/`. The filtered clinical
case table is stored there as `cases.parquet`. Track files missing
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
    # The source catalogue labels CO2 in mmHg, but actual API scale differs
    # by recording. See co2_unit() below for per-case empirical units.
    "Primus/CO2": ("capnography", 62.5, "mmHg"),
    "Primus/AWP": ("airway_pressure", 62.5, "mbar"),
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
    "Solar8000/ETCO2": "mmHg", "Primus/ETCO2": "mmHg",
    "Solar8000/PLETH_SPO2": "%", "BIS/BIS": "unitless",
    "Orchestra/DEX2_RATE": "mL/h", "Orchestra/DEX4_RATE": "mL/h",
    "Primus/EXP_SEVO": "kPa", "Primus/EXP_DES": "kPa",
}
CASE_COLUMNS = (
    "caseid", "subjectid", "ane_type", "age", "sex", "bmi", "asa",
    "department", "opname", "preop_htn", "opstart", "opend",
    "intraop_rocu", "intraop_vecu", "intraop_mdz", "intraop_ftn",
    "intraop_ppf", "intraop_eph", "intraop_phe", "intraop_epi",
)


def on_quantisation_grid(values, step, offset=0.0):
    code = (values - offset) / step
    return np.mean(np.abs(code - np.round(code)) < 0.02)


def co2_unit(samples):
    """Classify the CSV's effective unit without rescaling any native samples.

    Source catalogue: nominal mmHg. VitalDB metrology atlas
    (primus-waveform-gains.html): true 0.075 mmHg/code; most recordings use
    0.1 stored units/code (equivalent to mbar). Distinguish the two grids
    conservatively using distinct finite values; constant traces are ambiguous.
    """
    values = np.unique(samples[np.isfinite(samples)])
    if len(values) >= 10:
        mbar = on_quantisation_grid(values, 0.1)
        mmhg = on_quantisation_grid(values, 0.075)
        if mbar > 0.99 and mmhg < 0.98:
            return "mbar", "0.1 source units/code; effective mbar (nominal label mmHg)"
        if mmhg > 0.99 and mbar < 0.98:
            return "mmHg", "0.075 source units/code; effective mmHg"
    return "source units", "Ambiguous CO2 quantisation; nominal source label mmHg"


def awp_calibration(samples):
    """Identify likely AWP stored-gain family; retain nominal hPa and raw values."""
    values = np.unique(samples[np.isfinite(samples)])
    if len(values) < 10:
        return "Ambiguous airway-pressure quantisation; nominal hPa"
    standard = on_quantisation_grid(values, 0.1, -20)
    alt = on_quantisation_grid(values, 0.1064, -22)
    fine = on_quantisation_grid(values, 0.01)
    if standard > 0.99 and alt < 0.98:
        return "0.1 hPa/code, offset -20; consistent with nominal calibration"
    if alt > 0.99 and standard < 0.98:
        return "0.1064 hPa/code, offset -22; source calibration caveat: corrected hPa = (raw + 22) * 0.1 / 0.1064 - 20"
    if fine > 0.99 and standard < 0.98 and alt < 0.98:
        return "0.01 hPa/code, offset 0; source calibration caveat: corrected hPa = raw * 10 - 20"
    return "Ambiguous airway-pressure quantisation; nominal hPa"


def download_csv(path: Path, endpoint: str) -> Path:
    """Atomically cache one API CSV (the metadata tables and TID tracks use the same API)."""
    for attempt in range(3):
        if path.is_file():
            return path
        try:
            with urllib.request.urlopen(API + endpoint, timeout=120) as response:
                content = response.read()
            body = content if content[:2] == b"\x1f\x8b" else gzip.compress(content)
            with TemporaryDirectory(dir=path.parent) as temporary:
                partial_path = Path(temporary) / "track.csv.gz"
                partial_path.write_bytes(body)
                pd.read_csv(partial_path, nrows=1)
                partial_path.rename(path)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    return path


def track_file(source_dir: Path, tid: str) -> Path:
    folder = source_dir / "waveforms"
    folder.mkdir(exist_ok=True)
    return download_csv(folder / f"{tid}.csv.gz", tid)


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
    calibration = {}
    for row in tracks:
        t, v = read_track(track_file(source_dir, str(row["tid"])), row["tname"])
        if row["tname"] in WAVES:
            name, rate, unit = WAVES[row["tname"]]
            start, samples, residual = wave_signal(t, v, rate)
            residuals.append(residual)
            if row["tname"] == "Primus/CO2":
                unit, evidence = co2_unit(samples)
                calibration[name] = {"source_unit": "mmHg", "calibration_evidence": evidence,
                                     "measurement": "sidestream capnography"}
            elif row["tname"] == "Primus/AWP":
                calibration[name] = {"source_unit": "hPa", "calibration_evidence": awp_calibration(samples),
                                     "measurement": "airway pressure"}
            signals.setdefault(rate, []).append((name, start, samples, unit, row["tname"]))
        else:
            numeric.append(pd.DataFrame({"track": row["tname"], "time_s": t, "value": v, "unit": NUMERIC[row["tname"]]}))
    if not signals:
        return None
    grids = build_grids(signals)
    for _, meta in grids.values():
        for name, info in calibration.items():
            if name in meta:
                meta[name].update(info)
    has_co2 = any(r["tname"] == "Primus/CO2" for r in tracks)
    primary = "capnography" if has_co2 else next(iter(next(iter(grids.values()))[0]))
    condition = "zero recorded NMB bolus; ventilation unconfirmed"
    quality = ("native sidestream CO2; ventilation status unconfirmed; "
               "breath detector uses unchanged source values and reports timing only")
    if not has_co2:
        condition += "; native sidestream CO2 absent"
        quality = "native sidestream CO2 absent; monitor ETCO2 and other recorded waveforms retained"
    quality += f"; maximum waveform end-anchor residual {max(residuals, default=0):.3f} s"

    def write(out):
        rid = save_record(out, "vitaldb", key, str(int(case["subjectid"])), condition, grids, primary,
                          session=key, source="VitalDB open API", quality=quality, extract_breaths=has_co2)
        if numeric:
            pd.concat(numeric, ignore_index=True).to_parquet(out / rid / "irregular_tracks.parquet", index=False)
        (out / rid / "source_tracks.json").write_text(json.dumps([r["tid"] for r in tracks]))
        return rid

    return stage_atomically(stage_dir, write)


def read_table(source_dir: Path, name: str) -> pd.DataFrame:
    path = source_dir / f"{name}.csv.gz"
    if not path.exists():
        legacy = source_dir / f"{name}.csv"
        path = legacy if legacy.exists() else download_csv(path, name)
    # Original VitalDB API returns gzip, including historical caches named .csv.
    with path.open("rb") as fh:
        compressed = fh.read(2) == b"\x1f\x8b"
    return pd.read_csv(path, compression="gzip" if compressed else None)


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    cases = read_table(source_dir, "cases")
    tracks = read_table(source_dir, "trks")
    cases = cases[(cases.intraop_rocu.fillna(0) <= 0) & (cases.intraop_vecu.fillna(0) <= 0)].sort_values("caseid")
    clinical = cases[list(CASE_COLUMNS)].copy()
    clinical["has_roc_rate_track"] = clinical.caseid.isin(
        tracks.loc[tracks.tname.eq("Orchestra/ROC_RATE"), "caseid"]
    )
    # Presence is a screening flag, not evidence of bolus dose or ventilation.
    clinical.to_parquet(stage_dir / "cases.parquet", index=False)
    tracks = tracks[tracks.tname.isin(set(WAVES) | set(NUMERIC))]
    by_case = {cid: group.to_dict("records") for cid, group in tracks.groupby("caseid")}
    items = [(case, by_case.get(case["caseid"], [])) for case in cases.to_dict("records")]
    staged = map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), items, workers)
    return [rid for rid in staged if rid is not None]
