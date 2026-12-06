"""Soroka et al. 24-hour bilateral nasal airflow at the deposit's native 6 Hz.

Each visit folder holds `All.mat` (the full recording) and `sleep.mat`. The
sleep interval is located by matching the start of `sleep.mat` inside
`All.mat` and staged as a reconstructed event. Native polarity is retained and
nostril laterality is unconfirmed.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

import numpy as np
from scipy.io import loadmat

from harp_adapters.wave import map_items, save_record, stage_atomically

FS = 6
PROBE = 120


def locate(haystack: np.ndarray, needle: np.ndarray) -> int | None:
    """Return the first sample where the first PROBE rows of `needle` occur in `haystack`."""
    if len(needle) < PROBE or len(haystack) < PROBE:
        return None
    for index in np.flatnonzero(np.isclose(haystack[:, 0], needle[0, 0], atol=1e-5)):
        window = haystack[index : index + PROBE]
        if len(window) == PROBE and np.allclose(window, needle[:PROBE], atol=1e-5):
            return int(index)
    return None


def convert(visit: Path, source_dir: Path, stage_dir: Path) -> str:
    relative = visit.relative_to(source_dir)
    person = relative.parts[0]
    key = "_".join(relative.parts)
    full = loadmat(visit / "All.mat")["fieldValue"]
    if full.ndim != 2 or full.shape[1] != 2:
        raise ValueError(f"{key}: expected two nasal channels")
    events = []
    if (visit / "sleep.mat").exists():
        sleep = loadmat(visit / "sleep.mat")["fieldValue"]
        start = locate(full, sleep)
        if start is not None:
            events.append(("reconstructed_sleep_interval", start / FS, len(sleep) / FS))
    grids = {FS: (
        {"nasal_1": full[:, 0], "nasal_2": full[:, 1]},
        {"nasal_1": dict(measurement="unilateral nasal signal")},
    )}
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "soroka", key, person, "ambulatory", grids, "nasal_1", events, session=key,
        source=str((visit / "All.mat").relative_to(source_dir)),
        quality="native polarity retained; nostril laterality unconfirmed",
    ))


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    visits = sorted(p.parent for p in source_dir.glob("subj_*/**/All.mat"))
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), visits, workers)
