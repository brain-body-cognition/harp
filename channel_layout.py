"""Catalogue native channel clocks and give waveform groups browsable BIDS stems."""

import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
from harp_adapters.calibration import channel_metadata, source_sensor

NAMES = {
    "PSG_THOR": "thoracic_effort",
    "Resp C": "thoracic_effort",
    "CHEST": "thoracic_effort",
    "Resp chest": "thoracic_effort",
    "thor": "thoracic_effort",
    "thorax": "thoracic_effort",
    "chest_mm": "chest_displacement",
    "abdomen_mm": "abdominal_displacement",
    "PSG_ABD": "abdominal_effort",
    "Resp A": "abdominal_effort",
    "ABD": "abdominal_effort",
    "Resp abdomen": "abdominal_effort",
    "ab": "abdominal_effort",
    "abdomen": "abdominal_effort",
    "PSG_THER": "nasal_thermal",
    "PSG_CAN": "nasal_pressure",
    "Resp nasal": "nasal_airflow",
    "Resp N": "nasal_airflow",
    "AIRFLOW": "airflow",
    "flow_l_s": "airflow",
    "pressure_cmh2o": "airway_pressure",
    "volume_l": "tidal_volume",
    "RESP": "thoracic_impedance",
    "CO2": "carbon_dioxide",
    "RIP": "inductance_belt",
    "Force": "force_belt",
    "PZT": "piezoelectric_belt",
    "SpO2": "oxygen_saturation",
    "SaO2": "oxygen_saturation",
    "resp_wave": "ecg_derived_respiration",
    "belt": "respiratory_belt",
    "resp": "respiration",
    "time_s": "time",
    "timestamp_s": "device_timestamp",
    "co2": "carbon_dioxide",
    "O2": "oxygen",
    "capnography": "carbon_dioxide",
    "Respiration": "respiratory_belt",
    "Pulse": "pulse",
    "pleth": "pulse",
}
VENTURI = dict(
    time_s="Time [s]",
    pressure_cmh2o="Pressure [cmH2O]",
    flow_l_s="Flow [L/s]",
    volume_l="V_tidal [L]",
    chest_mm="Chest [mm]",
    abdomen_mm="Abd [mm]",
)


def label(value):
    x = re.sub(r"[^a-zA-Z0-9]", "", str(value))
    if not x:
        raise ValueError(f"Empty BIDS label for {value!r}")
    return x


