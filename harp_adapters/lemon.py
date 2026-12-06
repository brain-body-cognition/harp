"""MPI-LEMON resting MRI respiration in BIDS physio files with their JSON sidecars.

Some LEMON sidecars carry a session label that differs from their folder. The
adapter then uses the single sidecar in the same folder with the same task,
direction and run, and records the substitution in `source_quality`.
"""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path

import pandas as pd

from harp_adapters.wave import map_items, save_record, stage_atomically


def sidecar(path: Path) -> tuple[Path, bool]:
    direct = path.with_name(path.name.replace(".tsv.gz", ".json"))
    if direct.exists():
        return direct, False
    suffix = path.name.split("_task-", 1)[1].replace(".tsv.gz", ".json")
    candidates = list(path.parent.glob("*_task-" + suffix)) or list(path.parent.glob("*task-" + suffix))
    if len(candidates) != 1:
        raise ValueError(f"{path.name}: ambiguous sidecar {[c.name for c in candidates]}")
    return candidates[0], True


def convert(path: Path, source_dir: Path, stage_dir: Path) -> str:
    side_path, inferred = sidecar(path)
    side = json.loads(side_path.read_text())
    table = pd.read_csv(path, sep=r"\s+", header=None, float_precision="round_trip")
    table.columns = side["Columns"]
    person = path.parent.parent.parent.name
    session = person + "_" + path.parent.parent.name
    key = path.parent.parent.name + "_" + path.name.split("_recording")[0]
    quality = "session directory and filename conflict" if session not in path.name else "source recording"
    if inferred:
        quality += "; sidecar session label differs; matched same folder, task, direction and run"
    grids = {side["SamplingFrequency"]: (dict(table.items()), {})}
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "lemon", key, person, "rest", grids, "resp", session=session,
        source=str(path.relative_to(source_dir)), origin=side["StartTime"], quality=quality,
    ))


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    paths = sorted(source_dir.rglob("*resp_physio.tsv.gz"))
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), paths, workers)
