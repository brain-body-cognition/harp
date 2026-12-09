"""Kluger, Gross & Keitel (2024), OSF ysb3g — released FieldTrip traces.

Keep all seven source traces at the shared 600 Hz sample grid. Respiration
is a filtered chest-belt signal, not airflow. The EyeLink right-eye area is
in uncalibrated source units. No cardiac channel is present in the release.
"""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from scipy.io import loadmat

from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record

COHORT = Cohort(
    name="kluger",
    title="Kluger, Gross & Keitel (2024) — A Dynamic Link between Respiration and Arousal",
    upstream="https://doi.org/10.1523/JNEUROSCI.1173-24.2024",
    access="Public OSF ysb3g; no data licence specified; use locally",
    layout="preproc_rest.zip, preproc_deepnormal.zip, preproc_task.zip from OSF ysb3g",
    module="sl1309_kluger",
    role="Continuous chest belt and right-eye pupil area during rest, breathing manipulation and visual task",
    version="2024 OSF data",
    licence="No data licence specified at OSF (MIT refers to analysis code only)",
)
CHANNELS = {
    "respir": ("belt", "chest movement, BIOPAC belt; source zero-phase filtered"),
    "eyeh": ("gaze_horizontal", "right-eye horizontal gaze, uncalibrated"),
    "eyev": ("gaze_vertical", "right-eye vertical gaze, uncalibrated"),
    "eyepupil": ("pupil_area", "right-eye EyeLink 1000 plus pupil area, uncleaned"),
    "eyepupil_int": ("pupil_area_interpolated", "right-eye pupil area, blink-interpolated"),
    "eyepupil_filt_regr": ("pupil_area_clean", "right-eye pupil area, blink-response regressed and low-pass filtered"),
    "eyepupil_filt_slow": ("pupil_area_slow", "right-eye pupil area, source slow component"),
}
ARCHIVES = ("preproc_rest.zip", "preproc_deepnormal.zip", "preproc_task.zip")


def stage_one(item, stage_dir):
    archive, member = item
    stem = Path(member).stem
    match = re.fullmatch(r"(A\d{4})(?:_(deep|normal|\d{2}))?", stem)
    if not match:
        raise ValueError(f"Unexpected recording name {member}")
    person, suffix = match.groups()
    condition = {"deep": "deep_breathing", "normal": "normal_breathing", None: "rest"}.get(suffix, "visual_detection_task")
    with ZipFile(archive) as z:
        data = loadmat(BytesIO(z.read(member)), simplify_cells=True)
    # The task archives use "data2"; most other archives use "data".
    data = data.get("data2", data.get("data"))
    labels = list(data["label"])
    values = np.asarray(data["trial"])
    times = np.asarray(data["time"]).reshape(-1)
    fs = float(data["fsample"])
    if set(labels) != set(CHANNELS) or values.shape != (len(labels), len(times)):
        raise ValueError(f"{member}: unexpected channels or dimensions")
    if fs != 600 or not np.allclose(np.diff(times), 1/fs, atol=1e-8, rtol=0):
        raise ValueError(f"{member}: unexpected released sample grid")
    waves = {"time_s": times}
    meta = {"time_s": {"unit": "s", "source_label": "data.time"}}
    for label, row in zip(labels, values, strict=True):
        name, measurement = CHANNELS[label]
        waves[name] = row
        meta[name] = dict(unit="a.u.", measurement=measurement, source_label=label)
    key = stem if suffix else f"{person}_rest"
    return save_record(
        stage_dir, COHORT.name, key, person, condition,
        {fs: (waves, meta)}, "belt",
        source=f"{archive.name}:{member}",
        quality="Released preprocessed FieldTrip traces; raw pupil also retained",
        polarity_known="false",
        polarity_evidence="BIOPAC chest belt; polarity relative to inspiration not established in release",
        run_fields={"task_block": int(suffix) if suffix and suffix.isdigit() else None},
    )


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    files = []
    for name in ARCHIVES:
        archive = source_dir / name
        with ZipFile(archive) as z:
            files.extend((archive, filename) for filename in sorted(z.namelist())
                         if filename.endswith(".mat") and not filename.startswith("__MACOSX"))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(partial(stage_one, stage_dir=stage_dir), files))