def layout(root, frames):
    people = {
        p["participant_id"]: str(p["source_person"]) for p in frames["participants"]
    }
    qc = {q["run_id"]: q for q in frames["sensor_qc"]}
    channels = defaultdict(list)
    for c in frames["channels"]:
        channels[c["run_id"]].append(c)
    visits = defaultdict(dict)
    takes = defaultdict(int)

    # Stable numeric ordering of source records, including BOAS sub-2 before sub-10.
    def natural(r):
        return re.split(r"(\d+)", r["run_id"])[0], tuple(
            int(x) if x.isdigit() else x for x in re.split(r"(\d+)", r["run_id"])
        )

    for r in sorted(frames["runs"], key=natural):
        ds = r["dataset"]
        rid = r["run_id"]
        pid = r["participant_id"]
        person = people.get(pid)
        if person is None:
            sub = "rec" + label(r["source_record"])
        else:
            sub = label(re.sub("^sub-", "", person))
            if ds == "boas":
                sub = sub.zfill(3)
        folder = Path("waveforms") / ds / ("sub-" + sub)
        stem = "sub-" + sub
        if (
            person is not None
            and pd.notna(r["session_id"])
            and ds not in ("grip", "wearable", "bidmc")
        ):
            mapping = visits[ds, sub]
            visit = mapping.setdefault(r["session_id"], len(mapping) + 1)
            ses = f"ses-{visit:02}"
            if ds == "boas":
                ses = "ses-rec" + label(r["source_record"].removeprefix("sub-"))
            elif ds == "schumann":
                ses = "ses-" + r["source_record"].split("_")[1].zfill(2)
            elif ds == "lemon":
                ses = r["source_record"].split("_")[0]
            elif ds == "soroka":
                ses = (
                    "ses-baseline"
                    if r["source_record"] == person
                    else "ses-" + label(r["source_record"])
                )
            elif ds == "aabc":
                ses = "ses-" + label(str(r["session_id"]).rsplit("_", 1)[-1])
            elif ds not in ("hcp", "wearable", "nki_rockland", "ds000113", "bbbd", "lmu_eeg"):
                ses = "ses-rec" + label(r["source_record"])
            folder = folder / ses
            stem += "_" + ses
        task = (
            "sleep"
            if ds in ("boas", "psg_ipa", "challenge", "apnea_ecg", "ucddb", "capslpdb")
            else label(r["condition"]).lower()
        )
        stem += "_task-" + task
        takes[ds, stem] += 1
        if ds not in ("boas", "psg_ipa", "challenge", "apnea_ecg") or takes[ds, stem] > 1:
            stem += f"_run-{takes[ds, stem]:02}"
        ref = (
            "associated scan start"
            if ds in (
                "grip",
                "lemon",
                "nki_rockland",
                "ds002785",
                "ds002790",
                "ds000113",
                "ds000030",
                "ds005418",
            )
            else (
                "source time axis"
                if ds
                in (
                    "cpap",
                    "peep",
                    "canterbury",
                    "szymanski",
                    "schumann",
                )
                else "recording start"
            )
        )
        r["time_reference_id"] = rid
        r["time_zero"] = ref
        r["first_sample_to_scan_start_s"] = (
            r["start_s"] if ref == "associated scan start" else None
        )
        grids = defaultdict(list)
        for c in channels[rid]:
            grids[c["waveform"]].append(c)
        n_time_grids = sum(
            1 for cols in grids.values() if any(c["channel"] == "time_s" for c in cols)
        )
        main = r["waveform"]
        for old, cols in grids.items():
            fs = cols[0]["fs_hz"]
            tag = (
                "respiratory" if len(grids) == 1 else f"grid{int(round(fs * 1000))}mHz"
            )
            modality = (
                "func"
                if ds
                in (
                    "grip",
                    "hcp",
                    "ds003974",
                    "ds003872",
                    "lemon",
                    "aabc",
                    "nki_rockland",
                    "wand",
                    "ds002785",
                    "ds002790",
                    "ds000113",
                    "ds000030",
                    "ds005418",
                )
                else (
                    "eeg"
                    if ds
                    in ("boas", "psg_ipa", "challenge", "ucddb", "capslpdb", "bbbd", "lmu_eeg")
                    else "meg"
                    if ds == "hcp_meg"
                    else "beh"
                )
            )
            rel = folder / modality / (stem + "_recording-" + tag + "_physio.parquet")
            if (root / rel).exists():
                raise ValueError(f"Waveform path collision {rel}")
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / old).rename(root / rel)
            if old == main:
                r["waveform"] = str(rel)
            explicit = "time_s" if any(c["channel"] == "time_s" for c in cols) else None
            seen_std = {}
            for c in cols:
                name = c["channel"]
                c["waveform"] = str(rel)
                base_std = NAMES.get(
                    name, re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "channel"
                )
                c.update(channel_metadata(ds, name, c))
                base_std = source_sensor(ds, name, c) or base_std
                if name == "time_s" and n_time_grids > 1:
                    base_std = f"time_{tag}"
                if base_std in seen_std:
                    seen_std[base_std] += 1
                    c["standard_name"] = f"{base_std}_{seen_std[base_std]}"
                else:
                    seen_std[base_std] = 1
                    c["standard_name"] = base_std
                c["source_label"] = (
                    c.get("source_label", VENTURI.get(name, name))
                    if ds in ("cpap", "peep", "canterbury")
                    else c.get("source_label") or name
                )
                if ds == "shafiq" and name != "time_s":
                    c["source_label"] = "mp36_s row " + str(
                        ["switch", "belt", "ecg", "nasal_thermal"].index(name) + 1
                    )
                c["clock_id"] = rid + "_" + tag
                c["time_reference_id"] = rid
                c["time_zero"] = ref
                c["start_s"] = c.get("start_s", r["start_s"])
                c["time_column"] = c.get("time_column", explicit)
                c["polarity_evidence"] = (
                    qc[rid]["polarity_evidence"]
                    if name == qc[rid]["source_channel"]
                    else None
                )
                if name == "time_s":
                    c["unit"] = "s"
                if name == qc[rid]["source_channel"] and not c.get("prefilter"):
                    c["prefilter"] = qc[rid].get("hardware_passband")
    # The staging layout is gone once all file links have been moved.
    for p in sorted(
        (root / "waveforms").rglob("*"), key=lambda p: len(p.parts), reverse=True
    ):
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()
