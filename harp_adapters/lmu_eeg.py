"""LMU respiration and memory EEG (Open Data LMU 596) from continuous FieldTrip files.

Each session folder `P<nn>_<obj|sce>/<loc|ret1|ret2>/` holds a full-session
FieldTrip `.mat` file (MATLAB v7.3 or v5) at 200 Hz, decimated from a 1 kHz
acquisition, plus a BrainVision `.vmrk` marker file on the 1 kHz clock.

`Resp1` and `Resp2` are monopolar channels dominated by shared common-mode
drift. Their bipolar difference `Resp1 - Resp2` isolates the breathing
waveform. Both native channels are staged losslessly and single-channel breath
extraction is left to downstream work on the verified bipolar difference.
"""

from __future__ import annotations

import re
import zipfile
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from harp_adapters.wave import map_items, save_record, stage_atomically

ARCHIVE = "openData.zip"
SESSION_FILE = re.compile(r"(?:^|/)(P\d+)_(obj|sce)/(loc|ret1|ret2)/P\d+_(?:obj|sce)_(?:loc|ret1|ret2)\.mat$")
RESPIRATION = ("Resp1", "Resp2")
NOTE = "monopolar Resp1 and Resp2 share common-mode drift; derive breathing from Resp1 - Resp2"


def read_fieldtrip(path: Path) -> dict:
    """Return labels, units, the continuous trial, its time axis and both sampling rates."""
    try:
        from scipy.io import loadmat

        contents = loadmat(path, simplify_cells=True)
        data = next(v for k, v in contents.items() if not k.startswith("__"))
        return dict(
            label=list(data["label"]), unit=list(data["hdr"]["chanunit"]),
            trial=np.atleast_2d(data["trial"]), time=np.ravel(data["time"]),
            fs=float(data["fsample"]), acquisition_fs=float(data["hdr"]["Fs"]),
        )
    except NotImplementedError:
        import h5py

        with h5py.File(path, "r") as h:
            group = h[next(k for k in h if not k.startswith("#"))]

            def strings(node):
                return ["".join(map(chr, h[ref][()].ravel())) for ref in node[()].ravel()]

            return dict(
                label=strings(group["label"]), unit=strings(group["hdr/chanunit"]),
                trial=h[group["trial"][()].ravel()[0]][()].T, time=h[group["time"][()].ravel()[0]][()].ravel(),
                fs=float(group["fsample"][()].item()), acquisition_fs=float(group["hdr/Fs"][()].item()),
            )


def read_markers(text: str, acquisition_fs: float) -> list:
    events = []
    for line in text.splitlines():
        match = re.fullmatch(r"Mk\d+=(.*)", line.strip())
        if not match:
            continue
        kind, description, sample, size = match[1].split(",")[:4]
        label = "brainvision_" + kind.lower().replace(" ", "_")
        if description.strip():
            label += "_" + re.sub(r"\s+", "", description)
        events.append((label, (int(sample) - 1) / acquisition_fs, int(size) / acquisition_fs))
    return events


def convert(item, source_dir: Path, stage_dir: Path) -> str:
    member, person, day, task = item
    archive = source_dir / ARCHIVE
    with TemporaryDirectory(dir=stage_dir, prefix=".lmu-") as temporary:
        if archive.is_file():
            with zipfile.ZipFile(archive) as z:
                session = z.extract(member, temporary)
                markers = [n for n in z.namelist() if n.startswith(member.rsplit("/", 1)[0] + "/") and n.endswith(".vmrk")]
                marker_text = z.read(markers[0]).decode("utf-8-sig", errors="replace") if len(markers) == 1 else ""
        else:
            session = source_dir / member
            markers = list(session.parent.glob("*.vmrk"))
            marker_text = markers[0].read_text("utf-8-sig", errors="replace") if len(markers) == 1 else ""
        data = read_fieldtrip(Path(session))
    if data["trial"].shape[0] != len(data["label"]):
        data["trial"] = data["trial"].T
    clock = data["time"]
    if not np.allclose(np.diff(clock), 1 / data["fs"], atol=1e-6):
        raise ValueError(f"{member}: irregular FieldTrip time axis")
    waves = {name: data["trial"][data["label"].index(name)] for name in RESPIRATION}
    meta = {name: {"unit": data["unit"][data["label"].index(name)], "measurement": NOTE} for name in RESPIRATION}
    start, end = clock[0], clock[-1] + 1 / data["fs"]
    events = [e for e in read_markers(marker_text, data["acquisition_fs"]) if start <= e[1] and e[1] + e[2] <= end]
    key = f"{person}_{day}_{task}"
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "lmu_eeg", key, person, f"{day}_{task}", {data["fs"]: (waves, meta)}, "Resp1", events,
        session=f"{person}_{day}", source=f"{ARCHIVE}#{member}", origin=float(start),
        quality="source recording; " + NOTE, extract_breaths=False,
        run_fields={"source_original_rate_hz": data["acquisition_fs"]},
    ))


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    archive = source_dir / ARCHIVE
    if archive.is_file():
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
    else:
        names = [p.relative_to(source_dir).as_posix() for p in source_dir.rglob("*.mat")]
    items = [(name, *SESSION_FILE.search(name).groups()) for name in sorted(names) if SESSION_FILE.search(name)]
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), items, workers)
