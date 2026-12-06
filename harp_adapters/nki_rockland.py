"""NKI-Rockland Sample open BIDS physiology for rest, breath-hold and diffusion scans.

Physiology is recorded at 62.5 Hz. Sessions with a documented age under 18 are
excluded, as are sessions of unknown age from participants with any documented
minor session. Despiked derivative recordings are skipped.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from functools import partial
from pathlib import Path

import pandas as pd

from harp_adapters.wave import map_items, save_record, stage_atomically

FS = 62.5
TASK = re.compile(r"_(task-(rest|BREATHHOLD)(_acq-[A-Za-z0-9]+)?)_physio\.tsv\.gz$")


def kind_of(path: Path) -> str | None:
    if "_recording-despiked_" in path.name:
        return None
    if path.parent.name == "dwi":
        return "dwi"
    match = TASK.search(path.name)
    return match[1] if match else None


def session_ages(source_dir: Path) -> dict:
    ages = {}
    for table_path in source_dir.glob("sub-*/sub-*_sessions.tsv"):
        sub = table_path.name.split("_")[0].removeprefix("sub-")
        # A minority of session tables are comma-separated despite the .tsv name.
        sep = "\t" if "\t" in table_path.open().readline() else ","
        table = pd.read_csv(table_path, sep=sep, dtype=str)
        table.columns = table.columns.str.strip().str.removeprefix("\ufeff")
        column = "session" if "session" in table else "session_id"
        for row in table.to_dict("records"):
            ages[sub, str(row[column]).removeprefix("ses-")] = pd.to_numeric(row.get("age"), errors="coerce")
    return ages


def convert(item, source_dir: Path, stage_dir: Path) -> str:
    path, sub, ses, kind, age, traits = item
    side = json.loads(path.with_name(path.name.replace(".tsv.gz", ".json")).read_text())
    if side["SamplingFrequency"] != FS:
        raise ValueError(f"{path.name}: unexpected sampling rate")
    table = pd.read_csv(path, sep="\t", header=None, float_precision="round_trip")
    names = list(side["Columns"])
    if table.shape[1] == len(names) + 1 and table.iloc[:, -1].isna().all():
        table = table.iloc[:, :-1]  # trailing tab on every line
    if table.shape[1] != len(names) or not len(table):
        raise ValueError(f"{path.name}: column count differs from sidecar")
    seen = Counter()
    unique = []
    for name in names:
        seen[name] += 1
        unique.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    waves = {name: table.iloc[:, i].to_numpy(float) for i, name in enumerate(unique)}
    meta = {u: {"unit": side.get(n, {}).get("Units", "source units")} for n, u in zip(names, unique)}
    events = []
    events_path = path.with_name(path.name.replace("_physio.tsv.gz", "_events.tsv"))
    if events_path.is_file():
        source_events = pd.read_csv(events_path, sep="\t")
        events = [(str(t), float(o), float(d)) for o, d, t in source_events[["onset", "duration", "trial_type"]].itertuples(index=False)]
    phenotype = {k: v for k, v in traits.items() if pd.notna(v)}
    if pd.notna(age):
        phenotype["age_years"] = float(age)
    quality = (
        "source recording; adult session (age >= 18 at scan)"
        if pd.notna(age)
        else "source recording; scan age unreported (no minor sessions documented)"
    )
    condition = kind.replace("task-", "").replace("_acq-", " acq-").lower()
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "nki_rockland", f"{sub}_{ses}_{kind}", sub, condition, {FS: (waves, meta)}, "respiratory", events,
        phenotype=phenotype, session=f"{sub}_{ses}", source=str(path.relative_to(source_dir)),
        origin=float(side.get("StartTime", 0.0)), quality=quality,
    ))


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    ages = session_ages(source_dir)
    minors = {sub for (sub, _), age in ages.items() if pd.notna(age) and age < 18}
    people = pd.read_csv(source_dir / "participants.tsv", sep="\t", dtype=str)
    people["participant_id"] = people.participant_id.str.strip().str.removeprefix("sub-")
    traits = people.set_index("participant_id")[["sex", "handedness"]].to_dict("index")
    items = []
    for path in sorted(source_dir.glob("sub-*/ses-*/*/*_physio.tsv.gz")):
        kind = kind_of(path)
        if kind is None:
            continue
        sub = path.parts[-4].removeprefix("sub-")
        ses = path.parts[-3].removeprefix("ses-")
        age = ages.get((sub, ses), float("nan"))
        eligible = age >= 18 if pd.notna(age) else sub not in minors
        if eligible:
            items.append((path, sub, ses, kind, age, traits.get(sub, {})))
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), items, workers)
