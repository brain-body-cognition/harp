"""AABC Release 2 CMRR physiology with harmonised adult phenotypes.

CMRR logs record TRIG, ACQ, EXT, RESP and PULS at 400 Hz. RESP and PULS are
12-bit ADC counts. Menopause_Adjud and STRAW10 are Release 2 completeness flags
(data available yes or no) and never encode menopausal status. Release 2 codes
ages of 90 and above as text, kept here as 90 with `age_truncated_at_90`.
"""

from __future__ import annotations

import re
from functools import partial
from pathlib import Path

import pandas as pd

from harp_adapters.wave import map_items, save_record, stage_atomically

FS = 400
METADATA = "AABC_Release2_Non-imaging_Data-XL.csv"
RUN_PATTERN = re.compile(r"^(rfMRI_REST|tfMRI_|mbPCASL|dMRI)")
VISIT_PATTERN = re.compile(r"^(HCA\d+)_(V[1-4])_MR$")
CHANNELS = {
    "TRIG": ("trigger", "boolean"),
    "ACQ": ("acquisition", "boolean"),
    "EXT": ("external_trigger", "boolean"),
    "RESP": ("belt", "source digital counts"),
    "PULS": ("pulse", "source digital counts"),
}
ADC = dict(digital_min=0, digital_max=4095)
PHENOTYPE_COLUMNS = {
    "age_open": "age_years",
    "sex": "sex",
    "bmi": "bmi",
    "race": "race",
    "ethnicity": "ethnicity",
    "site": "site",
    "scanner": "scanner",
    "study": "source_study",
    "RESPIRATORY_MEDS": "respiratory_medication_count",
    "BP_MEDS": "blood_pressure_medication_count",
    "CARDIOVASCULAR_MEDS": "cardiovascular_medication_count",
    "HORMONE_MEDS": "hormone_medication_count",
    "ESTROGEN_MEDS": "estrogen_medication_count",
    "Menopause_Adjud": "menopause_adjudication_data_available",
    "STRAW10": "straw10_data_available",
}
NUMERIC = {"age_years", "bmi"} | {v for v in PHENOTYPE_COLUMNS.values() if v.endswith("_count")}


def phenotypes(path: Path) -> dict:
    if not path.is_file():
        return {}
    table = pd.read_csv(path, low_memory=False)
    table.columns = [c.split(" - ")[0] for c in table.columns]
    table = table.set_index("id_event")[list(PHENOTYPE_COLUMNS)].rename(columns=PHENOTYPE_COLUMNS)
    table["age_truncated_at_90"] = table.age_years.eq("90 or older")
    table["age_years"] = table.age_years.replace("90 or older", 90)
    for col in NUMERIC:
        table[col] = pd.to_numeric(table[col], errors="coerce")
    for col in ("menopause_adjudication_data_available", "straw10_data_available"):
        table[col] = table[col].map({"YES": True, "NO": False})
    rows = table.to_dict("index")
    return {event: {k: v for k, v in row.items() if pd.notna(v)} for event, row in rows.items()}


def read_log(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if list(frame.columns) != list(CHANNELS):
        raise ValueError("Unexpected CMRR column header")
    if frame.empty or frame.to_numpy().dtype.kind != "i":
        raise ValueError("CMRR log is empty or holds non-integer samples")
    if frame.to_numpy().min() < 0 or frame.to_numpy().max() > 4095:
        raise ValueError("CMRR samples outside the 12-bit ADC range")
    return frame


def convert(item, source_dir: Path, stage_dir: Path) -> str:
    visit, run, log, phenotype = item
    person, session, _ = visit.name.split("_")
    frame = read_log(log)
    waves = {CHANNELS[c][0]: frame[c].to_numpy().astype("int16") for c in CHANNELS}
    meta = {
        CHANNELS[c][0]: dict(unit=CHANNELS[c][1], source_column=c, **(ADC if c in ("RESP", "PULS") else {}))
        for c in CHANNELS
    }
    meta["belt"]["measurement"] = "chest movement"
    return stage_atomically(stage_dir, lambda out: save_record(
        out, "aabc", f"{person}_{session}_{run.name}", person, run.name, {FS: (waves, meta)}, "belt",
        phenotype=phenotype, session=f"{person}_{session}", source=str(log.relative_to(source_dir)),
    ))


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    traits = phenotypes(source_dir / METADATA)
    items = []
    for visit in sorted(p for p in source_dir.iterdir() if VISIT_PATTERN.match(p.name)):
        for run in sorted((visit / "unprocessed").glob("*")):
            logs = sorted((run / "LINKED_DATA/PHYSIO").glob("*.csv"))
            if not run.is_dir() or not RUN_PATTERN.match(run.name) or not logs:
                continue
            if len(logs) > 1:
                raise ValueError(f"More than one physiology CSV in {run.relative_to(source_dir)}")
            items.append((visit, run, logs[0], traits.get(visit.name.removesuffix("_MR"), {})))
    return map_items(partial(convert, source_dir=source_dir, stage_dir=stage_dir), items, workers)
