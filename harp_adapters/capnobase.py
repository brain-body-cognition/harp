"""CapnoBase benchmark cases from MATLAB v7.3 (HDF5) files with rater annotations."""

from __future__ import annotations

from functools import partial
from pathlib import Path

import numpy as np

from harp_adapters.wave import map_items, save_record, stage_atomically


def read_case(path: Path) -> dict:
    import h5py

    with h5py.File(path, "r") as h:
        def values(name):
            node = h[name]
            return np.array([]) if node.attrs.get("MATLAB_empty") else node[()].ravel()

        def text(name):
            return bytes(h[name][()].ravel().astype("uint8")).decode()

        rates = {k: float(values(f"param/samplingrate/{k}")[0]) for k in h["param/samplingrate"]}
        if len(set(rates.values())) != 1:
            raise ValueError("CapnoBase channels on different clocks")
        rate = rates["co2"]
        waves = {k: values(f"signal/{k}/y") for k in ("co2", "pleth", "ecg")}
        if len({len(v) for v in waves.values()}) != 1:
            raise ValueError("CapnoBase channel lengths differ")
        # Rater sample indices map to time as index / fs, matching the publisher's reference trends.
        events = []
        for signal, label in (("co2", "startexp"), ("co2", "startinsp"), ("pleth", "peak"), ("ecg", "peak")):
            events += [(f"rater:{signal}_{label}", x / rate, 0.0) for x in values(f"labels/{signal}/{label}/x")]
        for signal in ("co2", "pleth", "ecg"):
            bounds = values(f"labels/{signal}/artif/x")
            if len(bounds) % 2:
                raise ValueError("Unpaired artefact bounds")
            events += [(f"rater:{signal}_artifact", a / rate, (b - a) / rate) for a, b in bounds.reshape(-1, 2)]
        phenotype = {}
        for field, name in (("age", "age_years"), ("weight", "weight_kg")):
            v = values(f"meta/subject/{field}")
            if len(v) and np.isfinite(v[0]):
                phenotype[name] = float(v[0])
        return dict(
            key=text("param/case/id"), rate=rate, waves=waves, phenotype=phenotype,
            events=sorted(events, key=lambda e: (e[1], e[0])),
            ventilation=text("meta/treatment/ventilation"),
        )


def convert(path: Path, source_dir: Path, stage_dir: Path) -> str:
    case = read_case(path)
    # The publisher states no physical units for these waveforms.
    meta = {k: {"unit": "source units"} for k in case["waves"]}
    meta["co2"]["measurement"] = "capnogram periodicity"
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "capnobase", case["key"], case["key"], f"anaesthesia {case['ventilation']} ventilation",
        {case["rate"]: (case["waves"], meta)}, "co2", case["events"], case["phenotype"],
        session=case["key"], source=str(path.relative_to(source_dir)),
    ))


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    paths = sorted(source_dir.glob("*.mat"))
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), paths, workers)
