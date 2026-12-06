"""Perez et al. narrative attention respiration and ECG from the Paris source matrices.

`RAW_RESP` is a story by condition cell array whose columns are participants.
ECG sits in `ECG_A` (condition 1) and `ECG_D` (condition 2) on its own clock.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.io import loadmat

from harp_adapters.wave import save_record, stage_atomically

SOURCE = "RAW_RESP_Paris.mat and RAW_ECG_Paris.mat; source matrix columns"


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    # Both matrices are loaded once, so this cohort stages serially.
    resp = loadmat(source_dir / "RAW_RESP_Paris.mat")
    ecg = loadmat(source_dir / "RAW_ECG_Paris.mat")
    resp_fs = float(resp["SF_RESP"].item())
    ecg_fs = float(ecg["SF_ECG"].item())
    cells = resp["RAW_RESP"]
    staged = []
    for story, condition in np.ndindex(cells.shape):
        for person in range(cells[story, condition].shape[1]):
            key = f"{story + 1:02}_{condition + 1}_{person + 1:02}"
            grids = {
                resp_fs: ({"respiration": cells[story, condition][:, person]}, {}),
                ecg_fs: ({"ecg": ecg[("ECG_A", "ECG_D")[condition]][0, story][:, person]}, {}),
            }
            staged.append(stage_atomically(stage_dir, lambda out: save_record(
                out, "perez", key, str(person + 1), f"story {story + 1} condition {condition + 1}",
                grids, "respiration", source=SOURCE,
            )))
    return staged
