"""HCP Young Adult CMRR physiology logs at their native 400 Hz in int16 counts."""

from __future__ import annotations

import hashlib
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from harp_adapters.wave import map_items, save_record, stage_atomically

FS = 400
NAMES = ("trigger", "belt", "pulse")


def identify(path: Path) -> dict:
    """Derive run, session and condition labels from the HCP log name."""
    tokens = path.name.removesuffix(".gz").removesuffix(".txt").split("_")
    person = tokens[0]
    embedded_retest = len(tokens) > 2 and tokens[1] == "retest"
    if embedded_retest:
        tokens = [tokens[0]] + tokens[2:]
    if len(tokens) < 5 or tokens[1] != "3T" or not person.isdigit():
        raise ValueError(f"Unexpected HCP log name: {path.name}")
    retest = embedded_retest or any("retest" in part.lower() for part in path.parent.parts)
    parts = tokens[2:]
    prefix = "_retest_" if retest else "_"
    return dict(
        person=person,
        key=person + prefix + "_".join(tokens[1:]) if retest else "_".join(tokens),
        condition=("retest_" if retest else "") + "_".join(parts[:-2]),
        session=person + prefix + "_".join(parts[:-3]),
    )


def convert(item, source_dir: Path, stage_dir: Path) -> str:
    path, label = item
    samples = pd.read_csv(path, sep=r"\s+", header=None).to_numpy()
    if samples.ndim != 2 or samples.shape[1] != 3 or not len(samples):
        raise ValueError("Expected trigger, belt and pulse columns")
    if not np.isfinite(samples).all() or not np.equal(samples, np.trunc(samples)).all():
        raise ValueError("Non-integer HCP digital samples")
    if samples.min() < -32768 or samples.max() > 32767:
        raise ValueError("HCP samples exceed int16")
    waves = dict(zip(NAMES, samples.astype("int16").T))
    grids = {FS: (waves, {name: {"unit": "source digital counts"} for name in NAMES})}
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "hcp", label["key"], label["person"], label["condition"], grids, "belt",
        session=label["session"], source=str(path.relative_to(source_dir)),
    ))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    by_key = {}
    for path in sorted(source_dir.rglob("*_Physio_log.txt*")):
        if path.name.startswith("._") or not path.stat().st_size:
            continue
        label = identify(path)
        # The same retest log can appear in more than one release folder.
        if label["key"] in by_key:
            if digest(by_key[label["key"]][0]) != digest(path):
                raise ValueError(f"Conflicting HCP logs for {label['key']}")
            continue
        by_key[label["key"]] = (path, label)
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), by_key.values(), workers)
