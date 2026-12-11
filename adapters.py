"""Read acquisition-native samples, source identities and annotations."""

import hashlib
import io
import json
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd
import wfdb
from hard_data.sources import file_sha256 as digest
from hard_data.readers.physiology import read_wfdb
from harp_adapters.raw_source_trace import source_members
from scipy.io import loadmat


def venturi(rows, root, dataset):
    labels = [
        "time_s",
        "pressure_cmh2o",
        "flow_l_s",
        "volume_l",
        "chest_mm",
        "abdomen_mm",
    ]
    expected = [
        "Time [s]",
        "Pressure [cmH2O]",
        "Flow [L/s]",
        "V_tidal [L]",
        "Chest [mm]",
        "Abd [mm]",
    ]
    phenotypes = {}
    if dataset == "cpap":
        sheet = pd.read_excel(
            root / next(r.path for r in rows if r.path.endswith("subject-info.csv"))
        )
        sheet.columns = sheet.columns.str.strip()
        for _, row in sheet.iterrows():
            if pd.isna(row["Subject Number"]):
                continue
            key = str(int(row["Subject Number"])).zfill(2)
            phenotypes[key] = {
                "age_years": row["Age [years]"],
                "sex": row["Sex"],
                "bmi": row["Weight [kg]"] / (row["Height [cm]"] / 100) ** 2,
                "asthma_source": row["Asthmatic (Y/N)"],
                "medication_source": row["Asthma Medication"],
            }
    for r in rows:
        if r.kind != "processed":
            continue
        src = pd.read_csv(root / r.path, float_precision="round_trip")
        if list(src.columns[:6]) != expected:
            raise ValueError(f"Unexpected source columns: {r.path}")
        wave = src.iloc[:, :6].copy()
        wave.columns = labels
        # EIT and inspiration index lists are padded columns on independent axes.
        wave = wave.dropna(how="all").reset_index(drop=True)
        marks = src.iloc[:, 6].dropna().to_numpy()
        # MATLAB pads its one-based event lists with zeros.
        marks = marks[marks != 0]
        if not (
            (marks == marks.astype(int)) & (marks >= 1) & (marks <= len(wave))
        ).all():
            raise ValueError(f"Invalid source index: {r.path}")
        times = wave.time_s.to_numpy()[marks.astype(int) - 1]
        events = [("publisher_inspiratory_index", t, 0.0) for t in times]
        yield {
            "dataset": dataset,
            "record": r.record,
            "person": r.person,
            "condition": r.condition,
            "wave": wave,
            "fs": 100.0,
            "signal": "flow_l_s",
            "source": r.path,
            "events": events,
            "phenotype": phenotypes.get(r.person, {}),
        }


def impedance(rows, root):
    for r in rows:
        if r.kind != "hea":
            continue
        path = root / r.path
        rec = read_wfdb(path.with_suffix(""),physical=True,smooth_frames=True)
        names = [n.rstrip(",").strip() for n in rec.sig_name]
        wave = pd.DataFrame(rec.p_signal, columns=names)
        wave.insert(0, "time_s", np.arange(len(wave)) / rec.fs)
        comments = " ".join(rec.comments)
        person = re.search(r"matched/(s[0-9]+)/", comments)[1]
        group = "p_" + hashlib.sha256(person.encode()).hexdigest()[:16]
        phen = re.search(r"<age>:\s*(\S+)\s+<sex>:\s*(\S+)", comments)
        annotation = wfdb.rdann(str(path.with_suffix("")), "breath")
        ann_csv = next(
            x for x in rows if x.record == r.record and x.kind == "annotations"
        )
        references = pd.read_csv(root / ann_csv.path)
        events, marks = [], {}
        for name, col in zip(("ann1", "ann2"), references.columns, strict=True):
            indices = np.unique(references[col].dropna().to_numpy()) - 1
            if not (
                (indices == indices.astype(int))
                & (indices >= 0)
                & (indices < len(wave))
            ).all():
                raise ValueError(f"Invalid annotation in {r.record}")
            marks[name] = indices
            events.extend((name, i / rec.fs, 0.0) for i in indices)
        for name, expected in marks.items():
            marked = annotation.sample[np.array(annotation.aux_note) == name]
            if name == "ann1":
                expected = np.setdiff1d(
                    expected, np.intersect1d(marks["ann1"], marks["ann2"])
                )
                # Some coincident annotations are represented in both WFDB streams.
                marked = np.setdiff1d(marked, marks["ann2"])
            if not np.array_equal(expected, marked):
                raise ValueError(f"Annotation mismatch in {r.record}")
        age = phen[1] if phen else ""
        yield {
            "dataset": "bidmc",
            "record": r.record,
            "person": group,
            "condition": "ICU bedside",
            "wave": wave,
            "fs": rec.fs,
            "signal": "RESP",
            "source": r.path,
            "events": events,
            "units": dict(zip(names, rec.units)),
            "source_trace": {
                "members": source_members(root, {"wfdb_header": path, "wfdb_signal":path.with_suffix(".dat"),
                            "annotation_wfdb":path.with_suffix(".breath"), "annotation_csv":root/ann_csv.path}),
                "channels": {name: {"origin":"source_recorded","operation":"calibrated",
                    "native_field":native, "member_roles":["wfdb_signal","wfdb_header"],
                    "description":"WFDB physical values from digitised source samples: (digital - baseline) / adc_gain",
                    "parameters":{"baseline":float(base),"adc_gain":float(gain),"source_unit":unit}}
                    for name,native,base,gain,unit in zip(names,rec.sig_name,rec.baseline,rec.adc_gain,rec.units)},
                "clock": {"origin":"archive_derived", "description":"Source sample index divided by header sampling frequency", "member_roles":["wfdb_header"]},
                "events": {"origin":"source_derived","operation":"standardised", "description":"Publisher two-annotator breath indices validated against WFDB sample annotations; CSV indices are one-based, convert to seconds on source sampling grid", "member_roles":["annotation_wfdb","annotation_csv","wfdb_header"]},
            },
            "phenotype": {
                "age_years": int(age) if age.isdigit() else None,
                "age_source": age,
                "sex": phen[2] if phen else None,
            },
        }


def shafiq(rows, root, trials):
    for r in rows:
        with ZipFile(root / r.path) as archive:
            for t in trials[trials.condition == r.condition].itertuples():
                buf = archive.read(t.archive_member)
                if hashlib.sha256(buf).hexdigest() != t.member_sha256:
                    raise ValueError(t.archive_member)
                matrix = loadmat(io.BytesIO(buf), variable_names=["mp36_s"])["mp36_s"]
                if matrix.shape != (4, t.n_samples):
                    raise ValueError(t.trial)
                wave = pd.DataFrame(
                    matrix.T, columns=["switch", "belt", "ecg", "nasal_thermal"]
                )
                wave.insert(0, "time_s", np.arange(len(wave)) / 100)
                switch = wave["switch"].to_numpy() > 1
                bounds = np.flatnonzero(np.diff(np.r_[False, switch, False])).reshape(
                    -1, 2
                )
                events = [
                    ("hand_switch_high", a / 100, (b - a) / 100) for a, b in bounds
                ]
                yield {
                    "dataset": "shafiq",
                    "record": t.trial,
                    "person": t.participant,
                    "condition": t.condition,
                    "fs": 100.0,
                    "wave": wave,
                    "signal": "belt",
                    "source": r.path + "#" + t.archive_member,
                    "events": events,
                    "quality": t.paper_quality,
                }


