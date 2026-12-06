"""Cardiff WAND session 6 LabChart physiology split into native 1 kHz blocks.

Each LabChart export interleaves header lines with numeric rows of elapsed time,
O2, CO2, pulse, respiration, the scanner volume trigger and transducer force.
The elapsed-time column restarts at each recording block, so every block is a
separate run. The longest block is the rest scan. Gas channels record fraction
in percent. Documented minors (age under 18) are excluded.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from harp_adapters.wave import map_items, save_record, stage_atomically

FS = 1000
NAMES = ["time_s", "O2", "CO2", "Pulse", "Respiration", "Volume_trigger", "trans_force"]


def is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def read_export(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """Return the numeric rows and header lines of one LabChart text export."""
    rows, headers = [], []
    with path.open(errors="replace") as stream:
        for line in stream:
            fields = line.rstrip("\r\n").split("\t")
            if fields and is_number(fields[0]):
                if len(fields) == 6:
                    fields.append("NaN")  # some exports omit the final force channel
                if len(fields) < 7 or (len(fields) > 7 and is_number(fields[7])):
                    raise ValueError(f"{path.name}: unexpected numeric width {len(fields)}")
                rows.append(fields[:7])
            elif line.strip():
                headers.append(line)
    frame = pd.DataFrame(rows, columns=NAMES).astype(float)
    return frame.astype({n: "float32" for n in NAMES[1:]}), headers


def declared_units(headers: list[str]) -> dict:
    for line in headers:
        fields = line.rstrip("\r\n").split("\t")
        if len(fields) > 1 and fields[0] == "UnitName=":
            return dict(zip(NAMES[1:], fields[1:]))
    return {}


def convert(item, source_dir: Path, stage_dir: Path) -> list:
    path, person, phenotype = item
    frame, headers = read_export(path)
    units = declared_units(headers)
    if units and (units.get("O2"), units.get("CO2")) != ("%O2", "%CO2"):
        raise ValueError(f"{person}: unexpected WAND gas units")
    meta = {name: {"unit": "source units"} for name in NAMES[1:]}
    meta["O2"] = {"unit": "%", "measurement": "expired O2 fraction"}
    meta["CO2"] = {"unit": "%", "measurement": "expired CO2 fraction"}
    meta["Respiration"] = {"unit": "source units", "measurement": "chest movement"}
    meta["time_s"] = {"unit": "s"}
    clock = frame.time_s.to_numpy()
    starts = np.r_[0, np.flatnonzero(np.diff(clock) < 0) + 1, len(clock)]
    longest = int(np.argmax(np.diff(starts)))
    staged = []
    for block, (a, b) in enumerate(zip(starts[:-1], starts[1:]), 1):
        if not np.allclose(clock[a:b], clock[a] + np.arange(b - a) / FS, atol=1e-6, rtol=0):
            raise ValueError(f"{person}: block {block} clock is irregular")
        waves = {name: frame[name].to_numpy()[a:b] for name in NAMES}
        condition = "7T rest scan" if block - 1 == longest else "7T rest auxiliary block"
        key = f"{person}_ses-06_block-{block:02}"
        staged.append(stage_atomically(stage_dir, lambda out: save_record(
            out, "wand", key, person, condition, {FS: (waves, meta)}, "Respiration",
            phenotype=phenotype, session=f"{person}_ses-06", source=str(path.relative_to(source_dir)),
        )))
    return staged


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    people = pd.read_csv(source_dir / "participants.tsv", sep="\t").set_index("participant_id")
    items = []
    for path in sorted(source_dir.glob("sub-*/ses-06/func/*_ses-06_task-rest_physio.tsv")):
        person = path.name.split("_")[0]
        phenotype = {}
        if person in people.index:
            row = people.loc[person]
            age = pd.to_numeric(row.get("age"), errors="coerce")
            if pd.notna(age) and age < 18:
                continue
            if pd.notna(age):
                phenotype["age_years"] = float(age)
            if pd.notna(row.get("sex")):
                phenotype["sex"] = row["sex"]
        items.append((path, person, phenotype))
    nested = map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), items, workers)
    return [rid for rids in nested for rid in rids]
